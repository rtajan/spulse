import { registerWidget } from "../sdk/widget.js";
import { drawAxes, extent } from "../sdk/plot.js";
import { eyeTraces } from "../sdk/analysis-logic.js";
import { COMPLEX_VECTOR } from "../sdk/frames.js";
import { CanvasWidget, SIGNAL_SOURCES, REFRESH_PROP } from "./canvas-base.js";

const MAX_TRACES = 1500;

/** The symbols of a frame laid over each other, `span` symbols wide: how open the eye is tells how clean the signal is. */
export class EyeDiagram extends CanvasWidget {
  static manifest = {
    type: "eye-diagram", label: "Eye diagram", apiVersion: 1,
    description: "The frame cut into symbols of `sps` samples and laid over each other (span symbols wide): an open eye is a clean signal.",
    accepts: SIGNAL_SOURCES,
    props: { type: "object", properties: {
      sps: { type: "integer", minimum: 2, maximum: 256, default: 8, description: "Samples per symbol." },
      span: { type: "integer", minimum: 1, maximum: 4, default: 2, description: "Symbols shown side by side." },
      offset: { type: "integer", minimum: 0, maximum: 255, default: 0, description: "Samples skipped at the start of the frame: moves the eye so that it is centred." },
      of: { type: "string", enum: ["re", "im", "abs"], default: "re", description: "For a complex_vector: the real part, the imaginary part or the magnitude." },
      trail: { type: "integer", minimum: 0, maximum: 20, default: 4, description: "Previous frames kept, fainter." },
      refresh: REFRESH_PROP } },
    size: { w: 5, h: 6, minW: 3, minH: 3 },
  };

  start() { this.history = []; this.auto = 1e-6; }

  newFrame(f) {
    const { sps, span, offset, of } = this.props;
    const traces = eyeTraces(f.data, f.kind === COMPLEX_VECTOR, of, sps, span, offset);
    this.history.unshift(traces);
    this.history.length = Math.min(this.history.length, this.props.trail + 1);
    while (this.history.length > 1 && this.history.reduce((n, t) => n + t.length, 0) > MAX_TRACES) this.history.pop();
    let m = 0;
    for (const t of traces) for (let i = 0; i < t.length; i++) { const a = Math.abs(t[i]); if (a > m) m = a; }
    this.auto = Math.max(m, this.auto * 0.97);
  }

  draw(ctx, w, h, colors) {
    const box = { x: 46, y: 10, w: w - 56, h: h - 34 }, { sps, span } = this.props;
    if (box.w < 20 || box.h < 20) return;
    const r = this.auto * 1.15 || 1;
    const xlim = [0, span], xr = this.axisRange("x", xlim, xlim), yr = this.axisRange("y", [-r, r]);
    this.plot = { box, xr, yr, xlim, ylim: null };
    const { px, py } = drawAxes(ctx, box, xr, yr, colors, { xLabel: v => +v.toPrecision(3), yLabel: v => +v.toPrecision(2) });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    ctx.strokeStyle = colors.muted; ctx.setLineDash([3, 3]);
    for (let s = 0.5; s < span; s += 1) { ctx.beginPath(); ctx.moveTo(px(s) + 0.5, box.y); ctx.lineTo(px(s) + 0.5, box.y + box.h); ctx.stroke(); }
    ctx.setLineDash([]);
    ctx.strokeStyle = colors.accent; ctx.lineWidth = 1; ctx.lineJoin = "round";
    for (let k = this.history.length - 1; k >= 0; k--) {   // oldest first, the newest on top
      ctx.globalAlpha = k === 0 ? 0.45 : 0.18 * (1 - k / (this.history.length + 1));
      for (const t of this.history[k]) {
        ctx.beginPath();
        for (let i = 0; i < t.length; i++) { const x = px(i / sps), y = py(t[i]); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); }
        ctx.stroke();
      }
    }
    ctx.restore();
    const n = this.history[0] ? this.history[0].length : 0;
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "right"; ctx.textBaseline = "top";
    ctx.fillText(`${n} traces · ${sps} samples per symbol · x in symbols · frame #${this.frame.frame}${n ? "" : " (shorter than one trace)"}`, box.x + box.w - 4, box.y + 3);
  }
}
registerWidget(EyeDiagram);
