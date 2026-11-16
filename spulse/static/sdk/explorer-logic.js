/*
 * Logic of the socket explorer (no DOM): how a flat frame of a socket is read as a matrix, with the description the
 * user gives (a shape, complex or not), and how a cell is written.
 *
 * A socket has no description: StreamPU only knows its number of elements and its type. The user says what the data
 * are: `{shape: "32x32", complex: true, order: "C", show: "ri"}`. The frame is a flat list of float32.
 */

export const MAX_SHAPE = 1e7;

/** Key of the description of a socket in the layout: task id and socket name. */
export function describeKey(task, name) { return `${task}:${name}`; }

/**
 * Read "32x32", "32×32", "4,256", "4 256", "8x?", "?x8", "x8" or "-1x8". One dimension may be left to be deduced
 * (empty, `?`, `*` or -1). Returns `null` for an empty text (no shape: one row), `{rows, cols}` (null for the
 * dimension to deduce) or `{error}`.
 */
export function parseShape(text) {
  const t = String(text ?? "").trim();
  if (!t) return null;
  const parts = t.split(/\s*(?:[x×,;]|\s)\s*/i);
  if (parts.length === 1 && /^\d+$/.test(parts[0])) return { rows: 1, cols: +parts[0] };   // "16": a row of 16
  if (parts.length !== 2) return { error: `shape "${t}": expected rows x cols (for example 32x32)` };
  const dim = p => {
    if (p === "" || p === "?" || p === "*" || p === "-1") return null;
    if (!/^\d+$/.test(p)) return NaN;
    return +p;
  };
  const [rows, cols] = parts.map(dim);
  if (Number.isNaN(rows) || Number.isNaN(cols)) return { error: `shape "${t}": the sizes are whole numbers (or ? to deduce one)` };
  if (rows === 0 || cols === 0) return { error: `shape "${t}": a size cannot be 0` };
  if (rows === null && cols === null) return { error: `shape "${t}": only one size can be deduced` };
  return { rows, cols };
}

/**
 * Arrange a flat frame (Float32Array) as a matrix with a description. Returns
 * `{rows, cols, n, complex, order, at(r, c) -> [re, im], error, note}`; with a shape that does not fit, `error` says
 * why and the data are shown as one row.
 */
export function arrange(flat, desc = {}) {
  const complex = !!desc.complex;
  let n = complex ? Math.floor(flat.length / 2) : flat.length, note = "", error = "";
  if (complex && flat.length % 2) note = "odd number of values: the last one is ignored";
  const order = desc.order === "F" ? "F" : "C";
  let rows = 1, cols = n;   // no description: the data in a line, like a MATLAB row vector
  const shape = parseShape(desc.shape);
  if (shape && shape.error) error = shape.error;
  else if (shape) {
    let r = shape.rows, c = shape.cols;
    if (r === null) r = n % c === 0 ? n / c : NaN;
    if (c === null) c = n % r === 0 ? n / r : NaN;
    if (Number.isNaN(r) || Number.isNaN(c)) error = `shape ${shape.rows ?? "?"}x${shape.cols ?? "?"} does not divide the ${n} ${complex ? "complex values" : "values"}`;
    else if (r * c !== n) error = `shape ${r}x${c} needs ${r * c} ${complex ? "complex values" : "values"}, the socket has ${n}`;
    else { rows = r; cols = c; }
  }
  const index = order === "F" ? (r, c) => c * rows + r : (r, c) => r * cols + c;
  const at = complex ? (r, c) => { const i = 2 * index(r, c); return [flat[i], flat[i + 1]]; }
                     : (r, c) => [flat[index(r, c)], 0];
  return { rows, cols, n, complex, order, at, error, note };
}

/** The real number a cell stands for in the plots and statistics: the value, or what `show` says of a complex one. */
export function scalarOf([re, im], show) {
  switch (show) {
    case "abs": return Math.hypot(re, im);
    case "phase": return Math.atan2(im, re);
    case "re": return re;
    case "im": return im;
    default: return Math.hypot(re, im);
  }
}

export function fmtNumber(v, digits = 5) {
  if (Number.isNaN(v)) return "NaN";
  if (!Number.isFinite(v)) return v > 0 ? "Inf" : "-Inf";
  if (v === 0) return "0";
  const a = Math.abs(v);
  return a >= 1e6 || a < 1e-4 ? v.toExponential(Math.max(0, digits - 1)) : String(+v.toPrecision(digits));
}

/** Text of a cell: a real value, or a complex one as `re+imj` (`show` "ri") or one of its parts. */
export function cellText(cell, complex, show, digits = 5) {
  if (!complex) return fmtNumber(cell[0], digits);
  if (show === "ri" || !show) {
    const im = fmtNumber(cell[1], digits);
    return `${fmtNumber(cell[0], digits)}${im.startsWith("-") ? "" : "+"}${im}j`;
  }
  return fmtNumber(scalarOf(cell, show), digits);
}

