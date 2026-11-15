/*
 * Zoom and pan of the plots: the arithmetic on ranges [lo, hi], without DOM so that it is tested alone.
 * A `limits` argument [L0, L1] keeps the range inside the data; `null` leaves it free.
 */

/** Move `range` inside `limits` without changing its span (a span larger than the limits becomes the limits). */
export function fitInside(range, limits) {
  if (!limits) return range;
  const span = range[1] - range[0];
  if (span >= limits[1] - limits[0]) return [limits[0], limits[1]];
  if (range[0] < limits[0]) return [limits[0], limits[0] + span];
  if (range[1] > limits[1]) return [limits[1] - span, limits[1]];
  return range;
}

/**
 * Zoom around `anchor` (a value of the axis, which stays where it is on the screen). `factor` < 1 zooms in, > 1 out.
 * The span never goes under `minSpan`.
 */
export function zoomRange(range, anchor, factor, limits = null, minSpan = 0) {
  const span = range[1] - range[0];
  const next = Math.max(minSpan, span * factor);
  const k = next / span;
  const lo = anchor - (anchor - range[0]) * k;
  return fitInside([lo, lo + next], limits);
}

/** Shift `range` by `delta` (axis units), staying inside `limits`. */
export function panRange(range, delta, limits = null) {
  return fitInside([range[0] + delta, range[1] + delta], limits);
}

/** True when `range` covers the whole of `limits` (nothing zoomed): the view can go back to automatic. */
export function isFull(range, limits, tolerance = 1e-9) {
  return !!limits && range[0] <= limits[0] + tolerance && range[1] >= limits[1] - tolerance;
}

/** Axis value under pixel `p` of a box that starts at `start` and measures `size` pixels (`flip`: value grows downwards). */
export function valueAt(range, p, start, size, flip = false) {
  const t = (p - start) / size;
  return flip ? range[1] - t * (range[1] - range[0]) : range[0] + t * (range[1] - range[0]);
}

/** Axis units for a move of `pixels` over a box of `size` pixels (the range moves against the pointer). */
export function pixelsToUnits(range, pixels, size) {
  return -pixels / size * (range[1] - range[0]);
}

/** Zoom factor of a wheel event: `deltaY` > 0 zooms out. `deltaMode` 1 counts lines instead of pixels. */
export function wheelFactor(deltaY, deltaMode = 0) {
  return Math.exp(deltaY * (deltaMode === 1 ? 0.05 : 0.0015));
}
