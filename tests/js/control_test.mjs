// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { ControlTracker } from "../../spulse/static/sdk/control.js";
import { decimalsOf, formatNumber, withUnit, sparklinePoints, fraction } from "../../spulse/static/sdk/format.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const tick = () => new Promise(r => setTimeout(r, 0));
const deferred = () => { let resolve, reject; const p = new Promise((a, b) => { resolve = a; reject = b; }); return { p, resolve, reject }; };

// formatting
check("decimalsOf", decimalsOf(0.25) === 2 && decimalsOf(1) === 0 && decimalsOf(undefined) === 0);
check("formatNumber", formatNumber(1234.567, 1) === "1,234.6" && formatNumber(5, 0) === "5");
check("formatNumber: not a number", formatNumber(undefined) === "–" && formatNumber(NaN) === "–" && formatNumber(null) === "–");
check("withUnit", withUnit("5", "dB") === "5 dB" && withUnit("5", "") === "5");
check("sparkline needs two points", sparklinePoints([1], 100, 28) === "");
check("sparkline spans the box", sparklinePoints([0, 10], 100, 28, 2) === "2.0,26.0 98.0,2.0");
check("sparkline of a flat series does not divide by zero", sparklinePoints([5, 5, 5], 100, 28).split(" ").length === 3);
check("fraction", fraction(5, 0, 10) === 0.5 && fraction(-1, 0, 10) === 0 && fraction(99, 0, 10) === 1 && fraction(1, 3, 3) === 0);

// tracker
let clock = 0;
const make = send => new ControlTracker({ send, now: () => clock, holdMs: 1000 });

let t = make(async v => v);
t.incoming(5);
check("first server value is shown", t.shown === 5 && t.sent === 5);
clock = 10000; t.incoming(7);
check("server value follows when at rest", t.shown === 7);

t = make(async v => v);
t.incoming(1);
clock = 20000; t.user(2, true);
t.incoming(9);
check("server value ignored while a request is pending", t.shown === 2);
await tick();
check("applied value shown after the request", t.shown === 2 && !t.busy && t.error === "");
clock = 20500; t.incoming(9);
check("server value ignored during the hold time", t.shown === 2);
clock = 22000; t.incoming(9);
check("server value accepted after the hold time", t.shown === 9);

// alignment by the server
t = make(async v => Math.round(v / 5) * 5);
t.incoming(0);
clock = 30000; t.user(7, true);
await tick();
check("value aligned by the server replaces the shown one", t.shown === 5 && t.sent === 5);

// one request at a time, latest value wins
const calls = [], gates = [];
t = make(v => { calls.push(v); const d = deferred(); gates.push(d); return d.p; });
t.incoming(0);
clock = 40000;
t.user(1, true); t.user(2, true); t.user(3, true);
check("only one request at a time", eq(calls, [1]));
gates[0].resolve(1); await tick();
check("then only the latest queued value", eq(calls, [1, 3]));
gates[1].resolve(3); await tick();
check("everything settled", t.shown === 3 && !t.busy);

// held (slider dragged on a non-live control): nothing sent until release
t = make(async v => v);
t.incoming(0);
clock = 50000;
const sent = [];
t = make(async v => { sent.push(v); return v; });
t.incoming(0);
t.hold();
t.user(4, false); t.user(6, false);
check("dragging a non-live control sends nothing", sent.length === 0 && t.busy && t.shown === 6);
t.incoming(0);
check("server value ignored while held", t.shown === 6);
t.release(); await tick();
check("release sends the final value once", eq(sent, [6]) && !t.busy);

// refusal
t = make(async v => { throw new Error("out of range"); });
t.incoming(1);
clock = 60000; t.user(99, true); await tick();
check("refusal is reported", t.error === "out of range" && !t.busy);
t.incoming(1);
check("then the widget returns to the applied value", t.shown === 1);

// change notifications
let changes = 0;
t = new ControlTracker({ send: async v => v, onChange: () => changes++, now: () => clock });
t.incoming(1); t.user(2, true); await tick();
check("onChange is called", changes >= 3);

if (failed) throw new Error(failed + " check(s) failed");
print("all passed");
