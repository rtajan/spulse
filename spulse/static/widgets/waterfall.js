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
    const bins = this.rows[0].length, nrows = this.rows.length;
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
    const shownRows = Math.min(nrows, this.props.history);
    const rowH = box.h / this.props.history;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(this.off, 0, 0, bins, nrows, box.x, box.y, box.w, rowH * shownRows);
    const [f0, f1] = this.freqRange();
    drawAxes(ctx, box, [f0, f1], [0, 1], { ...colors, line: "transparent" },
      { xLabel: v => this.freqLabel(v), yLabel: () => "", yTicks: 1 });
    // colorbar
    const cb = { x: box.x + box.w + 12, y: box.y, w: 10, h: box.h };
    for (let i = 0; i < cb.h; i++) {
      const [R, G, B] = colormap(1 - i / cb.h);
      ctx.fillStyle = `rgb(${R},${G},${B})`;
      ctx.fillRect(cb.x, cb.y + i, cb.w, 1);
    }
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText(ymax + "", cb.x + cb.w + 3, cb.y + 5);
    ctx.fillText(ymin + "", cb.x + cb.w + 3, cb.y + cb.h - 5);
    ctx.textAlign = "right"; ctx.textBaseline = "top";
    ctx.fillText(`dB · newest on top · nfft ${this.props.nfft}`, box.x + box.w - 4, box.y + 3);
  }
}
registerWidget(Waterfall);
