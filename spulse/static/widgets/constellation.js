import { registerWidget } from "../sdk/widget.js";
import { drawAxes } from "../sdk/plot.js";
import { CanvasWidget, REFRESH_PROP } from "./canvas-base.js";

/** I against Q of the latest frame (and of the few before it, fading), with optional ideal points. */
export class Constellation extends CanvasWidget {
  static manifest = {
    type: "constellation", label: "Constellation", apiVersion: 1,
    description: "Les échantillons complexes de la trame, I en abscisse et Q en ordonnée.",
    accepts: ["complex_vector"],
    props: { type: "object", properties: {
      range: { type: "number", minimum: 0, description: "Demi-étendue des axes (0 ou absent : automatique)." },
      trail: { type: "integer", minimum: 0, maximum: 30, default: 3, description: "Trames précédentes gardées, de plus en plus pâles." },
      pointSize: { type: "number", minimum: 1, maximum: 10, default: 2, description: "Taille des points, en pixels." },
      ideal: { type: "array", description: "Points idéaux [[i, q], …], dessinés en cercles." },
      refresh: REFRESH_PROP } },
    size: { w: 4, h: 6, minW: 3, minH: 3 },
  };

  start() { this.history = []; this.auto = 1e-6; }

  newFrame(f) {
    this.history.unshift(f.data);
    if (this.history.length > this.props.trail + 1) this.history.length = this.props.trail + 1;
    let m = 0;
    for (let i = 0; i < f.data.length; i++) { const a = Math.abs(f.data[i]); if (a > m) m = a; }
    this.auto = Math.max(m, this.auto * 0.97);  // follows the signal up at once, down slowly
  }

  draw(ctx, w, h, colors) {
    const side = Math.min(w - 50, h - 30);
    if (side < 40) return;
    const box = { x: Math.round((w - side) / 2) + 14, y: 8, w: side, h: side };
    const r = this.props.range > 0 ? this.props.range : this.auto * 1.15;
    const xr = this.axisRange("x", [-r, r]), yr = this.axisRange("y", [-r, r]);
    this.plot = { box, xr, yr, xlim: null, ylim: null, equal: true };   // both axes zoom and pan together
    const { px, py } = drawAxes(ctx, box, xr, yr, colors,
      { xTicks: 4, yTicks: 4, xLabel: v => +v.toPrecision(2), yLabel: v => +v.toPrecision(2) });
    ctx.save();
    ctx.strokeStyle = colors.muted; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(px(xr[0]), py(0) + 0.5); ctx.lineTo(px(xr[1]), py(0) + 0.5);
    ctx.moveTo(px(0) + 0.5, py(yr[0])); ctx.lineTo(px(0) + 0.5, py(yr[1])); ctx.stroke();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    const s = this.props.pointSize;
    ctx.fillStyle = colors.accent;
    for (let k = this.history.length - 1; k >= 0; k--) {  // oldest first, the newest on top
      ctx.globalAlpha = k === 0 ? 0.9 : 0.5 * (1 - k / (this.history.length + 1));
      const d = this.history[k];
      for (let i = 0; i + 1 < d.length; i += 2) ctx.fillRect(px(d[i]) - s / 2, py(d[i + 1]) - s / 2, s, s);
    }
    ctx.globalAlpha = 1;
    ctx.strokeStyle = colors.second; ctx.lineWidth = 1.5;
    for (const p of this.props.ideal || []) {
      if (!Array.isArray(p) || p.length < 2) continue;
      ctx.beginPath(); ctx.arc(px(p[0]), py(p[1]), 6, 0, 2 * Math.PI); ctx.stroke();
    }
    ctx.restore();
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillText(`${this.frame.n} samples · frame #${this.frame.frame}`, box.x + 4, box.y + 3);
  }
}
registerWidget(Constellation);
