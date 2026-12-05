/**
 * GeoGebra-inspired 60fps HiDPI Interactive Plotting Canvas
 * Supports Time Domain (linear & log-x), s-Plane (Pole-Zero + ROC),
 * Frequency Bode (Magnitude + Phase), and Pulse & Fourier dual view.
 */
class SysGebraPlotter {
  constructor(canvas, onCoordChange) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.onCoordChange = onCoordChange || (() => {});

    this.mode = "time"; // "time" | "s-plane" | "frequency" | "fourier"
    this.xLog = false;
    this.showGrid = true;
    this.showMinorGrid = true;
    this.showMarkers = true;

    this.analysis = null;
    this.visibleCurves = {
      step: true,
      impulse: true,
      pulse_x: true,
      pulse_y: true,
      step_abs: false,
    };

    // Viewport bounds [xmin, xmax, ymin, ymax]
    this.view = { xmin: -10, xmax: 10, ymin: -6, ymax: 6 };
    this.isDragging = false;
    this.dragStart = { x: 0, y: 0 };
    this.dragViewStart = null;
    this.mousePos = null;

    this._bindEvents();
    this.resize();
  }

  resize() {
    const rect = this.canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    this.width = Math.max(rect.width, 100);
    this.height = Math.max(rect.height, 100);
    this.canvas.width = Math.round(this.width * dpr);
    this.canvas.height = Math.round(this.height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.render();
  }

  setData(analysis) {
    this.analysis = analysis;
    this.render();
  }

  setMode(mode) {
    this.mode = mode;
    this.fitView();
  }

  setVisibleCurves(vis) {
    this.visibleCurves = { ...vis };
    this.render();
  }

  fitView() {
    if (!this.analysis) {
      this.view = { xmin: -10, xmax: 10, ymin: -6, ymax: 6 };
      this.render();
      return;
    }
    const s = this.analysis.series;
    const sys = this.analysis.system;

    if (this.mode === "s-plane") {
      const ptsRe = [...sys.poles.map((p) => p.re), ...sys.zeros.map((z) => z.re), 0];
      const ptsIm = [...sys.poles.map((p) => p.im), ...sys.zeros.map((z) => z.im), 0];
      const minRe = Math.min(...ptsRe);
      const maxRe = Math.max(...ptsRe);
      const minIm = Math.min(...ptsIm);
      const maxIm = Math.max(...ptsIm);
      const spanRe = Math.max(maxRe - minRe, 0.5);
      const spanIm = Math.max(maxIm - minIm, 0.5);
      const padRe = 0.35 * spanRe;
      const padIm = 0.45 * spanIm;
      this.view = {
        xmin: minRe - padRe,
        xmax: Math.max(maxRe + padRe, 0.25 * spanRe),
        ymin: minIm - padIm,
        ymax: maxIm + padIm,
      };
    } else if (this.mode === "frequency") {
      const w = s.omega;
      const mag = s.bode_mag_db;
      const minDb = Math.max(-80, Math.min(...mag) - 5);
      const maxDb = Math.max(...mag) + 8;
      this.view = {
        xmin: Math.log10(w[0]),
        xmax: Math.log10(w[w.length - 1]),
        ymin: minDb,
        ymax: maxDb,
      };
    } else if (this.mode === "fourier") {
      const tp = s.t_periodic;
      const allY = [...s.periodic_x_ideal, ...s.periodic_x_recon, ...s.periodic_y_recon];
      const minY = Math.min(...allY);
      const maxY = Math.max(...allY);
      const spanY = Math.max(maxY - minY, 0.5);
      this.view = {
        xmin: -0.03 * tp[tp.length - 1],
        xmax: tp[tp.length - 1] * 1.03,
        ymin: minY - 0.15 * spanY,
        ymax: maxY + 0.18 * spanY,
      };
    } else {
      // Time domain
      const t = s.t;
      let ys = [];
      if (this.visibleCurves.step) ys.push(...s.step_s);
      if (this.visibleCurves.impulse) ys.push(...s.impulse_h);
      if (this.visibleCurves.pulse_x) ys.push(...s.pulse_x);
      if (this.visibleCurves.pulse_y) ys.push(...s.pulse_y);
      if (this.visibleCurves.step_abs) ys.push(...s.step_abs);
      if (ys.length === 0) ys = [0, 1];
      const minY = Math.min(...ys, 0);
      const maxY = Math.max(...ys, 0.5);
      const spanY = Math.max(maxY - minY, 0.2);

      if (this.xLog) {
        const tPos = t.find((v) => v > 0) || 0.05;
        this.view = {
          xmin: Math.log10(Math.max(tPos, 1e-2)),
          xmax: Math.log10(t[t.length - 1]),
          ymin: minY - 0.12 * spanY,
          ymax: maxY + 0.15 * spanY,
        };
      } else {
        this.view = {
          xmin: -0.04 * t[t.length - 1],
          xmax: t[t.length - 1] * 1.04,
          ymin: minY - 0.12 * spanY,
          ymax: maxY + 0.15 * spanY,
        };
      }
    }
    this.render();
  }

  zoomBy(factor, cx = null, cy = null) {
    const px = cx !== null ? cx : this.width / 2;
    const py = cy !== null ? cy : this.height / 2;
    const wx = this.pxToWorldX(px);
    const wy = this.pxToWorldY(py);
    this.view.xmin = wx - (wx - this.view.xmin) * factor;
    this.view.xmax = wx + (this.view.xmax - wx) * factor;
    this.view.ymin = wy - (wy - this.view.ymin) * factor;
    this.view.ymax = wy + (this.view.ymax - wy) * factor;
    this.render();
  }

  _bindEvents() {
    this.canvas.addEventListener("mousedown", (e) => {
      this.isDragging = true;
      this.dragStart = { x: e.clientX, y: e.clientY };
      this.dragViewStart = { ...this.view };
    });

    window.addEventListener("mousemove", (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const px = e.clientX - rect.left;
      const py = e.clientY - rect.top;

      if (this.isDragging && this.dragViewStart) {
        const dx = e.clientX - this.dragStart.x;
        const dy = e.clientY - this.dragStart.y;
        const spanX = this.dragViewStart.xmax - this.dragViewStart.xmin;
        const spanY = this.dragViewStart.ymax - this.dragViewStart.ymin;
        const dwx = (dx / this.width) * spanX;
        const dwy = (dy / this.height) * spanY;
        this.view.xmin = this.dragViewStart.xmin - dwx;
        this.view.xmax = this.dragViewStart.xmax - dwx;
        this.view.ymin = this.dragViewStart.ymin + dwy;
        this.view.ymax = this.dragViewStart.ymax + dwy;
        this.render();
      }

      if (px >= 0 && px <= this.width && py >= 0 && py <= this.height) {
        this.mousePos = { x: px, y: py };
        const wx = this.pxToWorldX(px);
        const wy = this.pxToWorldY(py);
        const dispX = this._isLogXActive() ? Math.pow(10, wx) : wx;
        this.onCoordChange(dispX, wy, this.mode);
        if (!this.isDragging) this.render();
      } else {
        this.mousePos = null;
      }
    });

    window.addEventListener("mouseup", () => {
      this.isDragging = false;
    });

    this.canvas.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const rect = this.canvas.getBoundingClientRect();
        const px = e.clientX - rect.left;
        const py = e.clientY - rect.top;
        const factor = e.deltaY < 0 ? 0.86 : 1.16;
        this.zoomBy(factor, px, py);
      },
      { passive: false }
    );
  }

  _isLogXActive() {
    return this.mode === "frequency" || (this.mode === "time" && this.xLog);
  }

  pxToWorldX(px, rect = null) {
    const r = rect || { left: 0, width: this.width };
    return this.view.xmin + ((px - r.left) / r.width) * (this.view.xmax - this.view.xmin);
  }

  pxToWorldY(py, rect = null) {
    const r = rect || { top: 0, height: this.height };
    return this.view.ymax - ((py - r.top) / r.height) * (this.view.ymax - this.view.ymin);
  }

  worldToPxX(wx, rect = null) {
    const r = rect || { left: 0, width: this.width };
    return r.left + ((wx - this.view.xmin) / (this.view.xmax - this.view.xmin)) * r.width;
  }

  worldToPxY(wy, rect = null, ymin = null, ymax = null) {
    const r = rect || { top: 0, height: this.height };
    const y0 = ymin !== null ? ymin : this.view.ymin;
    const y1 = ymax !== null ? ymax : this.view.ymax;
    return r.top + ((y1 - wy) / (y1 - y0)) * r.height;
  }

  _niceStep(span, targetTicks = 9) {
    const rough = span / Math.max(targetTicks, 2);
    const pow10 = Math.pow(10, Math.floor(Math.log10(rough)));
    const norm = rough / pow10;
    let nice = 1;
    if (norm < 1.5) nice = 1;
    else if (norm < 3.5) nice = 2;
    else if (norm < 7.5) nice = 5;
    else nice = 10;
    return nice * pow10;
  }

  _fmtTick(val) {
    if (Math.abs(val) < 1e-11) return "0";
    if (Math.abs(val) >= 1e4 || Math.abs(val) < 1e-3) return val.toExponential(1);
    return Number(val.toPrecision(4)).toString();
  }

  _drawGridAndAxes(rect, viewOverride = null, logX = false, logY = false, xLabel = "", yLabel = "") {
    const ctx = this.ctx;
    const v = viewOverride || {
      xmin: this.view.xmin,
      xmax: this.view.xmax,
      ymin: this.view.ymin,
      ymax: this.view.ymax,
    };

    ctx.save();
    ctx.beginPath();
    ctx.rect(rect.left, rect.top, rect.width, rect.height);
    ctx.clip();

    const w2x = (wx) => rect.left + ((wx - v.xmin) / (v.xmax - v.xmin)) * rect.width;
    const w2y = (wy) => rect.top + ((v.ymax - wy) / (v.ymax - v.ymin)) * rect.height;

    const xStep = logX ? 1 : this._niceStep(v.xmax - v.xmin, Math.max(4, Math.floor(rect.width / 85)));
    const yStep = logY ? 1 : this._niceStep(v.ymax - v.ymin, Math.max(3, Math.floor(rect.height / 65)));

    // Minor grid
    if (this.showGrid && this.showMinorGrid) {
      ctx.strokeStyle = "#F2F2F2";
      ctx.lineWidth = 1;
      if (logX) {
        const kStart = Math.floor(v.xmin);
        const kEnd = Math.ceil(v.xmax);
        for (let k = kStart; k <= kEnd; k++) {
          for (let m = 2; m <= 9; m++) {
            const px = w2x(k + Math.log10(m));
            ctx.beginPath();
            ctx.moveTo(px, rect.top);
            ctx.lineTo(px, rect.top + rect.height);
            ctx.stroke();
          }
        }
      } else {
        const minorX = xStep / 5;
        const startX = Math.floor(v.xmin / minorX) * minorX;
        for (let x = startX; x <= v.xmax; x += minorX) {
          const px = w2x(x);
          ctx.beginPath();
          ctx.moveTo(px, rect.top);
          ctx.lineTo(px, rect.top + rect.height);
          ctx.stroke();
        }
      }

      if (!logY) {
        const minorY = yStep / 5;
        const startY = Math.floor(v.ymin / minorY) * minorY;
        for (let y = startY; y <= v.ymax; y += minorY) {
          const py = w2y(y);
          ctx.beginPath();
          ctx.moveTo(rect.left, py);
          ctx.lineTo(rect.left + rect.width, py);
          ctx.stroke();
        }
      }
    }

    // Major grid
    if (this.showGrid) {
      ctx.strokeStyle = "#E0E0E0";
      ctx.lineWidth = 1;
      const startX = Math.floor(v.xmin / xStep) * xStep;
      for (let x = startX; x <= v.xmax; x += xStep) {
        const px = w2x(x);
        ctx.beginPath();
        ctx.moveTo(px, rect.top);
        ctx.lineTo(px, rect.top + rect.height);
        ctx.stroke();
      }
      const startY = Math.floor(v.ymin / yStep) * yStep;
      for (let y = startY; y <= v.ymax; y += yStep) {
        const py = w2y(y);
        ctx.beginPath();
        ctx.moveTo(rect.left, py);
        ctx.lineTo(rect.left + rect.width, py);
        ctx.stroke();
      }
    }

    // Main Axes
    ctx.strokeStyle = "#333333";
    ctx.lineWidth = 1.25;
    const axisY = Math.min(Math.max(w2y(0), rect.top + 14), rect.top + rect.height - 22);
    const axisX = Math.min(Math.max(w2x(0), rect.left + 44), rect.left + rect.width - 14);

    if (!logY && v.ymin <= 0 && v.ymax >= 0) {
      ctx.beginPath();
      ctx.moveTo(rect.left, w2y(0));
      ctx.lineTo(rect.left + rect.width, w2y(0));
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.moveTo(rect.left, rect.top + rect.height - 20);
      ctx.lineTo(rect.left + rect.width, rect.top + rect.height - 20);
      ctx.stroke();
    }

    if (!logX && v.xmin <= 0 && v.xmax >= 0) {
      ctx.beginPath();
      ctx.moveTo(w2x(0), rect.top);
      ctx.lineTo(w2x(0), rect.top + rect.height);
      ctx.stroke();
    } else {
      ctx.beginPath();
      ctx.moveTo(rect.left + 42, rect.top);
      ctx.lineTo(rect.left + 42, rect.top + rect.height);
      ctx.stroke();
    }

    // Tick Labels (Sans Serif)
    ctx.fillStyle = "#52525B";
    ctx.font = '11px "Segoe UI", sans-serif';
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const labelYPos = !logY && v.ymin <= 0 && v.ymax >= 0 ? Math.min(w2y(0) + 5, rect.top + rect.height - 16) : rect.top + rect.height - 16;

    const startX = Math.floor(v.xmin / xStep) * xStep;
    for (let x = startX; x <= v.xmax; x += xStep) {
      if (!logX && Math.abs(x) < 1e-11) continue;
      const px = w2x(x);
      if (px < rect.left + 28 || px > rect.left + rect.width - 20) continue;
      const lbl = logX ? `10^${Math.round(x)}` : this._fmtTick(x);
      ctx.fillText(lbl, px, labelYPos);
    }

    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    const labelXPos = !logX && v.xmin <= 0 && v.xmax >= 0 ? Math.max(w2x(0) - 6, rect.left + 38) : rect.left + 38;
    const startY = Math.floor(v.ymin / yStep) * yStep;
    for (let y = startY; y <= v.ymax; y += yStep) {
      if (!logY && Math.abs(y) < 1e-11) continue;
      const py = w2y(y);
      if (py < rect.top + 12 || py > rect.top + rect.height - 18) continue;
      const lbl = logY ? `10^${Math.round(y)}` : this._fmtTick(y);
      ctx.fillText(lbl, labelXPos, py);
    }

    if (xLabel) {
      ctx.fillStyle = "#27272A";
      ctx.font = '600 12.5px "Cambria Math", serif';
      ctx.textAlign = "right";
      ctx.textBaseline = "bottom";
      ctx.fillText(xLabel, rect.left + rect.width - 12, labelYPos - 4);
    }
    if (yLabel) {
      ctx.fillStyle = "#27272A";
      ctx.font = '600 12.5px "Cambria Math", serif';
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      ctx.fillText(yLabel, labelXPos + 10, rect.top + 8);
    }

    ctx.restore();
  }

  _drawPolyline(xs, ys, color, lineWidth = 2, dash = [], rect = null, viewOverride = null, logX = false, logY = false) {
    if (!xs || !ys || xs.length === 0) return;
    const ctx = this.ctx;
    const r = rect || { left: 0, top: 0, width: this.width, height: this.height };
    const v = viewOverride || this.view;

    ctx.save();
    ctx.beginPath();
    ctx.rect(r.left, r.top, r.width, r.height);
    ctx.clip();

    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth;
    ctx.setLineDash(dash);
    ctx.beginPath();

    let started = false;
    for (let i = 0; i < xs.length; i++) {
      let xv = xs[i];
      let yv = ys[i];
      if (logX) {
        if (xv <= 0) continue;
        xv = Math.log10(xv);
      }
      if (logY) {
        if (yv <= 0) continue;
        yv = Math.log10(yv);
      }
      if (!Number.isFinite(xv) || !Number.isFinite(yv)) continue;
      const px = r.left + ((xv - v.xmin) / (v.xmax - v.xmin)) * r.width;
      const py = r.top + ((v.ymax - yv) / (v.ymax - v.ymin)) * r.height;
      if (!started) {
        ctx.moveTo(px, py);
        started = true;
      } else {
        ctx.lineTo(px, py);
      }
    }
    ctx.stroke();
    ctx.restore();
  }

  _drawMarker(wx, wy, color, label, rect = null) {
    const r = rect || { left: 0, top: 0, width: this.width, height: this.height };
    const xv = this._isLogXActive() ? (wx > 0 ? Math.log10(wx) : null) : wx;
    if (xv === null || !Number.isFinite(wy)) return;
    const px = r.left + ((xv - this.view.xmin) / (this.view.xmax - this.view.xmin)) * r.width;
    const py = r.top + ((this.view.ymax - wy) / (this.view.ymax - this.view.ymin)) * r.height;

    const ctx = this.ctx;
    ctx.save();
    ctx.fillStyle = color;
    ctx.strokeStyle = "#FFFFFF";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(px, py, 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    ctx.font = '600 11px "Segoe UI", sans-serif';
    const tw = ctx.measureText(label).width;
    const bx = Math.min(px + 8, this.width - tw - 16);
    const by = Math.max(py - 22, 8);
    ctx.fillStyle = "rgba(255,255,255,0.92)";
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.fillRect(bx, by, tw + 10, 18);
    ctx.strokeRect(bx, by, tw + 10, 18);
    ctx.fillStyle = "#111111";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(label, bx + 5, by + 9);
    ctx.restore();
  }

  render() {
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.width, this.height);
    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, this.width, this.height);

    const fullRect = { left: 0, top: 0, width: this.width, height: this.height };

    if (!this.analysis) {
      this._drawGridAndAxes(fullRect, null, false, false, "t", "y");
      return;
    }

    const s = this.analysis.series;
    const sys = this.analysis.system;
    const m = this.analysis.metrics;

    if (this.mode === "s-plane") {
      // Shade ROC before grid
      if (sys.sigma_max !== null) {
        const pxSig = this.worldToPxX(sys.sigma_max);
        if (pxSig < this.width) {
          ctx.fillStyle = "rgba(101, 87, 210, 0.08)";
          ctx.fillRect(Math.max(0, pxSig), 0, this.width - Math.max(0, pxSig), this.height);
          ctx.strokeStyle = "#6557D2";
          ctx.lineWidth = 1.3;
          ctx.setLineDash([5, 4]);
          ctx.beginPath();
          ctx.moveTo(pxSig, 0);
          ctx.lineTo(pxSig, this.height);
          ctx.stroke();
          ctx.setLineDash([]);
        }
      }

      this._drawGridAndAxes(fullRect, null, false, false, "Re(s) [σ]", "Im(s) [jω]");

      // Draw Zeros (blue circles)
      for (const z of sys.zeros) {
        const px = this.worldToPxX(z.re);
        const py = this.worldToPxY(z.im);
        ctx.strokeStyle = "#1D4ED8";
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        ctx.arc(px, py, 6.5, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Draw Poles (red crosses)
      for (const p of sys.poles) {
        const px = this.worldToPxX(p.re);
        const py = this.worldToPxY(p.im);
        ctx.strokeStyle = "#DC2626";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(px - 6, py - 6);
        ctx.lineTo(px + 6, py + 6);
        ctx.moveTo(px + 6, py - 6);
        ctx.lineTo(px - 6, py + 6);
        ctx.stroke();

        ctx.fillStyle = "#111111";
        ctx.font = '12px "Cambria Math", serif';
        ctx.fillText(`(${p.re.toFixed(4)}, ${p.im.toFixed(3)}j)`, px + 10, py - 6);
      }
    } else if (this.mode === "frequency") {
      const topH = Math.floor(this.height * 0.52);
      const botH = this.height - topH;
      const topRect = { left: 0, top: 0, width: this.width, height: topH };
      const botRect = { left: 0, top: topH, width: this.width, height: botH };

      this._drawGridAndAxes(topRect, this.view, true, false, "ω (rad/s)", "|H(jω)| dB");
      this._drawPolyline(s.omega, s.bode_mag_db, "#1D4ED8", 2.2, [], topRect, this.view, true, false);

      // Phase subplot
      const phMin = Math.min(...s.bode_phase_deg) - 10;
      const phMax = Math.max(...s.bode_phase_deg) + 10;
      const phView = { xmin: this.view.xmin, xmax: this.view.xmax, ymin: phMin, ymax: phMax };
      this._drawGridAndAxes(botRect, phView, true, false, "ω (rad/s)", "Phase ∠H(jω) [deg]");
      this._drawPolyline(s.omega, s.bode_phase_deg, "#DC2626", 2.0, [], botRect, phView, true, false);

      ctx.strokeStyle = "#CCCCCC";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, topH);
      ctx.lineTo(this.width, topH);
      ctx.stroke();
    } else if (this.mode === "fourier") {
      const topH = Math.floor(this.height * 0.54);
      const botH = this.height - topH;
      const topRect = { left: 0, top: 0, width: this.width, height: topH };
      const botRect = { left: 0, top: topH, width: this.width, height: botH };

      this._drawGridAndAxes(topRect, this.view, false, false, "t (s)", "Periodic Reconstruction");
      this._drawPolyline(s.t_periodic, s.periodic_x_ideal, "#9CA3AF", 1.3, [5, 4], topRect, this.view);
      this._drawPolyline(s.t_periodic, s.periodic_x_recon, "#111111", 1.7, [], topRect, this.view);
      this._drawPolyline(s.t_periodic, s.periodic_y_recon, "#1D4ED8", 2.3, [], topRect, this.view);

      // Bottom: CTFT log-log comparison
      const wLogMin = Math.log10(s.omega[0]);
      const wLogMax = Math.log10(s.omega[s.omega.length - 1]);
      const specView = { xmin: wLogMin, xmax: wLogMax, ymin: -4.5, ymax: Math.log10(Math.max(...s.ctft_xp_mag, 1) * 2) };
      this._drawGridAndAxes(botRect, specView, true, true, "ω (rad/s)", "log₁₀ |CTFT|");
      this._drawPolyline(s.omega, s.ctft_xp_mag, "#111111", 1.6, [], botRect, specView, true, true);
      this._drawPolyline(s.omega, s.ctft_yp_mag, "#DC2626", 2.1, [], botRect, specView, true, true);

      ctx.strokeStyle = "#CCCCCC";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, topH);
      ctx.lineTo(this.width, topH);
      ctx.stroke();
    } else {
      // Time Domain
      this._drawGridAndAxes(fullRect, null, this.xLog, false, "t (s)", "Amplitude");

      if (this.visibleCurves.pulse_x) {
        this._drawPolyline(s.t, s.pulse_x, "#71717A", 1.4, [6, 4], fullRect, null, this.xLog);
      }
      if (this.visibleCurves.impulse) {
        this._drawPolyline(s.t, s.impulse_h, "#DC2626", 1.9, [], fullRect, null, this.xLog);
      }
      if (this.visibleCurves.step) {
        this._drawPolyline(s.t, s.step_s, "#1D4ED8", 2.3, [], fullRect, null, this.xLog);
      }
      if (this.visibleCurves.pulse_y) {
        this._drawPolyline(s.t, s.pulse_y, "#111111", 2.2, [], fullRect, null, this.xLog);
      }
      if (this.visibleCurves.step_abs) {
        this._drawPolyline(s.t, s.step_abs, "#059669", 2.0, [3, 3], fullRect, null, this.xLog);
      }

      if (this.showMarkers) {
        if (this.visibleCurves.impulse && m.impulse_peak_time > 0) {
          this._drawMarker(
            m.impulse_peak_time,
            m.impulse_peak_amp,
            "#DC2626",
            `h_peak (${m.impulse_peak_time.toFixed(2)}s, ${m.impulse_peak_amp.toFixed(4)})`
          );
        }
        if (this.visibleCurves.pulse_y && m.pulse_peak_time > 0) {
          this._drawMarker(
            m.pulse_peak_time,
            m.pulse_peak_amp,
            "#111111",
            `y_p peak (${m.pulse_peak_time.toFixed(2)}s, ${m.pulse_peak_amp.toFixed(4)})`
          );
        }
        if (this.visibleCurves.step && m.settling_time_99 !== null && m.step_steady_state !== null) {
          this._drawMarker(
            m.settling_time_99,
            0.99 * m.step_steady_state,
            "#1D4ED8",
            `t_s(99%) = ${m.settling_time_99.toFixed(2)}s`
          );
        }
      }
    }

    // Crosshair
    if (this.mousePos && !this.isDragging) {
      ctx.save();
      ctx.strokeStyle = "rgba(101, 87, 210, 0.35)";
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(this.mousePos.x, 0);
      ctx.lineTo(this.mousePos.x, this.height);
      ctx.moveTo(0, this.mousePos.y);
      ctx.lineTo(this.width, this.mousePos.y);
      ctx.stroke();
      ctx.restore();
    }
  }
}
