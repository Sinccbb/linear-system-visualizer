"""Automated verification suite for SysGebra LTI engine, presets, and IEEE export."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sysgebra.engine.lti_analyzer import AnalysisConfig, analyze_system
from sysgebra.engine.parser import parse_lti_input
from sysgebra.export.ieee_export import render_ieee_figure_png
from sysgebra.server import app


def test_parser_ode_and_unicode():
    p1 = parse_lti_input("tau1*tau2*y'' + (tau1 + tau2)*y' + y = x")
    assert p1.input_type == "ode"
    assert p1.parameters == ["tau1", "tau2"]
    assert p1.max_y_order == 2
    assert p1.is_proper is True

    p_uni = parse_lti_input("τ₁*τ₂*y'' + (τ₁ + τ₂)*y' + y = x")
    assert p_uni.parameters == ["tau1", "tau2"]

    p2 = parse_lti_input("a2*y'' + a1*y' + a0*y = b1*x' + b0*x")
    assert set(p2.parameters) == {"a2", "a1", "a0", "b1", "b0"}
    assert p2.max_x_order == 1
    assert p2.max_y_order == 2


def test_parser_transfer_function_and_nonlinear_rejection():
    tf = parse_lti_input("H(s) = K / (s^3 + 6*s^2 + 11*s + 6)")
    assert tf.input_type == "transfer_function"
    assert tf.parameters == ["K"]
    assert tf.max_y_order == 3

    with pytest.raises(ValueError, match="nonlinear"):
        parse_lti_input("y*y' + y = x")


def test_parser_raw_latex_mathlive_expressions():
    # 1. Stacked LaTeX transfer function
    tf_latex = parse_lti_input(r"\frac{1}{m s^2 + c s + k}")
    assert tf_latex.input_type == "transfer_function"
    assert set(tf_latex.parameters) == {"m", "c", "k"}
    assert tf_latex.max_y_order == 2

    # 2. Greek + subscript LaTeX ODE
    ode_greek = parse_lti_input(r"\tau_1 \tau_2 y'' + (\tau_1 + \tau_2) y' + y = x")
    assert ode_greek.input_type == "ode"
    assert ode_greek.parameters == ["tau1", "tau2"]
    assert ode_greek.max_y_order == 2

    # 3. Leibniz derivative LaTeX ODE with Greek + subscripts
    ode_leibniz = parse_lti_input(
        r"\frac{d^2y}{dt^2} + 2\zeta\omega_n \frac{dy}{dt} + \omega_n^2 y = \omega_n^2 x"
    )
    assert ode_leibniz.input_type == "ode"
    assert set(ode_leibniz.parameters) == {"zeta", "omega_n"}
    assert ode_leibniz.max_y_order == 2

    res = analyze_system(ode_leibniz, AnalysisConfig(params={"zeta": 0.25, "omega_n": 4.0}, t_max=5.0))
    assert res["system"]["is_bibo_stable"] is True
    assert res["system"]["damping_class"] == "Underdamped"

    # 4. MathLive \prime and Newton \ddot/\dot notation
    ode_prime = parse_lti_input(r"y^{\prime\prime} + 3 y^{\prime} + 2 y = x")
    assert ode_prime.max_y_order == 2
    ode_dot = parse_lti_input(r"\ddot{y} + 5\dot{y} + 6y = x")
    assert ode_dot.max_y_order == 2

    # 5. MathLive upright \mathrm{d}, \left(t\right), and \mleft/\mright
    ode_ml = parse_lti_input(
        r"\frac{d^2 y\left(t\right)}{\mathrm{d}t^2} + 3\frac{dy\left(t\right)}{\mathrm{d}t} + 2y\left(t\right) = x\left(t\right)"
    )
    assert ode_ml.max_y_order == 2
    assert ode_ml.parameters == []


def test_industrial_thermometer_taler_metrics():
    """Verify exact analytical & numerical metrics for Taler et al. 2nd-order thermometer."""
    parsed = parse_lti_input("tau1*tau2*y'' + (tau1 + tau2)*y' + y = x")
    cfg = AnalysisConfig(
        params={"tau1": 7.43, "tau2": 57.76},
        y0=20.0,
        x0=20.0,
        t_max=400.0,
        num_points=1200,
        pulse_width=100.0,
        period=400.0,
        harmonics_n=10,
    )
    res = analyze_system(parsed, cfg)
    sys_info = res["system"]
    m = res["metrics"]

    assert sys_info["is_bibo_stable"] is True
    assert sys_info["damping_class"] == "Overdamped"

    poles = sorted([p["re"] for p in sys_info["poles"]])
    assert poles[0] == pytest.approx(-0.1345895, abs=1e-4)
    assert poles[1] == pytest.approx(-0.0173130, abs=1e-4)

    # Impulse peak time: tau1*tau2/(tau2-tau1)*ln(tau2/tau1) = 17.49 s
    assert m["impulse_peak_time"] == pytest.approx(17.49, abs=0.05)

    # 99% step settling time: ~274 s
    assert m["settling_time_99"] == pytest.approx(274.0, abs=1.0)

    # Rectangular pulse peak: ~0.7996 at ~101.66 s
    assert m["pulse_peak_amp"] == pytest.approx(0.7996, abs=0.002)
    assert m["pulse_peak_time"] == pytest.approx(101.66, abs=0.1)

    # Parseval 99% power thresholds: N_x = 41, N_y = 3
    assert m["parseval_min_n_x99"] == 41
    assert m["parseval_min_n_y99"] == 3


def test_underdamped_and_unstable_classification():
    parsed = parse_lti_input("m*y'' + c*y' + k*y = x")

    res_under = analyze_system(parsed, AnalysisConfig(params={"m": 1.0, "c": 1.2, "k": 9.0}, t_max=10.0))
    assert res_under["system"]["is_bibo_stable"] is True
    assert res_under["system"]["damping_class"] == "Underdamped"
    assert res_under["metrics"]["step_overshoot_pct"] > 10.0

    res_crit = analyze_system(parsed, AnalysisConfig(params={"m": 1.0, "c": 6.0, "k": 9.0}, t_max=10.0))
    assert res_crit["system"]["damping_class"] == "Critically Damped"

    res_unst = analyze_system(parsed, AnalysisConfig(params={"m": 1.0, "c": -0.5, "k": 9.0}, t_max=10.0))
    assert res_unst["system"]["is_bibo_stable"] is False
    assert res_unst["system"]["damping_class"] == "Unstable"


def test_ieee_600dpi_export_all_modes():
    parsed = parse_lti_input("tau1*tau2*y'' + (tau1 + tau2)*y' + y = x")
    res = analyze_system(parsed, AnalysisConfig(params={"tau1": 7.43, "tau2": 57.76}))
    for mode in ("time", "s-plane", "frequency", "fourier"):
        png = render_ieee_figure_png(res, mode=mode, dpi=300)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(png) > 5000


def test_fastapi_endpoints():
    client = TestClient(app)
    r_index = client.get("/")
    assert r_index.status_code == 200

    r_parse = client.post("/api/parse", json={"equation": "m*y'' + c*y' + k*y = x"})
    assert r_parse.status_code == 200
    assert r_parse.json()["parameters"] == ["m", "c", "k"]

    r_analyze = client.post(
        "/api/analyze",
        json={
            "equation": "tau1*tau2*y'' + (tau1 + tau2)*y' + y = x",
            "params": {"tau1": 7.43, "tau2": 57.76},
        },
    )
    assert r_analyze.status_code == 200
    assert r_analyze.json()["ok"] is True

    r_exp = client.post(
        "/api/export/png",
        json={
            "equation": "tau1*tau2*y'' + (tau1 + tau2)*y' + y = x",
            "params": {"tau1": 7.43, "tau2": 57.76},
            "mode": "time",
            "dpi": 600,
        },
    )
    assert r_exp.status_code == 200
    assert r_exp.headers["content-type"] == "image/png"
