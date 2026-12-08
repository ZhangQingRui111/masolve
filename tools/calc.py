"""公式库 —— 所有算术都在这里完成，LLM 不参与任何数值计算。

范围：教材《工程力学》第 1 篇 静力学 + 第 2 篇 材料力学，16 个题型
（与 tools/spec.py 一一对应，每个题型在评测集中各有 2 题）。

单位约定（内部自洽，不做二次换算）：
- 力 N、长度 mm → 应力自动是 MPa（1 MPa = 1 N/mm²）、弯矩 N·mm
- 对外输出时按题型换成更自然的单位：kN、N·m、deg

每个函数返回 {"value", "unit", "steps"}，steps 供节点 6 生成讲解时引用，
保证"讲解里的数字"与"算出来的数字"永远同一来源。
"""
from __future__ import annotations

import math


def _res(value: float, unit: str, steps: list[str], **extra) -> dict:
    out = {"value": float(value), "unit": unit, "steps": steps}
    out.update(extra)
    return out


# --------------------------------------------------------------------------
# 第 1 篇 静力学
# --------------------------------------------------------------------------
def resultant_force(F1, F2, theta):
    th = math.radians(theta)
    R = math.sqrt(F1**2 + F2**2 + 2 * F1 * F2 * math.cos(th))
    return _res(
        R,
        "N",
        [
            "R² = F1² + F2² + 2F1F2cosθ",
            f"R² = {F1:.6g}² + {F2:.6g}² + 2×{F1:.6g}×{F2:.6g}×cos{theta}° = {R**2:.6g}",
            f"R = {R:.4f} N",
        ],
    )


def moment_of_force(F, x, y, alpha):
    a = math.radians(alpha)
    Fx, Fy = F * math.cos(a), F * math.sin(a)
    M = x * Fy - y * Fx  # N·mm，逆时针为正
    return _res(
        M / 1000,
        "N*m",
        [
            f"分解：Fx = Fcosα = {Fx:.4f} N，Fy = Fsinα = {Fy:.4f} N",
            f"M = x·Fy - y·Fx = {x:.6g}×{Fy:.4f} - {y:.6g}×{Fx:.4f}",
            f"M = {M:.6g} N·mm = {M / 1000:.4f} N·m（正值表示逆时针）",
        ],
    )


def reaction_simply_supported(F, L, a):
    Ra = F * (L - a) / L
    Rb = F - Ra
    return _res(
        Ra / 1000,
        "kN",
        [
            "取 B 端为矩心：Ra·L = F·(L-a)",
            f"Ra = F(L-a)/L = {F:.6g}×({L:.6g}-{a:.6g})/{L:.6g} = {Ra:.6g} N",
            f"Ra = {Ra / 1000:.4f} kN，对应 Rb = {Rb / 1000:.4f} kN（Ra+Rb=F，可作校核）",
        ],
    )


def truss_member_force(P, theta):
    th = math.radians(theta)
    N = P / (2 * math.sin(th))
    return _res(
        N / 1000,
        "kN",
        [
            "节点竖向平衡：2N·sinθ = P",
            f"N = P/(2sinθ) = {P:.6g}/(2×{math.sin(th):.6f}) = {N:.6g} N",
            f"N = {N / 1000:.4f} kN（对称荷载下两杆内力相等）",
        ],
    )


def friction_limit(W, f, theta=0.0):
    th = math.radians(theta)
    Fmax = f * W * math.cos(th)
    slide = W * math.sin(th)
    verdict = "会下滑（下滑分量大于最大静摩擦力）" if slide > Fmax else "不会下滑（最大静摩擦力足够）"
    return _res(
        Fmax,
        "N",
        [
            f"法向反力 N = Wcosθ = {W * math.cos(th):.4f} N",
            f"最大静摩擦力 Fmax = fN = {f:.4g}×{W * math.cos(th):.4f} = {Fmax:.4f} N",
            f"下滑分量 Wsinθ = {slide:.4f} N → {verdict}",
        ],
    )


# --------------------------------------------------------------------------
# 第 2 篇 材料力学
# --------------------------------------------------------------------------
def axial_stress(F, d):
    A = math.pi * d * d / 4
    s = F / A
    return _res(s, "MPa", [f"A = πd²/4 = {A:.4f} mm²", f"σ = F/A = {s:.4f} MPa"])


def axial_deformation(F, L, A, E):
    EA = E * A
    dL = F * L / EA
    return _res(dL, "mm", [f"EA = {EA:.6g} N", f"ΔL = FL/(EA) = {dL:.6g} mm"])


def shear_stress(F, d, n=1):
    A = math.pi * d * d / 4
    total = n * A
    tau = F / total
    name = {1: "单剪", 2: "双剪"}.get(int(n), f"{n} 个剪切面")
    return _res(
        tau,
        "MPa",
        [
            f"单个剪切面面积 A = πd²/4 = {A:.4f} mm²",
            f"{name}：总剪切面积 = {n:.0f}×{A:.4f} = {total:.4f} mm²",
            f"τ = F/(nA) = {F:.6g}/{total:.4f} = {tau:.4f} MPa",
        ],
    )


def torsion_shear(T, d):
    Wp = math.pi * d**3 / 16
    t = T / Wp
    return _res(t, "MPa", [f"Wp = πd³/16 = {Wp:.6g} mm³", f"τ = T/Wp = {t:.4f} MPa"])


