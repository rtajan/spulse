/*
 * Pure logic of the analysis widgets (no DOM): the eye diagram, the comparison of two frames, the curve of a measure against a
 * parameter, the status LED, the alert rules, the peaks of a spectrum and the small Markdown of the text widget.
 */
import { valuesOf } from "./stats-logic.js";

/** The traces of an eye diagram: `span` symbols of `sps` samples each, starting every symbol from `offset`; `sps * span + 1` points each. */
export function eyeTraces(data, complex, of, sps, span, offset = 0) {
  const vals = complex ? valuesOf(data, true, of) : data;
  const len = Math.max(1, Math.floor(sps * span)), out = [];
  for (let s = Math.max(0, Math.floor(offset)); s + len < vals.length; s += Math.max(1, Math.floor(sps))) out.push(vals.subarray(s, s + len + 1));
  return out;
}

/**
 * Compare two frames element by element (a complex element is one value: the modulus of the difference counts). Frames of
 * different lengths are compared on the shorter one. Returns `{error}` when a is complex and b is not, or
 * `{n, na, nb, diff, max, maxAt, first, count, rms, bad}`: `first` is the index of the first element that differs by more than `tol`
 * (-1: none), `count` how many do, `bad` how many of those are NaN or Inf on either side.
 */
export function diffFrames(a, b, ca, cb, tol = 0) {
  if (ca !== cb) return { error: `${ca ? "a is complex and b is real" : "a is real and b is complex"}: compare two frames of the same kind` };
  const na = ca ? a.length >> 1 : a.length, nb = cb ? b.length >> 1 : b.length, n = Math.min(na, nb);
  const diff = new Float32Array(n);
  let max = 0, maxAt = -1, first = -1, count = 0, bad = 0, sum2 = 0, finite = 0;
  for (let i = 0; i < n; i++) {
    const d = ca ? Math.hypot(a[2 * i] - b[2 * i], a[2 * i + 1] - b[2 * i + 1]) : Math.abs(a[i] - b[i]);
    diff[i] = d;
    if (!Number.isFinite(d)) { bad++; count++; if (first < 0) first = i; continue; }
    sum2 += d * d; finite++;
    if (d > max || maxAt < 0) { max = d; maxAt = i; }
    if (d > tol) { count++; if (first < 0) first = i; }
  }
  return { n, na, nb, diff, max, maxAt, first, count, bad, rms: finite ? Math.sqrt(sum2 / finite) : NaN };
}

/** Add a measure `y` taken while the parameter was `x` to `points` (a Map): the curve keeps the mean of the y of each x (x rounded to `digits`). */
export function curveAdd(points, x, y, digits = 3) {
  if (!Number.isFinite(x) || !Number.isFinite(y)) return false;
  const key = +x.toFixed(digits);
  const p = points.get(key) || { x: key, sum: 0, n: 0 };
  p.sum += y; p.n++;
  points.set(key, p);
  return true;
}

/** The points of a curve, by increasing x: `[{x, y (the mean), n}]`. */
export function curveSeries(points) {
  return [...points.values()].map(p => ({ x: p.x, y: p.sum / p.n, n: p.n })).sort((p, q) => p.x - q.x);
}

/** `"ok"`, `"warn"`, `"bad"` or `"none"` (no value) for a value, given `good` and `warn` thresholds and a `direction` (`"above"`: higher is better). */
export function ledState(value, { good, warn, direction = "above" } = {}) {
  if (typeof value !== "number" || !Number.isFinite(value) || good === undefined) return "none";
  const up = direction !== "below", reached = t => (up ? value >= t : value <= t);
  if (reached(good)) return "ok";
  return warn !== undefined && reached(warn) ? "warn" : "bad";
}

export const OPERATORS = ["<", "<=", ">", ">=", "==", "!="];

/** Is the alert condition `value op threshold` true? A value that is not a number never is. */
export function ruleHolds(op, threshold, value) {
  if (typeof value !== "number" || Number.isNaN(value)) return false;
  switch (op) {
    case "<": return value < threshold;
    case "<=": return value <= threshold;
    case ">": return value > threshold;
    case ">=": return value >= threshold;
    case "==": return value === threshold;
    case "!=": return value !== threshold;
    default: throw new Error(`unknown operator "${op}" (one of ${OPERATORS.join(" ")})`);
  }
}

/**
 * Peaks of a spectrum in dB: the `count` highest local maxima at least `minDistance` bins apart, strongest first, as bin indices.
 * A flat top counts once (its first bin).
 */
export function findPeaks(db, count, minDistance = 3) {
  const cand = [];
  for (let k = 0; k < db.length; k++) {
    const left = k > 0 ? db[k - 1] : -Infinity, right = k + 1 < db.length ? db[k + 1] : -Infinity;
    if (Number.isFinite(db[k]) && db[k] > left && db[k] >= right) cand.push(k);
  }
  cand.sort((i, j) => db[j] - db[i]);
  const out = [];
  for (const k of cand) {
    if (out.length >= count) break;
    if (out.every(o => Math.abs(o - k) >= minDistance)) out.push(k);
  }
  return out;
}

const SAFE_LINK = /^(https?:\/\/|mailto:)/i;

/** Inline Markdown: `**bold**`, `*italic*`, `` `code` ``, `[text](url)` (http, https, mailto only). Returns `[{t, text, href?}]`; never HTML. */
export function parseInline(text) {
  const out = [], re = /\*\*(.+?)\*\*|\*(.+?)\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push({ t: "text", text: text.slice(last, m.index) });
    if (m[1] !== undefined) out.push({ t: "b", text: m[1] });
    else if (m[2] !== undefined) out.push({ t: "i", text: m[2] });
    else if (m[3] !== undefined) out.push({ t: "code", text: m[3] });
    else out.push(SAFE_LINK.test(m[5]) ? { t: "a", text: m[4], href: m[5] } : { t: "text", text: m[0] });
    last = re.lastIndex;
  }
  if (last < text.length) out.push({ t: "text", text: text.slice(last) });
  return out;
}

/** Blocks of a small Markdown: `# ` to `### ` headings, `- ` lists, fenced code, paragraphs (blank-line separated). */
export function parseMarkdown(source) {
  const blocks = [], lines = String(source ?? "").replace(/\r\n?/g, "\n").split("\n");
  let para = [], list = null;
  const flush = () => {
    if (para.length) blocks.push({ type: "p", inline: parseInline(para.join(" ")) });
    if (list) blocks.push({ type: "ul", items: list });
    para = []; list = null;
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^```/.test(line)) {
      flush();
      const code = [];
      for (i++; i < lines.length && !/^```/.test(lines[i]); i++) code.push(lines[i]);
      blocks.push({ type: "code", text: code.join("\n") });
      continue;
    }
    const h = /^(#{1,3})\s+(.*)$/.exec(line), li = /^\s*[-*]\s+(.*)$/.exec(line);
    if (h) { flush(); blocks.push({ type: "h", level: h[1].length, inline: parseInline(h[2]) }); }
    else if (li) { if (para.length) { blocks.push({ type: "p", inline: parseInline(para.join(" ")) }); para = []; } (list ||= []).push(parseInline(li[1])); }
    else if (!line.trim()) flush();
    else { if (list) { blocks.push({ type: "ul", items: list }); list = null; } para.push(line.trim()); }
  }
  flush();
  return blocks;
}
