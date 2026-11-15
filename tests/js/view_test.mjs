// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { fitInside, zoomRange, panRange, isFull, valueAt, pixelsToUnits, wheelFactor } from "../../spulse/static/sdk/view.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) < 1e-9);

check("fitInside keeps a range inside", eq(fitInside([2, 4], [0, 10]), [2, 4]) && eq(fitInside([-1, 3], [0, 10]), [0, 4]) && eq(fitInside([8, 12], [0, 10]), [6, 10]));
check("fitInside of a range larger than the limits is the limits", eq(fitInside([-5, 20], [0, 10]), [0, 10]) && eq(fitInside([-5, 20], null), [-5, 20]));

let r = zoomRange([0, 10], 5, 0.5, [0, 10]);
check("zoom in around the middle", eq(r, [2.5, 7.5]));
r = zoomRange([0, 10], 0, 0.5, [0, 10]);
check("zoom in at the left end keeps the left end", eq(r, [0, 5]));
r = zoomRange([0, 10], 10, 0.5, [0, 10]);
check("zoom in at the right end keeps the right end", eq(r, [5, 10]));
// the anchor stays at the same relative position on the screen
const before = (3 - 0) / 10;
r = zoomRange([0, 10], 3, 0.25, null);
check("the anchor keeps its place on screen", Math.abs((3 - r[0]) / (r[1] - r[0]) - before) < 1e-12);
check("zoom out beyond the limits stops at the limits", eq(zoomRange([2, 4], 3, 100, [0, 10]), [0, 10]));
check("zoom out near an end slides back inside", eq(zoomRange([8, 10], 10, 2, [0, 10]), [6, 10]));
check("minSpan stops the zoom", eq(zoomRange([0, 10], 5, 1e-9, [0, 10], 1), [4.5, 5.5]));
check("zoom without limits goes anywhere", eq(zoomRange([0, 10], 5, 3, null), [-10, 20]));
const there = zoomRange([0, 10], 4, 0.5, null), back = zoomRange(there, 4, 2, null);
check("zoom in then out is the identity", eq(back, [0, 10]));

check("pan", eq(panRange([2, 4], 1, [0, 10]), [3, 5]) && eq(panRange([2, 4], -5, [0, 10]), [0, 2]) && eq(panRange([8, 10], 5, [0, 10]), [8, 10]));
check("pan keeps the span", Math.abs(panRange([2, 4.5], 100, [0, 10])[1] - panRange([2, 4.5], 100, [0, 10])[0] - 2.5) < 1e-12);

check("isFull", isFull([0, 10], [0, 10]) && !isFull([1, 10], [0, 10]) && !isFull([0, 10], null));
check("valueAt", valueAt([0, 10], 150, 100, 100) === 5 && valueAt([0, 10], 100, 100, 100) === 0 && valueAt([0, 10], 150, 100, 100, true) === 5 && valueAt([0, 10], 100, 100, 100, true) === 10);
check("pixelsToUnits moves against the pointer", pixelsToUnits([0, 10], 50, 100) === -5 && pixelsToUnits([0, 10], -20, 100) === 2);
check("wheelFactor", wheelFactor(0) === 1 && wheelFactor(100) > 1 && wheelFactor(-100) < 1 && Math.abs(wheelFactor(100) * wheelFactor(-100) - 1) < 1e-12 && wheelFactor(3, 1) > wheelFactor(3, 0));

if (failed) throw new Error(failed + " check(s) failed");
print("all passed");
