// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { toBits, fieldValue, fieldText } from "../../spulse/static/sdk/bits-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }

// an ADS-B identification message, DF17 of 4840D6 with the callsign KLM1023 (the example of "The 1090 MHz Riddle")
const hex = "8D4840D6202CC371C32CE0576098";
const bits = [];
for (const c of hex) for (let k = 3; k >= 0; k--) bits.push((parseInt(c, 16) >> k) & 1);
check("hard bits: a value above 0.5 is a 1", JSON.stringify(toBits(Float32Array.from([0, 1, 1, 0]), 0, 4)) === "[0,1,1,0]");
check("soft bits: threshold 0 and inverted", JSON.stringify(toBits(Float32Array.from([-2, 3, 0.1, -0.1]), 1, 4, 0, true)) === "[0,0,1]");
check("value of a field, most significant bit first", fieldValue(bits, 0, 5) === 17n && fieldValue(bits, 32, 5) === 4n);
check("hex, padded to the length of the field", fieldText(bits, { start: 8, len: 24 }) === "0x4840D6" && fieldText(bits, { start: 5, len: 3 }) === "0x5");
check("decimal and binary", fieldText(bits, { start: 0, len: 5, format: "dec" }) === "17" && fieldText(bits, { start: 0, len: 5, format: "bin" }) === "10001");
check("6-bit characters", fieldText(bits, { start: 40, len: 48, format: "char6" }) === "KLM1023 ");
check("8-bit text, unprintable as a dot", fieldText([0,1,0,0,0,0,0,1, 0,0,0,0,0,0,0,1], { start: 0, len: 16, format: "ascii" }) === "A·");
check("a field past the end of the frame reads what there is", fieldValue([1, 1], 0, 8) === 3n);

print(failed ? `${failed} failed` : "all passed");