/** Min, max, mean and standard deviation of what the cells show (the module of a complex value by default). */
export function matrixStats(m, show) {
  let lo = Infinity, hi = -Infinity, sum = 0, sum2 = 0, count = 0, bad = 0;
  for (let c = 0; c < m.cols; c++) for (let r = 0; r < m.rows; r++) {
    const v = scalarOf(m.at(r, c), m.complex ? (show === "ri" ? "abs" : show) : "re");
    if (!Number.isFinite(v)) { bad++; continue; }
    if (v < lo) lo = v;
    if (v > hi) hi = v;
    sum += v; sum2 += v * v; count++;
  }
  const mean = count ? sum / count : NaN;
  return { min: count ? lo : NaN, max: count ? hi : NaN, mean, std: count ? Math.sqrt(Math.max(0, sum2 / count - mean * mean)) : NaN, bad };
}

/** One line for the workspace list: how the socket is read ("32x32 complex", "1024"). */
export function summary(item, desc = {}) {
  const m = arrange(new Float32Array(item.elmts), desc);
  const shape = m.error || m.rows === 1 ? `${item.elmts}` : `${m.rows}x${m.cols}`;
  return desc.complex && !m.error ? `${shape} complex` : shape;
}

// --- selecting cells and copying them as a list ----------------------------------------------------------------

/** The shortest text that reads back as the same float32 (0.1 stays "0.1", not 0.10000000149011612). */
export function f32str(v) {
  if (!Number.isFinite(v)) return String(v);
  if (Number.isInteger(v) && Math.abs(v) < 1e15) return String(v);
  for (let p = 1; p <= 9; p++) {
    const s = v.toPrecision(p);
    if (Math.fround(+s) === v) return String(+s);
  }
  return String(v);
}

/** The cells between an anchor and a focus (any order), kept inside the matrix: `{r0, r1, c0, c1}` (inclusive). */
export function selectionRect(a, b, m) {
  const clamp = (v, n) => Math.max(0, Math.min(n - 1, v));
  return { r0: clamp(Math.min(a.r, b.r), m.rows), r1: clamp(Math.max(a.r, b.r), m.rows),
           c0: clamp(Math.min(a.c, b.c), m.cols), c1: clamp(Math.max(a.c, b.c), m.cols) };
}

export const COPY_FORMATS = [["python", "Python list"], ["numpy", "NumPy array"], ["matlab", "MATLAB"], ["tsv", "Tab-separated"]];

/**
 * The text of the cells of `rect` ({r0, r1, c0, c1}) in a format: "python" (a flat list for one row or one column, else a
 * list of rows), "numpy" (`np.array(...)`, shape kept), "matlab" (`[1 2 3; 4 5 6]`), "tsv" (a row per line, a tab between
 * cells: pastes into a spreadsheet). A complex cell is `1+2j` (`1+2i` in MATLAB) with `show` "ri", else the part `show` names.
 */
export function formatSelection(m, rect, format = "python", show = "ri") {
  const { r0, r1, c0, c1 } = rect;
  const matlab = format === "matlab";
  const num = v => {
    if (Number.isNaN(v)) return format === "python" || format === "numpy" ? (format === "numpy" ? "np.nan" : "float('nan')") : "NaN";
    if (!Number.isFinite(v)) return format === "python" ? `float('${v > 0 ? "" : "-"}inf')` : format === "numpy" ? (v > 0 ? "np.inf" : "-np.inf") : (v > 0 ? "Inf" : "-Inf");
    return f32str(v);
  };
  const cell = (r, c) => {
    const [re, im] = m.at(r, c);
    if (!m.complex) return num(re);
    if (show !== "ri" && show) return num(Math.fround(scalarOf([re, im], show)));
    const imText = num(Math.abs(im) === 0 && Object.is(im, -0) ? 0 : im);
    return `${num(re)}${imText.startsWith("-") ? "" : "+"}${imText}${matlab ? "i" : "j"}`;
  };
  const rows = [];
  for (let r = r0; r <= r1; r++) { const row = []; for (let c = c0; c <= c1; c++) row.push(cell(r, c)); rows.push(row); }
  const flat = r0 === r1 || c0 === c1;
  if (format === "tsv") return rows.map(r => r.join("\t")).join("\n");
  if (format === "matlab") return "[" + (r0 === r1 ? rows[0].join(" ") : rows.map(r => r.join(" ")).join("; ")) + "]";
  const list = flat ? "[" + rows.flat().join(", ") + "]" : "[" + rows.map(r => "[" + r.join(", ") + "]").join(", ") + "]";
  if (format === "numpy") return `np.array(${list})`;
  return list;
}
