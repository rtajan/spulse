import { registerWidget } from "../sdk/widget.js";
import { drawAxes } from "../sdk/plot.js";
import { SpectrumWidget, SPECTRUM_PROPS } from "./spectrum-base.js";
import { averagePowerTime } from "../sdk/dsp.js";
import { SIGNAL_SOURCES } from "./canvas-base.js";
import { findPeaks } from "../sdk/analysis-logic.js";

/** Power spectrum of the latest frames, averaged: FFT computed in the browser. */
export class Periodogram extends SpectrumWidget {
  static manifest = {
    type: "periodogram", label: "Periodogram", apiVersion: 1,
    description: "Power spectrum of the frame in dB (FFT in the browser), averaged over several frames.",
    accepts: SIGNAL_SOURCES,
    props: { type: "object", properties: {
      ...SPECTRUM_PROPS,
      peaks: { type: "integer", minimum: 0, maximum: 8, default: 0, description: "Mark the strongest lines (frequency and level) of the spectrum: how many (0: none)." },
      readout: { type: "boolean", default: true, description: "Frequency and level under the pointer, with a cross on the curve." },
      avg: { type: "integer", minimum: 0, maximum: 10000, default: 200, "x-scale": "log", "x-logMin": 20,
        description: "Time constant of the exponential average, in ms (0: no averaging). Independent of the refresh period: a slower refresh does not change the smoothing." } } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  start() {
    const c = this.canvas;
    c.addEventListener("pointermove", e => { const r = c.getBoundingClientRect(); this.hover = { x: e.clientX - r.left }; if (this.props.readout) this.requestRender(); });
    c.addEventListener("pointerleave", () => { this.hover = null; if (this.props.readout) this.requestRender(); });
  }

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
    const mark = (k, text, above) => {
      const x = px(this.frequency(k)), y = py(Math.min(ymax, Math.max(ymin, db[k])));
      if (x < box.x || x > box.x + box.w) return;
      ctx.save();
      ctx.fillStyle = colors.second; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = above ? "bottom" : "top";
      ctx.beginPath(); ctx.arc(x, y, 3, 0, 2 * Math.PI); ctx.fill();
      ctx.fillStyle = colors.text;
      ctx.fillText(text, Math.min(box.x + box.w - 30, Math.max(box.x + 30, x)), above ? Math.max(box.y + 10, y - 5) : y + 5);
      ctx.restore();
    };
    if (this.props.peaks > 0) {
      for (const k of findPeaks(db, this.props.peaks, Math.max(3, this.props.nfft >> 5))) mark(k, `${this.freqLabel(this.frequency(k))} · ${db[k].toFixed(1)} dB`, true);
    }
    const hover = this.props.readout && this.hover;
    if (hover && hover.x >= box.x && hover.x <= box.x + box.w) {
      const f = xr[0] + (hover.x - box.x) / box.w * (xr[1] - xr[0]), f0 = this.frequency(0), df = this.frequency(1) - f0;
      const k = Math.min(db.length - 1, Math.max(0, Math.round((f - f0) / df)));
      ctx.save();
      ctx.strokeStyle = colors.muted; ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(px(this.frequency(k)) + 0.5, box.y); ctx.lineTo(px(this.frequency(k)) + 0.5, box.y + box.h); ctx.stroke();
      ctx.restore();
      mark(k, `${this.freqLabel(this.frequency(k))} · ${db[k].toFixed(1)} dB`, false);
    }
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "right"; ctx.textBaseline = "top";
    ctx.fillText(`peak ${this.freqLabel(this.frequency(peak))} · ${db[peak].toFixed(1)} dB · nfft ${this.props.nfft}`, box.x + box.w - 4, box.y + 3);
  }
}
registerWidget(Periodogram);
