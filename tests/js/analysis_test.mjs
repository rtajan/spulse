// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { eyeTraces, diffFrames, curveAdd, curveSeries, ledState, ruleHolds, findPeaks, parseInline, parseMarkdown } from "../../spulse/static/sdk/analysis-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const f32 = a => Float32Array.from(a);

// eye diagram
const ramp = f32(Array.from({ length: 40 }, (_, i) => i));
let t = eyeTraces(ramp, false, "re", 8, 2);
check("eye: traces of span x sps + 1 points, one per symbol", t.length === 3 && t.every(x => x.length === 17) && t[1][0] === 8);
check("eye: the offset moves every trace", eyeTraces(ramp, false, "re", 8, 2, 3)[0][0] === 3);
check("eye: a frame shorter than a trace gives none", eyeTraces(f32([1, 2, 3]), false, "re", 8, 2).length === 0);
t = eyeTraces(f32([3, 4, 0, 1, 6, 8, 0, 0, 5, 12, 0, 0]), true, "abs", 1, 2);
check("eye: a complex frame is read as its modulus, real or imaginary part", t[0][0] === 5 && t[0][1] === 1 && eyeTraces(f32([3, 4, 0, 1, 6, 8, 0, 0]), true, "im", 1, 1)[0][0] === 4);

// comparison
let d = diffFrames(f32([1, 2, 3, 4]), f32([1, 2, 5, 4]), false, false, 0);
check("diff: first difference, count and maximum", d.first === 2 && d.count === 1 && d.max === 2 && d.maxAt === 2 && d.n === 4);
d = diffFrames(f32([1, 2, 3, 4]), f32([1, 2.05, 3, 4]), false, false, 0.1);
check("diff: a difference within the tolerance is not one", d.first === -1 && d.count === 0 && Math.abs(d.max - 0.05) < 1e-6);
d = diffFrames(f32([1, 2, 3]), f32([1, 2, 3, 9, 9]), false, false);
check("diff: frames of different lengths are compared on the shorter one", d.n === 3 && d.na === 3 && d.nb === 5 && d.count === 0);
d = diffFrames(f32([1, NaN, 3]), f32([1, 2, 3]), false, false);
check("diff: NaN is a difference and is counted as bad", d.first === 1 && d.count === 1 && d.bad === 1 && d.max === 0 && d.rms === 0);
d = diffFrames(f32([0, 0, 1, 1]), f32([3, 4, 1, 1]), true, true);
check("diff: a complex element differs by the modulus of the difference", d.n === 2 && d.max === 5 && d.first === 0 && d.count === 1);
check("diff: real against complex is refused with a reason", diffFrames(f32([1]), f32([1, 2]), false, true).error.includes("same kind"));

// curve
const pts = new Map();
curveAdd(pts, 2, 0.1); curveAdd(pts, 2, 0.3); curveAdd(pts, 1, 0.5); curveAdd(pts, 2.0004, 0.2);
check("curve: the mean of the measures of each x, by increasing x", eq(curveSeries(pts).map(p => [p.x, +p.y.toFixed(3), p.n]), [[1, 0.5, 1], [2, 0.2, 3]]));
check("curve: NaN and Inf are not points", !curveAdd(pts, NaN, 1) && !curveAdd(pts, 1, Infinity) && curveSeries(pts).length === 2);

// LED
check("led: above is good", ledState(10, { good: 6, warn: 3 }) === "ok" && ledState(4, { good: 6, warn: 3 }) === "warn" && ledState(1, { good: 6, warn: 3 }) === "bad");
check("led: below is good", ledState(0.001, { good: 0.01, direction: "below" }) === "ok" && ledState(0.5, { good: 0.01, warn: 0.1, direction: "below" }) === "bad");
check("led: no value or no threshold is none", ledState(NaN, { good: 1 }) === "none" && ledState(undefined, { good: 1 }) === "none" && ledState(1, {}) === "none");
check("led: a 0/1 control", ledState(1, { good: 0.5 }) === "ok" && ledState(0, { good: 0.5 }) === "bad");

// alert rules
check("rules: operators", ruleHolds("<", 6, 5) && !ruleHolds("<", 6, 6) && ruleHolds("<=", 6, 6) && ruleHolds(">", 1, 2) && ruleHolds(">=", 2, 2) && ruleHolds("==", 2, 2) && ruleHolds("!=", 2, 3));
check("rules: a missing value never holds", !ruleHolds("<", 6, undefined) && !ruleHolds("!=", 1, NaN));
let threw = false; try { ruleHolds("=>", 1, 1); } catch (e) { threw = e.message.includes("unknown operator"); }
check("rules: an unknown operator is explained", threw);

// peaks
const db = f32([-90, -80, -20, -80, -85, -40, -30, -45, -90, -10, -10, -90]);
check("peaks: strongest first, local maxima only", eq(findPeaks(db, 3, 1), [9, 2, 6]));
check("peaks: a peak closer than the minimum distance to a stronger one is dropped", eq(findPeaks(db, 5, 5), [9, 2]));
check("peaks: none asked, none given", findPeaks(db, 0).length === 0 && findPeaks(f32([1, 1, 1]), 3).length === 1);

// markdown
check("inline: bold, italic, code, link", eq(parseInline("a **b** *c* `d` [e](https://x.org)").map(x => x.t), ["text", "b", "text", "i", "text", "code", "text", "a"]));
check("inline: a javascript: link stays text, never a link", parseInline("[x](javascript:alert(1))").every(x => x.t === "text"));
check("inline: html is only text", eq(parseInline("<img src=x onerror=alert(1)>"), [{ t: "text", text: "<img src=x onerror=alert(1)>" }]));
const md = parseMarkdown("# Title\n\nsome *text*\nover two lines\n\n- one\n- two\n\n```\ncode here\n```\n## Next");
check("markdown: heading, paragraph, list, code, heading", eq(md.map(b => b.type), ["h", "p", "ul", "code", "h"]) && md[0].level === 1 && md[2].items.length === 2 && md[3].text === "code here" && md[4].level === 2);
check("markdown: lines of a paragraph are joined", md[1].inline.map(x => x.text).join("") === "some text over two lines");
check("markdown: nothing gives no block", parseMarkdown("").length === 0 && parseMarkdown(undefined).length === 0);

print(failed ? `${failed} FAILED` : "all passed");
