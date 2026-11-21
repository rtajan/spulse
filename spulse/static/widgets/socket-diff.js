import { registerWidget } from "../sdk/widget.js";
import { drawAxes } from "../sdk/plot.js";
import { diffFrames } from "../sdk/analysis-logic.js";
import { COMPLEX_VECTOR } from "../sdk/frames.js";
import { CanvasWidget, SIGNAL_SOURCES, REFRESH_PROP } from "./canvas-base.js";

/** Two frames compared element by element: where they first differ, by how much, and the difference along the frame. */
export class SocketDiff extends CanvasWidget {
  static manifest = {
    type: "socket-diff", label: "Difference of two signals", apiVersion: 1,
    description: "Compares two frames (two taps, or a tap and a reference): the difference along the frame, where it first exceeds the tolerance, how many elements differ.",
    sources: {
      a: { accepts: SIGNAL_SOURCES, label: "A" },
      b: { accepts: SIGNAL_SOURCES, label: "B" },
    },
    props: { type: "object", properties: {
      tol: { type: "number", minimum: 0, default: 0, description: "An element differs when |a − b| is above this (0: any difference)." },
      refresh: REFRESH_PROP } },
    size: { w: 6, h: 5, minW: 3, minH: 3 },
  };

  start() { this.frames = {}; }

  onData(frame, role) {
    this.frames[role] = frame;
    const { a, b } = this.frames;
    if (!a || !b) return;
    this.throttled(true, () => {
      this.res = diffFrames(a.data, b.data, a.kind === COMPLEX_VECTOR, b.kind === COMPLEX_VECTOR, this.props.tol);
      this.res.frames = [a.frame, b.frame];
      this.frame = this.res;
      this.requestRender();
    });
  }

  draw(ctx, w, h, colors) {
    const r = this.res, box = { x: 46, y: 38, w: w - 56, h: h - 62 };
    ctx.font = "11px system-ui, sans-serif"; ctx.textBaseline = "top"; ctx.textAlign = "left";
    if (r.error) { ctx.fillStyle = colors.second; ctx.fillText(r.error, 12, 12); return; }
    if (box.w < 20 || box.h < 20) return;
    const tol = this.props.tol, top = Math.max(r.max, tol) * 1.1 || 1;
    const xlim = [0, Math.max(1, r.n - 1)];
    const xr = this.axisRange("x", xlim, xlim), yr = this.axisRange("y", [0, top]);
    this.plot = { box, xr, yr, xlim, ylim: null };
    const { px, py } = drawAxes(ctx, box, xr, yr, colors, { xLabel: v => Math.round(v), yLabel: v => +v.toPrecision(3) });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    if (tol > 0) {
      ctx.fillStyle = colors.accent; ctx.globalAlpha = 0.08;
      ctx.fillRect(box.x, py(tol), box.w, py(0) - py(tol));
      ctx.globalAlpha = 1;
    }
    ctx.strokeStyle = colors.accent; ctx.lineWidth = 1.2; ctx.lineJoin = "round";
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < r.n; i++) {
      if (!Number.isFinite(r.diff[i])) { started = false; continue; }
      const x = px(i), y = py(r.diff[i]);
      if (started) ctx.lineTo(x, y); else { ctx.moveTo(x, y); started = true; }
    }
    ctx.stroke();
    if (r.first >= 0) {
      ctx.strokeStyle = colors.second; ctx.setLineDash([4, 3]);
      ctx.beginPath(); ctx.moveTo(px(r.first), box.y); ctx.lineTo(px(r.first), box.y + box.h); ctx.stroke();
    }
    ctx.restore();
    ctx.textAlign = "left";
    ctx.fillStyle = r.count ? colors.second : colors.accent; ctx.font = "600 12px system-ui, sans-serif";
    const same = r.na === r.nb ? "" : ` · a has ${r.na} elements, b ${r.nb}: first ${r.n} compared`;
    ctx.fillText(r.count ? `${r.count} of ${r.n} differ · first at #${r.first}${r.bad ? ` · ${r.bad} NaN/Inf` : ""}` : `identical${this.props.tol ? ` within ${this.props.tol}` : ""} · ${r.n} elements`, box.x, 5);
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "left";
    const fr = r.frames[0] === r.frames[1] ? `frame #${r.frames[0]}` : `a #${r.frames[0]}, b #${r.frames[1]}: not the same frame`;
    ctx.fillText(`max ${+r.max.toPrecision(4)}${r.maxAt >= 0 ? ` at #${r.maxAt}` : ""} · rms ${Number.isFinite(r.rms) ? +r.rms.toPrecision(4) : "–"} · ${fr}${same}`, box.x, 22);
  }
}
registerWidget(SocketDiff);
