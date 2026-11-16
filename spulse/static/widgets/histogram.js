import { registerWidget } from "../sdk/widget.js";
import { COMPLEX_VECTOR } from "../sdk/frames.js";
import { drawAxes } from "../sdk/plot.js";
import { histogram, valuesOf } from "../sdk/stats-logic.js";
import { CanvasWidget, SIGNAL_SOURCES, REFRESH_PROP } from "./canvas-base.js";

function fmt(v) { return Number.isFinite(v) ? String(+v.toPrecision(4)) : "–"; }

/** How the values of the latest frame are distributed: counts per bin, with the mean and the spread. */
export class Histogram extends CanvasWidget {
  static manifest = {
    type: "histogram", label: "Histogramme", apiVersion: 1,
    description: "Répartition des valeurs de la dernière trame en classes égales (module, partie réelle, imaginaire ou phase pour un complexe).",
    accepts: SIGNAL_SOURCES,
    props: { type: "object", properties: {
      bins: { type: "integer", minimum: 2, maximum: 1024, default: 64, description: "Nombre de classes." },
      min: { type: "number", description: "Borne basse (avec max ; sinon le minimum des valeurs)." },
      max: { type: "number", description: "Borne haute." },
      of: { type: "string", enum: ["abs", "re", "im", "phase"], default: "abs", description: "Pour un complex_vector : le module, la partie réelle, la partie imaginaire ou la phase (rad)." },
      log: { type: "boolean", default: false, description: "Échelle logarithmique des effectifs." },
      refresh: REFRESH_PROP } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  newFrame(frame) {
    const complex = frame.kind === COMPLEX_VECTOR, { bins, min, max, of } = this.props;
    const bounded = min !== undefined && max !== undefined;
    this.hist = histogram(valuesOf(frame.data, complex, of), bins, bounded ? min : undefined, bounded ? max : undefined);
    this.what = complex ? { abs: "magnitude", re: "real part", im: "imaginary part", phase: "phase (rad)" }[of] : "value";
  }

  draw(ctx, w, h, colors) {
    const hist = this.hist, f = this.frame;
    const box = { x: 46, y: 10, w: w - 56, h: h - 34 };
    if (!hist || box.w < 20 || box.h < 20) return;
    const log = this.props.log, tr = c => log ? Math.log10(1 + c) : c;
    let top = 0;
    for (const c of hist.counts) top = Math.max(top, tr(c));
    if (!(top > 0)) top = 1;
    const xlim = [hist.lo, hist.hi];
    const xr = this.axisRange("x", xlim, xlim), yr = [0, top * 1.08];
    this.plot = { box, xr, yr, xlim, ylim: null };
    const { px, py } = drawAxes(ctx, box, xr, yr, colors,
      { xLabel: v => +v.toPrecision(4), yLabel: v => log ? Math.round(10 ** v - 1) : Math.round(v) });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    ctx.fillStyle = colors.accent; ctx.globalAlpha = 0.75;
    const base = py(0);
    for (let k = 0; k < hist.counts.length; k++) {
      const c = hist.counts[k];
      if (!c) continue;
      const x0 = px(hist.lo + k * hist.width), x1 = px(hist.lo + (k + 1) * hist.width), y = py(tr(c));
      ctx.fillRect(x0 + 0.5, y, Math.max(1, x1 - x0 - 1), base - y);
    }
    ctx.globalAlpha = 1;
    if (Number.isFinite(hist.mean)) {      // the mean, and one standard deviation each side of it
      ctx.strokeStyle = colors.second; ctx.lineWidth = 1.2; ctx.setLineDash([5, 3]);
      ctx.beginPath(); ctx.moveTo(px(hist.mean), box.y); ctx.lineTo(px(hist.mean), box.y + box.h); ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 0.12; ctx.fillStyle = colors.second;
      ctx.fillRect(px(hist.mean - hist.std), box.y, px(hist.mean + hist.std) - px(hist.mean - hist.std), box.h);
      ctx.globalAlpha = 1;
    }
    ctx.restore();
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "right"; ctx.textBaseline = "top";
    const out = hist.below + hist.above ? ` · ${hist.below + hist.above} outside` : "", bad = hist.bad ? ` · ${hist.bad} NaN/Inf` : "";
    ctx.fillText(`${this.what} · n ${hist.n} · mean ${fmt(hist.mean)} · std ${fmt(hist.std)} · min ${fmt(hist.min)} · max ${fmt(hist.max)}${out}${bad} · frame #${f.frame}`, box.x + box.w - 4, box.y + 3);
  }
}
registerWidget(Histogram);
