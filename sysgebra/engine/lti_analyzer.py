"""Core numerical & symbolic LTI system analyzer: poles/zeros, properties,
time-domain responses, frequency response, and Fourier/Parseval analysis.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import sympy as sp
from scipy import optimize, signal

from .parser import ParsedSystem


@dataclass
class AnalysisConfig:
    """Configuration for system evaluation and signal testing."""

    params: Dict[str, float] = field(default_factory=dict)
    y0: float = 0.0
    x0: float = 0.0
    t_max: float = 400.0
    num_points: int = 1200
    pulse_width: float = 100.0
    period: float = 400.0
    harmonics_n: int = 10
    omega_min: float = 1e-4
    omega_max: float = 100.0
    omega_points: int = 600


def _fmt_num(val: float, sig: int = 5) -> str:
    """Format a float cleanly for LaTeX/UI display."""
    if abs(val) < 1e-12:
        return "0"
    if abs(val) >= 1e4 or (abs(val) < 1e-3 and abs(val) > 0):
        return f"{val:.{sig-1}e}"
    return f"{val:.{sig}g}"


def _poly_to_latex(coeffs: np.ndarray, var: str = "s") -> str:
    """Format descending polynomial coefficients into clean LaTeX."""
    deg = len(coeffs) - 1
    parts: List[str] = []
    for i, c in enumerate(coeffs):
        power = deg - i
        if abs(c) < 1e-12:
            continue
        sign = "-" if c < 0 else "+"
        mag = abs(c)
        mag_str = "" if (abs(mag - 1.0) < 1e-9 and power > 0) else _fmt_num(mag, 5)
        if power == 0:
            term = mag_str
        elif power == 1:
            term = f"{mag_str}{var}"
        else:
            term = f"{mag_str}{var}^{{{power}}}"

        if not parts:
            parts.append(f"-{term}" if sign == "-" else term)
        else:
            parts.append(f" - {term}" if sign == "-" else f" + {term}")
    return "".join(parts) if parts else "0"


def _factored_to_latex(roots: np.ndarray, var: str = "s") -> str:
    """Format roots into factored (s - r) or quadratic conjugate pairs."""
    if len(roots) == 0:
        return "1"
    used = [False] * len(roots)
    factors: List[str] = []
    for i, r in enumerate(roots):
        if used[i]:
            continue
        if abs(r.imag) < 1e-7:
            used[i] = True
            re_val = r.real
            if abs(re_val) < 1e-9:
                factors.append(var)
            elif re_val < 0:
                factors.append(rf"\left({var} + {_fmt_num(-re_val, 5)}\right)")
            else:
                factors.append(rf"\left({var} - {_fmt_num(re_val, 5)}\right)")
        else:
            # Find conjugate partner
            conj_idx = None
            for j in range(i + 1, len(roots)):
                if not used[j] and abs(roots[j] - np.conj(r)) < 1e-6:
                    conj_idx = j
                    break
            if conj_idx is not None:
                used[i] = True
                used[conj_idx] = True
                b1 = -2.0 * r.real
                b0 = float(r.real ** 2 + r.imag ** 2)
                b1_str = f" + {_fmt_num(b1, 4)}{var}" if b1 >= 0 else f" - {_fmt_num(-b1, 4)}{var}"
                if abs(b1) < 1e-9:
                    b1_str = ""
                factors.append(rf"\left({var}^2{b1_str} + {_fmt_num(b0, 4)}\right)")
            else:
                used[i] = True
                factors.append(rf"\left({var} - ({_fmt_num(r.real, 4)}{r.imag:+.4g}j)\right)")
    return "".join(factors)


def _time_constant_latex(
    num_coeffs: np.ndarray,
    poles: np.ndarray,
    zeros: np.ndarray,
) -> Optional[str]:
    """Generate time-constant form H(s) = K * prod(tau_z*s + 1) / prod(tau_p*s + 1) if applicable."""
    if len(poles) == 0:
        return None
    if any(abs(p) < 1e-9 or abs(p.imag) > 1e-7 for p in poles):
        return None
    if any(abs(z) < 1e-9 or abs(z.imag) > 1e-7 for z in zeros):
        return None

    # Evaluate DC gain
    k_dc = float(np.polyval(num_coeffs, 0.0) / np.prod(-poles).real)
    # Wait: den(0) = a_n * prod(-p_i), so use exact den_coeffs at 0 in caller if needed.
    # Here we construct from poles & zeros:
    den_terms = "".join(
        rf"\left({_fmt_num(-1.0 / p.real, 4)}s + 1\right)" for p in poles
    )
    if len(zeros) == 0:
        num_str = _fmt_num(k_dc, 5)
    else:
        num_terms = "".join(
            rf"\left({_fmt_num(-1.0 / z.real, 4)}s + 1\right)" for z in zeros
        )
        num_str = rf"{_fmt_num(k_dc, 5)}\,{num_terms}" if abs(k_dc - 1.0) > 1e-7 else num_terms
    return rf"H(s) = \frac{{{num_str}}}{{{den_terms}}}"


def _classify_system(poles: np.ndarray) -> Tuple[bool, str, str]:
    """Return (is_bibo_stable, damping_class, stability_explanation)."""
    if len(poles) == 0:
        return True, "Memoryless (Static Gain)", "No finite poles; static proportional system is BIBO stable."

    tol = 1e-8
    max_re = float(np.max(poles.real))
    min_re = float(np.min(poles.real))

    if max_re > tol:
        return (
            False,
            "Unstable",
            f"At least one pole lies in the Right-Half Plane (max Re(s) = {max_re:.5g} > 0), "
            "so |h(t)| grows unbounded and is not absolutely integrable.",
        )

    # Check poles on imaginary axis
    jw_poles = [p for p in poles if abs(p.real) <= tol]
    if jw_poles:
        # Check multiplicity of jw poles
        for i, p in enumerate(jw_poles):
            mult = sum(1 for q in jw_poles if abs(p - q) < 1e-6)
            if mult >= 2:
                return (
                    False,
                    "Unstable",
                    "Repeated poles on the imaginary axis produce secular t*e^(jωt) growth (not BIBO stable).",
                )
        if all(abs(p.imag) > tol for p in jw_poles) and len(jw_poles) == len(poles):
            return (
                False,
                "Undamped (Marginally Stable)",
                "Simple conjugate poles lie strictly on the jω-axis (Re(s) = 0); sustained oscillation, not BIBO stable.",
            )
        return (
            False,
            "Marginally Stable",
            "Simple pole(s) on the jω-axis (Re(s) = 0); bounded inputs at pole frequency cause unbounded output.",
        )

    # All poles strictly in LHP
    has_complex = any(abs(p.imag) > 1e-5 * max(1.0, abs(p.real)) for p in poles)
    if has_complex:
        return (
            True,
            "Underdamped",
            f"All poles lie strictly in the LHP (max Re(s) = {max_re:.5g} < 0) with complex conjugate pair(s), "
            "producing decaying oscillatory response.",
        )

    # All real negative poles: check for repeated poles
    sorted_re = np.sort(poles.real)
    has_repeated = any(
        abs(sorted_re[i + 1] - sorted_re[i]) < 1e-4 * max(1.0, abs(sorted_re[i]))
        for i in range(len(sorted_re) - 1)
    )
    if has_repeated:
        return (
            True,
            "Critically Damped",
            f"All poles are real, negative, and repeated (max Re(s) = {max_re:.5g} < 0); fastest non-oscillatory decay.",
        )

    return (
        True,
        "Overdamped",
        f"All {len(poles)} poles are real, distinct, and strictly in the LHP (max Re(s) = {max_re:.5g} < 0); "
        "exponentially decaying, non-oscillatory response.",
    )


def _eval_tf_complex(num_coeffs: np.ndarray, den_coeffs: np.ndarray, s_vals: np.ndarray) -> np.ndarray:
    """Evaluate H(s) = N(s)/D(s) at complex array s_vals."""
    return np.polyval(num_coeffs, s_vals) / np.polyval(den_coeffs, s_vals)


def _find_settling_time(
    sys_lti: signal.lti,
    s_inf: float,
    t_max_search: float,
    band_fraction: float,
) -> Optional[float]:
    """Find exact settling time t_s where |s(t) - s_inf| <= band_fraction * |s_inf| for all t >= t_s."""
    if abs(s_inf) < 1e-12:
        return None
    tol = band_fraction * abs(s_inf)

    # Sample densely up to extended horizon to find last excursion outside tol
    horizon = max(t_max_search * 2.5, 500.0)
    t_grid = np.linspace(0.0, horizon, 3000)
    _, y_grid = signal.step(sys_lti, T=t_grid)
    err = np.abs(y_grid - s_inf)

    outside_idx = np.where(err > tol)[0]
    if len(outside_idx) == 0:
        return 0.0
    last_idx = int(outside_idx[-1])
    if last_idx >= len(t_grid) - 2:
        # Try even longer horizon
        horizon2 = horizon * 4.0
        t_grid2 = np.linspace(horizon, horizon2, 2000)
        _, y_grid2 = signal.step(sys_lti, T=t_grid2)
        err2 = np.abs(y_grid2 - s_inf)
        outside2 = np.where(err2 > tol)[0]
        if len(outside2) == 0:
            t_a, t_b = t_grid[-2], t_grid2[1]
        elif int(outside2[-1]) >= len(t_grid2) - 2:
            return None
        else:
            idx2 = int(outside2[-1])
            t_a, t_b = t_grid2[idx2], t_grid2[idx2 + 1]
    else:
        t_a, t_b = t_grid[last_idx], t_grid[last_idx + 1]

    def _f(t_val: float) -> float:
        _, y_v = signal.step(sys_lti, T=np.array([0.0, t_val]))
        return float(abs(y_v[-1] - s_inf) - tol)

    try:
        fa, fb = _f(t_a), _f(t_b)
        if fa * fb <= 0:
            return float(optimize.brentq(_f, t_a, t_b, xtol=1e-6))
    except Exception:
        pass
    return float(0.5 * (t_a + t_b))


def analyze_system(parsed: ParsedSystem, config: AnalysisConfig) -> Dict[str, Any]:
    """Run full symbolic & numerical LTI analysis for the given system and parameters."""
    s_sym = parsed.s_symbol
    subs_map = {sp.Symbol(p, real=True): float(config.params.get(p, 1.0)) for p in parsed.parameters}
    # Also substitute any matching symbol by name
    for sym in parsed.num_sym.free_symbols | parsed.den_sym.free_symbols:
        if sym != s_sym and str(sym) in config.params:
            subs_map[sym] = float(config.params[str(sym)])

    num_eval = sp.expand(parsed.num_sym.subs(subs_map))
    den_eval = sp.expand(parsed.den_sym.subs(subs_map))

    if num_eval.free_symbols - {s_sym} or den_eval.free_symbols - {s_sym}:
        missing = [str(z) for z in (num_eval.free_symbols | den_eval.free_symbols) - {s_sym}]
        raise ValueError(f"Missing numeric values for parameters: {', '.join(missing)}")

    num_poly = sp.Poly(num_eval, s_sym)
    den_poly = sp.Poly(den_eval, s_sym)
    num_coeffs = np.array([float(c) for c in num_poly.all_coeffs()], dtype=float)
    den_coeffs = np.array([float(c) for c in den_poly.all_coeffs()], dtype=float)

    if len(den_coeffs) == 0 or np.all(np.abs(den_coeffs) < 1e-15):
        raise ValueError("Denominator polynomial evaluates to zero.")

    # Normalize leading denominator sign to positive
    if den_coeffs[0] < 0:
        den_coeffs = -den_coeffs
        num_coeffs = -num_coeffs

    poles = np.roots(den_coeffs)
    zeros = np.roots(num_coeffs)

    # Sort poles by real part descending (dominant first)
    poles = poles[np.argsort(-poles.real)]
    zeros = zeros[np.argsort(-zeros.real)] if len(zeros) > 0 else zeros

    is_stable, damping_class, stability_reason = _classify_system(poles)
    sigma_max = float(np.max(poles.real)) if len(poles) > 0 else -float("inf")
    roc_latex = (
        rf"\text{{ROC}}: \operatorname{{Re}}(s) > {_fmt_num(sigma_max, 5)}"
        if len(poles) > 0
        else r"\text{ROC}: s \in \mathbb{C}"
    )

    # Gain factor K_pz = leading(num) / leading(den)
    k_pz = float(num_coeffs[0] / den_coeffs[0])
    dc_gain = float(np.polyval(num_coeffs, 0.0) / np.polyval(den_coeffs, 0.0)) if abs(np.polyval(den_coeffs, 0.0)) > 1e-12 else None

    # LaTeX representations
    num_lat = _poly_to_latex(num_coeffs, "s")
    den_lat = _poly_to_latex(den_coeffs, "s")
    tf_poly_latex = rf"H(s) = \frac{{{num_lat}}}{{{den_lat}}}"

    k_str = "" if abs(k_pz - 1.0) < 1e-9 else f"{_fmt_num(k_pz, 5)}\\,"
    z_fac = _factored_to_latex(zeros, "s")
    p_fac = _factored_to_latex(poles, "s")
    tf_factored_latex = rf"H(s) = {k_str}\frac{{{z_fac}}}{{{p_fac}}}"

    # Time constant form
    tf_tc_latex = None
    if len(poles) > 0 and all(abs(p) > 1e-9 and abs(p.imag) < 1e-7 for p in poles) and all(abs(z) > 1e-9 and abs(z.imag) < 1e-7 for z in zeros):
        if dc_gain is not None:
            den_terms = "".join(rf"\left({_fmt_num(-1.0 / p.real, 4)}s + 1\right)" for p in poles)
            if len(zeros) == 0:
                num_tc = _fmt_num(dc_gain, 5)
            else:
                z_terms = "".join(rf"\left({_fmt_num(-1.0 / z.real, 4)}s + 1\right)" for z in zeros)
                num_tc = rf"{_fmt_num(dc_gain, 5)}\,{z_terms}" if abs(dc_gain - 1.0) > 1e-7 else z_terms
            tf_tc_latex = rf"H(s) = \frac{{{num_tc}}}{{{den_terms}}}"

    # Frequency response LaTeX
    num_jw = _poly_to_latex(num_coeffs, r"(j\omega)")
    den_jw = _poly_to_latex(den_coeffs, r"(j\omega)")
    freq_latex = rf"H(j\omega) = \frac{{{num_jw}}}{{{den_jw}}}"

    # Deviation variable LaTeX
    deviation_latex = (
        rf"\tilde{{x}}(t) = x(t) - {_fmt_num(config.x0, 5)}, \quad "
        rf"\tilde{{y}}(t) = y(t) - {_fmt_num(config.y0, 5)}"
    )

    # Time-domain grid
    t_max = max(float(config.t_max), 1e-3)
    n_pts = max(int(config.num_points), 200)
    t_grid = np.linspace(0.0, t_max, n_pts)

    # Check if proper for scipy.signal.lti
    if not parsed.is_proper:
        raise ValueError(
            "System is improper (numerator degree > denominator degree). "
            "Causal time-domain simulation requires deg(N) <= deg(D)."
        )

    sys_lti = signal.lti(num_coeffs, den_coeffs)

    # 1. Impulse Response h(t)
    _, h_vals = signal.impulse(sys_lti, T=t_grid)
    h_peak_idx = int(np.argmax(np.abs(h_vals)))
    t_peak_coarse = float(t_grid[h_peak_idx])
    h_peak_val = float(h_vals[h_peak_idx])

    # Refine impulse peak with Brent optimization if interior
    if 0 < h_peak_idx < len(t_grid) - 1 and is_stable:
        t_lo = float(t_grid[max(0, h_peak_idx - 2)])
        t_hi = float(t_grid[min(len(t_grid) - 1, h_peak_idx + 2)])
        sign_peak = 1.0 if h_vals[h_peak_idx] >= 0 else -1.0

        def _neg_h(tv: float) -> float:
            _, hv = signal.impulse(sys_lti, T=np.array([0.0, tv]))
            return -sign_peak * float(hv[-1])

        try:
            res = optimize.minimize_scalar(_neg_h, bounds=(t_lo, t_hi), method="bounded")
            if res.success:
                t_peak_coarse = float(res.x)
                _, hv = signal.impulse(sys_lti, T=np.array([0.0, t_peak_coarse]))
                h_peak_val = float(hv[-1])
        except Exception:
            pass

    # 2. Step Response s(t)
    _, s_vals = signal.step(sys_lti, T=t_grid)
    s_abs_vals = s_vals + config.y0

    s_max = float(np.max(s_vals))
    s_min = float(np.min(s_vals))
    overshoot_pct = 0.0
    if dc_gain is not None and abs(dc_gain) > 1e-12 and is_stable:
        if dc_gain > 0:
            overshoot_pct = max(0.0, (s_max - dc_gain) / dc_gain * 100.0)
        else:
            overshoot_pct = max(0.0, (dc_gain - s_min) / abs(dc_gain) * 100.0)

    # Settling times (99%, 98%, 95%)
    ts_99 = _find_settling_time(sys_lti, dc_gain, t_max, 0.01) if (is_stable and dc_gain is not None) else None
    ts_98 = _find_settling_time(sys_lti, dc_gain, t_max, 0.02) if (is_stable and dc_gain is not None) else None
    ts_95 = _find_settling_time(sys_lti, dc_gain, t_max, 0.05) if (is_stable and dc_gain is not None) else None

    # Inflection point of step response (where s''(t) = h'(t) = 0, which is impulse peak if h(0)=0)
    t_inflection = t_peak_coarse if t_peak_coarse > 1e-6 else None
    s_inflection = None
    if t_inflection is not None:
        _, sv = signal.step(sys_lti, T=np.array([0.0, t_inflection]))
        s_inflection = float(sv[-1])

    # 3. Single Rectangular Pulse Response x_p(t) = u(t) - u(t - Tp)
    tp = max(float(config.pulse_width), 1e-6)
    x_pulse = np.where((t_grid >= 0.0) & (t_grid <= tp), 1.0, 0.0)
    # Exact LTI superposition: y_p(t) = s(t) - s(t - Tp)*u(t - Tp)
    t_shifted = t_grid - tp
    mask_after = t_shifted > 0.0
    y_pulse = s_vals.copy()
    if np.any(mask_after):
        y_pulse[mask_after] -= np.interp(t_shifted[mask_after], t_grid, s_vals)

    yp_peak_idx = int(np.argmax(np.abs(y_pulse)))
    tp_peak_time = float(t_grid[yp_peak_idx])
    tp_peak_val = float(y_pulse[yp_peak_idx])

    # Refine pulse peak with Brent optimization
    if 0 < yp_peak_idx < len(t_grid) - 1:
        t_lo = float(t_grid[max(0, yp_peak_idx - 2)])
        t_hi = float(t_grid[min(len(t_grid) - 1, yp_peak_idx + 2)])
        sign_p = 1.0 if y_pulse[yp_peak_idx] >= 0 else -1.0

        def _neg_yp(tv: float) -> float:
            _, sv1 = signal.step(sys_lti, T=np.array([0.0, tv]))
            val = float(sv1[-1])
            if tv > tp:
                _, sv2 = signal.step(sys_lti, T=np.array([0.0, tv - tp]))
                val -= float(sv2[-1])
            return -sign_p * val

        try:
            res_p = optimize.minimize_scalar(_neg_yp, bounds=(t_lo, t_hi), method="bounded")
            if res_p.success:
                tp_peak_time = float(res_p.x)
                tp_peak_val = -sign_p * float(res_p.fun)
        except Exception:
            pass

    post_pulse_delay = max(0.0, tp_peak_time - tp)
    peak_attenuation_pct = max(0.0, (1.0 - abs(tp_peak_val)) * 100.0)

    # 4. Frequency Response H(j*omega) & CTFT Pulse Comparison
    w_min = max(float(config.omega_min), 1e-6)
    w_max = max(float(config.omega_max), w_min * 10.0)
    w_grid = np.logspace(math.log10(w_min), math.log10(w_max), int(config.omega_points))
    jw = 1j * w_grid
    h_jw = _eval_tf_complex(num_coeffs, den_coeffs, jw)
    mag_abs = np.abs(h_jw)
    mag_db = 20.0 * np.log10(np.maximum(mag_abs, 1e-15))
    phase_deg = np.degrees(np.unwrap(np.angle(h_jw)))

    # CTFT of rectangular pulse: Xp(jw) = (1 - exp(-jw*Tp)) / (jw)
    xp_jw = (1.0 - np.exp(-jw * tp)) / jw
    yp_jw = h_jw * xp_jw
    xp_mag = np.abs(xp_jw)
    yp_mag = np.abs(yp_jw)

    # 5. Periodic Fourier Series & Parseval Power Analysis
    T0 = max(float(config.period), tp * 1.01)
    w0 = 2.0 * math.pi / T0
    N_harm = max(1, min(int(config.harmonics_n), 200))

    # Compute harmonics up to K_TOTAL = 2000 for exact Parseval reference
    K_TOTAL = 2000
    k_all = np.arange(1, K_TOTAL + 1, dtype=float)
    c0 = tp / T0
    ck_all = (1.0 - np.exp(-1j * k_all * w0 * tp)) / (1j * 2.0 * math.pi * k_all)
    h_k_all = _eval_tf_complex(num_coeffs, den_coeffs, 1j * k_all * w0)
    dk_all = h_k_all * ck_all
    d0 = complex(_eval_tf_complex(num_coeffs, den_coeffs, np.array([0.0j]))[0]) * c0

    # Total input power = Tp / T0 (exact analytical integral of 1^2 over [0, Tp] / T0)
    p_x_total = tp / T0
    p_y_total = float(abs(d0) ** 2 + 2.0 * np.sum(np.abs(dk_all) ** 2))

    # Cumulative power arrays for k = 0..K_TOTAL
    cum_px = np.empty(K_TOTAL + 1, dtype=float)
    cum_py = np.empty(K_TOTAL + 1, dtype=float)
    cum_px[0] = abs(c0) ** 2
    cum_py[0] = abs(d0) ** 2
    cum_px[1:] = cum_px[0] + 2.0 * np.cumsum(np.abs(ck_all) ** 2)
    cum_py[1:] = cum_py[0] + 2.0 * np.cumsum(np.abs(dk_all) ** 2)

    px_pct_all = np.clip(cum_px / p_x_total * 100.0, 0.0, 100.0) if p_x_total > 0 else np.zeros_like(cum_px)
    py_pct_all = np.clip(cum_py / p_y_total * 100.0, 0.0, 100.0) if p_y_total > 0 else np.zeros_like(cum_py)

    n_min_x99 = int(np.argmax(px_pct_all >= 99.0)) if np.any(px_pct_all >= 99.0) else None
    n_min_y99 = int(np.argmax(py_pct_all >= 99.0)) if np.any(py_pct_all >= 99.0) else None

    # Reconstruct periodic waveforms for N_harm harmonics on [0, max(t_max, T0)]
    t_per_max = max(t_max, T0)
    t_per = np.linspace(0.0, t_per_max, n_pts)
    x_ideal_per = np.where((t_per % T0) <= tp, 1.0, 0.0)

    k_sel = np.arange(1, N_harm + 1, dtype=float)
    ck_sel = ck_all[:N_harm]
    dk_sel = dk_all[:N_harm]
    phases = np.outer(t_per, k_sel * w0)  # (n_pts, N_harm)
    exp_pos = np.exp(1j * phases)

    x_recon = np.real(c0 + 2.0 * np.sum(ck_sel * exp_pos, axis=1))
    y_recon = np.real(d0 + 2.0 * np.sum(dk_sel * exp_pos, axis=1))

    # Build harmonic table (first min(N_harm, 25) harmonics)
    table_k = min(max(N_harm, 12), 30)
    harmonics_table = [
        {
            "k": 0,
            "omega_k": 0.0,
            "ck_mag": float(abs(c0)),
            "dk_mag": float(abs(d0)),
            "px_pct": float(px_pct_all[0]),
            "py_pct": float(py_pct_all[0]),
        }
    ]
    for k_i in range(1, table_k + 1):
        harmonics_table.append(
            {
                "k": k_i,
                "omega_k": float(k_i * w0),
                "ck_mag": float(abs(ck_all[k_i - 1])),
                "dk_mag": float(abs(dk_all[k_i - 1])),
                "px_pct": float(px_pct_all[k_i]),
                "py_pct": float(py_pct_all[k_i]),
            }
        )

    # LTI 4-Property Proofs
    lti_properties = [
        {
            "name": "Linearity",
            "status": True,
            "summary": "Satisfies Superposition & Homogeneity",
            "detail": (
                "The governing equation is a linear combination of y, x, and their derivatives with "
                "zero-state deviation variables (x̃ = x − x₀, ỹ = y − y₀), so T{a·x₁ + b·x₂} = a·T{x₁} + b·T{x₂}."
            ),
        },
        {
            "name": "Time-Invariance",
            "status": True,
            "summary": "Constant Coefficients (Shift-Invariant)",
            "detail": (
                "All differential equation coefficients are independent of time t. Shifting the input "
                "by t₀ shifts the output identically: x(t − t₀) → y(t − t₀)."
            ),
        },
        {
            "name": "Causality",
            "status": parsed.is_proper,
            "summary": "Causal: h(t) = 0 for t < 0" if parsed.is_proper else "Non-Causal",
            "detail": (
                f"H(s) is proper (deg N = {len(num_coeffs)-1} ≤ deg D = {len(den_coeffs)-1}) with "
                f"right-sided ROC Re(s) > {_fmt_num(sigma_max, 4)}, ensuring h(t) = 0 for all t < 0."
            ),
        },
        {
            "name": "BIBO Stability",
            "status": is_stable,
            "summary": f"{'BIBO Stable' if is_stable else 'Not BIBO Stable'} ({damping_class})",
            "detail": stability_reason,
        },
    ]

    return {
        "system": {
            "raw_input": parsed.raw_input,
            "input_type": parsed.input_type,
            "parameters": parsed.parameters,
            "num_coeffs": num_coeffs.tolist(),
            "den_coeffs": den_coeffs.tolist(),
            "poles": [{"re": float(p.real), "im": float(p.imag)} for p in poles],
            "zeros": [{"re": float(z.real), "im": float(z.imag)} for z in zeros],
            "dc_gain": dc_gain,
            "is_bibo_stable": is_stable,
            "damping_class": damping_class,
            "sigma_max": sigma_max if math.isfinite(sigma_max) else None,
        },
        "latex": {
            "ode_symbolic": parsed.latex_ode,
            "ode_numeric": rf"{_poly_to_latex(den_coeffs, 'D')}\,y(t) = {_poly_to_latex(num_coeffs, 'D')}\,x(t)"
            if False
            else parsed.latex_ode,
            "tf_symbolic": parsed.latex_tf,
            "tf_poly": tf_poly_latex,
            "tf_factored": tf_factored_latex,
            "tf_time_constant": tf_tc_latex,
            "roc": roc_latex,
            "freq_response": freq_latex,
            "deviation": deviation_latex,
        },
        "properties": lti_properties,
        "metrics": {
            "impulse_peak_time": t_peak_coarse,
            "impulse_peak_amp": h_peak_val,
            "step_steady_state": dc_gain,
            "step_inflection_time": t_inflection,
            "step_inflection_val": s_inflection,
            "step_overshoot_pct": overshoot_pct,
            "settling_time_99": ts_99,
            "settling_time_98": ts_98,
            "settling_time_95": ts_95,
            "pulse_width": tp,
            "pulse_peak_time": tp_peak_time,
            "pulse_peak_amp": tp_peak_val,
            "pulse_post_delay": post_pulse_delay,
            "pulse_attenuation_pct": peak_attenuation_pct,
            "period_T0": T0,
            "harmonics_N": N_harm,
            "parseval_px_pct": float(px_pct_all[min(N_harm, K_TOTAL)]),
            "parseval_py_pct": float(py_pct_all[min(N_harm, K_TOTAL)]),
            "parseval_min_n_x99": n_min_x99,
            "parseval_min_n_y99": n_min_y99,
        },
        "series": {
            "t": t_grid.tolist(),
            "impulse_h": h_vals.tolist(),
            "step_s": s_vals.tolist(),
            "step_abs": s_abs_vals.tolist(),
            "pulse_x": x_pulse.tolist(),
            "pulse_y": y_pulse.tolist(),
            "omega": w_grid.tolist(),
            "bode_mag_abs": mag_abs.tolist(),
            "bode_mag_db": mag_db.tolist(),
            "bode_phase_deg": phase_deg.tolist(),
            "ctft_xp_mag": xp_mag.tolist(),
            "ctft_yp_mag": yp_mag.tolist(),
            "t_periodic": t_per.tolist(),
            "periodic_x_ideal": x_ideal_per.tolist(),
            "periodic_x_recon": x_recon.tolist(),
            "periodic_y_recon": y_recon.tolist(),
            "harmonics_table": harmonics_table,
        },
    }
