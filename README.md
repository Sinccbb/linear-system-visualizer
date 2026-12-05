# SysGebra - Universal Linear System Workbench

**SysGebra** is a domain-agnostic Continuous-Time Linear Time-Invariant (LTI) System Analyzer & Visualizer modeled after the clean, light-canvas ergonomics of **GeoGebra Calculator Suite**.

## Features

### 1. Universal Symbolic & Numerical LTI Engine (`SymPy` + `SciPy` + `NumPy`)
- **Universal Input Parser**: Accepts arbitrary 1st, 2nd, or $n$-th order differential equations (e.g. `tau1*tau2*y'' + (tau1 + tau2)*y' + y = x`, `m*y'' + c*y' + k*y = x`, `L*C*y'' + R*C*y' + y = x`) as well as direct Laplace transfer functions (`H(s) = K / (s^3 + 6*s^2 + 11*s + 6)`).
- **Automatic Deviation Variable Shift**: Supports non-zero equilibrium offsets ($x_0, y_0$) via $\tilde{x}(t) = x(t) - x_0$ and $\tilde{y}(t) = y(t) - y_0$.
- **Dynamic Auto-Sliders**: Automatically detects every symbolic parameter and builds real-time sliders with editable `min`, `max`, `step`, and Play/Pause animation.
- **LTI Properties & Transfer Function Analysis**:
  - Polynomial, time-constant, and factored pole-zero forms of $H(s)$, plus Region of Convergence ($\text{ROC}: \operatorname{Re}(s) > \sigma_{\max}$).
  - Frequency response $H(j\omega)$ magnitude & phase.
  - Automated verification of **Linearity**, **Time-Invariance**, **Causality**, and **BIBO Stability** (classifying *Overdamped*, *Critically Damped*, *Underdamped*, *Undamped*, *Marginally Stable*, or *Unstable*).
- **Multi-Domain Responses & Signal Testing**:
  - **Impulse Response** $h(t)$ with exact peak time $t_{\text{peak}}$ and amplitude.
  - **Step Response** $s(t)$ with inflection point, overshoot %, and exact 99% / 98% / 95% settling times via numerical root-finding (`brentq`).
  - **Single Rectangular Pulse** $x_p(t) = u(t) - u(t - T_p)$ with post-pulse peak delay, attenuation %, and CTFT spectral comparison.
  - **Periodic Fourier Series & Parseval Power Analysis**: Harmonic reconstruction for $N$ harmonics and exact captured power percentages $P_N / P_{\text{total}}$ (reporting minimum $N$ for $\ge 99\%$ power).

### 2. GeoGebra-Inspired Desktop UI
- **5-Zone Workbench**: Top Header Bar, Far-Left Navigation Rail (`Algebra`, `Signals`, `Analysis`), Collapsible Algebra Panel with colored visibility toggle dots, 60fps HiDPI Pan-and-Zoom Canvas (with Linear / Logarithmic X-axis toggle), and Collapsible Bottom Math Keypad.
- **100% Blank Zero-Assumption Startup**: Opens with a single empty equation input box and an empty Cartesian grid.
- **Strict Two-Font Typography**: Uses `Cambria Math` for all equations and mathematical symbols, and `Sans Serif` for all UI controls and labels.
- **600 DPI IEEE Publication Export**: Renders crisp Matplotlib figures using `Cambria Math` and `Sans Serif` directly from any active view.

## Quick Start (Windows)

1. Run `setup.bat` once to create the local `venv`, install dependencies, and generate the application icon.
2. Double-click `run.bat` (or `launch_silent.vbs`) to open **SysGebra** with no visible console window.

## Running Tests

```powershell
.\venv\Scripts\pytest.exe -v
```
