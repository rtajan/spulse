import { registerWidget } from "../sdk/widget.js";
import { drawAxes, extent } from "../sdk/plot.js";
import { curveAdd, curveSeries } from "../sdk/analysis-logic.js";
import { CanvasWidget } from "./canvas-base.js";

/** A measure against a parameter that is swept (an error rate against Eb/N0 or the gain): one point per value, the mean of what was measured there. */
export class BerCurve extends CanvasWidget {
  static manifest = {
    type: "ber-curve", label: "Measure against a parameter", apiVersion: 1,
    description: "Plots a quantity (an error rate) against a parameter you sweep (a control such as the gain or Eb/N0): each value of the parameter gets the mean of what was measured there. Del or the Clear button starts again.",
    sources: {
      x: { accepts: ["control", "scalar"], label: "Parameter (x)" },
      y: { accepts: ["scalar"], label: "Measure (y)" },
    },
    props: { type: "object", properties: {
      log: { type: "boolean", default: true, description: "Logarithmic axis for the measure." },
      floor: { type: "number", minimum: 1e-300, default: 1e-6, description: "On a logarithmic axis, the lowest value shown: a measure of zero is drawn there, as an empty circle." },
      digits: { type: "integer", minimum: 0, maximum: 6, default: 2, description: "Decimals of the parameter: values closer than this share a point." },
      settle: { type: "integer", minimum: 0, maximum: 20, default: 2, description: "Samples of the measure ignored after the parameter changes (what was measured before the change)." },
      ref: { type: "array", description: "A reference curve [[x, y], …], dashed (the theory)." },
      xlabel: { type: "string", description: "Label of the horizontal axis (defaults to the parameter's)." } } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  start() {
    this.points = new Map();
    this.x = undefined; this.skip = 0;
    this.frame = true;
    const b = document.createElement("button");
    b.type = "button"; b.textContent = "Clear";
    Object.assign(b.style, { position: "absolute", top: "4px", right: "58px", font: "11px system-ui,sans-serif", padding: "1px 8px", border: "1px solid var(--sp-line)", borderRadius: "6px", background: "var(--sp-panel)", color: "var(--sp-muted)", cursor: "pointer", opacity: "0.8" });
    b.addEventListener("click", () => this.clear());
    this.body.appendChild(b);
    this.canvas.addEventListener("keydown", e => { if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); this.clear(); } });
  }

  clear() { this.points.clear(); this.requestRender(); }

  onData(value, role) {
    if (role === "x") {
      if (typeof value === "number" && value !== this.x) { this.x = value; this.skip = this.props.settle; }
    } else if (this.x !== undefined) {
      if (this.skip > 0) this.skip--;
      else curveAdd(this.points, this.x, value, this.props.digits);
    }
    this.requestRender();
  }

  draw(ctx, w, h, colors) {
    const box = { x: 56, y: 10, w: w - 66, h: h - 38 }, { log, floor } = this.props;
    const series = curveSeries(this.points), ref = (this.props.ref || []).filter(p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]));
    ctx.font = "11px system-ui, sans-serif"; ctx.textBaseline = "top"; ctx.textAlign = "left"; ctx.fillStyle = colors.muted;
    if (box.w < 20 || box.h < 20) return;
    if (!series.length && !ref.length) { ctx.fillText(this.x === undefined ? "waiting for the parameter…" : "waiting for measures…", 12, 20); return; }
    const ty = v => (log ? Math.log10(Math.max(v, floor)) : v);
    const xs = series.map(p => p.x).concat(ref.map(p => p[0])), ys = series.map(p => ty(p.y)).concat(ref.map(p => ty(p[1])));
    let [x0, x1] = extent(xs), [y0, y1] = extent(ys);
    if (x1 - x0 < 1e-9) { x0 -= 0.5; x1 += 0.5; }
    if (log) { y0 = Math.floor(y0 - 1e-9); y1 = Math.ceil(y1 + 1e-9); if (y1 === y0) y1 = y0 + 1; }
    else { const pad = (y1 - y0 || 1) * 0.08; y0 -= pad; y1 += pad; }
    const xp = (x1 - x0) * 0.04;
    const xlim = [x0 - xp, x1 + xp], xr = this.axisRange("x", xlim, xlim), yr = this.axisRange("y", [y0, y1]);
    this.plot = { box, xr, yr, xlim, ylim: null };
    const m = this.meta("x");
    const { px, py } = drawAxes(ctx, box, xr, yr, colors, { xLabel: v => +v.toPrecision(3), yLabel: v => (log ? (10 ** v).toExponential(0).replace("e-", "e−") : +v.toPrecision(3)) });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    const line = (pts, color, dash) => {
      ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.setLineDash(dash); ctx.beginPath();
      pts.forEach((p, i) => { const x = px(p[0]), y = py(ty(p[1])); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
      ctx.stroke(); ctx.setLineDash([]);
    };
    if (ref.length) line([...ref].sort((p, q) => p[0] - q[0]), colors.second, [6, 4]);
    line(series.map(p => [p.x, p.y]), colors.accent, []);
    for (const p of series) {
      const zero = log && p.y < floor;
      ctx.beginPath(); ctx.arc(px(p.x), py(ty(p.y)), 3.5, 0, 2 * Math.PI);
      if (zero) { ctx.strokeStyle = colors.accent; ctx.stroke(); } else { ctx.fillStyle = colors.accent; ctx.fill(); }
    }
    ctx.restore();
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "bottom";
    ctx.fillText(this.props.xlabel || m.label || this.bindings.x || "", box.x + box.w / 2, h - 1);
    ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillText(`${series.length} point${series.length === 1 ? "" : "s"} · ${series.reduce((s, p) => s + p.n, 0)} measures`, box.x + 4, box.y + 3);
  }
}
registerWidget(BerCurve);
