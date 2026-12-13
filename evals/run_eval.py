"""双层评测：oracle 模式与 full 模式。

- oracle：直接用数据集里的 params 调公式库，跳过 LLM。**免费、秒级**，
  用来保证"数据集答案"与"公式库实现"永远一致（回归测试）。
- full：跑完整七节点链。**这是对外报告的成绩。**

用法：
    python evals/run_eval.py --mode oracle
    python evals/run_eval.py --mode full --tag v0.1
    python evals/run_eval.py --mode full --tag v0.4 --types buckling,bending_stress
    python evals/run_eval.py --mode full --limit 5          # 冒烟测试，几厘钱
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

# Windows 控制台默认 GBK，脚本会打印 σ²/τ/✅ 这类字符，不转 utf-8 会直接 UnicodeEncodeError
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATA = ROOT / "evals" / "dataset.jsonl"
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)


def load_env(path: Path = ROOT / ".env") -> None:
    """极简 .env 读取，避免额外依赖。

    容错三种常见存盘：UTF-8、UTF-8 with BOM（Windows 记事本默认）、GBK（记事本选 "ANSI"）。
    不这样写的话，用户一旦用记事本另存为 ANSI，整个评测会直接 UnicodeDecodeError。
    """
    if not path.exists():
        return
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="gbk", errors="replace")
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def rel_err(got: float, want: float) -> float:
    if want == 0:
        return abs(got - want)
    return abs(got - want) / abs(want)


def expected(row: dict) -> tuple[float, str]:
    """判分依据：有教材答案就用教材答案（外部真值），否则退回公式库算出的 answer。

    为什么要分开：answer 由公式库自己算出，拿它对公式库判分是自证循环。
    tb_answer 是人工从教材抄下来的，不可由代码重算，才是真正的外部校验。
    """
    tb = row.get("tb_answer")
    if isinstance(tb, (int, float)):
        return float(tb), "textbook"
    return float(row["answer"]), "computed"


def load_rows(limit=None, types=None, ids=None):
    rows = []
    for line in DATA.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if types and r["type"] not in types:
            continue
        if ids and r["id"] not in ids:
            continue
        rows.append(r)
    if limit:
        rows = rows[:limit]
    return rows


def evaluate_row(row, mode, explain=False):
    from tools.calc import run_calc

    t0 = time.time()
    if mode == "oracle":
        try:
            res = run_calc(row["type"], row["params"])
            got, unit, ok, note = res["value"], res["unit"], True, ""
        except Exception as exc:
            got, unit, ok, note = None, None, False, f"公式执行失败: {exc}"
    elif mode == "baseline":
        import pipeline

        trace = pipeline.solve_baseline(row["question"])
        got = trace.get("answer_value")
        unit = trace.get("answer_unit")
        ok = bool(trace.get("ok"))
        note = "模型未给出可解析的答案" if not ok else ""
    else:
        import pipeline

        trace = pipeline.solve(row["question"], explain=explain)
        got = trace.get("answer_value")
        unit = trace.get("answer_unit")
        ok = bool(trace.get("ok"))
        note = "; ".join(trace.get("node5_verify", {}).get("problems", []))
        if trace.get("node1_classify", {}).get("type") != row["type"]:
            ok = False
            note = f"题型判错: {trace['node1_classify']['type']} != {row['type']}"

    want, want_src = expected(row)
    correct = ok and got is not None and rel_err(got, want) <= row.get("tol", 0.01)
    return {
        "id": row["id"],
        "type": row["type"],
        "difficulty": row["difficulty"],
        "unit_ok": (unit == row["unit"]) if mode != "baseline" else True,
        "got": got,
        "want": want,
        "want_source": want_src,
        "rel_err": round(rel_err(got, want), 6) if got is not None else None,
        "correct": bool(correct),
        "note": note,
        "elapsed_s": round(time.time() - t0, 2),
    }


def summarize(items):
    n = len(items)
    corr = sum(i["correct"] for i in items)
    by_type, by_diff = {}, {}
    for i in items:
        by_type.setdefault(i["type"], []).append(i["correct"])
        by_diff.setdefault(i["difficulty"], []).append(i["correct"])
    # 归因：失败到底卡在"算"还是"抽"
    error_kind = {"数值错": 0, "单位错": 0, "执行失败": 0, "题型判错": 0}
    for i in items:
        if i["correct"]:
            continue
        if "题型判错" in i["note"]:
            error_kind["题型判错"] += 1
        elif "公式执行失败" in i["note"]:
            error_kind["执行失败"] += 1
        elif not i["unit_ok"]:
            error_kind["单位错"] += 1
        else:
            error_kind["数值错"] += 1
    return {
        "n": n,
        "correct": corr,
        "accuracy": round(corr / n, 4) if n else 0.0,
        "n_textbook_truth": sum(1 for i in items if i.get("want_source") == "textbook"),
        "by_type": {k: round(sum(v) / len(v), 4) for k, v in sorted(by_type.items())},
        "by_difficulty": {k: round(sum(v) / len(v), 4) for k, v in sorted(by_diff.items())},
        "error_kind": error_kind,
        "avg_elapsed_s": round(sum(i["elapsed_s"] for i in items) / n, 2) if n else 0.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["oracle", "full", "baseline"], default="oracle")
    ap.add_argument("--tag", default=None, help="版本标签，如 v0.1；用于画迭代曲线")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--types", default=None, help="逗号分隔的题型过滤")
    ap.add_argument("--ids", default=None, help="逗号分隔的题号过滤")
    ap.add_argument("--explain", action="store_true", help="full 模式下同时生成讲解（更贵）")
    args = ap.parse_args()

    load_env()
    types = set(args.types.split(",")) if args.types else None
    ids = set(args.ids.split(",")) if args.ids else None
    rows = load_rows(args.limit, types, ids)
    if not rows:
        print("没有匹配的题目")
        return

    items = []
    for row in rows:
        item = evaluate_row(row, args.mode, args.explain)
        items.append(item)
        flag = "PASS" if item["correct"] else "FAIL"
        got = f"{item['got']:.6g}" if isinstance(item["got"], (int, float)) else "None"
        print(f"[{flag}] {item['id']:<6} {item['type']:<28} got={got:<12} want={row['answer']:<12} {item['note']}")

    summary = summarize(items)

    tag = args.tag or os.getenv("MASOLVE_PROMPT_VERSION", "dev")
    model = os.getenv("MASOLVE_MODEL", "deepseek-chat")
    payload = {
        "mode": args.mode,
        "tag": tag,
        "model": model if args.mode != "oracle" else "none(oracle)",
        "prompt_version": os.getenv("MASOLVE_PROMPT_VERSION", "dev"),
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "summary": summary,
        "items": items,
    }

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = LOGS / f"eval_{args.mode}_{tag}_{model}_{stamp}.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    fails = LOGS / f"fails_{args.mode}_{tag}.jsonl"
    with fails.open("w", encoding="utf-8") as fh:
        for i in items:
            if not i["correct"]:
                fh.write(json.dumps(i, ensure_ascii=False) + "\n")

    print("\n" + "=" * 72)
    print(f"mode={args.mode}  tag={tag}  model={payload['model']}")
    print(f"总通过率: {summary['correct']}/{summary['n']} = {summary['accuracy'] * 100:.1f}%")
    print(f"判分依据: 其中 {summary['n_textbook_truth']} 题用外部校验值，其余用公式库计算值")
    print(f"分题型: {json.dumps(summary['by_type'], ensure_ascii=False)}")
    print(f"分难度: {json.dumps(summary['by_difficulty'], ensure_ascii=False)}")
    print(f"错误归因: {json.dumps(summary['error_kind'], ensure_ascii=False)}")
    print(f"平均耗时: {summary['avg_elapsed_s']} s/题")
    print(f"明细已写入: {out}")
    print(f"失败清单: {fails}")


if __name__ == "__main__":
    main()
