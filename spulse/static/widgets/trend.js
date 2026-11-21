import { registerWidget } from "../sdk/widget.js";
import { drawAxes, extent, formatSI } from "../sdk/plot.js";
import { formatNumber } from "../sdk/format.js";
import { CanvasWidget } from "./canvas-base.js";

/** A quantity over the last minutes: the values received, against the time that has passed, with optional threshold lines. */
export class Trend extends CanvasWidget {
  static manifest = {
    type: "trend", label: "Trend", apiVersion: 1,
    description: "A quantity over the last seconds or minutes as a curve, with optional warning and alarm lines.",
    accepts: ["scalar"],
    props: { type: "object", properties: {
      window: { type: "number", minimum: 1, maximum: 3600, default: 60, description: "Seconds shown." },
      ymin: { type: "number", description: "Lower bound of the axis (absent: automatic)." },
      ymax: { type: "number", description: "Upper bound of the axis (absent: automatic)." },
      log: { type: "boolean", default: false, description: "Logarithmic axis (values of zero or less are not drawn): for an error rate." },
      warn: { type: "number", description: "A dashed orange line at this value." },
      alarm: { type: "number", description: "A dashed red line at this value." },
      label: { type: "string", description: "Label (defaults to the source's)." },
      unit: { type: "string", description: "Unit (defaults to the source's)." } } },
    size: { w: 6, h: 4, minW: 3, minH: 2 },
  };

  start() { this.points = []; }

  onData(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) return;
    const now = performance.now() / 1000;
    this.points.push({ t: now, v: value });
    const keep = now - this.props.window * 1.1;
    let drop = 0;
    while (drop < this.points.length && this.points[drop].t < keep) drop++;
    if (drop) this.points.splice(0, drop);
    this.frame = this.points;
    this.requestRender();
  }

  draw(ctx, w, h, colors) {
    const box = { x: 50, y: 24, w: w - 60, h: h - 48 };
    if (box.w < 20 || box.h < 20) return;
    const { log, window: win } = this.props, now = performance.now() / 1000;
    const tr = v => (log ? Math.log10(v) : v);
    const usable = this.points.filter(p => !log || p.v > 0);
    const guides = [["warn", "#e0a100"], ["alarm", colors.bad || "#d1342f"]].filter(([k]) => Number.isFinite(this.props[k]) && (!log || this.props[k] > 0));
    const seen = usable.map(p => tr(p.v)).concat(guides.map(([k]) => tr(this.props[k])));
    let [lo, hi] = extent(seen);
    if (hi - lo < 1e-9) { lo -= 0.5; hi += 0.5; }
    const pad = (hi - lo) * 0.08;
    let ymin = this.props.ymin !== undefined ? tr(this.props.ymin) : lo - pad, ymax = this.props.ymax !== undefined ? tr(this.props.ymax) : hi + pad;
    if (!Number.isFinite(ymin) || !Number.isFinite(ymax) || ymax <= ymin) { ymin = lo - pad; ymax = hi + pad; }
    const xr = this.axisRange("x", [-win, 0], [-win, 0]), yr = this.axisRange("y", [ymin, ymax]);
    this.plot = { box, xr, yr, xlim: [-win, 0], ylim: null };
    const label = v => (log ? formatSI(10 ** v) : +v.toPrecision(3));
    const { px, py } = drawAxes(ctx, box, xr, yr, colors, { xLabel: v => `${+v.toPrecision(3)} s`, yLabel: label });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    ctx.lineWidth = 1; ctx.setLineDash([5, 3]);
    for (const [k, color] of guides) {
      ctx.strokeStyle = color;
      const y = Math.round(py(tr(this.props[k]))) + 0.5;
      ctx.beginPath(); ctx.moveTo(box.x, y); ctx.lineTo(box.x + box.w, y); ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.strokeStyle = colors.accent; ctx.lineWidth = 1.5; ctx.lineJoin = "round";
    ctx.beginPath();
    usable.forEach((p, i) => { const x = px(p.t - now), y = py(tr(p.v)); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
    ctx.stroke();
    ctx.restore();
    const m = this.meta("source"), unit = this.props.unit ?? m.unit ?? "", last = this.points[this.points.length - 1];
    ctx.fillStyle = colors.text; ctx.font = "600 12px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillText(this.props.label || m.label || this.bindings.source || "", box.x, 5);
    ctx.fillStyle = colors.muted; ctx.font = "11px ui-monospace, Menlo, monospace"; ctx.textAlign = "right";
    ctx.fillText(`${log && last.v < 1e-2 ? last.v.toExponential(2) : formatNumber(last.v, 2)}${unit ? " " + unit : ""}`, box.x + box.w, 6);
  }
}
registerWidget(Trend);
