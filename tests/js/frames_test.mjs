// Run with JavaScriptCore (jsc -m) by tests/test_js.py, with a frame encoded by spulse/frames.py as hex after `--`.
import { decodeFrame, describeFrame, VECTOR, COMPLEX_VECTOR } from "../../spulse/static/sdk/frames.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const fromHex = h => { const b = new Uint8Array(h.length / 2); for (let i = 0; i < b.length; i++) b[i] = parseInt(h.substr(2 * i, 2), 16); return b.buffer; };

const [vectorHex, complexHex] = arguments;
let f = decodeFrame(fromHex(vectorHex));
check("vector: header", f.id === "tap:x" && f.kind === VECTOR && f.seq === 7 && f.n === 5 && f.frame === 123456789012 && f.time === 1.5e9);
check("vector: payload", f.data instanceof Float32Array && f.data.length === 5 && f.data[0] === 0 && f.data[4] === 4);
check("vector: payload aligned", f.data.byteOffset % 8 === 0);
f = decodeFrame(fromHex(complexHex));
check("complex: n samples, 2n floats", f.kind === COMPLEX_VECTOR && f.n === 3 && f.data.length === 6 && f.data[5] === 5);
check("describe", describeFrame(f).includes("3 complex samples") && describeFrame(f).includes("max 5"));

let threw = 0;
for (const bad of ["00".repeat(40), vectorHex.slice(0, -2), vectorHex.replace(/^53505631/, "00000000")]) {
  try { decodeFrame(fromHex(bad)); } catch (e) { threw++; }
}
check("malformed frames are refused", threw === 3);

if (failed) throw new Error(failed + " check(s) failed");
print("all passed");
