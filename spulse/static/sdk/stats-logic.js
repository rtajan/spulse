/*
 * Statistics of a list of values (no DOM): the histogram widget and its tests.
 */

/** Minimum, maximum, mean and standard deviation of the finite values; `bad` counts NaN and Inf. */
export function summarize(values) {
  let lo = Infinity, hi = -Infinity, sum = 0, sum2 = 0, n = 0, bad = 0;
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    if (!Number.isFinite(v)) { bad++; continue; }
    if (v < lo) lo = v;
    if (v > hi) hi = v;
    sum += v; sum2 += v * v; n++;
  }
  const mean = n ? sum / n : NaN;
  return { n, bad, min: n ? lo : NaN, max: n ? hi : NaN, mean, std: n ? Math.sqrt(Math.max(0, sum2 / n - mean * mean)) : NaN };
}

/**
 * Histogram of `values` in `bins` equal bins between `lo` and `hi` (default: the extremes of the values; a single
 * value gets a range of 1 around it). The last bin includes `hi`; values outside the range and NaN/Inf are counted apart.
 * Returns `{counts (Float64Array), lo, hi, width, below, above, ...summarize(values)}`.
 */
export function histogram(values, bins = 64, lo = undefined, hi = undefined) {
  bins = Math.max(1, Math.floor(bins));
  const s = summarize(values);
  let a = lo ?? s.min, b = hi ?? s.max;
  if (!Number.isFinite(a) || !Number.isFinite(b)) { a = 0; b = 1; }
  if (b === a) { a -= 0.5; b += 0.5; }
  if (b < a) [a, b] = [b, a];
  const width = (b - a) / bins, counts = new Float64Array(bins);
  let below = 0, above = 0;
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    if (!Number.isFinite(v)) continue;
    if (v < a) { below++; continue; }
    if (v > b) { above++; continue; }
    counts[Math.min(bins - 1, Math.floor((v - a) / width))]++;
  }
  return { counts, lo: a, hi: b, width, below, above, ...s };
}

/** The real values a frame stands for: the values, or for a complex frame (interleaved I, Q) one of `abs`, `re`, `im`, `phase`. */
export function valuesOf(data, complex, of = "abs") {
  if (!complex) return data;
  const n = data.length >> 1, out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const re = data[2 * i], im = data[2 * i + 1];
    out[i] = of === "re" ? re : of === "im" ? im : of === "phase" ? Math.atan2(im, re) : Math.hypot(re, im);
  }
  return out;
}