def torsion_angle(T, L, G, d):
    Ip = math.pi * d**4 / 32
    phi = T * L / (G * Ip)
    deg = math.degrees(phi)
    return _res(
        deg,
        "deg",
        [
            f"Ip = πd⁴/32 = {Ip:.6g} mm⁴",
            f"GIp = {G:.6g}×{Ip:.6g} = {G * Ip:.6g} N·mm²",
            f"φ = TL/(GIp) = {T:.6g}×{L:.6g}/{G * Ip:.6g} = {phi:.6g} rad",
            f"φ = {phi:.6g} rad = {deg:.4f}°",
        ],
    )


def section_inertia_parallel(b, h, offset):
    Ic = b * h**3 / 12
    A = b * h
    shift = A * offset**2
    I = Ic + shift
    return _res(
        I,
        "mm^4",
        [
            f"A = b·h = {A:.6g} mm²",
            f"形心轴惯性矩 Ic = bh³/12 = {Ic:.6g} mm⁴",
            f"移轴项 A·d² = {A:.6g}×{offset:.6g}² = {shift:.6g} mm⁴",
            f"I = Ic + A·d² = {I:.6g} mm⁴",
        ],
    )


def _bending_moment(F, L, case):
    if case == "cantilever_end":
        return F * L, "M = FL（悬臂梁自由端集中力）"
    return F * L / 4, "M = FL/4（简支梁跨中集中力）"


def bending_stress(F, L, b, h, case="simply_supported_center"):
    M, mstep = _bending_moment(F, L, case)
    W = b * h * h / 6
    s = M / W
    return _res(
        s,
        "MPa",
        [mstep, f"M = {M:.6g} N·mm", f"W = bh²/6 = {W:.6g} mm³", f"σ = M/W = {s:.4f} MPa"],
    )


def bending_deflection(F, L, E, b, h, case="simply_supported_center"):
    I = b * h**3 / 12
    EI = E * I
    if case == "cantilever_end":
        d = F * L**3 / (3 * EI)
        form = "δ = FL³/(3EI)（悬臂梁自由端集中力）"
    else:
        d = F * L**3 / (48 * EI)
        form = "δ = FL³/(48EI)（简支梁跨中集中力）"
    return _res(
        d,
        "mm",
        [f"I = bh³/12 = {I:.6g} mm⁴", f"EI = {EI:.6g} N·mm²", form, f"δ = {d:.6g} mm"],
    )


def principal_stress(sx, sy, txy):
    avg = (sx + sy) / 2
    rad = math.sqrt(((sx - sy) / 2) ** 2 + txy**2)
    s1 = avg + rad
    s2 = avg - rad
    return _res(
        s1,
        "MPa",
        [
            f"(σx+σy)/2 = {avg:.4f} MPa",
            f"√[((σx-σy)/2)²+τxy²] = {rad:.4f} MPa",
            f"σ1 = {s1:.4f} MPa，σ2 = {s2:.4f} MPa",
        ],
    )


def combined_stress(F, d, e):
    A = math.pi * d * d / 4
    W = math.pi * d**3 / 32
    s1, s2 = F / A, F * e / W
    s = s1 + s2
    return _res(
        s,
        "MPa",
        [
            f"A = {A:.6g} mm², W = {W:.6g} mm³",
            f"轴压分量 F/A = {s1:.4f} MPa",
            f"弯曲分量 Fe/W = {s2:.4f} MPa",
            f"σmax = {s1:.4f} + {s2:.4f} = {s:.4f} MPa",
        ],
    )


def buckling(E, d, L, mu):
    I = math.pi * d**4 / 64
    EI = E * I
    Pcr = math.pi**2 * EI / (mu * L) ** 2
    return _res(
        Pcr / 1000,
        "kN",
        [
            f"I = πd⁴/64 = {I:.6g} mm⁴",
            f"EI = {EI:.6g} N·mm²",
            f"μL = {mu * L:.6g} mm",
            f"Pcr = π²EI/(μL)² = {Pcr:.6g} N = {Pcr / 1000:.4f} kN",
            "注意：欧拉公式仅适用于细长杆（λ ≥ λp），本题默认满足大柔度条件",
        ],
    )


# --------------------------------------------------------------------------
# 路由表：题型 -> 计算函数（确定性映射，不经 LLM）
# --------------------------------------------------------------------------
REGISTRY = {
    # 静力学
    "resultant_force": resultant_force,
    "moment_of_force": moment_of_force,
    "reaction_simply_supported": reaction_simply_supported,
    "truss_member_force": truss_member_force,
    "friction_limit": friction_limit,
    # 材料力学
    "axial_stress": axial_stress,
    "axial_deformation": axial_deformation,
    "shear_stress": shear_stress,
    "torsion_shear": torsion_shear,
    "torsion_angle": torsion_angle,
    "section_inertia_parallel": section_inertia_parallel,
    "bending_stress": bending_stress,
    "bending_deflection": bending_deflection,
    "principal_stress": principal_stress,
    "combined_stress": combined_stress,
    "buckling": buckling,
}


def run_calc(qtype: str, params: dict) -> dict:
    """按题型调用对应公式函数，参数名不匹配直接报错（不给 LLM 蒙混空间）。"""
    fn = REGISTRY.get(qtype)
    if fn is None:
        raise KeyError(f"未注册的题型: {qtype}")
    cleaned = {k: v for k, v in params.items() if v is not None}
    try:
        return fn(**cleaned)
    except TypeError as exc:
        raise TypeError(f"参数与 {qtype} 的签名不匹配: {exc}") from exc
