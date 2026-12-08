"""改完 params 之后，用它重算 answer —— 不要手算。

为什么需要它：answer 是 params 的函数，手算填进去等于把自己算错的数当成"标准答案"，
评测就变成自我确认。所有 answer 一律由公式库生成。

用法：
    python scripts/recalc_answers.py            # 只检查，不写入（安全）
    python scripts/recalc_answers.py --write    # 确认无误后写回 dataset.jsonl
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
from tools.spec import TYPE_SPEC  # noqa: E402

DATA = ROOT / "evals" / "dataset.jsonl"


def rel_err(got: float, want: float) -> float:
    if want == 0:
        return abs(got - want)
    return abs(got - want) / abs(want)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="把重算结果写回文件")
    ap.add_argument("--file", default=str(DATA))
    args = ap.parse_args()

    path = Path(args.file)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    changed, problems = [], []
    stale_tb = []  # answer 变了但 tb_answer 还留着旧值——params 很可能被改过，教材答案已失效
    for row in rows:
        rid, qtype = row["id"], row["type"]

        if qtype not in TYPE_SPEC:
            problems.append(f"{rid}: 题型 `{qtype}` 不在 spec 里")
            continue

        try:
            res = run_calc(qtype, row["params"])
        except Exception as exc:
            problems.append(f"{rid}: 计算失败 —— {exc}")
            continue

        new_val, new_unit = res["value"], res["unit"]
        spec_unit = TYPE_SPEC[qtype]["answer_unit"]

        if new_unit != spec_unit:
            problems.append(f"{rid}: 单位不一致 —— 计算给出 {new_unit}，spec 要求 {spec_unit}")
        if new_unit != row.get("unit"):
            problems.append(f"{rid}: unit 字段是 {row.get('unit')}，实际应为 {new_unit}")

        old_val = row.get("answer")
        if old_val is None:
            problems.append(f"{rid}: 缺少 answer")
        else:
            err = rel_err(new_val, old_val)
            if err > 1e-6:
                changed.append((rid, old_val, new_val, err))
                row["answer"] = new_val
                if row.get("tb_answer") is not None:
                    stale_tb.append((rid, row["tb_answer"], new_val))

        # 顺手做一次物理区间自检，抓"单位忘换算"这类低级错误
        lo, hi = TYPE_SPEC[qtype]["range"]
        if not (lo <= new_val <= hi):
            problems.append(f"{rid}: 结果 {new_val:.6g} 超出合理区间 [{lo}, {hi}]，检查 params 的单位")

        row["unit"] = new_unit

    print(f"共 {len(rows)} 题")
    if problems:
        print(f"\n发现 {len(problems)} 个问题（必须修）：")
        for p in problems:
            print(f"  ✗ {p}")

    if changed:
        print(f"\n发现 {len(changed)} 题 answer 需要更新：")
        for rid, old, new, err in changed:
            print(f"  · {rid}: {old} → {new:.6g}  (原值偏差 {err * 100:.2f}%)")
    else:
        print("\n所有 answer 与公式库一致，无需更新。")

    if stale_tb:
        print("\n" + "!" * 72)
        print(f"警告：以下 {len(stale_tb)} 题已有教材答案，但 answer 刚刚发生变化。")
        print("这说明你动过 params。教材答案是针对教材原题的数字算出来的，")
        print("你一旦改了数字，旧 tb_answer 就不再适用——请逐条确认：")
        for rid, tb, new in stale_tb:
            print(f"  · {rid}: 教材答案仍为 {tb:.6g}，公式库新值 {new:.6g}")
        print("处理方式：① 改回教材原题的数字（推荐）；② 或把该题 tb_answer 置为 null，")
        print("          并在 README 里计入「教材未给答案」的题数，不要留一个失效的旧值。")
        print("确认后再跑 scripts/verify_against_textbook.py 复核。")
        print("!" * 72)

    if not problems and changed and args.write:
        path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
            encoding="utf-8",
        )
        print(f"\n已写回 {path}")
    elif changed and not args.write:
        print("\n（未写入。确认上面每条都符合预期后，加 --write 再跑一次）")

    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
