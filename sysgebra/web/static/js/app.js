/**
 * SysGebra — Universal Linear System Workbench Frontend Controller
 */
(function () {
  "use strict";

  const CURVE_DEFS = [
    { key: "step", label: "Step Response s(t)", color: "#1D4ED8" },
    { key: "impulse", label: "Impulse Response h(t)", color: "#DC2626" },
    { key: "pulse_y", label: "Pulse Response yₚ(t)", color: "#111111" },
    { key: "pulse_x", label: "Rect Pulse Input xₚ(t)", color: "#71717A" },
    { key: "step_abs", label: "Absolute Step y(t) + y₀", color: "#059669" },
  ];

  const KEYPAD_LAYOUTS = {
    num: [
      { label: "7", val: "7" }, { label: "8", val: "8" }, { label: "9", val: "9" }, { label: "(", val: "(" }, { label: ")", val: ")" },
      { label: "4", val: "4" }, { label: "5", val: "5" }, { label: "6", val: "6" }, { label: "×", val: "\\cdot " }, { label: "a/b", val: "\\frac{#@}{#?}" },
      { label: "1", val: "1" }, { label: "2", val: "2" }, { label: "3", val: "3" }, { label: "+", val: "+" }, { label: "−", val: "-" },
      { label: "0", val: "0" }, { label: ".", val: "." }, { label: "=", val: "=" }, { label: "□²", val: "^{2}" }, { label: "↵", val: "ENTER", accent: true },
    ],
    func: [
      { label: "x", val: "x" }, { label: "y", val: "y" }, { label: "s", val: "s" }, { label: "t", val: "t" }, { label: "√□", val: "\\sqrt{#0}" },
      { label: "e^□", val: "e^{#0}" }, { label: "π", val: "\\pi " }, { label: "sin", val: "\\sin(#0)" }, { label: "cos", val: "\\cos(#0)" }, { label: "□^□", val: "^{#0}" },
      { label: "a₂", val: "a_{2}" }, { label: "a₁", val: "a_{1}" }, { label: "a₀", val: "a_{0}" }, { label: "K", val: "K" }, { label: "⌫", val: "BACK" },
    ],
    ode: [
      { label: "y''", val: "y''" }, { label: "y'", val: "y'" }, { label: "d²y/dt²", val: "\\frac{d^{2}y}{dt^{2}}" }, { label: "dy/dt", val: "\\frac{dy}{dt}" }, { label: "H(s)=", val: "H(s)=" },
      { label: "x'", val: "x'" }, { label: "ÿ", val: "\\ddot{y}" }, { label: "τ₁", val: "\\tau_{1}" }, { label: "τ₂", val: "\\tau_{2}" }, { label: "ζ", val: "\\zeta " },
      { label: "ωₙ", val: "\\omega_{n}" }, { label: "m", val: "m" }, { label: "c", val: "c" }, { label: "k", val: "k" }, { label: "↵", val: "ENTER", accent: true },
    ],
    greek: [
      { label: "τ", val: "\\tau " }, { label: "ω", val: "\\omega " }, { label: "ζ", val: "\\zeta " }, { label: "α", val: "\\alpha " }, { label: "β", val: "\\beta " },
      { label: "γ", val: "\\gamma " }, { label: "δ", val: "\\delta " }, { label: "θ", val: "\\theta " }, { label: "λ", val: "\\lambda " }, { label: "μ", val: "\\mu " },
      { label: "σ", val: "\\sigma " }, { label: "ρ", val: "\\rho " }, { label: "φ", val: "\\phi " }, { label: "π", val: "\\pi " }, { label: "⌫", val: "BACK" },
    ],
  };

  // Application State (100% Blank Zero-Assumption Startup)
  const state = {
    equation: "",
    paramMeta: {},
    y0: 0.0,
    x0: 0.0,
    t_max: 20.0,
    pulse_width: 5.0,
    period: 20.0,
    harmonics_n: 10,
    mode: "time",
    analysis: null,
    history: [],
    historyIdx: -1,
    animatingParam: null,
    animTimer: null,
  };

  // DOM Elements
  const canvas = document.getElementById("plot-canvas");
  const coordReadout = document.getElementById("coord-readout");
  const plotter = new SysGebraPlotter(canvas, (wx, wy, mode) => {
    if (mode === "s-plane") {
      coordReadout.textContent = `σ: ${wx.toFixed(4)}, jω: ${wy.toFixed(4)}`;
    } else if (mode === "frequency") {
      coordReadout.textContent = `ω: ${wx.toPrecision(4)} rad/s, y: ${wy.toFixed(2)}`;
    } else {
      coordReadout.textContent = `t: ${wx.toFixed(2)} s, y: ${wy.toFixed(4)}`;
    }
  });

  const eqInput = document.getElementById("eq-input");
  const eqError = document.getElementById("eq-error");
  const slidersContainer = document.getElementById("sliders-container");
  let analyzeDebounce = null;

  function renderLatex(elId, latexStr) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!latexStr) {
      el.classList.add("hidden");
      return;
    }
    el.classList.remove("hidden");
    if (window.katex) {
      try {
        window.katex.render(latexStr, el, { throwOnError: false, displayMode: false });
        return;
      } catch (_) {}
    }
    el.textContent = latexStr;
  }

  function pushHistory() {
    const snap = JSON.stringify({
      equation: state.equation,
      paramMeta: state.paramMeta,
      y0: state.y0,
      x0: state.x0,
      pulse_width: state.pulse_width,
      period: state.period,
      harmonics_n: state.harmonics_n,
      t_max: state.t_max,
    });
    if (state.history[state.historyIdx] === snap) return;
    state.history = state.history.slice(0, state.historyIdx + 1);
    state.history.push(snap);
    state.historyIdx = state.history.length - 1;
    updateUndoRedoBtns();
  }

  function updateUndoRedoBtns() {
    document.getElementById("btn-undo").disabled = state.historyIdx <= 0;
    document.getElementById("btn-redo").disabled = state.historyIdx >= state.history.length - 1;
  }

  function restoreSnapshot(snapStr) {
    const s = JSON.parse(snapStr);
    state.equation = s.equation;
    state.paramMeta = s.paramMeta;
    state.y0 = s.y0;
    state.x0 = s.x0;
    state.pulse_width = s.pulse_width;
    state.period = s.period;
    state.harmonics_n = s.harmonics_n;
    state.t_max = s.t_max;
    syncInputsFromState();
    runAnalyze(false, true);
  }

  function syncInputsFromState() {
    eqInput.value = state.equation;
    document.getElementById("input-x0").value = state.x0;
    document.getElementById("input-y0").value = state.y0;
    document.getElementById("num-tp").value = state.pulse_width;
    document.getElementById("slider-tp").value = state.pulse_width;
    document.getElementById("num-t0").value = state.period;
    document.getElementById("slider-t0").value = state.period;
    document.getElementById("num-harm").value = state.harmonics_n;
    document.getElementById("slider-harm").value = state.harmonics_n;
    document.getElementById("num-tmax").value = state.t_max;
    document.getElementById("slider-tmax").value = state.t_max;
  }

  function buildSliders(paramNames) {
    // Preserve existing bounds/values for known params, initialize new ones
    const nextMeta = {};
    for (const p of paramNames) {
      if (state.paramMeta[p]) {
        nextMeta[p] = state.paramMeta[p];
      } else {
        nextMeta[p] = { value: 1.0, min: 0.05, max: 20.0, step: 0.05 };
      }
    }
    state.paramMeta = nextMeta;
    slidersContainer.innerHTML = "";

    for (const p of paramNames) {
      const m = state.paramMeta[p];
      const card = document.createElement("div");
      card.className = "slider-card";
      card.innerHTML = `
        <div class="slider-head">
          <span class="slider-name">${p}</span>
          <div class="slider-controls">
            <input class="val-input" type="number" step="${m.step}" value="${m.value}" data-param-num="${p}" />
            <button class="play-btn ${state.animatingParam === p ? "playing" : ""}" data-param-play="${p}" title="Animate ${p}">▶</button>
          </div>
        </div>
        <input type="range" min="${m.min}" max="${m.max}" step="${m.step}" value="${m.value}" data-param-range="${p}" />
        <div class="slider-bounds">
          <label>min <input type="number" value="${m.min}" step="any" data-bound-min="${p}" /></label>
          <label>step <input type="number" value="${m.step}" step="any" data-bound-step="${p}" /></label>
          <label>max <input type="number" value="${m.max}" step="any" data-bound-max="${p}" /></label>
        </div>
      `;
      slidersContainer.appendChild(card);
    }

    // Bind slider events
    slidersContainer.querySelectorAll("[data-param-range]").forEach((el) => {
      el.addEventListener("input", (e) => {
        const p = e.target.dataset.paramRange;
        const val = parseFloat(e.target.value);
        state.paramMeta[p].value = val;
        slidersContainer.querySelector(`[data-param-num="${p}"]`).value = val;
        scheduleAnalyze(false);
      });
      el.addEventListener("change", () => pushHistory());
    });

    slidersContainer.querySelectorAll("[data-param-num]").forEach((el) => {
      el.addEventListener("change", (e) => {
        const p = e.target.dataset.paramNum;
        let val = parseFloat(e.target.value);
        if (!Number.isFinite(val)) return;
        const m = state.paramMeta[p];
        if (val < m.min) m.min = val;
        if (val > m.max) m.max = val;
        m.value = val;
        const rng = slidersContainer.querySelector(`[data-param-range="${p}"]`);
        rng.min = m.min;
        rng.max = m.max;
        rng.value = val;
        pushHistory();
        runAnalyze(false, false);
      });
    });

    slidersContainer.querySelectorAll("[data-bound-min]").forEach((el) => {
      el.addEventListener("change", (e) => {
        const p = e.target.dataset.boundMin;
        state.paramMeta[p].min = parseFloat(e.target.value);
        slidersContainer.querySelector(`[data-param-range="${p}"]`).min = state.paramMeta[p].min;
      });
    });
    slidersContainer.querySelectorAll("[data-bound-max]").forEach((el) => {
      el.addEventListener("change", (e) => {
        const p = e.target.dataset.boundMax;
        state.paramMeta[p].max = parseFloat(e.target.value);
        slidersContainer.querySelector(`[data-param-range="${p}"]`).max = state.paramMeta[p].max;
      });
    });
    slidersContainer.querySelectorAll("[data-bound-step]").forEach((el) => {
      el.addEventListener("change", (e) => {
        const p = e.target.dataset.boundStep;
        const st = Math.max(parseFloat(e.target.value) || 0.01, 1e-6);
        state.paramMeta[p].step = st;
        slidersContainer.querySelector(`[data-param-range="${p}"]`).step = st;
        slidersContainer.querySelector(`[data-param-num="${p}"]`).step = st;
      });
    });

    slidersContainer.querySelectorAll("[data-param-play]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const p = e.target.dataset.paramPlay;
        toggleAnimateParam(p);
      });
    });
  }

  function toggleAnimateParam(paramName) {
    if (state.animTimer) {
      clearInterval(state.animTimer);
      state.animTimer = null;
    }
    if (state.animatingParam === paramName) {
      state.animatingParam = null;
      buildSliders(Object.keys(state.paramMeta));
      return;
    }
    state.animatingParam = paramName;
    buildSliders(Object.keys(state.paramMeta));
    let dir = 1;
    state.animTimer = setInterval(() => {
      const m = state.paramMeta[paramName];
      if (!m) return;
      const span = m.max - m.min;
      let next = m.value + dir * (span / 60);
      if (next >= m.max) { next = m.max; dir = -1; }
      if (next <= m.min) { next = m.min; dir = 1; }
      m.value = Number(next.toPrecision(4));
      const rng = slidersContainer.querySelector(`[data-param-range="${paramName}"]`);
      const num = slidersContainer.querySelector(`[data-param-num="${paramName}"]`);
      if (rng) rng.value = m.value;
      if (num) num.value = m.value;
      runAnalyze(false, false);
    }, 90);
  }

  function scheduleAnalyze(fitView = false) {
    clearTimeout(analyzeDebounce);
    analyzeDebounce = setTimeout(() => runAnalyze(true, fitView), 45);
  }

  async function runAnalyze(recordHistory = false, fitView = false) {
    if (!state.equation || !state.equation.trim()) {
      resetBlankWorkspace(false);
      return;
    }
    const paramsPayload = {};
    for (const [k, v] of Object.entries(state.paramMeta)) {
      paramsPayload[k] = v.value;
    }

    try {
      const resp = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          equation: state.equation,
          params: paramsPayload,
          y0: state.y0,
          x0: state.x0,
          t_max: state.t_max,
          pulse_width: state.pulse_width,
          period: state.period,
          harmonics_n: state.harmonics_n,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        eqError.textContent = data.detail || "Invalid equation.";
        eqError.classList.remove("hidden");
        return;
      }

      eqError.classList.add("hidden");
      state.analysis = data;

      document.getElementById("badge-damping").classList.remove("hidden");
      document.getElementById("deviation-card").classList.remove("hidden");
      document.getElementById("tf-card").classList.remove("hidden");
      document.getElementById("freq-card").classList.remove("hidden");

      // Rebuild sliders if parameter list changed
      const newParams = data.system.parameters || [];
      const curParams = Object.keys(state.paramMeta);
      if (JSON.stringify(newParams) !== JSON.stringify(curParams)) {
        buildSliders(newParams);
        // Re-run once if new params were initialized with defaults
        if (newParams.some((p) => !(p in paramsPayload))) {
          return runAnalyze(recordHistory, fitView);
        }
      }

      updateUIWithAnalysis(data);
      plotter.setData(data);
      if (fitView) plotter.fitView();
      if (recordHistory) pushHistory();
    } catch (err) {
      eqError.textContent = `Connection error: ${err.message}`;
      eqError.classList.remove("hidden");
    }
  }

  function updateUIWithAnalysis(data) {
    const sys = data.system;
    const lat = data.latex;
    const m = data.metrics;

    // Damping badge
    const badge = document.getElementById("badge-damping");
    badge.textContent = sys.damping_class;
    badge.classList.toggle("unstable", !sys.is_bibo_stable);

    // LaTeX previews
    renderLatex("latex-ode-preview", lat.ode_symbolic);
    renderLatex("latex-deviation", lat.deviation);
    renderLatex("latex-tf-poly", lat.tf_poly);
    renderLatex("latex-tf-tc", lat.tf_time_constant);
    renderLatex("latex-tf-factored", lat.tf_factored);
    renderLatex("latex-roc", lat.roc);
    renderLatex("latex-freq", lat.freq_response);

    // Metrics Grid
    const fmt = (v, unit = "") => (v === null || v === undefined ? "—" : `${Number(v).toPrecision(5)}${unit}`);
    const metricsItems = [
      { label: "Impulse Peak t_peak", val: fmt(m.impulse_peak_time, " s") },
      { label: "Impulse Peak h_peak", val: fmt(m.impulse_peak_amp) },
      { label: "Step Inflection t", val: fmt(m.step_inflection_time, " s") },
      { label: "Overshoot %", val: `${m.step_overshoot_pct.toFixed(2)}%` },
      { label: "Settling t_s (99%)", val: fmt(m.settling_time_99, " s") },
      { label: "Settling t_s (98% / 95%)", val: `${fmt(m.settling_time_98, "s")} / ${fmt(m.settling_time_95, "s")}` },
      { label: "Pulse Peak y_p", val: `${fmt(m.pulse_peak_amp)} @ ${fmt(m.pulse_peak_time, "s")}` },
      { label: "Post-Pulse Delay Δt", val: fmt(m.pulse_post_delay, " s") },
      { label: "Peak Attenuation", val: `${m.pulse_attenuation_pct.toFixed(2)}%` },
      { label: "Parseval Power (x / y)", val: `${m.parseval_px_pct.toFixed(2)}% / ${m.parseval_py_pct.toFixed(2)}%` },
    ];
    const mg = document.getElementById("metrics-grid");
    mg.innerHTML = metricsItems
      .map((it) => `<div class="metric-box"><div class="metric-label">${it.label}</div><div class="metric-val">${it.val}</div></div>`)
      .join("");

    // LTI 4-Property Proofs
    const pl = document.getElementById("lti-proofs-list");
    pl.innerHTML = data.properties
      .map(
        (pr) => `
      <div class="proof-item ${pr.status ? "" : "fail"}">
        <div class="proof-head">
          <span>${pr.name}</span>
          <span>${pr.status ? "✓ Verified" : "✕ Fails"}</span>
        </div>
        <div class="proof-detail"><strong>${pr.summary}:</strong> ${pr.detail}</div>
      </div>`
      )
      .join("");

    // Pole-Zero Table
    const pzRows = [
      ...sys.poles.map((p, idx) => ({
        type: `Pole p${idx + 1}`,
        val: `${p.re.toFixed(5)} ${p.im >= 0 ? "+" : "-"} ${Math.abs(p.im).toFixed(4)}j`,
        tau: p.re < -1e-9 ? `${(-1 / p.re).toFixed(3)} s` : "—",
      })),
      ...sys.zeros.map((z, idx) => ({
        type: `Zero z${idx + 1}`,
        val: `${z.re.toFixed(5)} ${z.im >= 0 ? "+" : "-"} ${Math.abs(z.im).toFixed(4)}j`,
        tau: z.re < -1e-9 ? `${(-1 / z.re).toFixed(3)} s` : "—",
      })),
    ];
    document.getElementById("pz-table-wrap").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Root</th><th>Location (σ + jω)</th><th>τ = −1/σ</th></tr></thead>
        <tbody>${pzRows.map((r) => `<tr><td>${r.type}</td><td>${r.val}</td><td>${r.tau}</td></tr>`).join("")}</tbody>
      </table>`;

    // Parseval Summary & Harmonics Table
    document.getElementById("parseval-summary").innerHTML = `
      <strong>Parseval ≥ 99% Power Threshold:</strong><br/>
      Input pulse train requires <strong>N ≥ ${m.parseval_min_n_x99 ?? "—"}</strong> harmonics.<br/>
      Filtered output requires <strong>N ≥ ${m.parseval_min_n_y99 ?? "—"}</strong> harmonics.
    `;

    const hRows = data.series.harmonics_table;
    document.getElementById("harmonics-table-wrap").innerHTML = `
      <table class="data-table">
        <thead><tr><th>k</th><th>|cₖ|</th><th>|dₖ|</th><th>Pₓ %</th><th>Pᵧ %</th></tr></thead>
        <tbody>${hRows
          .map(
            (r) => `<tr style="${r.k === m.harmonics_N ? "background:#efedfb;font-weight:700;" : ""}">
            <td>${r.k}</td>
            <td>${r.ck_mag.toFixed(4)}</td>
            <td>${r.dk_mag.toFixed(4)}</td>
            <td>${r.px_pct.toFixed(2)}%</td>
            <td>${r.py_pct.toFixed(2)}%</td>
          </tr>`
          )
          .join("")}</tbody>
      </table>`;

    updateLegend();
  }

  function updateLegend() {
    const leg = document.getElementById("canvas-legend");
    let items = [];
    if (state.mode === "time") {
      items = CURVE_DEFS.filter((c) => plotter.visibleCurves[c.key]).map((c) => ({ label: c.label, color: c.color }));
    } else if (state.mode === "s-plane") {
      items = [
        { label: "× Poles", color: "#DC2626" },
        { label: "○ Zeros", color: "#1D4ED8" },
        { label: "ROC", color: "#6557D2" },
      ];
    } else if (state.mode === "frequency") {
      items = [
        { label: "|H(jω)| dB (Top)", color: "#1D4ED8" },
        { label: "∠H(jω) deg (Bottom)", color: "#DC2626" },
      ];
    } else if (state.mode === "fourier") {
      items = [
        { label: "x_N(t) / |Xₚ(jω)|", color: "#111111" },
        { label: "y_N(t) (Top)", color: "#1D4ED8" },
        { label: "|Yₚ(jω)| (Bottom)", color: "#DC2626" },
      ];
    }
    leg.innerHTML = items
      .map((it) => `<div class="legend-item"><span class="legend-swatch" style="background:${it.color}"></span><span>${it.label}</span></div>`)
      .join("");
  }

  function buildCurveToggles() {
    const wrap = document.getElementById("curve-toggles");
    wrap.innerHTML = CURVE_DEFS.map(
      (c) => `
      <div class="curve-toggle-row" data-toggle-curve="${c.key}">
        <span class="vis-dot ${plotter.visibleCurves[c.key] ? "active" : ""}" style="border-color:${c.color};${plotter.visibleCurves[c.key] ? `background:${c.color}` : ""}"></span>
        <span>${c.label}</span>
      </div>`
    ).join("");

    wrap.querySelectorAll("[data-toggle-curve]").forEach((row) => {
      row.addEventListener("click", () => {
        const key = row.dataset.toggleCurve;
        plotter.visibleCurves[key] = !plotter.visibleCurves[key];
        buildCurveToggles();
        plotter.render();
        updateLegend();
      });
    });
  }

  function resetBlankWorkspace(focusInput = true) {
    if (state.animTimer) {
      clearInterval(state.animTimer);
      state.animTimer = null;
      state.animatingParam = null;
    }
    state.equation = "";
    state.paramMeta = {};
    state.y0 = 0.0;
    state.x0 = 0.0;
    state.t_max = 20.0;
    state.pulse_width = 5.0;
    state.period = 20.0;
    state.harmonics_n = 10;
    state.analysis = null;

    syncInputsFromState();
    slidersContainer.innerHTML = "";
    eqError.classList.add("hidden");
    document.getElementById("badge-damping").classList.add("hidden");
    document.getElementById("latex-ode-preview").classList.add("hidden");
    document.getElementById("deviation-card").classList.add("hidden");
    document.getElementById("tf-card").classList.add("hidden");
    document.getElementById("freq-card").classList.add("hidden");
    document.getElementById("metrics-grid").innerHTML = "";
    document.getElementById("lti-proofs-list").innerHTML = "";
    document.getElementById("pz-table-wrap").innerHTML = "";
    document.getElementById("parseval-summary").innerHTML = "";
    document.getElementById("harmonics-table-wrap").innerHTML = "";
    document.getElementById("canvas-legend").innerHTML = "";

    plotter.setData(null);
    plotter.fitView();
    if (focusInput) eqInput.focus();
  }

  async function exportIeeePng() {
    const dpi = parseInt(document.getElementById("sel-dpi").value, 10) || 600;
    const paramsPayload = {};
    for (const [k, v] of Object.entries(state.paramMeta)) paramsPayload[k] = v.value;

    const btn = document.getElementById("btn-export-ieee");
    const origText = btn.querySelector("span").textContent;
    btn.querySelector("span").textContent = "Rendering...";
    btn.disabled = true;

    try {
      const resp = await fetch("/api/export/png", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          equation: state.equation,
          params: paramsPayload,
          y0: state.y0,
          x0: state.x0,
          t_max: state.t_max,
          pulse_width: state.pulse_width,
          period: state.period,
          harmonics_n: state.harmonics_n,
          mode: state.mode,
          dpi,
          x_log: plotter.xLog,
        }),
      });
      if (!resp.ok) throw new Error("Export failed");
      const blob = await resp.blob();
      const fname = `sysgebra_${state.mode}_${dpi}dpi.png`;

      // Use PyWebView native save dialog if available
      if (window.pywebview && window.pywebview.api && window.pywebview.api.save_png_base64) {
        const reader = new FileReader();
        reader.onloadend = async () => {
          const b64 = reader.result.split(",")[1];
          await window.pywebview.api.save_png_base64(fname, b64);
        };
        reader.readAsDataURL(blob);
      } else {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = fname;
        a.click();
        URL.revokeObjectURL(url);
      }
    } finally {
      btn.querySelector("span").textContent = origText;
      btn.disabled = false;
    }
  }

  function renderKeypad(tabKey) {
    const keys = KEYPAD_LAYOUTS[tabKey] || KEYPAD_LAYOUTS.num;
    const container = document.getElementById("keypad-keys");
    container.innerHTML = keys
      .map((k) => `<button class="kp-key ${k.accent ? "accent-key" : ""}" data-kp-val="${k.val}">${k.label}</button>`)
      .join("");

    container.querySelectorAll(".kp-key").forEach((btn) => {
      btn.addEventListener("click", () => {
        const val = btn.dataset.kpVal;
        if (val === "ENTER") {
          state.equation = eqInput.value;
          runAnalyze(true, true);
          return;
        }
        if (val === "BACK") {
          eqInput.focus();
          if (typeof eqInput.executeCommand === "function") {
            eqInput.executeCommand("deleteBackward");
          }
          return;
        }
        eqInput.focus();
        if (typeof eqInput.executeCommand === "function") {
          eqInput.executeCommand(["insert", val]);
        } else {
          eqInput.value = (eqInput.value || "") + val;
        }
      });
    });
  }

  function initEvents() {
    // Mode switcher
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".mode-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.mode = btn.dataset.mode;
        plotter.setMode(state.mode);
        updateLegend();
      });
    });

    // Rail tabs
    const TAB_TITLES = {
      algebra: "Algebra & System Model",
      signals: "Signals & Time Metrics",
      analysis: "LTI Proofs & Harmonic Tables",
    };
    document.querySelectorAll(".rail-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".rail-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const tab = btn.dataset.tab;
        document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
        document.getElementById(`tab-${tab}`).classList.add("active");
        document.getElementById("side-panel-title").textContent = TAB_TITLES[tab];
        document.getElementById("side-panel").classList.remove("collapsed");
        document.getElementById("btn-expand-panel").classList.add("hidden");
        plotter.resize();
      });
    });

    // Collapse / Expand side panel
    document.getElementById("btn-collapse-panel").addEventListener("click", () => {
      document.getElementById("side-panel").classList.add("collapsed");
      document.getElementById("btn-expand-panel").classList.remove("hidden");
      plotter.resize();
    });
    document.getElementById("btn-expand-panel").addEventListener("click", () => {
      document.getElementById("side-panel").classList.remove("collapsed");
      document.getElementById("btn-expand-panel").classList.add("hidden");
      plotter.resize();
    });
    document.getElementById("btn-add-item").addEventListener("click", () => {
      document.querySelector('[data-tab="algebra"]').click();
      eqInput.focus();
    });

    // Panel Resizer
    const resizer = document.getElementById("panel-resizer");
    const sidePanel = document.getElementById("side-panel");
    let resizing = false;
    resizer.addEventListener("mousedown", () => { resizing = true; });
    window.addEventListener("mousemove", (e) => {
      if (!resizing) return;
      const newW = Math.min(Math.max(e.clientX - 56, 280), 560);
      sidePanel.style.width = `${newW}px`;
      plotter.resize();
    });
    window.addEventListener("mouseup", () => { resizing = false; });

    // Configure MathLive WYSIWYG Equation Editor
    if (eqInput) {
      eqInput.smartFence = true;
      eqInput.smartSuperscript = true;
      eqInput.mathVirtualKeyboardPolicy = "manual";
      eqInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          state.equation = eqInput.value;
          runAnalyze(true, true);
        }
      });
      eqInput.addEventListener("change", () => {
        state.equation = eqInput.value;
        runAnalyze(true, true);
      });
    }

    // Equation apply button
    document.getElementById("btn-apply-eq").addEventListener("click", () => {
      state.equation = eqInput.value;
      runAnalyze(true, true);
    });

    // Offsets
    document.getElementById("input-x0").addEventListener("change", (e) => {
      state.x0 = parseFloat(e.target.value) || 0;
      runAnalyze(true, false);
    });
    document.getElementById("input-y0").addEventListener("change", (e) => {
      state.y0 = parseFloat(e.target.value) || 0;
      runAnalyze(true, false);
    });

    // Signal sliders
    function bindSignalPair(rangeId, numId, stateKey, fitOnChange = false) {
      const rEl = document.getElementById(rangeId);
      const nEl = document.getElementById(numId);
      rEl.addEventListener("input", () => {
        state[stateKey] = parseFloat(rEl.value);
        nEl.value = state[stateKey];
        scheduleAnalyze(fitOnChange);
      });
      rEl.addEventListener("change", () => pushHistory());
      nEl.addEventListener("change", () => {
        state[stateKey] = parseFloat(nEl.value) || 1;
        rEl.value = state[stateKey];
        pushHistory();
        runAnalyze(false, fitOnChange);
      });
    }
    bindSignalPair("slider-tp", "num-tp", "pulse_width");
    bindSignalPair("slider-t0", "num-t0", "period");
    bindSignalPair("slider-harm", "num-harm", "harmonics_n");
    bindSignalPair("slider-tmax", "num-tmax", "t_max", true);

    // Floating tools
    document.getElementById("tool-home").addEventListener("click", () => plotter.fitView());
    document.getElementById("tool-zoom-in").addEventListener("click", () => plotter.zoomBy(0.75));
    document.getElementById("tool-zoom-out").addEventListener("click", () => plotter.zoomBy(1.33));
    document.getElementById("tool-log-x").addEventListener("click", (e) => {
      plotter.xLog = !plotter.xLog;
      e.target.classList.toggle("active", plotter.xLog);
      plotter.fitView();
    });
    document.getElementById("tool-settings").addEventListener("click", () => {
      document.getElementById("settings-popover").classList.toggle("hidden");
    });
    document.getElementById("chk-grid").addEventListener("change", (e) => {
      plotter.showGrid = e.target.checked;
      plotter.render();
    });
    document.getElementById("chk-minor-grid").addEventListener("change", (e) => {
      plotter.showMinorGrid = e.target.checked;
      plotter.render();
    });
    document.getElementById("chk-markers").addEventListener("change", (e) => {
      plotter.showMarkers = e.target.checked;
      plotter.render();
    });

    // Hamburger Menu
    document.getElementById("btn-menu").addEventListener("click", (e) => {
      e.stopPropagation();
      document.getElementById("hamburger-menu").classList.toggle("hidden");
    });
    document.addEventListener("click", (e) => {
      const menu = document.getElementById("hamburger-menu");
      if (!menu.contains(e.target) && e.target.id !== "btn-menu") {
        menu.classList.add("hidden");
      }
    });
    document.getElementById("menu-new-blank").addEventListener("click", () => {
      document.getElementById("hamburger-menu").classList.add("hidden");
      resetBlankWorkspace(true);
    });
    document.getElementById("menu-export-png").addEventListener("click", exportIeeePng);
    document.getElementById("menu-reset-view").addEventListener("click", () => plotter.fitView());
    document.getElementById("btn-export-ieee").addEventListener("click", exportIeeePng);

    // Undo / Redo
    document.getElementById("btn-undo").addEventListener("click", () => {
      if (state.historyIdx > 0) {
        state.historyIdx--;
        updateUndoRedoBtns();
        restoreSnapshot(state.history[state.historyIdx]);
      }
    });
    document.getElementById("btn-redo").addEventListener("click", () => {
      if (state.historyIdx < state.history.length - 1) {
        state.historyIdx++;
        updateUndoRedoBtns();
        restoreSnapshot(state.history[state.historyIdx]);
      }
    });

    // Math Keypad
    document.getElementById("btn-keypad-toggle").addEventListener("click", () => {
      document.getElementById("math-keypad").classList.toggle("hidden");
    });
    document.getElementById("kp-close").addEventListener("click", () => {
      document.getElementById("math-keypad").classList.add("hidden");
    });
    document.querySelectorAll(".kp-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".kp-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        renderKeypad(tab.dataset.kp);
      });
    });

    window.addEventListener("resize", () => plotter.resize());
  }

  async function bootstrap() {
    initEvents();
    buildCurveToggles();
    renderKeypad("num");
    resetBlankWorkspace(true);
  }

  bootstrap();
})();
