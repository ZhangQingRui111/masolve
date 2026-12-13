"""MaSolve Streamlit 界面。

设计取向：界面不是"聊天框"，而是**链的可视化**——
每个节点的输入/输出都摊开给评审看，让"这七个节点各干了什么"不证自明。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent

st.set_page_config(page_title="MaSolve · 工程力学计算题求解链", page_icon="🧮", layout="wide")


def _secret(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, default))
    except Exception:
        return default


def fix_latex(text: str) -> str:
    """把模型常用的 LaTeX 定界符归一成 Streamlit/KaTeX 认的 $...$ 与 $$...$$。

    模型时常输出 \\( ... \\) 或 \\[ ... \\]，Streamlit 不认，会原样显示成括号。
    """
    if not text:
        return ""
    text = re.sub(r"\\\[(.+?)\\\]", lambda m: "\n$$\n" + m.group(1).strip() + "\n$$\n", text, flags=re.S)
    text = re.sub(r"\\\((.+?)\\\)", lambda m: "$" + m.group(1).strip() + "$", text, flags=re.S)
    return text


os.environ.setdefault("MASOLVE_API_KEY", _secret("MASOLVE_API_KEY"))
os.environ.setdefault("MASOLVE_BASE_URL", _secret("MASOLVE_BASE_URL", "https://api.deepseek.com/v1"))
os.environ.setdefault("MASOLVE_MODEL", _secret("MASOLVE_MODEL", "deepseek-chat"))

SAMPLES = [
    "矩形截面简支梁，跨长 4 m，跨中作用集中力 20 kN，截面宽 100 mm、高 200 mm，求最大弯曲正应力。",
    "两端铰支的圆截面钢压杆，直径 20 mm，杆长 1 m，E=200 GPa，求欧拉临界力。",
    "简支梁 AB 跨长 6 m，集中力 12 kN 作用在距 A 端 4 m 处，求 A 端支座反力。",
    "直径 50 mm 的实心圆轴，长 1 m，切变模量 G=80 GPa，传递扭矩 1 kN·m，求两端截面的相对扭转角。",
    "平面桁架节点受竖向荷载 P=10 kN，两杆对称布置各与水平线成 45°，求杆件内力。",
]

# ---------------------------------------------------------------- 侧栏
with st.sidebar:
    st.header("运行配置")
    st.text_input("模型", key="model_input", value=os.environ.get("MASOLVE_MODEL", "deepseek-chat"))
    st.caption("任何 OpenAI 兼容服务都行：deepseek-chat / qwen-plus / glm-4-flash …")
    st.text_input("API Base URL", key="base_input", value=os.environ.get("MASOLVE_BASE_URL"))
    st.text_input("Prompt 版本标签", key="ver_input", value="demo")
    show_trace = st.toggle("展开完整 trace", value=True)
    gen_explain = st.toggle("生成讲解（节点 6）", value=True)
    st.divider()
    st.caption(
        "**链的分工**\n\n"
        "节点 1–2：LLM 只做语言→结构\n\n"
        "节点 3–5：代码负责路由、计算、自检\n\n"
        "节点 6：LLM 只解释，不重算"
    )

os.environ["MASOLVE_MODEL"] = st.session_state.get("model_input", "deepseek-chat")
os.environ["MASOLVE_BASE_URL"] = st.session_state.get("base_input", os.environ["MASOLVE_BASE_URL"])
os.environ["MASOLVE_PROMPT_VERSION"] = st.session_state.get("ver_input", "demo")

# ---------------------------------------------------------------- 主体
st.title("MaSolve")
st.caption("《工程力学》计算题的**可验证**求解链（静力学 + 材料力学）—— LLM 从不做算术，答案由代码算出并经自检。")

col_left, col_right = st.columns([3, 2])
with col_left:
    sample = st.selectbox("示例题目", ["（手动输入）"] + SAMPLES)
    default_text = "" if sample == "（手动输入）" else sample
    question = st.text_area("题目", value=default_text, height=130)
    run = st.button("求解", type="primary", use_container_width=True)

with col_right:
    st.markdown(
        "**为什么不让模型自己算？**\n\n"
        "让 LLM 直接算，错误率随题长和单位复杂度上升且不可定位。\n\n"
        "本链把算术交给公式库，模型只输出结构化参数——"
        "于是「算错」这一整类错误在结构上不存在，只剩下单位与抽取问题，"
        "而这两类问题**可以被自检抓出来并回环修复**。"
    )

if run and question.strip():
    if not os.environ.get("MASOLVE_API_KEY"):
        st.error("未配置 MASOLVE_API_KEY。本地写在 .env，部署写在 Streamlit Cloud 的 Secrets 里。")
        st.stop()

    import pipeline

    pipeline.reset_usage()
    with st.spinner("跑链中…"):
        try:
            trace = pipeline.solve(question.strip(), explain=gen_explain)
        except Exception as exc:
            st.exception(exc)
            st.stop()

    if trace.get("answer_value") is None:
        st.error("未能得到答案，见下方 trace 的节点 5 报错信息。")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("答案", f"{trace['answer_value']:.6g} {trace['answer_unit']}")
        c2.metric("自检", "通过" if trace.get("ok") else "未通过")
        c3.metric("耗时 / 回环", f"{trace['elapsed_s']} s", f"重抽 {trace['repaired']} 次")

    if trace.get("explanation"):
        st.markdown("### 讲解")
        st.markdown(fix_latex(trace["explanation"]))

    if show_trace:
        st.markdown("### 节点 trace")
        n1 = trace.get("node1_classify", {})
        with st.expander(f"节点 1 · 题型分类 → {n1.get('type')}（置信度 {n1.get('confidence')}）", expanded=True):
            st.json(n1)

        with st.expander("节点 2 · 参数抽取与单位归一", expanded=True):
            st.json({"params": trace.get("params"), "missing": trace.get("missing"),
                     "assumptions": trace.get("assumptions")})

        with st.expander("节点 3 · 路由（确定性代码）"):
            st.json(trace.get("node3_route"))

        with st.expander("节点 4 · 计算步骤（公式库输出）", expanded=True):
            st.json(trace.get("node4_execute"))

        with st.expander(f"节点 5 · 数值自检 → {'通过' if trace.get('ok') else '失败'}", expanded=True):
            st.json(trace.get("node5_verify"))

        if trace.get("repaired"):
            with st.expander(f"自修复回环记录（{trace['repaired']} 次）"):
                st.json(trace.get("attempts"))

        u = trace.get("usage", {})
        st.caption(
            f"本次消耗：{u.get('calls', 0)} 次调用 / "
            f"{u.get('prompt_tokens', 0)} 输入 token / {u.get('completion_tokens', 0)} 输出 token "
            f"≈ ¥{u.get('cost_cny', 0)}"
        )

        with st.expander("完整 JSON（可直接复制进迭代日志）"):
            st.code(json.dumps(trace, ensure_ascii=False, indent=2), language="json")

elif run:
    st.warning("先输入题目。")
