"""诊断 .env 与 API key 配置。

当出现「缺少 MASOLVE_API_KEY」但你已经填过 key 时，跑这个脚本。
它会把查找路径、逐行解析结果、最终环境变量状态全部打出来。

用法：
    masolve scripts\\doctor.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDERS = {"sk-xxxxxxxxxxxxxxxx", "your-key", "xxx", ""}


def mask(v: str) -> str:
    v = v.strip()
    if not v:
        return "（空）"
    if len(v) <= 12:
        return v[0] + "*" * (len(v) - 1)
    return v[:6] + "…" + v[-4:] + f"（长度 {len(v)}）"


def main() -> int:
    print("=" * 70)
    print("MaSolve 配置诊断")
    print("=" * 70)

    print(f"\n[1] 项目根目录（脚本认定的）\n    {ROOT}")
    print(f"    evals/dataset.jsonl 存在: {(ROOT / 'evals' / 'dataset.jsonl').exists()}")

    env_path = ROOT / ".env"
    print(f"\n[2] 期望的配置文件\n    {env_path}")
    print(f"    存在: {env_path.exists()}")
    if not env_path.exists():
        print("\n    ✗ 文件不存在 —— 这就是报错的直接原因")
        print("    修复：Copy-Item .env.example .env  然后填入 key")
        return 1

    raw = env_path.read_bytes()
    print(f"    大小: {len(raw)} 字节 | 有 BOM: {raw[:3] == b'\xef\xbb\xbf'}")

    try:
        text = env_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = env_path.read_text(encoding="gbk", errors="replace")
        print("    ⚠ 文件不是 UTF-8，已按 GBK 读取（不影响使用）")

    print("\n[3] 逐行解析")
    kv: dict[str, str] = {}
    problems: list[str] = []
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            continue
        if "＝" in s or "：" in s:
            problems.append(f"第 {i} 行用了全角符号（＝ 或 ：），应为半角 =")
            print(f"    行 {i}: ✗ 全角符号")
            continue
        if "=" not in s:
            problems.append(f"第 {i} 行没有 = 号：{s[:40]}")
            print(f"    行 {i}: ✗ 缺少 = 号")
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if "#" in v:
            problems.append(f"第 {i} 行 {k} 的值里有 # （行内注释不会被去掉）：{mask(v)}")
        if k in kv:
            problems.append(f"{k} 重复出现（第 {i} 行）；旧版读取逻辑只用第一次出现的值")
        kv[k] = v
        print(f"    行 {i}: {k} = {mask(v)}")

    print("\n[4] 关键字段检查")
    key = kv.get("MASOLVE_API_KEY", "")
    if not kv:
        print("    ✗ 没解析出任何键值对")
    if not key:
        problems.append("MASOLVE_API_KEY 未出现或为空")
        print("    ✗ MASOLVE_API_KEY 缺失")
    elif key in PLACEHOLDERS:
        problems.append(f"MASOLVE_API_KEY 仍是占位符：{key}")
        print(f"    ✗ 还是占位符：{key} —— 请换成真实 key")
    elif not key.startswith("sk-"):
        problems.append("MASOLVE_API_KEY 不以 sk- 开头，可能复制错了")
        print(f"    ⚠ 不以 sk- 开头：{mask(key)}")
    else:
        print(f"    ✓ MASOLVE_API_KEY = {mask(key)}")

    for k, default in (("MASOLVE_MODEL", "deepseek-flash"),
                       ("MASOLVE_THINKING", "disabled"),
                       ("MASOLVE_BASE_URL", "https://api.deepseek.com/v1")):
        v = kv.get(k, default)
        flag = "✓" if k in kv else "·"
        print(f"    {flag} {k} = {v}（{'来自 .env' if k in kv else '未设置，用默认值'}）")
        if k == "MASOLVE_THINKING" and v != "disabled":
            problems.append("MASOLVE_THINKING 不是 disabled，会导致 temperature 失效与 JSON 截断")

    print("\n[5] 当前进程环境变量（可能覆盖 .env）")
    for k in ("MASOLVE_API_KEY", "MASOLVE_MODEL", "MASOLVE_THINKING", "MASOLVE_BASE_URL"):
        v = os.environ.get(k)
        print(f"    {k}: {'未设置' if v is None else mask(v)}")

    print("\n[6] 附近其他 .env 文件（确认你没改错地方）")
    found = []
    for base in (ROOT.parent, Path.home(), Path.home() / "Desktop"):
        p = base / ".env"
        if p.exists() and p.resolve() != env_path.resolve():
            found.append(p)
    if found:
        for p in found:
            print(f"    ⚠ 另有 .env: {p}  ← 如果你改的是这个，脚本读不到")
        problems.append("存在其他 .env 文件，确认改的是项目根目录那个")
    else:
        print("    ✓ 没有歧义的 .env")

    print("\n" + "=" * 70)
    if problems:
        print(f"发现 {len(problems)} 个问题：")
        for p in problems:
            print(f"  ✗ {p}")
        print("=" * 70)
        return 1

    print("配置看起来正常。若仍报缺 key，请确认：")
    print("  · 你是用 masolve（指向项目 .venv）跑的，不是系统 python")
    print("  · 如果是 Streamlit 界面，它的 key 来自 .streamlit/secrets.toml，不是 .env")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
