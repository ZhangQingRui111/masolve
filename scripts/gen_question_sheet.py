"""从 dataset.jsonl 生成两份题目清单。

1. docs/题目清单.md   —— 含答案，供评审翻阅、README 引用
2. docs/题目清单-手算版.html —— 不含答案，留作答区，供两人独立手算（A4 可直接打印）

改完 dataset 重跑本脚本即可，两份清单永远与题库同步。

用法：
    masolve scripts\\gen_question_sheet.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evals" / "dataset.jsonl"
OUT_MD = ROOT / "docs" / "题目清单.md"
OUT_HTML = ROOT / "docs" / "题目清单-手算版.html"

DIFF_ZH = {"easy": "易", "medium": "中", "hard": "难"}


def fmt_cond(params: dict) -> str:
    parts = []
    for k, v in params.items():
        if isinstance(v, (int, float)):
            parts.append(f"{k} = {v:g}")
        else:
            parts.append(f"{k} = {v}")
    return "，".join(parts)


def load_rows():
    return [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]


def gen_md(rows):
    lines = [
        "# 题目清单（含答案）",
        "",
        "> 由 `scripts/gen_question_sheet.py` 自动生成，勿手改。改题库请改 `evals/dataset.jsonl`。",
        "> **含答案的版本只给评审与人读**；组员独立手算请用 `题目清单-手算版.html`（无答案）。",
        "",
        f"共 {len(rows)} 题，静力学 {sum(1 for r in rows if r['topic']=='静力学')} 题 + "
        f"材料力学 {sum(1 for r in rows if r['topic']=='材料力学')} 题，"
        f"覆盖 {len({r['type'] for r in rows})} 个题型。",
        "",
    ]
    for topic in ("静力学", "材料力学"):
        sub = [r for r in rows if r["topic"] == topic]
        lines += ["---", "", f"## {topic}（{len(sub)} 题）", ""]
        for r in sub:
            lines += [
                f"### {r['id']} · {r['chapter']} {r['section']} · {r['type']}",
                "",
                f"**题干**：{r['question']}",
                "",
                f"**已知**：{fmt_cond(r['params'])}",
                "",
                f"**答案**：{r['answer']:.6g} {r['unit']}"
                + (f"　（难度：{DIFF_ZH.get(r['difficulty'], r['difficulty'])}）" if r.get("difficulty") else ""),
                "",
            ]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return OUT_MD


CSS = """
:root{--line:#d0d7de;--ink:#1f2328;--muted:#656d76}
*{box-sizing:border-box}
body{font-family:"Microsoft YaHei","PingFang SC",sans-serif;color:var(--ink);
     max-width:820px;margin:28px auto;padding:0 22px 60px;line-height:1.7;font-size:14px}
h1{font-size:22px;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 18px;font-size:13px}
.box{background:#f6f8fa;border-left:4px solid #0969da;padding:10px 14px;border-radius:4px;margin:14px 0;font-size:13px}
h2{font-size:17px;margin:26px 0 10px;padding-bottom:5px;border-bottom:2px solid var(--line)}
.q{border:1px solid var(--line);border-radius:6px;padding:12px 14px;margin:12px 0;break-inside:avoid}
.qh{font-weight:600;font-size:13.5px;color:#0969da;margin-bottom:6px}
.qt{margin:6px 0}
.cond{background:#fff8c5;border-radius:4px;padding:6px 10px;margin:8px 0;font-size:13px}
.work{margin-top:10px}
.work .lbl{font-size:12px;color:var(--muted);margin-bottom:4px}
.line{border-bottom:1px solid #d8dee4;height:26px}
.ans{border:1px solid var(--line);border-radius:4px;padding:8px 10px;margin-top:8px;font-size:13px}
.foot{margin-top:30px;padding-top:12px;border-top:1px solid var(--line);color:var(--muted);font-size:12px}
@media print{
 body{margin:0;max-width:none;font-size:12px;padding:0}
 .q{page-break-inside:avoid}
 .noprint{display:none}
}
"""


def gen_html(rows):
    head = [
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<title>MaSolve 题目清单 · 手算复核版</title>",
        f"<style>{CSS}</style></head><body>",
        "<h1>题目清单 · 手算复核版</h1>",
        "<p class='sub'>MaSolve · 《工程力学》计算题求解链 · 共 "
        f"{len(rows)} 题 · <b>本版不含答案</b></p>",
        "<div class='box'><b>复核须知（务必遵守）</b><br>"
        "① 两人各自独立计算，<b>不互相看、不看代码输出</b>；<br>"
        "② 单位按题目给出的算，不要自行换算成别的单位；<br>"
        "③ 结果填在本页下方答案框，再统一抄到 <code>docs/内部复核表.md</code>；<br>"
        "④ 与代码值差异 &gt;1% 才算不一致；差异先查单位（kN→N、m→mm、GPa→MPa）。</div>",
    ]
    body = []
    for topic in ("静力学", "材料力学"):
        sub = [r for r in rows if r["topic"] == topic]
        body.append(f"<h2>{topic}（{len(sub)} 题）</h2>")
        for r in sub:
            body += [
                "<div class='q'>",
                f"<div class='qh'>{r['id']} · {r['chapter']} {r['section']} · {r['type']}</div>",
                f"<div class='qt'>{r['question']}</div>",
                f"<div class='cond'><b>已知</b>：{fmt_cond(r['params'])}</div>",
                "<div class='work'><div class='lbl'>计算过程</div>"
                "<div class='line'></div><div class='line'></div><div class='line'></div></div>",
                f"<div class='ans'><b>答案</b>：___________ {r['unit']}</div>",
                "</div>",
            ]
    tail = [
        "<p class='foot'>打印建议：Chrome / Edge 打开 → Ctrl+P → A4 纵向 → 缩放 100% → 勾选背景图形。"
        "每位复核人各打印一份。本页由 <code>scripts/gen_question_sheet.py</code> 生成。</p>",
        "</body></html>",
    ]
    OUT_HTML.write_text("\n".join(head + body + tail), encoding="utf-8")
    return OUT_HTML


def main():
    rows = load_rows()
    md = gen_md(rows)
    html = gen_html(rows)
    print(f"已生成: {md}  ({len(rows)} 题，含答案)")
    print(f"已生成: {html}  ({len(rows)} 题，不含答案，可打印)")


if __name__ == "__main__":
    main()
