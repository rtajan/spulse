/*
 * Drawing helpers for the signal widgets (canvas). The pure parts (ticks, colormap, SI
 * formatting) are tested without a browser.
 */

/** Round tick values covering [min, max], about `count` of them. */
export function niceTicks(min, max, count = 5) {
  if (!(max > min)) return [min];
  const raw = (max - min) / Math.max(1, count);
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
  const out = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-9; v += step) out.push(+v.toPrecision(12));
  return out;
}

/** 1234 -> "1.23 k", 0.002 -> "2 m", with the unit appended ("kHz"). */
export function formatSI(value, unit = "") {
  if (!Number.isFinite(value)) return "–";
  if (value === 0) return "0" + (unit ? " " + unit : "");
  const prefixes = [[1e9, "G"], [1e6, "M"], [1e3, "k"], [1, ""], [1e-3, "m"], [1e-6, "µ"], [1e-9, "n"]];
  const a = Math.abs(value);
  const [scale, p] = prefixes.find(([s]) => a >= s) || prefixes[prefixes.length - 1];
  return `${+(value / scale).toPrecision(3)} ${p}${unit}`.trim();
}

const VIRIDIS = [[68, 1, 84], [72, 40, 120], [62, 74, 137], [49, 104, 142], [38, 130, 142],
  [31, 158, 137], [53, 183, 121], [110, 206, 88], [181, 222, 43], [253, 231, 37]];

/** Colormap (viridis, 10 stops interpolated): t in [0, 1] -> [r, g, b]. */
export function colormap(t) {
  const x = Math.min(1, Math.max(0, Number.isFinite(t) ? t : 0)) * (VIRIDIS.length - 1);
  const i = Math.min(VIRIDIS.length - 2, Math.floor(x)), f = x - i;
  const a = VIRIDIS[i], b = VIRIDIS[i + 1];
  return [Math.round(a[0] + f * (b[0] - a[0])), Math.round(a[1] + f * (b[1] - a[1])), Math.round(a[2] + f * (b[2] - a[2]))];
}

/** Colors of the current theme, read from the CSS variables of the page. */
export function themeColors(el) {
  const cs = getComputedStyle(el);
  const v = (name, fallback) => cs.getPropertyValue(name).trim() || fallback;
  return { text: v("--sp-text", "#1b1f24"), muted: v("--sp-muted", "#69717d"), line: v("--sp-line", "#e2e5ea"),
    panel: v("--sp-panel", "#fff"), accent: v("--sp-accent", "#2f6fde"), second: "#e0731f" };
}

/** Make `canvas` match `width` x `height` CSS pixels on a high-density screen; returns its 2D context. */
export function setupCanvas(canvas, width, height) {
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.round(width * dpr));
  canvas.height = Math.max(1, Math.round(height * dpr));
  canvas.style.width = width + "px";
  canvas.style.height = height + "px";
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return ctx;
}

/**
 * Axes with grid lines and labels inside `box` {x, y, w, h}; `xr` and `yr` are [min, max].
 * Returns the mappings to pixels: `{px(x), py(y)}`.
 */
export function drawAxes(ctx, box, xr, yr, colors, opts = {}) {
  const { xLabel = v => String(v), yLabel = v => String(v), xTicks = 6, yTicks = 5 } = opts;
  const px = x => box.x + (x - xr[0]) / (xr[1] - xr[0]) * box.w;
  const py = y => box.y + box.h - (y - yr[0]) / (yr[1] - yr[0]) * box.h;
  ctx.save();
  ctx.font = "10px system-ui, sans-serif";
  ctx.lineWidth = 1;
  ctx.strokeStyle = colors.line;
  ctx.fillStyle = colors.muted;
  ctx.textBaseline = "middle";
  ctx.textAlign = "right";
  for (const t of niceTicks(Math.min(yr[0], yr[1]), Math.max(yr[0], yr[1]), yTicks)) {  // a reversed range (rows going down) has ticks too
    const y = Math.round(py(t)) + 0.5;
    ctx.beginPath(); ctx.moveTo(box.x, y); ctx.lineTo(box.x + box.w, y); ctx.stroke();
    ctx.fillText(yLabel(t), box.x - 4, y);
  }
  ctx.textBaseline = "top";
  ctx.textAlign = "center";
  for (const t of niceTicks(Math.min(xr[0], xr[1]), Math.max(xr[0], xr[1]), xTicks)) {
    const x = Math.round(px(t)) + 0.5;
    ctx.beginPath(); ctx.moveTo(x, box.y); ctx.lineTo(x, box.y + box.h); ctx.stroke();
    ctx.fillText(xLabel(t), x, box.y + box.h + 3);
  }
  ctx.strokeStyle = colors.muted;
  ctx.strokeRect(box.x + 0.5, box.y + 0.5, box.w, box.h);
  ctx.restore();
  return { px, py };
}

/** Min and max of an array, ignoring non-finite values; `[0, 1]` when there is none. */
export function extent(values) {
  let lo = Infinity, hi = -Infinity;
  for (const v of values) { if (Number.isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; } }
  return lo <= hi ? [lo, hi] : [0, 1];
}
