"""MaSolve 七节点链。

节点划分（前四个用 LLM，后三个用确定性代码 —— 这是本项目最核心的设计主张）：
  1. classify      LLM  题目 -> 题型枚举
  2. extract       LLM  题干 -> 参数 JSON（含单位归一）
  3. route         CODE 题型 -> 公式函数（确定性映射）
  4. execute       CODE 调公式库真实计算
  5. verify        CODE 量纲/数量级/边界自检，失败则回节点 2' 自修复重抽
  6. explain       LLM  用代码算出的步骤生成讲解（禁止自己算数）

LLM 从不做算术，因此"模型算错"这一类错误在结构上被消除。
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from pathlib import Path

from tools.calc import REGISTRY, run_calc
from tools.spec import ROOT, TYPE_SPEC, param_spec_json, type_menu

PROMPT_DIR = ROOT / "prompts"

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-flash"
MAX_REPAIR = int(os.getenv("MASOLVE_MAX_REPAIR", "2"))

# DeepSeek V4 系列默认开启思考模式，会带来两个连锁问题：
#   1) 思考模式不支持 temperature，本项目的 temperature=0 会被静默忽略
#   2) 思维链会先占满 max_tokens，导致 content 为空、JSON 解析失败
# 所以默认关闭思考模式，需要对比时可设 MASOLVE_THINKING=high 打开。
THINKING = os.getenv("MASOLVE_THINKING", "disabled").strip().lower()

# 用于成本核算的单价（元 / 百万 token），按你实际使用的模型改。
PRICE_IN = float(os.getenv("MASOLVE_PRICE_IN", "2.0"))
PRICE_OUT = float(os.getenv("MASOLVE_PRICE_OUT", "8.0"))

_client = None
USAGE = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}


def get_model() -> str:
    return os.getenv("MASOLVE_MODEL", DEFAULT_MODEL)


def get_client():
    global _client
    if _client is None:
        from openai import OpenAI

        key = os.getenv("MASOLVE_API_KEY")
        if not key or not key.strip() or key.strip() in ("sk-xxxxxxxxxxxxxxxx", ""):
            env_path = ROOT / ".env"
            raise RuntimeError(
                "\n" + "=" * 66 + "\n"
                "缺少 MASOLVE_API_KEY。\n\n"
                f"配置文件位置：{env_path}\n"
                f"（当前{'存在' if env_path.exists() else '不存在'}）\n\n"
                "修复方法：\n"
                "  1. 若 .env 不存在：Copy-Item .env.example .env\n"
                "  2. 用 Cursor / 记事本打开 .env，把 MASOLVE_API_KEY 改成真实 key\n"
                "  3. 确认 MASOLVE_MODEL=deepseek-flash、MASOLVE_THINKING=disabled\n\n"
                "验收命令（约 1 分钱）：\n"
                "  masolve evals\\run_eval.py --mode full --limit 3 --tag smoke\n"
                "  （若 masolve 函数未生效：.\\.venv\\Scripts\\python.exe evals\\run_eval.py --mode full --limit 3 --tag smoke）\n"
                + "=" * 66
            )
        _client = OpenAI(
            api_key=key.strip(),
            base_url=os.getenv("MASOLVE_BASE_URL", DEFAULT_BASE_URL),
        )
    return _client


def reset_usage() -> None:
    USAGE.update({"calls": 0, "prompt_tokens": 0, "completion_tokens": 0})


def usage_report() -> dict:
    cost = USAGE["prompt_tokens"] / 1e6 * PRICE_IN + USAGE["completion_tokens"] / 1e6 * PRICE_OUT
    return {**USAGE, "cost_cny": round(cost, 4)}


def _chat(messages: list[dict], temperature: float = 0.0, max_tokens: int = 1000) -> str:
    kwargs = {
        "model": get_model(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    # thinking 对象优先级高于 reasoning_effort（DeepSeek 官方文档）
    if THINKING == "disabled":
        kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
    elif THINKING in ("low", "high", "max"):
        kwargs["reasoning_effort"] = THINKING

    resp = get_client().chat.completions.create(**kwargs)
    if resp.usage:
        USAGE["calls"] += 1
        USAGE["prompt_tokens"] += resp.usage.prompt_tokens
        USAGE["completion_tokens"] += resp.usage.completion_tokens
    return (resp.choices[0].message.content or "").strip()


def load_prompt(name: str) -> str:
    return (PROMPT_DIR / name).read_text(encoding="utf-8")


def fill(template: str, **kw) -> str:
    out = template
    for k, v in kw.items():
        out = out.replace("{{" + k + "}}", str(v))
    return out


def parse_json(text: str) -> dict:
    """容忍模型多嘴：剥代码围栏、截取最外层花括号。"""
    raw = text.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            pass
    raise ValueError(f"模型未返回合法 JSON：{text[:200]}")


# ---------------------------------------------------------------------------
# 节点 1：题型分类
# ---------------------------------------------------------------------------
def node1_classify(question: str) -> dict:
    prompt = fill(load_prompt("01_classify.md"), TYPE_LIST=type_menu(), QUESTION=question)
    data = parse_json(_chat([{"role": "user", "content": prompt}], max_tokens=200))
    qtype = data.get("type")
    if qtype not in TYPE_SPEC:
        raise ValueError(f"分类器给了不在枚举内的题型: {qtype!r}")
    return {"type": qtype, "confidence": data.get("confidence", "medium"),
            "reason": data.get("reason", "")}


# ---------------------------------------------------------------------------
# 节点 2：参数抽取
# ---------------------------------------------------------------------------
def _coerce(qtype: str, params: dict) -> dict:
    """只保留参数表允许的字段，并按字段类型强制转型；防止模型自创字段污染下游。"""
    spec = {p["name"]: p for p in TYPE_SPEC[qtype]["params"]}
    out = {}
    for name, value in (params or {}).items():
        if name not in spec:
            continue
        enum = spec[name].get("enum")
        if enum:
            # 模型可能给出同义写法，做一次轻量归一，避免无谓的回环
            v = str(value).strip().lower().replace("-", "_").replace(" ", "_")
            alias = {
                "simple": "simply_supported_center",
                "simply_supported": "simply_supported_center",
                "center": "simply_supported_center",
                "cantilever": "cantilever_end",
                "cantilever_free_end": "cantilever_end",
                "free_end": "cantilever_end",
            }
            v = alias.get(v, v)
            if v in enum:
                out[name] = v
            continue
        if isinstance(value, str):
            value = value.strip().replace(",", "")
            m = re.match(r"^[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", value)
            if not m:
                continue
            value = float(m.group(0))
        try:
            out[name] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def node2_extract(question: str, qtype: str) -> dict:
    spec = TYPE_SPEC[qtype]
    prompt = fill(
        load_prompt("02_extract.md"),
        TYPE_NAME=qtype,
        TYPE_ZH=spec["name_zh"],
        PARAM_SPEC=param_spec_json(qtype),
        FORMULA=spec["formula"],
        QUESTION=question,
    )
    data = parse_json(_chat([{"role": "user", "content": prompt}], max_tokens=600))
    return {
        "params": _coerce(qtype, data.get("params", {})),
        "missing": data.get("missing", []) or [],
        "assumptions": data.get("assumptions", []) or [],
    }


# ---------------------------------------------------------------------------
# 节点 3：路由（确定性，不经 LLM）
# ---------------------------------------------------------------------------
def node3_route(qtype: str) -> dict:
    if qtype not in REGISTRY:
        raise KeyError(f"题型 {qtype} 没有对应公式函数")
    required = [p["name"] for p in TYPE_SPEC[qtype]["params"]]
    return {"func": REGISTRY[qtype].__name__, "required": required,
            "answer_unit": TYPE_SPEC[qtype]["answer_unit"]}


# ---------------------------------------------------------------------------
# 节点 4：执行计算
# ---------------------------------------------------------------------------
def node4_execute(qtype: str, params: dict) -> dict:
    return run_calc(qtype, params)


# ---------------------------------------------------------------------------
# 节点 5：数值自检（量纲 + 数量级 + 物理边界）
# ---------------------------------------------------------------------------
def node5_verify(qtype: str, params: dict, result: dict) -> dict:
    spec = TYPE_SPEC[qtype]
    problems: list[str] = []

    missing = [p["name"] for p in spec["params"] if p["name"] not in params]
    if missing:
        problems.append("缺少参数: " + ", ".join(missing))

    val = result.get("value")
    if val is None or not isinstance(val, (int, float)) or math.isnan(val) or math.isinf(val):
        problems.append("计算结果不是有限数值")
    else:
        lo, hi = spec["range"]
        if not (lo <= val <= hi):
            problems.append(
                f"结果 {val:.6g} {result.get('unit')} 超出物理合理区间 [{lo}, {hi}]，"
                f"最可能的原因是单位未换算（检查 N/kN、mm/m、MPa/GPa、N·mm/kN·m）"
            )
    if result.get("unit") != spec["answer_unit"]:
        problems.append(f"单位不一致：期望 {spec['answer_unit']}，实际 {result.get('unit')}")

    return {"ok": not problems, "problems": problems}


def node2b_repair(question: str, qtype: str, prev: dict, error: str) -> dict:
    spec = TYPE_SPEC[qtype]
    prompt = fill(
        load_prompt("03_repair.md"),
        ERROR=error,
        TYPE_NAME=qtype,
        TYPE_ZH=spec["name_zh"],
        ANSWER_UNIT=spec["answer_unit"],
        PARAM_SPEC=param_spec_json(qtype),
        PREV_JSON=json.dumps(prev.get("params", {}), ensure_ascii=False),
        QUESTION=question,
    )
    data = parse_json(_chat([{"role": "user", "content": prompt}], max_tokens=600))
    return {
        "params": _coerce(qtype, data.get("params", {})),
        "missing": data.get("missing", []) or [],
        "assumptions": prev.get("assumptions", []) + (data.get("assumptions", []) or []),
        "fatal": bool(data.get("fatal", False)),
        "fix_note": data.get("fix_note", ""),
    }


# ---------------------------------------------------------------------------
# 节点 6：讲解生成
# ---------------------------------------------------------------------------
def node6_explain(question: str, qtype: str, params: dict, result: dict, assumptions: list[str]) -> str:
    spec = TYPE_SPEC[qtype]
    prompt = fill(
        load_prompt("04_explain.md"),
        TYPE_ZH=spec["name_zh"],
        FORMULA=spec["formula"],
        PARAMS_JSON=json.dumps(params, ensure_ascii=False),
        ANSWER_VALUE=f"{result['value']:.6g}",
        ANSWER_UNIT=result["unit"],
        STEPS="\n".join(f"{i}. {s}" for i, s in enumerate(result["steps"], 1)),
        ASSUMPTIONS="; ".join(assumptions) if assumptions else "无",
    )
    return _chat([{"role": "user", "content": prompt}], temperature=0.2, max_tokens=900)


# ---------------------------------------------------------------------------
# 基线（仅用于消融对比，不是产品路径）
# ---------------------------------------------------------------------------
BASELINE_PROMPT = """你是《工程力学》（静力学与材料力学）的助教。解答下面的题目。

