/*
 * Signal processing in the browser, without library: FFT, windows, power spectrum.
 * Pure functions (no DOM) so that they are tested against numpy.
 */

export function isPowerOfTwo(n) { return Number.isInteger(n) && n >= 2 && (n & (n - 1)) === 0; }

/** In-place radix-2 FFT of `re` and `im` (Float64Array of the same power-of-two length). */
export function fft(re, im) {
  const n = re.length;
  if (!isPowerOfTwo(n) || im.length !== n) throw new Error("fft length must be a power of two");
  for (let i = 1, j = 0; i < n; i++) {  // bit reversal
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = -2 * Math.PI / len, wr = Math.cos(ang), wi = Math.sin(ang);
    const half = len >> 1;
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < half; k++) {
        const a = i + k, b = a + half;
        const tr = re[b] * cr - im[b] * ci, ti = re[b] * ci + im[b] * cr;
        re[b] = re[a] - tr; im[b] = im[a] - ti;
        re[a] += tr; im[a] += ti;
        const nr = cr * wr - ci * wi;
        ci = cr * wi + ci * wr; cr = nr;
      }
    }
  }
}

const WINDOWS = {
  rect: n => new Float64Array(n).fill(1),
  hann: n => Float64Array.from({ length: n }, (_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / n)),
  hamming: n => Float64Array.from({ length: n }, (_, i) => 0.54 - 0.46 * Math.cos(2 * Math.PI * i / n)),
  blackman: n => Float64Array.from({ length: n }, (_, i) =>
    0.42 - 0.5 * Math.cos(2 * Math.PI * i / n) + 0.08 * Math.cos(4 * Math.PI * i / n)),
};
export const WINDOW_NAMES = Object.keys(WINDOWS);

/** Periodic window of length n ("rect", "hann", "hamming" or "blackman"), as in scipy.signal.get_window. */
export function makeWindow(name, n) {
  const f = WINDOWS[name];
  if (!f) throw new Error("unknown window " + name);
  return f(n);
}

/**
 * Power spectrum in dB of the first `nfft` samples of `data` (zero-padded if shorter).
 * `data` holds interleaved I and Q when `complex` is true, real samples otherwise.
 * Power is |X[k]|^2 / (sum of the window)^2: a complex tone of amplitude A shows A^2 (0 dB for 1).
 * Complex input: nfft bins from -fs/2 (fftshift). Real input: nfft/2 + 1 bins from 0 to fs/2.
 */
export function powerSpectrum(data, complex, nfft, win) {
  const re = new Float64Array(nfft), im = new Float64Array(nfft);
  const avail = complex ? data.length >> 1 : data.length;
  const n = Math.min(nfft, avail);
  for (let i = 0; i < n; i++) {
    if (complex) { re[i] = data[2 * i] * win[i]; im[i] = data[2 * i + 1] * win[i]; }
    else re[i] = data[i] * win[i];
  }
  let norm = 0;
  for (let i = 0; i < nfft; i++) norm += win[i];
  norm = norm * norm;
  fft(re, im);
  const bins = complex ? nfft : nfft / 2 + 1;
  const power = new Float64Array(bins);
  for (let k = 0; k < bins; k++) {
    const src = complex ? (k + nfft / 2) % nfft : k;  // fftshift
    power[k] = (re[src] * re[src] + im[src] * im[src]) / norm;
  }
  return power;
}

/** Linear power to dB, with a floor so that silence does not give -Infinity. */
export function toDb(power, floor = 1e-20) {
  return Float32Array.from(power, p => 10 * Math.log10(p + floor));
}

/** Frequency of bin k, in the unit of `fs` (-fs/2 .. fs/2 for complex, 0 .. fs/2 for real). */
export function binFrequency(k, nfft, fs, complex) {
  return complex ? (k - nfft / 2) * fs / nfft : k * fs / nfft;
}

/**
 * Exponential average of power spectra over time: `tau` ms is the time constant, `dt` ms the time since the previous
 * spectrum. The smoothing depends on time, not on the number of frames, so changing the refresh period (fewer frames
 * received) does not change how much the spectrum is smoothed.
 */
export function averagePowerTime(previous, current, tau, dt) {
  if (!previous || previous.length !== current.length || !(tau > 0) || !(dt > 0)) return current;
  const a = 1 - Math.exp(-dt / tau);
  const out = new Float64Array(current.length);
  for (let k = 0; k < out.length; k++) out[k] = previous[k] + a * (current[k] - previous[k]);
  return out;
}

/** Exponential average of power spectra: `avg` frames weigh as many as the past (avg <= 1: no memory). */
export function averagePower(previous, current, avg) {
  if (!previous || previous.length !== current.length || avg <= 1) return current;
  const a = 1 / avg;
  const out = new Float64Array(current.length);
  for (let k = 0; k < out.length; k++) out[k] = previous[k] + a * (current[k] - previous[k]);
  return out;
}
