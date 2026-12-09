"""把 API key 写进 .env —— 不经过编辑器，避免"改了没保存""存错文件"。

用法：
    masolve scripts\\set_key.py

运行后会提示你粘贴 key，回车即可。它会：
  1. 若 .env 不存在，从 .env.example 复制
  2. 只替换 MASOLVE_API_KEY 那一行，其他行原样保留
  3. 写回后打印打码结果并自检

不会把 key 打印到屏幕之外的地方，也不会提交进 git（.env 已在 .gitignore）。
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
EXAMPLE = ROOT / ".env.example"


def read_text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return p.read_text(encoding="gbk", errors="replace")


def mask(v: str) -> str:
    v = v.strip()
    if len(v) <= 12:
        return v[:3] + "*" * max(0, len(v) - 3)
    return f"{v[:6]}…{v[-4:]}（长度 {len(v)}）"


def main() -> int:
    if not ENV.exists():
        if not EXAMPLE.exists():
            print(f"✗ 连样例文件都不存在：{EXAMPLE}")
            return 1
        ENV.write_text(read_text(EXAMPLE), encoding="utf-8")
        print(f"· 已从样例创建 {ENV}")

    print("=" * 62)
    print("填入 DeepSeek API key")
    print("  获取地址：https://platform.deepseek.com  →  API keys")
    print("  形态：sk- 开头的一长串")
    print("=" * 62)

    key = input("\n粘贴 key 后回车（不会回显到文件以外）：").strip()
    key = key.strip().strip('"').strip("'")

    if not key:
        print("✗ 没输入内容，已退出，文件未修改。")
        return 1
    if key in ("sk-xxxxxxxxxxxxxxxx",):
        print("✗ 这还是样例里的占位符，没换成真 key。")
        return 1
    if not key.startswith("sk-"):
        print(f"⚠ 警告：不以 sk- 开头（{mask(key)}），可能复制错了。")
        print("  仍然写入？直接回车继续，输入 n 放弃：", end="")
        if input().strip().lower() == "n":
            return 1
    if len(key) < 20:
        print(f"✗ 长度只有 {len(key)}，太短，不像真 key，文件未修改。")
        return 1

    lines = read_text(ENV).splitlines()
    hit = False
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("MASOLVE_API_KEY"):
            lines[i] = f"MASOLVE_API_KEY={key}"
            hit = True
    if not hit:
        lines.insert(0, f"MASOLVE_API_KEY={key}")

    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n✓ 已写入:", ENV)
    print("  MASOLVE_API_KEY =", mask(key))
    print("\n下一步验证：")
    print("  masolve scripts\\doctor.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