要求：最后一行严格按此格式输出，不要写别的：
答案: <数值> <单位>

题目：
{question}"""


def solve_baseline(question: str) -> dict:
    """单 prompt 一步求解 —— 用来回答"拆成七节点到底值不值"。

    刻意让模型自己算数、自己给单位，不做任何校验，以此作为对照组。
    """
    t0 = time.time()
    text = _chat([{"role": "user", "content": BASELINE_PROMPT.format(question=question)}],
                 max_tokens=900)
    m = re.findall(r"答案\s*[:：]\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([^\s，。]*)", text)
    value = float(m[-1][0]) if m else None
    unit = m[-1][1].strip() if m else None
    return {
        "question": question,
        "answer_value": value,
        "answer_unit": unit,
        "ok": value is not None,
        "raw": text,
        "elapsed_s": round(time.time() - t0, 2),
        "usage": usage_report(),
    }


# ---------------------------------------------------------------------------
# 编排
# ---------------------------------------------------------------------------
def solve(question: str, explain: bool = True) -> dict:
    """跑完整条链，返回可落盘的 trace。"""
    trace: dict = {"question": question, "version": os.getenv("MASOLVE_PROMPT_VERSION", "dev")}
    t0 = time.time()

    cls = node1_classify(question)
    trace["node1_classify"] = cls
    qtype = cls["type"]

    ext = node2_extract(question, qtype)
    trace["node2_extract"] = ext

    route = node3_route(qtype)
    trace["node3_route"] = route

    attempts = []
    result, verify = None, None
    max_round = 1 + MAX_REPAIR
    for round_idx in range(max_round):
        try:
            result = node4_execute(qtype, ext["params"])
        except Exception as exc:  # 计算失败也交给自修复，而不是直接崩
            result = None
            verify = {"ok": False, "problems": [f"公式执行失败: {exc}"]}
        else:
            verify = node5_verify(qtype, ext["params"], result)

        attempts.append({"round": round_idx, "params": ext["params"],
                         "result": result, "verify": verify})
        if verify["ok"] or ext.get("fatal"):
            break
        if round_idx == max_round - 1:
            break
        ext = node2b_repair(question, qtype, ext, "\n".join(verify["problems"]))

    trace["node4_execute"] = result
    trace["node5_verify"] = verify
    trace["attempts"] = attempts
    trace["repaired"] = len(attempts) - 1
    trace["params"] = ext["params"]
    trace["missing"] = ext.get("missing", [])
    trace["assumptions"] = ext.get("assumptions", [])
    trace["ok"] = bool(verify and verify["ok"])
    trace["answer_value"] = result.get("value") if result else None
    trace["answer_unit"] = result.get("unit") if result else None

    if explain and result:
        trace["explanation"] = node6_explain(
            question, qtype, ext["params"], result, trace["assumptions"]
        )

    trace["elapsed_s"] = round(time.time() - t0, 2)
    trace["usage"] = usage_report()
    return trace
