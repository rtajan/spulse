// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { parseShape, arrange, cellText, matrixStats, summary, describeKey, f32str, selectionRect, formatSelection } from "../../spulse/static/sdk/explorer-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const iota = n => Float32Array.from({ length: n }, (_, i) => i);

check("shape forms", eq(parseShape("32x32"), { rows: 32, cols: 32 }) && eq(parseShape("4,256"), { rows: 4, cols: 256 })
  && eq(parseShape("4 256"), { rows: 4, cols: 256 }) && eq(parseShape("8×2"), { rows: 8, cols: 2 }));
check("shape: empty is none, one number is a row", parseShape("") === null && parseShape(undefined) === null && eq(parseShape("16"), { rows: 1, cols: 16 }));
check("shape: one size to deduce", eq(parseShape("?x8"), { rows: null, cols: 8 }) && eq(parseShape("4x*"), { rows: 4, cols: null }) && eq(parseShape("-1x8"), { rows: null, cols: 8 }));
check("shape: errors", !!parseShape("3x3x3").error && !!parseShape("axb").error && !!parseShape("?x?").error && !!parseShape("0x4").error);

// real data, row by row (C) and column by column (MATLAB's reshape)
let m = arrange(iota(6), { shape: "2x3" });
check("reshape 2x3 by rows", m.rows === 2 && m.cols === 3 && eq(m.at(0, 2), [2, 0]) && eq(m.at(1, 0), [3, 0]) && !m.error);
m = arrange(iota(6), { shape: "2x3", order: "F" });
check("reshape 2x3 by columns", eq(m.at(0, 1), [2, 0]) && eq(m.at(1, 0), [1, 0]) && eq(m.at(1, 2), [5, 0]));
m = arrange(iota(12), { shape: "?x4" });
check("deduced size", m.rows === 3 && m.cols === 4 && !m.error);
m = arrange(iota(10), { shape: "3x3" });
check("shape that does not fit: an error and a row", m.rows === 1 && m.cols === 10 && /needs 9 values, the socket has 10/.test(m.error));
m = arrange(iota(10), { shape: "?x4" });
check("size that does not divide", /does not divide/.test(m.error) && m.rows === 1);
m = arrange(iota(5), {});
check("no description: a row", m.rows === 1 && m.cols === 5 && eq(m.at(0, 3), [3, 0]));

// complex interleaved
m = arrange(Float32Array.from([1, 2, 3, 4, 5, 6, 7, 8]), { complex: true, shape: "2x2" });
check("complex pairs", m.n === 4 && m.rows === 2 && m.cols === 2 && eq(m.at(0, 1), [3, 4]) && eq(m.at(1, 1), [7, 8]));
m = arrange(Float32Array.from([1, 2, 3]), { complex: true });
check("odd length", m.n === 1 && !!m.note);
m = arrange(iota(8), { complex: true, shape: "2x3" });
check("complex count in the message", /needs 6 complex values, the socket has 4/.test(m.error));

// text of cells
check("real cell", cellText([1.5, 0], false) === "1.5" && cellText([0, 0], false) === "0" && cellText([1234567, 0], false, "ri", 3) === "1.23e+6");
check("complex cells", cellText([1, -2], true, "ri") === "1-2j" && cellText([1, 2], true, "ri") === "1+2j"
  && cellText([3, 4], true, "abs") === "5" && cellText([0, 1], true, "phase", 4) === "1.571" && cellText([3, 4], true, "im") === "4");
check("NaN and Inf", cellText([NaN, 0], false) === "NaN" && cellText([-Infinity, 0], false) === "-Inf");

// statistics
const s = matrixStats(arrange(Float32Array.from([1, 2, 3, NaN]), { shape: "2x2" }), "ri");
check("stats skip NaN and count them", s.min === 1 && s.max === 3 && s.mean === 2 && s.bad === 1);
check("stats of a complex matrix: module", matrixStats(arrange(Float32Array.from([3, 4]), { complex: true }), "ri").max === 5);

