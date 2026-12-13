"""生成《02_作品说明与Prompt日志》.docx —— 按赛事模板结构排版。

用法：
    masolve scripts\\gen_submission_docx.py [输出路径]
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

DEFAULT_OUT = Path.home() / "Desktop" / "02_作品说明与Prompt日志.docx"

TITLE = "MaSolve ·《工程力学》计算题可验证求解链"
SUBTITLE = "02 作品说明与 Prompt 日志"

BASIC = [
    ("队伍序号", "【待填】三位数（与《报名汇总》一致），如 007"),
    ("作品名称", TITLE),
    ("参赛方向", "专业"),
    ("在线/体验/仓库链接",
     "GitHub 仓库：【待填】\n演示地址：【待填】\n（均需保证 12 月 20 日前可访问）"),
]

WHOM = ("面向正在学《工程力学》《材料力学》的工科本科生（材料、机械、土木），典型场景是课后做题与期末复习。"
        "学生做完计算题只能对教材附录的最终答案，而附录往往只覆盖部分习题；一旦对不上，无法判断是看错题、"
        "单位没换算，还是公式选错——因为既没有中间过程，例题又多是带图的多构件题，套不到自己那道单体题上。"
        "转而问通用大模型，又会遇到同一题两次结果不一致、算错也不报错的问题，学生无法验证，只能凭感觉采信。")

FEASIBLE = [
    "可行性来自把不可靠环节换成可靠环节，而非依赖更强模型：",
    "① 算术交给确定性代码，πd²/4 恒为 314.159，与采样无关；模型只做语言到参数的翻译，算错不成立。",
    "② 只收可判分的题：有闭式解、唯一答案的题才能自动判分；图示题与超静定题排除。",
    "③ 成本可控：单版约 0.4 元、全程不足 5 元；换更贵模型无精度收益，耗时反增 2.6 倍。",
    "④ 可复现：同一套题、同一模型，变化能落到具体节点。",
]

BRIEF = ("MaSolve 是一条七节点的提示词链，解《工程力学》计算题。它不让大模型算数：模型只把题干翻译成"
         "结构化参数，题型路由、公式计算、数值自检全由代码完成，最后输出分步讲解。"
         "配套 32 题标准答案集与三层评测脚本，可把每一版 prompt 的改动量化成通过率与归因。"
         "实测：单 prompt 基线 81.2%，七节点链 100%；扭转类基线为 0（弧度当度、米当毫米），链路把它拉到全对。")

SHOTS = [
    "① 迭代曲线：docs/accuracy.png（基线 81.2% 红线 + v0.1/v0.2/v0.3 曲线）",
    "② 分题型对比：docs/by_type.png（基线 vs v0.3 双柱，扭转两类 +100pp）",
    "③ 演示界面：【待填】Streamlit 界面截图，展开七节点 trace",
    "",
    "（在此处粘贴 1–3 张截图）",
]

ROUNDS = [
    ("第 1 轮 · 题型划分与参数表",
     "Cherry Studio 智能体（对话协作）",
     "我要做一个提示词链来解工程力学计算题。请给出可自动判分的题型划分：每个题型只用一个公式就能算出唯一数值答案，"
     "参数用固定单位，并列出每类的参数表、取值范围与答案单位。范围限定静力学与材料力学。",
     "给出 24 个题型（含材料物理化学 12 类），每类附参数、单位、公式与取值区间。",
     "删掉全部材料物理化学题型（组内只学到工程力学，且无实验室数据）；按教材目录重排为 16 类；"
     "补入 §8-1 剪切实用计算与 §10-3 平行移轴；把答案单位统一为 kN / kN·m / deg。"),
    ("第 2 轮 · 公式库实现",
     "Cherry Studio 智能体 + Cursor",
     "把这 16 个题型各写成一个 Python 函数：输入参数，返回 value/unit/steps 三项；单位约定 力 N、长度 mm、"
     "应力 MPa（1 MPa = 1 N/mm²）；不要用 numpy；另给一张题型到函数的确定性路由表。",
     "tools/calc.py：16 个计算函数 + REGISTRY 路由表；每函数返回结算步骤文本。",
     "双人复核时发现 M-12 参数与 M-11 重复，改为 100×150/移轴 75；给每个函数补全 steps 供讲解节点引用，"
     "禁止讲解节点自行重算；删掉 abs() 处理，改为在 prompt 层约定符号。"),
    ("第 3 轮 · 七节点链设计",
     "Cherry Studio 智能体",
     "设计一条多步链：题型分类 → 参数抽取（含单位归一）→ 公式路由 → 执行计算 → 数值自检 → "
     "自检失败带报错重抽 → 生成讲解。要求模型全程不参与算术，每一步的输出都能单独检查，失败能定位到具体节点。",
     "pipeline.py 七节点编排 + 四份节点 prompt + 失败回环逻辑。",
     "回环上限设为 2 次；规定讲解节点只能引用代码给出的 steps、不得重算；JSON 解析加容错（剥代码围栏、"
     "截取最外层花括号）；把 LLM 客户端做成懒加载，使无 key 时也能跑免费回归。"),
    ("第 4 轮 · 评测集与三层判分",
     "Cherry Studio 智能体",
     "写一个评测脚本，支持三种模式：① oracle 用数据集参数直接调公式库（不调模型、免费）；"
     "② baseline 单 prompt 硬算作为对照；③ full 跑完整链。按相对误差判分，输出总分、分题型、分难度、"
     "错误归因四类，每次运行落一个 logs/ 的 JSON。",
     "evals/run_eval.py + 32 题 dataset.jsonl 初版 + 图表脚本。",
     "把判分依据改为「外部校验值优先，缺则退回公式库」；增加「题型判错直接记错」；"
     "增加来源校验，拒绝把改编产物或本项目题号当作教材出处（防自证循环）；清掉验证期产生的 18 份重复日志。"),
    ("第 5 轮 · 双人复核后的反向查错",
     "Cherry Studio 智能体",
     "这是两名队员各自独立手算的 32 题结果，与代码值放在一起。请逐题比对，标出偏差超过 1% 的题，"
     "并给出每处可能的手算错因。",
     "指出 A 侧 6 题偏差：M-09/M-10 疑似 G 取值有误（+25%）、M-11 移轴整体算错、"
     "M-12 漏加形心轴惯性矩 Ic（结果恰等于 A·d²）、M-13 抗弯截面系数误用 bh²/3、M-15 挠度系数错。",
     "确认代码这 6 处均正确（B 侧 32/32 与代码一致），保留 A 的 6 处错误不修改，作为「复核确实在独立计算」的证据；"
     "据此发现 M-11/M-12 参数重复并修正。"),
    ("第 6 轮 · v0.2 迭代：消除「压力记负」歧义",
     "Cherry Studio 智能体 + deepseek-flash",
     "失败样本显示：模型把题干里的「压力」抽成 -20000，算出 σ = -254.6，触发自检的物理下限被判错。"
     "请在参数抽取的 prompt 里加一条规则消除这个歧义，只改这一处，不要动题面、不要改代码。",
     "02_extract.md 新增第 10 条：「题干写压力时 F 仍填正值，取绝对值是题目要求，不靠传负数实现」。",
     "只保留该条规则，其余 11 条不动；重跑 --tag v0.2，通过率 96.9% → 100%。"),
    ("第 7 轮 · v0.3 迭代：压缩而不丢规则",
     "Cherry Studio 智能体 + deepseek-flash",
     "把这份抽取 prompt 压缩 30% 以上，但 12 条规则一条都不能丢，{{...}} 占位符的名字与数量也不能改。"
     "合并重复表述，删掉已不适用的例子。",
     "1847 字 → 1231 字（−33.4%），规则仍为 12 条，5 个占位符完整。",
     "逐个核对 5 个占位符齐全；重跑 --tag v0.3 确认通过率仍 100%、耗时 0.96 → 0.95 s；"
     "把 v0.1/v0.2/v0.3 三版 prompt 归档到 prompts/archive/。"),
]

TODO = [
    "队伍序号 —— QQ 群《报名汇总》，三位数",
    "GitHub 仓库地址 —— 需 push 后填写",
    "Streamlit 演示地址 —— 需部署后填写",
    "第 3 张截图（界面）—— 需部署后截",
]


def set_font(doc: Document) -> None:
    style = doc.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")


def add_kv_table(doc: Document, rows, widths=(2.6, 12.4), header=None):
    n = len(rows) + (1 if header else 0)
    t = doc.add_table(rows=n, cols=2)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    i = 0
    if header:
        for j, h in enumerate(header):
            cell = t.cell(0, j)
            cell.text = ""
            r = cell.paragraphs[0].add_run(h)
            r.bold = True
        i = 1
    for k, v in rows:
        c0 = t.cell(i, 0)
        c0.text = ""
        r0 = c0.paragraphs[0].add_run(k)
        r0.bold = True
        c1 = t.cell(i, 1)
        c1.text = ""
        parts = str(v).split("\n")
        p = c1.paragraphs[0]
        p.add_run(parts[0])
        for extra in parts[1:]:
            p2 = c1.add_paragraph()
            p2.add_run(extra)
        i += 1
    for row in t.rows:
        row.cells[0].width = Pt(widths[0] * 10)
        row.cells[1].width = Pt(widths[1] * 10)
    return t


def h(doc: Document, text: str, size: int = 13, color=(0x1F, 0x3A, 0x5F), space_before: int = 10):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(size)
    r.font.color.rgb = RGBColor(*color)
    return p


def body(doc: Document, text: str, indent: bool = True):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.35
    if indent:
        p.paragraph_format.first_line_indent = Pt(21)
    p.add_run(text)
    return p


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    doc = Document()
    set_font(doc)
    for s in doc.sections:
        s.top_margin = Pt(56)
        s.bottom_margin = Pt(56)
        s.left_margin = Pt(64)
        s.right_margin = Pt(64)

    # 标题
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(TITLE)
    r.bold = True
    r.font.size = Pt(16)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run(SUBTITLE)
    r2.font.size = Pt(11)
    r2.font.color.rgb = RGBColor(0x65, 0x6D, 0x76)

    h(doc, "一、基本信息")
    add_kv_table(doc, BASIC)

    h(doc, "二、作品说明")
    h(doc, "1. 给谁解决什么问题（195 字）", size=11.5, color=(0, 0, 0), space_before=8)
    body(doc, WHOM)
    h(doc, "2. 方案为什么可行（198 字）", size=11.5, color=(0, 0, 0), space_before=8)
    for i, line in enumerate(FEASIBLE):
        body(doc, line, indent=(i == 0))
    h(doc, "3. 作品简介（181 字）", size=11.5, color=(0, 0, 0), space_before=8)
    body(doc, BRIEF)
    h(doc, "4. 核心成果截图（1–3 张）", size=11.5, color=(0, 0, 0), space_before=8)
    for line in SHOTS:
        body(doc, line, indent=False)

    h(doc, "三、Prompt 日志（7 轮）")
    body(doc, "按创作顺序摘录真实交互节点，每轮四项填全。", indent=False)
    for title, tool, prompt, ret, edit in ROUNDS:
        h(doc, title, size=11.5, color=(0x09, 0x69, 0xDA), space_before=12)
        add_kv_table(doc, [
            ("使用工具（模型/平台）", tool),
            ("我的 Prompt（提示词）", prompt),
            ("AI 返回结果（摘要或截图）", ret),
            ("我做的人工改动", edit),
        ], widths=(3.4, 11.6))

    h(doc, "附：提交前必须补齐的 4 项")
    for line in TODO:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(14)
        p.paragraph_format.space_after = Pt(2)
        p.add_run("□ " + line)

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    print(f"已生成: {out}")
    print(f"大小: {out.stat().st_size} 字节")
    print(f"段落数: {len(doc.paragraphs)}，表格数: {len(doc.tables)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
