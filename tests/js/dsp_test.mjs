// Run with JavaScriptCore (jsc -m) by tests/test_js.py. Arguments after `--`: a JSON document of cases computed by numpy.
import { fft, makeWindow, powerSpectrum, toDb, binFrequency, averagePower, averagePowerTime, isPowerOfTwo } from "../../spulse/static/sdk/dsp.js";
import { niceTicks, formatSI, colormap, extent } from "../../spulse/static/sdk/plot.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const maxDiff = (a, b) => { let m = 0; for (let i = 0; i < a.length; i++) m = Math.max(m, Math.abs(a[i] - b[i])); return m; };
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const cases = JSON.parse(arguments[0]);

// FFT against numpy
for (const c of cases.fft) {
  const re = Float64Array.from(c.re), im = Float64Array.from(c.im);
  fft(re, im);
  check(`fft n=${c.re.length}`, maxDiff(re, c.out_re) < 1e-9 && maxDiff(im, c.out_im) < 1e-9);
}
let threw = false;
try { fft(new Float64Array(6), new Float64Array(6)); } catch (e) { threw = true; }
check("fft refuses a length that is not a power of two", threw && isPowerOfTwo(8) && !isPowerOfTwo(6) && !isPowerOfTwo(1));

// windows against scipy.signal.get_window (periodic)
for (const [name, expected] of Object.entries(cases.windows)) {
  check(`window ${name}`, maxDiff(makeWindow(name, expected.length), expected) < 1e-12);
}

// power spectrum against numpy
for (const c of cases.spectra) {
  const data = Float32Array.from(c.data);
  const p = powerSpectrum(data, c.complex, c.nfft, makeWindow(c.window, c.nfft));
  check(`powerSpectrum ${c.name}: ${p.length} bins`, p.length === c.power.length);
  check(`powerSpectrum ${c.name}: values`, maxDiff(Array.from(p).map(x => 10 * Math.log10(x + 1e-20)), c.db) < 1e-4);
  check(`powerSpectrum ${c.name}: peak bin`, Array.from(p).indexOf(Math.max(...p)) === c.peak);
}
const db = toDb(new Float64Array([0, 1, 0.1]));
check("toDb has a floor and keeps dB", db[0] < -190 && Math.abs(db[1]) < 1e-6 && Math.abs(db[2] + 10) < 1e-4);
check("binFrequency", binFrequency(0, 8, 8, true) === -4 && binFrequency(4, 8, 8, true) === 0 && binFrequency(4, 8, 8, false) === 4);
check("averagePower", eq(Array.from(averagePower(new Float64Array([0, 4]), new Float64Array([4, 0]), 4)), [1, 3])
  && averagePower(null, new Float64Array([1]), 4)[0] === 1 && averagePower(new Float64Array([9]), new Float64Array([1]), 1)[0] === 1);
check("averagePowerTime: same smoothing whatever the frame rate", (() => {
  const run = dt => { let p = new Float64Array([0]); for (let t = 0; t < 1000; t += dt) p = averagePowerTime(p, new Float64Array([1]), 200, dt); return p[0]; };
  return Math.abs(run(10) - run(100)) < 1e-9 && Math.abs(run(10) - (1 - Math.exp(-5))) < 1e-9;
})() && averagePowerTime(new Float64Array([9]), new Float64Array([1]), 0, 50)[0] === 1);

// plot helpers
check("niceTicks", eq(niceTicks(0, 10, 5), [0, 2, 4, 6, 8, 10]) && eq(niceTicks(-0.5, 0.5, 4), [-0.4, -0.2, 0, 0.2, 0.4]));
check("niceTicks degenerate", eq(niceTicks(3, 3), [3]));
check("formatSI", formatSI(1500, "Hz") === "1.5 kHz" && formatSI(0.002, "s") === "2 ms" && formatSI(0, "Hz") === "0 Hz" && formatSI(NaN) === "–");
check("colormap ends and clamps", eq(colormap(0), [68, 1, 84]) && eq(colormap(1), [253, 231, 37]) && eq(colormap(-5), colormap(0)) && eq(colormap(NaN), colormap(0)));
check("extent ignores non finite values", eq(extent([3, NaN, -1, Infinity, 2]), [-1, 3]) && eq(extent([]), [0, 1]));

if (failed) throw new Error(failed + " check(s) failed");
print("all passed");
