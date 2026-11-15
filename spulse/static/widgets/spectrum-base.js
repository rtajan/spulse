import { makeWindow, powerSpectrum, averagePower, toDb, binFrequency, isPowerOfTwo, WINDOW_NAMES } from "../sdk/dsp.js";
import { formatSI } from "../sdk/plot.js";
import { COMPLEX_VECTOR } from "../sdk/frames.js";
import { CanvasWidget, REFRESH_PROP } from "./canvas-base.js";

export const SPECTRUM_PROPS = {
  nfft: { type: "integer", enum: [64, 128, 256, 512, 1024, 2048, 4096, 8192], default: 1024, description: "Points de la FFT (puissance de 2)." },
  window: { type: "string", enum: WINDOW_NAMES, default: "hann", description: "Fenêtre de pondération." },
  fs: { type: "number", minimum: 0, default: 1, description: "Fréquence d'échantillonnage (1 : fréquences normalisées)." },
  unit: { type: "string", default: "Hz", description: "Unité de fréquence." },
  ymin: { type: "number", default: -100, description: "Puissance minimale affichée, en dB." },
  ymax: { type: "number", default: 10, description: "Puissance maximale affichée, en dB." },
  refresh: REFRESH_PROP,
};

/** Base of the periodogram and the waterfall: the power spectrum of each frame. */
export class SpectrumWidget extends CanvasWidget {
  /** Power spectrum (linear) of a frame with the current settings. */
  spectrum(frame) {
    const { nfft } = this.props;
    if (!isPowerOfTwo(nfft)) throw new Error("nfft must be a power of two");
    if (!this._win || this._win.n !== nfft || this._win.name !== this.props.window) {
      this._win = { n: nfft, name: this.props.window, w: makeWindow(this.props.window, nfft) };
    }
    return powerSpectrum(frame.data, frame.kind === COMPLEX_VECTOR, nfft, this._win.w);
  }

  /** dB of a linear spectrum. */
  db(power) { return toDb(power); }

  freqLabel(v) {
    const { fs, unit } = this.props;
    return fs === 1 ? String(+v.toPrecision(3)) : formatSI(v, unit);
  }

  /** Frequency range of the axis for the current frame. */
  freqRange() {
    const fs = this.props.fs, complex = this.frame.kind === COMPLEX_VECTOR;
    return complex ? [-fs / 2, fs / 2] : [0, fs / 2];
  }

  bins() { return this.frame.kind === COMPLEX_VECTOR ? this.props.nfft : this.props.nfft / 2 + 1; }

  frequency(k) { return binFrequency(k, this.props.nfft, this.props.fs, this.frame.kind === COMPLEX_VECTOR); }
}
export { averagePower };
