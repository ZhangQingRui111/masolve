"""题型规格表 —— 全链唯一事实来源(single source of truth)。

范围界定：按教材《工程力学》章节配比，只做有闭式解且教材给答案的计算题。
16 个题型 = 32 题，每个题型各 2 题 —— 代码里的题型数 = 评测覆盖的题型数，不留未评测的死代码。

章节覆盖（详见 README「范围界定」）：
  静力学   §2-1～2-2 汇交力系合成 | §2-3 力对点之矩 | §3-2 平衡方程（支座反力）
           §3-5 静定桁架内力 | §5-1～5-3 摩擦
  材料力学 §7-3 轴向应力 | §7-7 轴向变形 | §8-1 剪切实用计算 | §9-4 扭转应力
           §9-5 扭转变形 | §10-3 平行移轴 | §12-2 弯曲正应力 | §13-4 弯曲变形
           §14-2 平面应力状态 | §15-2 拉压与弯曲组合 | §16-3 压杆稳定

设计要点：
- prompt 里的参数说明、代码里的路由表、评测集的单位，全部由这里生成。
- range 用于节点 5 的物理合理性自检（量纲之外的第二道闸）。
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 参数单位一律固定，抽取节点只负责"换算到该单位"，不做单位自由的想象。
TYPE_SPEC = {
    # ==================== 第 1 篇 静力学 ====================
    "resultant_force": {
        "name_zh": "平面汇交力系的合力",
        "when": "两个共点力的夹角已知，求合力大小（章节 §2-1～2-2）",
        "formula": "R = sqrt(F1^2 + F2^2 + 2*F1*F2*cos(theta))",
        "params": [
            {"name": "F1", "unit": "N", "desc": "第一个力的大小"},
            {"name": "F2", "unit": "N", "desc": "第二个力的大小"},
            {"name": "theta", "unit": "deg", "desc": "两力之间的夹角"},
        ],
        "answer_unit": "N",
        "range": [0.0, 1e7],
    },
    "moment_of_force": {
        "name_zh": "平面力对点之矩",
        "when": "已知力的大小、作用点坐标(x,y)与方向角，求对矩心之矩（§2-3，逆时针为正）",
        "formula": "M = x*Fy - y*Fx, Fx=F*cos(alpha), Fy=F*sin(alpha)",
        "params": [
            {"name": "F", "unit": "N", "desc": "力的大小"},
            {"name": "x", "unit": "mm", "desc": "作用点相对矩心的 x 坐标"},
            {"name": "y", "unit": "mm", "desc": "作用点相对矩心的 y 坐标"},
            {"name": "alpha", "unit": "deg", "desc": "力与 x 轴正方向的夹角"},
        ],
        "answer_unit": "N*m",
        "range": [-1e6, 1e6],
    },
    "reaction_simply_supported": {
        "name_zh": "简支梁支座反力",
        "when": "简支梁受集中力，求 A 端（左端）支座反力（§3-2 平衡方程）",
        "formula": "Ra = F*(L-a)/L",
        "params": [
            {"name": "F", "unit": "N", "desc": "集中力大小"},
            {"name": "L", "unit": "mm", "desc": "梁的跨度"},
            {"name": "a", "unit": "mm", "desc": "集中力作用点到 A 端的距离"},
        ],
        "answer_unit": "kN",
        "range": [0.0, 1e6],
    },
    "truss_member_force": {
        "name_zh": "静定桁架杆件内力（节点法）",
        "when": "对称平面桁架节点受竖向力，两杆与水平线夹角相同，求杆件内力（§3-5）",
        "formula": "N = P/(2*sin(theta))",
        "params": [
            {"name": "P", "unit": "N", "desc": "节点的竖向荷载"},
            {"name": "theta", "unit": "deg", "desc": "杆件与水平线的夹角"},
        ],
        "answer_unit": "kN",
        "range": [0.0, 1e6],
    },
    "friction_limit": {
        "name_zh": "斜面上的最大静摩擦力",
        "when": "物块置于斜面，已知重量与静摩擦系数，求最大静摩擦力（§5-1～5-3，水平面取 theta=0）",
        "formula": "Fmax = f*W*cos(theta)",
        "params": [
            {"name": "W", "unit": "N", "desc": "物块重量"},
            {"name": "f", "unit": "-", "desc": "静摩擦系数"},
            {"name": "theta", "unit": "deg", "desc": "斜面倾角（水平面填 0）"},
        ],
        "answer_unit": "N",
        "range": [0.0, 1e6],
    },
    # ==================== 第 2 篇 材料力学 ====================
    "axial_stress": {
        "name_zh": "轴向拉压正应力",
        "when": "等直圆杆受轴力，求横截面正应力（§7-3）",
        "formula": "sigma = F / (pi*d^2/4)",
        "params": [
            {"name": "F", "unit": "N", "desc": "轴向力(拉力为正)"},
            {"name": "d", "unit": "mm", "desc": "圆截面直径"},
        ],
        "answer_unit": "MPa",
        "range": [1e-6, 1e5],
    },
    "axial_deformation": {
        "name_zh": "轴向拉压变形量",
        "when": "等直杆在弹性范围内求伸长/缩短量（§7-7）",
        "formula": "dL = F*L/(E*A)",
        "params": [
            {"name": "F", "unit": "N", "desc": "轴向力"},
            {"name": "L", "unit": "mm", "desc": "杆长"},
            {"name": "A", "unit": "mm^2", "desc": "横截面积"},
            {"name": "E", "unit": "MPa", "desc": "弹性模量"},
        ],
        "answer_unit": "mm",
        "range": [1e-9, 1e5],
    },
    "shear_stress": {
        "name_zh": "连接件的剪切实用计算",
        "when": "螺栓/铆钉承受剪力，求平均剪应力（§8-1）",
        "formula": "tau = F/(n*pi*d^2/4), n 为剪切面数(单剪 1, 双剪 2)",
        "params": [
            {"name": "F", "unit": "N", "desc": "传递的剪力"},
            {"name": "d", "unit": "mm", "desc": "螺栓/铆钉直径"},
            {"name": "n", "unit": "-", "desc": "剪切面数（单剪 1，双剪 2）"},
        ],
        "answer_unit": "MPa",
        "range": [1e-6, 1e5],
    },
    "torsion_shear": {
        "name_zh": "圆轴扭转最大剪应力",
        "when": "实心圆轴受扭矩，求表面最大剪应力（§9-4）",
        "formula": "tau = T/(pi*d^3/16)",
        "params": [
            {"name": "T", "unit": "N*mm", "desc": "扭矩"},
            {"name": "d", "unit": "mm", "desc": "轴的直径"},
        ],
        "answer_unit": "MPa",
        "range": [1e-6, 1e5],
    },
    "torsion_angle": {
        "name_zh": "圆轴扭转角",
        "when": "实心圆轴，求两端截面的相对扭转角（§9-5）",
        "formula": "phi = T*L/(G*Ip), Ip=pi*d^4/32, 结果换算为度",
        "params": [
            {"name": "T", "unit": "N*mm", "desc": "扭矩"},
            {"name": "L", "unit": "mm", "desc": "轴段长度"},
            {"name": "G", "unit": "MPa", "desc": "切变模量"},
            {"name": "d", "unit": "mm", "desc": "轴的直径"},
        ],
        "answer_unit": "deg",
        "range": [0.0, 360.0],
    },
    "section_inertia_parallel": {
        "name_zh": "平行移轴后的惯性矩",
        "when": "矩形截面，求对与形心轴平行、相距 offset 的轴的惯性矩（§10-3）",
        "formula": "I = b*h^3/12 + b*h*offset^2（求对底边则 offset=h/2）",
        "params": [
            {"name": "b", "unit": "mm", "desc": "截面宽度"},
            {"name": "h", "unit": "mm", "desc": "截面高度"},
            {"name": "offset", "unit": "mm", "desc": "目标轴到形心轴的距离"},
        ],
        "answer_unit": "mm^4",
        "range": [1e-9, 1e20],
    },
    "bending_stress": {
        "name_zh": "梁的弯曲正应力",
        "when": "矩形截面梁，求最大弯曲正应力（§12-2）",
        "formula": "simply_supported_center: M=F*L/4 ; cantilever_end: M=F*L ; sigma=M/(b*h^2/6)",
        "params": [
            {"name": "F", "unit": "N", "desc": "集中力"},
            {"name": "L", "unit": "mm", "desc": "梁长(或跨长)"},
            {"name": "b", "unit": "mm", "desc": "截面宽度"},
            {"name": "h", "unit": "mm", "desc": "截面高度"},
            {
                "name": "case",
                "unit": "-",
                "desc": "支持形式",
                "enum": ["simply_supported_center", "cantilever_end"],
            },
        ],
        "answer_unit": "MPa",
        "range": [1e-6, 1e5],
    },
    "bending_deflection": {
        "name_zh": "梁的最大挠度",
        "when": "矩形截面等直梁，求最大挠度（§13-4 叠加法）",
        "formula": "simply_supported_center: d=F*L^3/(48*E*I) ; cantilever_end: d=F*L^3/(3*E*I) ; I=b*h^3/12",
        "params": [
            {"name": "F", "unit": "N", "desc": "集中力"},
            {"name": "L", "unit": "mm", "desc": "梁长(或跨长)"},
            {"name": "E", "unit": "MPa", "desc": "弹性模量"},
            {"name": "b", "unit": "mm", "desc": "截面宽度"},
            {"name": "h", "unit": "mm", "desc": "截面高度"},
            {
                "name": "case",
                "unit": "-",
                "desc": "支持形式",
                "enum": ["simply_supported_center", "cantilever_end"],
            },
        ],
        "answer_unit": "mm",
        "range": [1e-9, 1e5],
    },
    "principal_stress": {
        "name_zh": "平面应力状态的主应力",
        "when": "已知 sigma_x, sigma_y, tau_xy，求最大主应力（§14-2）",
        "formula": "sigma1 = (sx+sy)/2 + sqrt(((sx-sy)/2)^2 + txy^2)",
        "params": [
            {"name": "sx", "unit": "MPa", "desc": "x 向正应力(拉为正)"},
            {"name": "sy", "unit": "MPa", "desc": "y 向正应力"},
            {"name": "txy", "unit": "MPa", "desc": "切应力"},
        ],
        "answer_unit": "MPa",
        "range": [-1e5, 1e5],
    },
    "combined_stress": {
        "name_zh": "拉压与弯曲组合的最大正应力",
        "when": "圆截面杆受偏心压力，求截面边缘最大压应力（§15-2）",
        "formula": "sigma = F/(pi*d^2/4) + F*e/(pi*d^3/32)",
        "params": [
            {"name": "F", "unit": "N", "desc": "压力(取正值)"},
            {"name": "d", "unit": "mm", "desc": "圆截面直径"},
            {"name": "e", "unit": "mm", "desc": "偏心距"},
        ],
        "answer_unit": "MPa",
        "range": [1e-6, 1e5],
    },
    "buckling": {
        "name_zh": "压杆临界力(欧拉)",
        "when": "细长压杆，线弹性失稳，求临界力（§16-3）",
        "formula": "Pcr = pi^2*E*I/(mu*L)^2 ; I=pi*d^4/64",
        "params": [
            {"name": "E", "unit": "MPa", "desc": "弹性模量"},
            {"name": "d", "unit": "mm", "desc": "圆截面直径"},
            {"name": "L", "unit": "mm", "desc": "杆长"},
            {"name": "mu", "unit": "-", "desc": "长度系数(两端铰支1.0, 一端固定一端自由2.0, 两端固定0.5)"},
        ],
        "answer_unit": "kN",
        "range": [1e-9, 1e6],
    },
}

TYPES = list(TYPE_SPEC.keys())


def type_menu() -> str:
    """给节点 1 的题型清单（含适用场景），保证分类器只在这些枚举里选。"""
    lines = []
    for key, spec in TYPE_SPEC.items():
        lines.append(f"- `{key}`：{spec['name_zh']}｜适用：{spec['when']}")
    return "\n".join(lines)


def param_spec_json(qtype: str) -> str:
    import json

    return json.dumps(
        {"type": qtype, "answer_unit": TYPE_SPEC[qtype]["answer_unit"],
         "params": TYPE_SPEC[qtype]["params"]},
        ensure_ascii=False,
        indent=2,
    )
