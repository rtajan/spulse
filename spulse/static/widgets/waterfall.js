import { registerWidget } from "../sdk/widget.js";
import { colormap, drawAxes } from "../sdk/plot.js";
import { SpectrumWidget, SPECTRUM_PROPS } from "./spectrum-base.js";
import { SIGNAL_SOURCES } from "./canvas-base.js";

/** Spectrogram: one line per frame, the newest on top, colored by power. */
export class Waterfall extends SpectrumWidget {
  static manifest = {
    type: "waterfall", label: "Waterfall", apiVersion: 1,
    description: "Spectrogramme : un spectre par trame, du plus récent (en haut) au plus ancien.",
    accepts: SIGNAL_SOURCES,
    props: { type: "object", properties: {
      ...SPECTRUM_PROPS,
      history: { type: "integer", minimum: 10, maximum: 1000, default: 200, description: "Lignes gardées." } } },
    size: { w: 6, h: 8, minW: 3, minH: 3 },
  };

  start() { this.rows = []; this.off = document.createElement("canvas"); }

  newFrame(frame) {
    this.rows.unshift(this.db(this.spectrum(frame)));
    if (this.rows.length > this.props.history) this.rows.length = this.props.history;
  }

  draw(ctx, w, h, colors) {
    const box = { x: 46, y: 10, w: w - 96, h: h - 34 };
    if (box.w < 20 || box.h < 20 || !this.rows.length) return;
    const { ymin, ymax } = this.props;
    const bins = this.rows[0].length, nrows = this.rows.length, history = this.props.history;
    const [f0, f1] = this.freqRange();
    // horizontal: frequencies; vertical: rows of the history, 0 is the newest (on top), growing downwards
    const xr = this.axisRange("x", [f0, f1], [f0, f1]);
    const yr = this.axisRange("y", [0, history], [0, history]);
    this.plot = { box, xr, yr, xlim: [f0, f1], ylim: [0, history], yDown: true };

    const img = new ImageData(bins, nrows);
    for (let r = 0; r < nrows; r++) {
      const row = this.rows[r];
      if (row.length !== bins) continue;  // the settings changed: old rows do not fit
      for (let k = 0; k < bins; k++) {
        const [R, G, B] = colormap((row[k] - ymin) / (ymax - ymin));
        const o = 4 * (r * bins + k);
        img.data[o] = R; img.data[o + 1] = G; img.data[o + 2] = B; img.data[o + 3] = 255;
      }
    }
    this.off.width = bins; this.off.height = nrows;
    this.off.getContext("2d").putImageData(img, 0, 0);

    // the part of the image that is visible: columns of the frequency range, rows of the time range
    const kScale = bins / (f1 - f0);
    const sx = Math.max(0, (xr[0] - f0) * kScale), sx1 = Math.min(bins, (xr[1] - f0) * kScale);
    const sy = Math.max(0, yr[0]), sy1 = Math.min(nrows, yr[1]);
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    if (sx1 > sx && sy1 > sy) {
      const dx = box.x + (sx / kScale + f0 - xr[0]) / (xr[1] - xr[0]) * box.w, dw = (sx1 - sx) / kScale / (xr[1] - xr[0]) * box.w;
      const dy = box.y + (sy - yr[0]) / (yr[1] - yr[0]) * box.h, dh = (sy1 - sy) / (yr[1] - yr[0]) * box.h;
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(this.off, sx, sy, sx1 - sx, sy1 - sy, dx, dy, dw, dh);
    }
    ctx.restore();
    drawAxes(ctx, box, xr, [yr[1], yr[0]], { ...colors, line: "transparent" },
      { xLabel: v => this.freqLabel(v), yLabel: v => Math.round(v), yTicks: 5 });
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    // colorbar
    const cb = { x: box.x + box.w + 12, y: box.y, w: 10, h: box.h };
    for (let i = 0; i < cb.h; i++) {
      const [R, G, B] = colormap(1 - i / cb.h);
      ctx.fillStyle = `rgb(${R},${G},${B})`;
      ctx.fillRect(cb.x, cb.y + i, cb.w, 1);
    }
    ctx.fillStyle = colors.muted;
    ctx.fillText(ymax + "", cb.x + cb.w + 3, cb.y + 5);
    ctx.fillText(ymin + "", cb.x + cb.w + 3, cb.y + cb.h - 5);
    ctx.textAlign = "right"; ctx.textBaseline = "top";
    ctx.fillText(`dB · rows = frames ago · nfft ${this.props.nfft}`, box.x + box.w - 4, box.y + 3);
  }
}
registerWidget(Waterfall);
