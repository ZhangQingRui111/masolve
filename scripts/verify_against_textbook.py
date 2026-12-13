"""教材答案 vs 公式库 —— 外部校验。

回答的问题是：**"你们的公式库算得对不对，凭什么信？"**
答案不是"我们调试过"，而是"每一题都和教材印刷答案对过，最大偏差 X%"。

这个脚本做两件事：
1. 逐题比对 dataset 里的 `tb_answer`（人工抄自教材）与公式库计算值，报告偏差
2. 自动生成 `docs/答案对照表.md` —— 评审可直接看的那一页

用法：
    python scripts/verify_against_textbook.py
    python scripts/verify_against_textbook.py --strict   # 有任何冲突就返回非零（CI 用）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.calc import run_calc  # noqa: E402

DATA = ROOT / "evals" / "dataset.jsonl"
OUT_MD = ROOT / "docs" / "答案对照表.md"

# 判定门限（相对偏差）
OK = 0.01        # ≤1%：教材有效数字截断导致，属正常
MINOR = 0.03     # 1%~3%：需看是否抄错有效数字
CONFLICT = 0.03  # >3%：必须人工裁决


def rel(got: float, want: float) -> float:
    if want == 0:
        return abs(got - want)
    return abs(got - want) / abs(want)


# 防乌龙阀：拦住“把自己的改编产物当成教材”
_FORBIDDEN = ("题目+答案", "改编产物", "dataset", "jsonl", "题目答案修订")
import re as _re
_OWN_ID = _re.compile(r"^[SM]-\d{2}$")
_LOOKS_LIKE_BOOK = _re.compile(r"(习题|例题|例|练习|§|p\.?\s*\d+|第\s*\d+\s*版|复核|手算|内部)")


def check_tb_ref(row: dict) -> str | None:
    """检查 tb_ref 是否真的指向教材。这是防止“自证循环”重演的唯一闸门。"""
    ref = (row.get("tb_ref") or "").strip()
    if not ref:
        return None  # 没填也不报，由 tb_answer 是否为空决定
    for bad in _FORBIDDEN:
        if bad in ref:
            return f"tb_ref 指向了改编产物（含「{bad}」），不是教材，拒绝作为外部真值"
    if _OWN_ID.match(ref):
        return f"tb_ref 是本项目题号「{ref}」，不是教材题号（应形如 习题12-8 / 例9-2）"
    if row.get("tb_answer") is not None and not _LOOKS_LIKE_BOOK.search(ref):
        return f"tb_ref「{ref}」不像教材出处（应含 习题/例/§/页码/版次）"
    return None


def verdict(err: float) -> str:
    if err <= OK:
        return "✅ 一致"
    if err <= CONFLICT:
        return "⚠️ 有效数字差异"
    return "❌ 冲突，需裁决"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    rows = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]

    checked, missing, problems = [], [], []
    stale_tb = []
    for row in rows:
        rid = row["id"]
        bad_ref = check_tb_ref(row)
        if bad_ref:
            problems.append(f"{rid}: {bad_ref}")
        tb = row.get("tb_answer")
        calc = run_calc(row["type"], row["params"])
        calc_val = calc["value"]

        if not isinstance(tb, (int, float)):
            missing.append((rid, row["type"], calc_val, calc["unit"], row.get("tb_ref") or ""))
            continue

        tb_unit = row.get("tb_unit", row.get("unit"))
        if tb_unit != calc["unit"]:
            problems.append(f"{rid}: 教材答案单位 {tb_unit} 与该题规定单位 {calc['unit']} 不一致，请先换算")
            continue

        err = rel(calc_val, float(tb))
        checked.append(
            {
                "id": rid,
                "type": row["type"],
                "tb": float(tb),
                "calc": calc_val,
                "unit": calc["unit"],
                "err": err,
                "verdict": verdict(err),
                "ref": row.get("tb_ref", ""),
                "note": row.get("tb_note", ""),
            }
        )
        if err > CONFLICT:
            problems.append(f"{rid}: 公式库 {calc_val:.6g} 与教材 {tb:.6g} 偏差 {err * 100:.1f}%")

    # ---------------- 终端报告 ----------------
    print(f"共 {len(rows)} 题，其中 {len(checked)} 题已录入教材答案，{len(missing)} 题待补\n")

    if checked:
        worst = max(checked, key=lambda x: x["err"])
        avg = sum(x["err"] for x in checked) / len(checked)
        print(f"与外部校验值的平均偏差: {avg * 100:.3f}%")
        print(f"最大偏差: {worst['id']} —— {worst['err'] * 100:.3f}%（{worst['verdict']}）\n")
        for x in sorted(checked, key=lambda x: -x["err"]):
            print(
                f"  {x['verdict']:<16} {x['id']:<6} 外部 {x['tb']:<10.6g} 公式 {x['calc']:<10.6g} "
                f"{x['unit']:<8} 偏差 {x['err'] * 100:6.3f}%"
            )

    if missing:
        print(f"\n还没有录入外部校验值的题（{len(missing)} 道）：")
        for rid, qtype, v, u, ref in missing:
            tag = f"  [{ref}]" if ref else ""
            print(f"  · {rid:<6} {qtype:<28} 公式库值 {v:.6g} {u}{tag}")

    if problems:
        print(f"\n需要人工裁决（{len(problems)} 条）：")
        for p in problems:
            print(f"  ✗ {p}")

    # ---------------- 生成 Markdown ----------------
    lines = [
        "# 外部校验对照表（教材印刷答案 / 双人独立手算）",
        "",
        "> 本表由 `scripts/verify_against_textbook.py` 自动生成，请勿手改。",
        "> 左列是**外部真值**：教材印刷答案，或两名队员独立手算的结果；",
        "> 中列是**本项目公式库计算值**。两者对得上，公式库才可信。",
        "> 注：「内部复核」来源下偏差恒为 0 是预期的——它证明的是「代码与独立手算一致」，不是「与某本教材一致」。",
        "",
    ]
    if checked:
        avg = sum(x["err"] for x in checked) / len(checked)
        worst = max(checked, key=lambda x: x["err"])
        n_ok = sum(1 for x in checked if x["err"] <= OK)
        lines += [
            f"- 已对照：**{len(checked)} / {len(rows)}** 题",
            f"- 平均偏差：**{avg * 100:.3f}%**，最大偏差：**{worst['err'] * 100:.3f}%**（{worst['id']}）",
            f"- 偏差 ≤1% 的题：**{n_ok} / {len(checked)}**",
            "",
            "| 题号 | 题型 | 外部校验值 | 公式库计算值 | 相对偏差 | 判定 | 出处 |",
            "|---|---|---|---|---|---|---|",
        ]
        for x in checked:
            lines.append(
                f"| {x['id']} | `{x['type']}` | {x['tb']:.6g} {x['unit']} | "
                f"{x['calc']:.6g} {x['unit']} | {x['err'] * 100:.3f}% | {x['verdict']} | {x['ref']} |"
            )
    else:
        lines.append("**尚未录入外部校验值。** 录入后重跑脚本即可生成对照表。")

    if missing:
        lines += ["", f"## 待补外部校验（{len(missing)} 道）", "", "| 题号 | 题型 | 公式库计算值 | 当前标注 |", "|---|---|---|---|"]
        for rid, qtype, v, u, ref in missing:
            lines.append(f"| {rid} | `{qtype}` | {v:.6g} {u} | {ref} |")

    if problems:
        lines += ["", "## 需人工裁决", ""] + [f"- {p}" for p in problems]

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n已生成: {OUT_MD}")

    if args.strict and problems:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
