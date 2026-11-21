// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { fieldsFor, readField, showValue, withProp, withTitle, withSource, sourceChoices, declaredSource,
  hasSlider, sliderPosition, sliderValue, SLIDER_STEPS } from "../../spulse/static/sdk/inspector-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const schema = { type: "object", properties: {
  nfft: { type: "integer", enum: [64, 256, 1024], default: 1024, description: "FFT points" },
  window: { type: "string", enum: ["hann", "rect"], default: "hann" },
  fs: { type: "number", minimum: 0, default: 1 },
  rows: { type: "integer", minimum: 1, maximum: 100, default: 32 },
  showQ: { type: "boolean", default: true },
  unit: { type: "string", default: "Hz" },
  ideal: { type: "array" },
  ymin: { type: "number" } } };

const fields = fieldsFor(schema);
const byKey = Object.fromEntries(fields.map(f => [f.key, f]));
check("one field per property, in order", eq(fields.map(f => f.key), ["nfft", "window", "fs", "rows", "showQ", "unit", "ideal", "ymin"]));
check("kinds", eq(fields.map(f => f.kind), ["select", "select", "number", "integer", "boolean", "text", "json", "number"]));
check("bounds, default and description are kept", byKey.rows.min === 1 && byKey.rows.max === 100 && byKey.rows.default === 32 && byKey.nfft.description === "FFT points");
check("x-section is kept (display toggles)", fieldsFor({ properties: { a: { type: "boolean", "x-section": "display" }, b: { type: "boolean" } } }).map(f => f.section).join() === "display,");
check("no schema, no field", fieldsFor(undefined).length === 0 && fieldsFor({}).length === 0);

check("select: a number option is returned as a number", eq(readField(byKey.nfft, "256"), { value: 256 }));
check("select: unknown option", readField(byKey.window, "blackman").error !== undefined);
check("select: empty goes back to the default", readField(byKey.nfft, "").unset === true);
check("integer: ok", eq(readField(byKey.rows, "40"), { value: 40 }));
check("integer: not an integer, out of bounds, not a number",
  readField(byKey.rows, "2.5").error && readField(byKey.rows, "0").error && readField(byKey.rows, "101").error && readField(byKey.rows, "abc").error);
check("number: float and empty", eq(readField(byKey.fs, "1000000"), { value: 1000000 }) && readField(byKey.fs, "").unset === true && readField(byKey.fs, "-1").error);
check("boolean", eq(readField(byKey.showQ, true), { value: true }) && eq(readField(byKey.showQ, false), { value: false }));
check("text: empty is unset", readField(byKey.unit, "").unset === true && eq(readField(byKey.unit, "kHz"), { value: "kHz" }));
check("json: parsed, empty is unset, invalid is an error",
  eq(readField(byKey.ideal, "[[1,0],[0,1]]"), { value: [[1, 0], [0, 1]] }) && readField(byKey.ideal, " ").unset === true && readField(byKey.ideal, "[1,").error === "not valid JSON");

check("showValue", showValue(byKey.ideal, [[1, 0]]) === "[[1,0]]" && showValue(byKey.rows, undefined) === "" && showValue(byKey.showQ, undefined) === true && showValue(byKey.rows, 7) === 7);

// editing the layout entry (without touching the original)
const entry = { id: "psd", type: "periodogram", x: 0, y: 0, w: 6, h: 6, source: "tap:tone", props: { nfft: 1024 } };
let e = withProp(entry, "nfft", 256);
check("withProp sets and does not mutate", e.props.nfft === 256 && entry.props.nfft === 1024);
e = withProp(e, "ymin", -80);
check("withProp adds", eq(e.props, { nfft: 256, ymin: -80 }));
e = withProp(withProp(e, "nfft", undefined), "ymin", undefined);
check("withProp removes, and drops an empty props", !("props" in e));
check("withTitle", withTitle(entry, "Spectre").title === "Spectre" && !("title" in withTitle({ ...entry, title: "x" }, "")));

check("withSource keeps the shorthand", eq(withSource(entry, "source", "tap:qpsk").source, "tap:qpsk") && !("sources" in withSource(entry, "source", "tap:qpsk")));
check("withSource removes", !("source" in withSource(entry, "source", "")) && !("sources" in withSource(entry, "source", "")));
const multi = withSource({ type: "graph", x: 0, y: 0, w: 1, h: 1 }, "stats", "task_stats");
check("withSource for another role uses sources", eq(multi.sources, { stats: "task_stats" }) && !("source" in multi));
check("withSource converts the shorthand when a role is added", eq(withSource(entry, "stats", "task_stats").sources, { source: "tap:tone", stats: "task_stats" }));
check("declaredSource", declaredSource(entry, "source") === "tap:tone" && declaredSource(multi, "stats") === "task_stats" && declaredSource(multi, "graph") === "");

const manifest = { type: "periodogram", label: "P", accepts: ["vector", "complex_vector"] };
const sources = [{ id: "tap:tone", type: "complex_vector", label: "tone" }, { id: "tap:v", type: "vector" }, { id: "control:g", type: "control" }];
check("sourceChoices keeps the compatible sources", eq(sourceChoices(manifest, "source", sources).map(c => c.id), ["tap:tone", "tap:v"]));
check("sourceChoices shows the label", sourceChoices(manifest, "source", sources)[0].label === "tap:tone (tone)");
check("sourceChoices of an unknown role", sourceChoices(manifest, "nope", sources).length === 0);

// sliders: linear and logarithmic with 0 at the far left
const refresh = fieldsFor({ properties: { refresh: { type: "integer", minimum: 0, maximum: 5000, default: 0, "x-scale": "log", "x-logMin": 20 },
  rows: { type: "integer", minimum: 1, maximum: 101 }, free: { type: "number" }, name: { type: "string" } } });
const [fr, fl] = refresh;
check("hasSlider needs a number with both bounds", hasSlider(fr) && hasSlider(fl) && !hasSlider(refresh[2]) && !hasSlider(refresh[3]));
check("log slider: far left is 0, then 20 ms, far right is 5000", sliderPosition(fr, 0) === 0 && sliderPosition(fr, 20) === 1 && sliderPosition(fr, 5000) === SLIDER_STEPS);
check("log slider: values", sliderValue(fr, 0) === 0 && sliderValue(fr, 1) === 20 && sliderValue(fr, SLIDER_STEPS) === 5000);
check("log slider: the middle is the geometric middle", Math.abs(sliderValue(fr, 500) - 20 * Math.pow(250, 499 / 999)) < 1);
let ok = true;
for (const v of [0, 20, 33, 100, 250, 1000, 4000, 5000]) { if (Math.abs(sliderValue(fr, sliderPosition(fr, v)) - v) > Math.max(1, v * 0.01)) ok = false; }
check("log slider: value -> position -> value is stable", ok);
check("linear slider", sliderPosition(fl, 1) === 0 && sliderPosition(fl, 101) === SLIDER_STEPS && sliderValue(fl, 500) === 51 && sliderValue(fl, 0) === 1);
check("slider clamps", sliderPosition(fr, 99999) === SLIDER_STEPS && sliderPosition(fr, -5) === 0 && sliderValue(fr, 5000) === 5000 && sliderValue(fr, -3) === 0);
check("field keeps the scale", fr.scale === "log" && fr.logMin === 20 && fl.scale === "linear");

if (failed) throw new Error(failed + " check(s) failed");
print("all passed");