check("summary", summary({ elmts: 1024 }, { shape: "32x32" }) === "32x32" && summary({ elmts: 8 }, { complex: true, shape: "2x2" }) === "2x2 complex"
  && summary({ elmts: 10 }, { shape: "3x3" }) === "10" && summary({ elmts: 10 }, {}) === "10");
check("key", describeKey(3, "out") === "3:out");

// selecting cells and copying them
check("float32 shortest text", f32str(Math.fround(0.1)) === "0.1" && f32str(Math.fround(1 / 3)) === "0.33333334" && f32str(5) === "5" && f32str(-2.5) === "-2.5" && f32str(NaN) === "NaN");
const grid = arrange(Float32Array.from([1, 2, 3, 4, 5, 6]), { shape: "2x3" });
check("rectangle from any corner, kept inside", eq(selectionRect({ r: 1, c: 2 }, { r: 0, c: 1 }, grid), { r0: 0, r1: 1, c0: 1, c1: 2 }) && eq(selectionRect({ r: -3, c: 0 }, { r: 9, c: 9 }, grid), { r0: 0, r1: 1, c0: 0, c1: 2 }));
const all = { r0: 0, r1: 1, c0: 0, c1: 2 };
check("python: rows of lists, a flat list for one row or column", formatSelection(grid, all) === "[[1, 2, 3], [4, 5, 6]]"
  && formatSelection(grid, { r0: 1, r1: 1, c0: 0, c1: 2 }) === "[4, 5, 6]" && formatSelection(grid, { r0: 0, r1: 1, c0: 1, c1: 1 }) === "[2, 5]"
  && formatSelection(grid, { r0: 0, r1: 0, c0: 2, c1: 2 }) === "[3]");
check("numpy keeps the shape", formatSelection(grid, all, "numpy") === "np.array([[1, 2, 3], [4, 5, 6]])");
check("matlab: spaces and semicolons", formatSelection(grid, all, "matlab") === "[1 2 3; 4 5 6]" && formatSelection(grid, { r0: 0, r1: 0, c0: 0, c1: 2 }, "matlab") === "[1 2 3]");
check("tsv: a line per row", formatSelection(grid, all, "tsv") === "1\t2\t3\n4\t5\t6");
const cz = arrange(Float32Array.from([1, 2, 3, -4, NaN, 0]), { complex: true });      // 1+2j, 3-4j, NaN+0j: a row of three
const two = { r0: 0, r1: 0, c0: 0, c1: 1 };
check("complex cells", formatSelection(cz, two) === "[1+2j, 3-4j]" && formatSelection(cz, two, "matlab") === "[1+2i 3-4i]" && formatSelection(cz, two, "python", "abs") === "[2.236068, 5]"
  && formatSelection(cz, two, "python", "im") === "[2, -4]" && formatSelection(cz, { r0: 0, r1: 0, c0: 2, c1: 2 }) === "[float('nan')+0j]");
check("NaN and Inf are written so that the language reads them", formatSelection(arrange(Float32Array.from([NaN, Infinity, -Infinity])), { r0: 0, r1: 0, c0: 0, c1: 2 }) === "[float('nan'), float('inf'), float('-inf')]"
  && formatSelection(arrange(Float32Array.from([NaN, Infinity])), { r0: 0, r1: 0, c0: 0, c1: 1 }, "matlab") === "[NaN Inf]"
  && formatSelection(arrange(Float32Array.from([NaN, Infinity])), { r0: 0, r1: 0, c0: 0, c1: 1 }, "numpy") === "np.array([np.nan, np.inf])");
check("fill by columns is respected", formatSelection(arrange(Float32Array.from([1, 2, 3, 4, 5, 6]), { shape: "2x3", order: "F" }), all) === "[[1, 3, 5], [2, 4, 6]]");

print(failed ? `${failed} FAILED` : "all passed");
