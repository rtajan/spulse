/* Number formatting shared by the widgets. */

export function decimalsOf(step) {
  return (String(step).split(".")[1] || "").length;
}

/** `value` with `digits` decimals and thousands separators; "–" when it is not a number. */
export function formatNumber(value, digits = 1) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "–";
  return value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** Value and unit as one string ("12.5 dB"). */
export function withUnit(text, unit) {
  return unit ? `${text} ${unit}` : text;
}

/** SVG points of a sparkline: values spread over `width` x `height`, scaled on their own range. */
export function sparklinePoints(values, width, height, pad = 2) {
  if (values.length < 2) return "";
  let lo = Infinity, hi = -Infinity;
  for (const v of values) { if (v < lo) lo = v; if (v > hi) hi = v; }
  const span = hi - lo || 1;
  const step = (width - 2 * pad) / (values.length - 1);
  return values.map((v, i) =>
    `${(pad + i * step).toFixed(1)},${(height - pad - ((v - lo) / span) * (height - 2 * pad)).toFixed(1)}`).join(" ");
}

/** Position of `value` between `min` and `max`, clamped to [0, 1]. */
export function fraction(value, min, max) {
  if (!Number.isFinite(value) || max === min) return 0;
  return Math.min(1, Math.max(0, (value - min) / (max - min)));
}
