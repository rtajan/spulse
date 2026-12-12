import { registerWidget } from "../sdk/widget.js";
import { COMPLEX_VECTOR } from "../sdk/frames.js";
import { drawAxes, extent } from "../sdk/plot.js";
import { CanvasWidget, SIGNAL_SOURCES, REFRESH_PROP } from "./canvas-base.js";

/** The samples of the latest frame against their index: I and Q for a complex vector. */
export class IqTime extends CanvasWidget {
  static manifest = {
    type: "iq-time", label: "Time signal (I/Q)", apiVersion: 1,
    description: "The last frame's samples: I and Q for a complex_vector, one curve for a vector. A threshold line, fixed or bound to a control (drag it to change the control) or to a scalar.",
    sources: { source: { accepts: SIGNAL_SOURCES, label: "Signal" },
               threshold: { accepts: ["control", "scalar"], required: false, label: "Threshold (a control: the line can be dragged)" } },
    props: { type: "object", properties: {
      samples: { type: "integer", minimum: 2, maximum: 1000000, description: "Samples displayed (default: the whole frame)." },
      ymin: { type: "number", description: "Lower bound of the vertical axis (with ymax; otherwise automatic)." },
      ymax: { type: "number", description: "Upper bound of the vertical axis." },
      showQ: { type: "boolean", default: true, description: "Show Q (complex_vector)." },
      threshold: { type: "number", description: "A horizontal line at this value (a threshold source, if bound, wins)." },
      mirror: { type: "boolean", default: false, description: "Draw the threshold at minus its value too (a threshold on a magnitude)." },
      thresholdLabel: { type: "string", default: "threshold", description: "Text written on the threshold line." },
      refresh: REFRESH_PROP } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  onMount() {
    super.onMount();
    // drag of the threshold line: before the pan of the base class (a capture listener of the same element runs first)
    const c = this.canvas, pos = e => { const r = c.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    const near = p => this._thrPy && this._thrCtl && this.inBox(p) && Math.min(...this._thrPy.map(y => Math.abs(y - p.y))) < 6;
    c.addEventListener("pointerdown", e => {
      if (!near(pos(e))) return;
      e.stopImmediatePropagation();
      c.setPointerCapture(e.pointerId);
      const y = pos(e).y, ys = this._thrPy;   // with mirror, the lower line moves the value the other way
      this._thrDrag = { id: e.pointerId, sign: ys.length > 1 && Math.abs(y - ys[1]) < Math.abs(y - ys[0]) ? -1 : 1 };
    }, { capture: true });
    c.addEventListener("pointermove", e => {
      if (this._thrDrag && this._thrDrag.id === e.pointerId) {
        e.stopImmediatePropagation();
        const pl = this.plot, y = pos(e).y;
        let v = pl.yr[0] + (pl.box.y + pl.box.h - y) / pl.box.h * (pl.yr[1] - pl.yr[0]);
        this._thrLocal = this._clampThr(v * this._thrDrag.sign);
        this.redrawNow();
      } else if (!this._thrDrag) c.style.cursor = near(pos(e)) ? "ns-resize" : "";
    }, { capture: true });
    const end = e => {
      if (!this._thrDrag || this._thrDrag.id !== e.pointerId) return;
      e.stopImmediatePropagation();
      this._thrDrag = null;
      if (this._thrLocal !== undefined) {
        const v = this._thrLocal;
        this.conn.set(this.bindings.threshold, v).then(applied => { this._thr = applied; this._thrLocal = undefined; this.redrawNow(); })
          .catch(err => { this._thrLocal = undefined; this.showError && this.showError(String(err.message || err)); this.redrawNow(); });
      }
    };
    c.addEventListener("pointerup", end, { capture: true });
    c.addEventListener("pointercancel", end, { capture: true });
  }

  _clampThr(v) {
    const m = this._thrMeta || {};
    if (Number.isFinite(m.min)) v = Math.max(m.min, v);
    if (Number.isFinite(m.max)) v = Math.min(m.max, v);
    if (m.step > 0) v = Math.round(v / m.step) * m.step;
    return +v.toPrecision(6);
  }

  onData(value, role, sourceId) {
    if (role === "threshold") {
      if (typeof value === "number") { this._thr = value; this.requestRender(); }
      if (!this._thrMeta) {
        const s = (this.conn.sources || []).find(x => x.id === sourceId);
        this._thrMeta = s || {};
        this._thrCtl = !!s && s.type === "control";
      }
      return;
    }
    super.onData(value, role, sourceId);
  }

  draw(ctx, w, h, colors) {
    const f = this.frame, complex = f.kind === COMPLEX_VECTOR;
    const n = Math.min(f.n, this.props.samples || f.n);
    const box = { x: 46, y: 10, w: w - 56, h: h - 34 };
    if (box.w < 20 || box.h < 20) return;
    const I = new Float32Array(n), Q = complex ? new Float32Array(n) : null;
    for (let i = 0; i < n; i++) {
      if (complex) { I[i] = f.data[2 * i]; Q[i] = f.data[2 * i + 1]; } else I[i] = f.data[i];
    }
    const series = [[I, colors.accent]];
    if (complex && this.props.showQ) series.push([Q, colors.second]);

    // horizontal range: the samples shown (zoomable); the vertical one follows the visible samples unless it was set
    const xlim = [0, Math.max(1, n - 1)];
    const xr = this.axisRange("x", xlim, xlim);
    const i0 = Math.max(0, Math.floor(xr[0])), i1 = Math.min(n - 1, Math.ceil(xr[1]));
    let yr = this.view.y;
    if (!yr) {
      let lo = Infinity, hi = -Infinity;
      if (this.props.ymin !== undefined && this.props.ymax !== undefined) { lo = this.props.ymin; hi = this.props.ymax; }
      else for (const [s] of series) { const [a, b] = extent(s.subarray(i0, i1 + 1)); lo = Math.min(lo, a); hi = Math.max(hi, b); }
      if (!(hi > lo)) { lo -= 1; hi += 1; }
      if (this.props.ymin === undefined) { const pad = (hi - lo) * 0.08; lo -= pad; hi += pad; }
      yr = [lo, hi];
      const t = this._threshold();
      if (t !== undefined && this.props.ymin === undefined) {   // keep the threshold in view
        const vals = this.props.mirror ? [t, -t] : [t];
        yr = [Math.min(yr[0], ...vals.map(v => v - 0.05 * Math.abs(v || 1))), Math.max(yr[1], ...vals.map(v => v + 0.05 * Math.abs(v || 1)))];
      }
    }
    this.plot = { box, xr, yr, xlim, ylim: null };
    const { px, py } = drawAxes(ctx, box, xr, yr, colors, { yLabel: v => +v.toPrecision(3), xLabel: v => Math.round(v) });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    ctx.lineWidth = 1.2; ctx.lineJoin = "round";
    const shown = i1 - i0 + 1, perPixel = shown / box.w;   // samples per pixel among the visible ones
    for (const [s, color] of series) {
      ctx.strokeStyle = color;
      ctx.beginPath();
      if (perPixel > 2) {  // more samples than pixels: draw the min and max of each pixel column
        for (let x = 0; x < box.w; x++) {
          const a = Math.max(i0, Math.floor(xr[0] + x / box.w * (xr[1] - xr[0]))), b = Math.min(i1 + 1, Math.floor(xr[0] + (x + 1) / box.w * (xr[1] - xr[0])) + 1);
          let mn = Infinity, mx = -Infinity;
          for (let i = a; i < b; i++) { if (s[i] < mn) mn = s[i]; if (s[i] > mx) mx = s[i]; }
          if (mn <= mx) { ctx.moveTo(box.x + x + 0.5, py(mn)); ctx.lineTo(box.x + x + 0.5, py(mx)); }
        }
      } else {
        for (let i = Math.max(0, i0 - 1); i <= Math.min(n - 1, i1 + 1); i++) {
          const x = px(i), y = py(s[i]);
          if (i === Math.max(0, i0 - 1)) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
    }
    const thr = this._threshold();
    this._thrPy = null;
    if (thr !== undefined) {
      const ys = (this.props.mirror ? [thr, -thr] : [thr]).map(v => Math.round(py(v)) + 0.5);
      this._thrPy = ys;
      ctx.strokeStyle = colors.text; ctx.lineWidth = this._thrDrag ? 2 : 1.2; ctx.setLineDash([6, 4]);
      for (const y of ys) { ctx.beginPath(); ctx.moveTo(box.x, y); ctx.lineTo(box.x + box.w, y); ctx.stroke(); }
      ctx.setLineDash([]);
      ctx.fillStyle = colors.text; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "bottom";
      ctx.fillText(`${this.props.thresholdLabel ?? "threshold"} ${+thr.toPrecision(4)}${this._thrCtl ? " ↕" : ""}`, box.x + 4, ys[0] - 2);
    }
    ctx.restore();
    ctx.fillStyle = colors.muted;
    ctx.font = "10px system-ui, sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    const note = shown < n ? `samples ${i0}–${i1} of ${n}` : `${n} samples`;
    ctx.fillText(`${note}${perPixel > 2 ? ` · min/max of ${perPixel.toFixed(1)} per pixel` : ""} · frame #${f.frame}`, box.x + box.w - 4, box.y + 3);
  }

  /** The threshold shown: the one being dragged, else the bound source's, else the prop; undefined if none. */
  _threshold() {
    if (this._thrLocal !== undefined) return this._thrLocal;
    if (this.bindings.threshold && Number.isFinite(this._thr)) return this._thr;
    return Number.isFinite(this.props.threshold) ? this.props.threshold : undefined;
  }
}
registerWidget(IqTime);
