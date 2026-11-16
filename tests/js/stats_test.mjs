// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { summarize, histogram, valuesOf } from "../../spulse/static/sdk/stats-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const s = summarize(Float32Array.from([1, 2, 3, 4, NaN, Infinity]));
check("summary skips NaN and Inf and counts them", s.n === 4 && s.bad === 2 && s.min === 1 && s.max === 4 && s.mean === 2.5 && Math.abs(s.std - Math.sqrt(1.25)) < 1e-12);
check("summary of nothing", Number.isNaN(summarize([]).mean) && summarize([NaN]).bad === 1);

let h = histogram(Float32Array.from([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]), 5);
check("equal bins over the extremes, the last one includes the maximum", eq(Array.from(h.counts), [2, 2, 2, 2, 2]) && h.lo === 0 && h.hi === 9 && h.width === 1.8);
h = histogram(Float32Array.from([1, 1, 1, 2, 9]), 4, 0, 8);
check("a given range counts what is outside apart", eq(Array.from(h.counts), [3, 1, 0, 0]) && h.above === 1 && h.below === 0 && h.hi === 8);
h = histogram(Float32Array.from([5, 5, 5]), 3);
check("one value: a range around it", h.hi - h.lo === 1 && h.counts.reduce((a, b) => a + b) === 3 && h.counts[1] === 3);
h = histogram(Float32Array.from([NaN]), 4);
check("no finite value: an empty histogram", h.counts.every(c => c === 0) && h.bad === 1 && h.n === 0);
check("a value on the upper bound falls in the last bin", histogram(Float32Array.from([0, 10]), 2).counts[1] === 1);
check("total of the counts is the number of values in range", (() => { const v = Float32Array.from({ length: 1000 }, (_, i) => Math.sin(i)); const x = histogram(v, 37); return x.counts.reduce((a, b) => a + b) === 1000; })());

const z = Float32Array.from([3, 4, 0, -2]);
check("values of a complex frame", eq(Array.from(valuesOf(z, true, "abs")), [5, 2]) && eq(Array.from(valuesOf(z, true, "re")), [3, 0]) && eq(Array.from(valuesOf(z, true, "im")), [4, -2])
  && Math.abs(valuesOf(z, true, "phase")[1] + Math.PI / 2) < 1e-6 && valuesOf(z, false) === z);

print(failed ? `${failed} FAILED` : "all passed");
