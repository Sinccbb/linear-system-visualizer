"""IEEE 600 DPI publication-ready figure exporter using Matplotlib (Sans Serif + Cambria Math)."""

from __future__ import annotations

import io
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def _configure_ieee_style() -> None:
    """Configure Matplotlib rcParams for strict two-font system (Sans Serif + Cambria Math)."""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Segoe UI", "Arial", "DejaVu Sans"],
            "mathtext.fontset": "custom",
            "mathtext.rm": "Cambria Math",
            "mathtext.it": "Cambria Math:italic",
            "mathtext.bf": "Cambria Math:bold",
            "font.size": 9.5,
            "axes.titlesize": 10.5,
            "axes.labelsize": 9.5,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.5,
            "axes.linewidth": 0.8,
            "grid.linewidth": 0.5,
            "grid.color": "#D4D4D8",
            "axes.edgecolor": "#27272A",
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
        }
    )


def render_ieee_figure_png(
    analysis: Dict[str, Any],
    mode: str = "time",
    dpi: int = 600,
    x_log: bool = False,
) -> bytes:
    """Render a 600 DPI IEEE-compliant PNG figure for the active workbench view."""
    _configure_ieee_style()
    series = analysis["series"]
    metrics = analysis["metrics"]
    sys_info = analysis["system"]

    if mode == "s-plane":
        fig, ax = plt.subplots(figsize=(5.5, 4.4), dpi=dpi)
        poles = sys_info["poles"]
        zeros = sys_info["zeros"]

        # Shade ROC
        sigma_max = sys_info["sigma_max"]
        all_re = [p["re"] for p in poles] + [z["re"] for z in zeros] + [-1.0, 0.5]
        all_im = [p["im"] for p in poles] + [z["im"] for z in zeros] + [-1.0, 1.0]
        re_span = max(max(all_re) - min(all_re), 1.0)
        im_span = max(max(all_im) - min(all_im), 1.0)
        x_lo = min(all_re) - 0.3 * re_span
        x_hi = max(max(all_re) + 0.3 * re_span, 0.25 * re_span)
        y_lo = min(all_im) - 0.3 * im_span
        y_hi = max(all_im) + 0.3 * im_span

        if sigma_max is not None:
            ax.axvspan(sigma_max, x_hi, color="#6557D2", alpha=0.08, label=rf"ROC: $\mathrm{{Re}}(s) > {sigma_max:.4g}$")
            ax.axvline(sigma_max, color="#6557D2", linestyle="--", linewidth=0.9)

        ax.axhline(0, color="#52525B", linewidth=0.8)
        ax.axvline(0, color="#52525B", linewidth=0.8)

        if poles:
            ax.scatter(
                [p["re"] for p in poles],
                [p["im"] for p in poles],
                marker="x",
                s=70,
                linewidths=1.8,
                color="#DC2626",
                label="Poles",
                zorder=5,
            )
        if zeros:
            ax.scatter(
                [z["re"] for z in zeros],
                [z["im"] for z in zeros],
                marker="o",
                s=65,
                facecolors="none",
                edgecolors="#1D4ED8",
                linewidths=1.6,
                label="Zeros",
                zorder=5,
            )

        ax.set_xlim(x_lo, x_hi)
        ax.set_ylim(y_lo, y_hi)
        ax.set_xlabel(r"Real Axis $\sigma = \mathrm{Re}(s)$")
        ax.set_ylabel(r"Imaginary Axis $j\omega = \mathrm{Im}(s)$")
        ax.set_title(f"s-Plane Pole-Zero Map ({sys_info['damping_class']})")
        ax.grid(True, linestyle=":", alpha=0.8)
        ax.legend(loc="best", frameon=True, framealpha=0.95)

    elif mode == "frequency":
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.2, 5.0), dpi=dpi, sharex=True)
        w = np.array(series["omega"])
        mag_db = np.array(series["bode_mag_db"])
        phase = np.array(series["bode_phase_deg"])

        ax1.semilogx(w, mag_db, color="#1D4ED8", linewidth=1.6, label=r"$|H(j\omega)|_{\mathrm{dB}}$")
        ax1.set_ylabel(r"Magnitude (dB)")
        ax1.set_title(r"Frequency Response $H(j\omega)$ — Bode Diagram")
        ax1.grid(True, which="both", linestyle=":", alpha=0.7)
        ax1.legend(loc="best")

        ax2.semilogx(w, phase, color="#DC2626", linewidth=1.6, label=r"$\angle H(j\omega)$")
        ax2.set_xlabel(r"Angular Frequency $\omega$ (rad/s)")
        ax2.set_ylabel(r"Phase (deg)")
        ax2.grid(True, which="both", linestyle=":", alpha=0.7)
        ax2.legend(loc="best")

    elif mode == "fourier":
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.5, 5.2), dpi=dpi)
        tp = np.array(series["t_periodic"])
        x_id = np.array(series["periodic_x_ideal"])
        x_rec = np.array(series["periodic_x_recon"])
        y_rec = np.array(series["periodic_y_recon"])
        n_h = metrics["harmonics_N"]

        ax1.plot(tp, x_id, color="#71717A", linestyle="--", linewidth=1.0, label="Ideal Pulse Train")
        ax1.plot(tp, x_rec, color="#111111", linewidth=1.3, label=rf"$x_N(t)$ ($N={n_h}$, {metrics['parseval_px_pct']:.2f}% power)")
        ax1.plot(tp, y_rec, color="#1D4ED8", linewidth=1.6, label=rf"$y_N(t)$ ($N={n_h}$, {metrics['parseval_py_pct']:.2f}% power)")
        ax1.set_xlabel(r"Time $t$ (s)")
        ax1.set_ylabel("Amplitude")
        ax1.set_title(rf"Periodic Fourier Reconstruction ($T_p={metrics['pulse_width']:.3g}\,\mathrm{{s}}, T_0={metrics['period_T0']:.3g}\,\mathrm{{s}}$)")
        ax1.grid(True, linestyle=":", alpha=0.8)
        ax1.legend(loc="best", fontsize=8)

        w = np.array(series["omega"])
        ax2.loglog(w, np.maximum(series["ctft_xp_mag"], 1e-8), color="#111111", linewidth=1.3, label=r"$|X_p(j\omega)|$")
        ax2.loglog(w, np.maximum(series["ctft_yp_mag"], 1e-8), color="#DC2626", linewidth=1.5, label=r"$|Y_p(j\omega)|$")
        ax2.set_xlabel(r"Angular Frequency $\omega$ (rad/s)")
        ax2.set_ylabel("Spectral Magnitude")
        ax2.set_title("Single-Pulse CTFT Spectral Comparison")
        ax2.grid(True, which="both", linestyle=":", alpha=0.7)
        ax2.legend(loc="best", fontsize=8)

    else:  # "time"
        fig, ax = plt.subplots(figsize=(6.4, 4.4), dpi=dpi)
        t = np.array(series["t"])
        ax.plot(t, series["step_s"], color="#1D4ED8", linewidth=1.7, label=r"Step Response $s(t)$")
        ax.plot(t, series["impulse_h"], color="#DC2626", linewidth=1.4, label=r"Impulse Response $h(t)$")
        ax.plot(t, series["pulse_x"], color="#71717A", linestyle="--", linewidth=1.0, label=rf"Pulse Input $x_p(t)$ ($T_p={metrics['pulse_width']:.3g}\,\mathrm{{s}}$)")
        ax.plot(t, series["pulse_y"], color="#111111", linewidth=1.6, label=r"Pulse Response $y_p(t)$")

        if x_log:
            ax.set_xscale("log")
            ax.set_xlim(max(t[1] if len(t) > 1 else 1e-2, 1e-2), t[-1])

        ax.set_xlabel(r"Time $t$ (s)")
        ax.set_ylabel("Amplitude")
        ax.set_title("Time-Domain LTI System Responses")
        ax.grid(True, which="both" if x_log else "major", linestyle=":", alpha=0.8)
        ax.legend(loc="best", frameon=True, framealpha=0.95)

    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()
