import { registerWidget } from "../sdk/widget.js";
import { COMPLEX_VECTOR } from "../sdk/frames.js";
import { drawAxes, extent } from "../sdk/plot.js";
import { CanvasWidget, SIGNAL_SOURCES, REFRESH_PROP } from "./canvas-base.js";

/** The samples of the latest frame against their index: I and Q for a complex vector. */
export class IqTime extends CanvasWidget {
  static manifest = {
    type: "iq-time", label: "Signal temporel (I/Q)", apiVersion: 1,
    description: "Les échantillons de la dernière trame : I et Q pour un complex_vector, une courbe pour un vector.",
    accepts: SIGNAL_SOURCES,
    props: { type: "object", properties: {
      samples: { type: "integer", minimum: 2, maximum: 1000000, description: "Échantillons affichés (défaut : toute la trame)." },
      ymin: { type: "number", description: "Borne basse de l'axe vertical (avec ymax ; sinon automatique)." },
      ymax: { type: "number", description: "Borne haute de l'axe vertical." },
      showQ: { type: "boolean", default: true, description: "Afficher Q (complex_vector)." },
      refresh: REFRESH_PROP } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  draw(ctx, w, h, colors) {
    const f = this.frame, complex = f.kind === COMPLEX_VECTOR;
    const n = Math.min(f.n, this.props.samples || f.n);
    const box = { x: 46, y: 10, w: w - 56, h: h - 34 };
    if (box.w < 20 || box.h < 20) return;
    const series = [];
    const I = new Float32Array(n), Q = complex ? new Float32Array(n) : null;
    for (let i = 0; i < n; i++) {
      if (complex) { I[i] = f.data[2 * i]; Q[i] = f.data[2 * i + 1]; } else I[i] = f.data[i];
    }
    series.push([I, colors.accent]);
    if (complex && this.props.showQ) series.push([Q, colors.second]);
    let lo = Infinity, hi = -Infinity;
    if (this.props.ymin !== undefined && this.props.ymax !== undefined) {
      lo = this.props.ymin; hi = this.props.ymax;
    } else {
      for (const [s] of series) { const [a, b] = extent(s); lo = Math.min(lo, a); hi = Math.max(hi, b); }
    }
    if (!(hi > lo)) { lo -= 1; hi += 1; }
    if (this.props.ymin === undefined) { const pad = (hi - lo) * 0.08; lo -= pad; hi += pad; }
    const { px, py } = drawAxes(ctx, box, [0, Math.max(1, n - 1)], [lo, hi], colors,
      { yLabel: v => +v.toPrecision(3) });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    ctx.lineWidth = 1.2; ctx.lineJoin = "round";
    const perPixel = n / box.w;
    for (const [s, color] of series) {
      ctx.strokeStyle = color;
      ctx.beginPath();
      if (perPixel > 2) {  // more samples than pixels: draw the min and max of each pixel column
        for (let x = 0; x < box.w; x++) {
          const a = Math.floor(x * perPixel), b = Math.min(n, Math.floor((x + 1) * perPixel));
          let mn = Infinity, mx = -Infinity;
          for (let i = a; i < b; i++) { if (s[i] < mn) mn = s[i]; if (s[i] > mx) mx = s[i]; }
          ctx.moveTo(box.x + x + 0.5, py(mn)); ctx.lineTo(box.x + x + 0.5, py(mx));
        }
      } else {
        for (let i = 0; i < n; i++) { const x = px(i), y = py(s[i]); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); }
      }
      ctx.stroke();
    }
    ctx.restore();
    ctx.fillStyle = colors.muted;
    ctx.font = "10px system-ui, sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    ctx.fillText(`${n} samples${perPixel > 2 ? ` · min/max of ${perPixel.toFixed(1)} per pixel` : ""} · frame #${f.frame}`, box.x + box.w - 4, box.y + 3);
  }
}

registerWidget(IqTime);
