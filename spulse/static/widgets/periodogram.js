import { registerWidget } from "../sdk/widget.js";
import { drawAxes } from "../sdk/plot.js";
import { SpectrumWidget, SPECTRUM_PROPS } from "./spectrum-base.js";
import { averagePowerTime } from "../sdk/dsp.js";
import { SIGNAL_SOURCES } from "./canvas-base.js";

/** Power spectrum of the latest frames, averaged: FFT computed in the browser. */
export class Periodogram extends SpectrumWidget {
  static manifest = {
    type: "periodogram", label: "Périodogramme", apiVersion: 1,
    description: "Spectre de puissance en dB de la trame (FFT dans le navigateur), moyenné sur plusieurs trames.",
    accepts: SIGNAL_SOURCES,
    props: { type: "object", properties: {
      ...SPECTRUM_PROPS,
      avg: { type: "integer", minimum: 0, maximum: 10000, default: 200, "x-scale": "log", "x-logMin": 20,
        description: "Constante de temps de la moyenne exponentielle, en ms (0 : pas de moyenne). Indépendante de la période de rafraîchissement : un rafraîchissement plus lent ne change pas le lissage." } } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  newFrame(frame) {
    const p = this.spectrum(frame);
    const now = performance.now();
    this.power = averagePowerTime(this.power, p, this.props.avg, now - (this._tPower ?? now));
    this._tPower = now;
  }

  draw(ctx, w, h, colors) {
    const box = { x: 46, y: 10, w: w - 56, h: h - 34 };
    if (box.w < 20 || box.h < 20 || !this.power) return;
    const [f0, f1] = this.freqRange();
    const xr = this.axisRange("x", [f0, f1], [f0, f1]);
    const yr = this.axisRange("y", [this.props.ymin, this.props.ymax]);
    const { ymin, ymax } = { ymin: yr[0], ymax: yr[1] };
    this.plot = { box, xr, yr, xlim: [f0, f1], ylim: null };
    const { px, py } = drawAxes(ctx, box, xr, yr, colors,
      { xLabel: v => this.freqLabel(v), yLabel: v => +v.toPrecision(3) + " dB" });
    const db = this.db(this.power);
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    ctx.strokeStyle = colors.accent; ctx.lineWidth = 1.2; ctx.lineJoin = "round";
    ctx.beginPath();
    let peak = 0;
    for (let k = 0; k < db.length; k++) {
      const x = px(this.frequency(k)), y = py(Math.min(ymax, Math.max(ymin, db[k])));
      if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y);
      if (db[k] > db[peak]) peak = k;
    }
    ctx.stroke();
    ctx.restore();
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "right"; ctx.textBaseline = "top";
    ctx.fillText(`peak ${this.freqLabel(this.frequency(peak))} · ${db[peak].toFixed(1)} dB · nfft ${this.props.nfft}`, box.x + box.w - 4, box.y + 3);
  }
}
registerWidget(Periodogram);
