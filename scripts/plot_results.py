"""把 logs/ 里的评测结果画成图，输出到 docs/。

背后逻辑：没有现场答辩，图片就是唯一能让评审"一眼看到进步"的东西。
每次跑完评测执行一次，把 docs/accuracy.png 提交进仓库。

用法：
    python scripts/plot_results.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)

# 版本顺序（按你的迭代日志改；不在此表里的 tag 会排在最后）
VERSION_ORDER = ["v0.1", "v0.2", "v0.3", "v0.4", "v0.5", "v1.0"]

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def load_latest_by_tag(mode: str = "full") -> dict:
    """同一 tag 多次跑，取最新一次；不同模型分开算。

    排除以 ablate 开头的 tag：消融实验不是迭代版本，混进曲线会把趋势扯乱。
    """
    latest = {}
    for f in sorted(LOGS.glob(f"eval_{mode}_*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        tag = d.get("tag") or ""
        if tag.startswith("ablate") or tag.startswith("smoke") or tag == "dev":
            continue
        key = (tag, d.get("model"))
        if key not in latest or d["timestamp"] > latest[key]["timestamp"]:
            latest[key] = d
    return latest


def sort_key(tag: str) -> tuple:
    try:
        return (0, VERSION_ORDER.index(tag))
    except ValueError:
        return (1, tag)


def plot_curve(latest: dict) -> None:
    if not latest:
        print("logs/ 里没有 full 模式的评测结果，先跑一次 evals/run_eval.py --mode full")
        return

    models = sorted({k[1] for k in latest})
    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=160)

    for model in models:
        pts = sorted(
            [(k[0], v["summary"]["accuracy"]) for k, v in latest.items() if k[1] == model],
            key=lambda x: sort_key(x[0]),
        )
        xs = [p[0] for p in pts]
        ys = [p[1] * 100 for p in pts]
        ax.plot(xs, ys, marker="o", linewidth=2, label=model)
        for x, y in zip(xs, ys):
            ax.annotate(f"{y:.1f}%", (x, y), textcoords="offset points",
                        xytext=(0, 8), ha="center", fontsize=8)

    ax.set_xlabel("prompt 链版本")
    ax.set_ylabel("评测通过率 (%)")
    ax.set_ylim(0, 105)
    ax.grid(alpha=0.3, linestyle="--")

    # 基线（单 prompt，不拆链）以水平虚线作参照，它不属于迭代版本
    for f in sorted(LOGS.glob("eval_baseline_*.json")):
        try:
            b = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        acc = b["summary"]["accuracy"] * 100
        ax.axhline(acc, color="#d62728", linestyle="--", linewidth=1.4,
                   label=f"单 prompt 基线 {acc:.1f}%")
        ax.annotate(f"基线 {acc:.1f}%", (0, acc), textcoords="offset points",
                    xytext=(2, -12), fontsize=8, color="#d62728")
        break

    ax.set_title("MaSolve 迭代曲线：同一评测集下的通过率")
    ax.legend(fontsize=8)
    fig.tight_layout()
    out = DOCS / "accuracy.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"已保存 {out}")


def plot_by_type(latest: dict) -> None:
    if not latest:
        return
    tag = sorted({k[0] for k in latest}, key=sort_key)[-1]
    cands = [v for k, v in latest.items() if k[0] == tag]
    d = max(cands, key=lambda v: v["timestamp"])
    bt = d["summary"]["by_type"]
    if not bt:
        return

    items = sorted(bt.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(7.2, max(3.0, 0.28 * len(items))), dpi=160)
    ax.barh([k for k, _ in items], [v * 100 for _, v in items], color="#4C78A8")
    ax.set_xlim(0, 105)
    ax.set_xlabel("通过率 (%)")
    ax.set_title(f"分题型通过率（{tag}）")
    for i, (k, v) in enumerate(items):
        ax.text(v * 100 + 1, i, f"{v * 100:.0f}%", va="center", fontsize=7)
    fig.tight_layout()
    out = DOCS / "by_type.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"已保存 {out}")


if __name__ == "__main__":
    latest = load_latest_by_tag("full")
    plot_curve(latest)
    plot_by_type(latest)
