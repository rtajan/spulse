// Run with JavaScriptCore (jsc -m) by tests/test_js.py; prints one "ok"/"FAIL" line per check.
import { manifestRoles, checkManifest, resolveSources, applyProps, gridPlacement, effectiveRefresh } from "../../spulse/static/sdk/logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
check("refresh: own wins", effectiveRefresh(200, 500) === 200);
check("refresh: an explicit 0 means every frame, whatever the page says", effectiveRefresh(0, 500) === 0);
check("refresh: unset follows the page", effectiveRefresh(undefined, 500) === 500 && effectiveRefresh(null, 500) === 500);
check("refresh: nothing anywhere is every frame", effectiveRefresh(undefined, undefined) === 0 && effectiveRefresh(null, null) === 0);
check("refresh: nonsense counts as not given", effectiveRefresh("fast", "slow") === 0 && effectiveRefresh(-5, 300) === 300 && effectiveRefresh(NaN, 300) === 300);
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const SOURCES = [
  { id: "graph", type: "graph" }, { id: "task_stats", type: "task_stats" },
  { id: "scalar:a", type: "scalar" }, { id: "scalar:b", type: "scalar" }, { id: "control:g", type: "control" },
];
const kpi = { type: "kpi", label: "KPI", accepts: ["scalar"] };
const graph = { type: "graph", label: "G", sources: { graph: { accepts: ["graph"] }, stats: { accepts: ["task_stats"], required: false } } };

check("roles: accepts -> role source", eq(manifestRoles(kpi), { source: { accepts: ["scalar"], required: true, label: "source" } }));
check("roles: sources keep required false", manifestRoles(graph).stats.required === false);
check("roles: none", eq(manifestRoles({ type: "x", label: "x" }), {}));

check("manifest ok", checkManifest(kpi).length === 0);
check("manifest: bad type name", checkManifest({ type: "Bad Name", label: "x" }).length > 0);
check("manifest: future apiVersion", checkManifest({ ...kpi, apiVersion: 2 }).length > 0);
check("manifest: accepts + sources", checkManifest({ ...kpi, sources: {} }).length > 0);
check("manifest: unknown source type", checkManifest({ ...kpi, accepts: ["nope"] }).length > 0);

let r = resolveSources({ source: "scalar:a" }, kpi, SOURCES);
check("resolve: explicit", eq(r, { bindings: { source: "scalar:a" }, errors: [] }));
r = resolveSources({}, kpi, SOURCES);
check("resolve: ambiguous omitted source is an error", r.errors.length === 1 && r.errors[0].includes("several") && eq(r.bindings, {}));
r = resolveSources({}, graph, SOURCES);
check("resolve: unique omitted sources are taken", eq(r, { bindings: { graph: "graph", stats: "task_stats" }, errors: [] }));
r = resolveSources({ source: "control:g" }, kpi, SOURCES);
check("resolve: incompatible type", r.errors.length === 1 && r.errors[0].includes("control") && eq(r.bindings, {}));
r = resolveSources({ source: "scalar:zzz" }, kpi, SOURCES);
check("resolve: unknown source", r.errors[0].includes("unknown source"));
r = resolveSources({ sources: { nope: "graph" } }, graph, SOURCES);
check("resolve: unknown role", r.errors.some(e => e.includes("unknown source role")));
r = resolveSources({}, kpi, SOURCES.filter(s => s.type !== "scalar"));
check("resolve: no candidate", r.errors[0].includes("no source of type scalar"));
r = resolveSources({}, graph, SOURCES.filter(s => s.type !== "task_stats"));
check("resolve: optional role may stay unbound", eq(r, { bindings: { graph: "graph" }, errors: [] }));

const TAPS = [{ id: "tap:wave", type: "vector" }, { id: "tap:Tone.out", type: "vector", auto: true },
  { id: "tap:Mix.out", type: "vector", auto: true }, { id: "debug:socket", type: "vector" }];
const signal = { type: "periodogram", label: "P", accepts: ["vector", "complex_vector"] };
r = resolveSources({}, signal, [...SOURCES, ...TAPS]);
check("resolve: the tap the script declares wins over the automatic ones and the debugger's", eq(r, { bindings: { source: "tap:wave" }, errors: [] }));
r = resolveSources({}, signal, [...SOURCES, ...TAPS.filter(s => s.auto)]);
check("resolve: several automatic taps stay ambiguous, without the debugger's", r.errors[0].includes("tap:Tone.out, tap:Mix.out") && !r.errors[0].includes("debug:"));
r = resolveSources({}, signal, [...SOURCES, TAPS[0], { id: "tap:other", type: "vector" }]);
check("resolve: two taps of the script stay ambiguous", r.errors[0].includes("several") && r.errors[0].includes("tap:wave, tap:other"));
r = resolveSources({ source: "debug:socket" }, signal, [...SOURCES, ...TAPS]);
check("resolve: a source named in the layout is taken even if internal", eq(r, { bindings: { source: "debug:socket" }, errors: [] }));

const seqWidget = { type: "sequence-control", label: "S", sources: {
  state: { accepts: ["control"], default: "control:sequence" },
  reset: { accepts: ["control"], default: "control:sequence_reset", required: false } } };
const withSeq = [...SOURCES, { id: "control:sequence", type: "control" }, { id: "control:sequence_reset", type: "control" }];
r = resolveSources({}, seqWidget, withSeq);
check("resolve: default sources are used", eq(r, { bindings: { state: "control:sequence", reset: "control:sequence_reset" }, errors: [] }));
r = resolveSources({ sources: { state: "control:g" } }, seqWidget, withSeq);
check("resolve: the layout overrides a default", r.bindings.state === "control:g");
r = resolveSources({}, seqWidget, SOURCES);
check("resolve: missing default of a required role is explained", r.errors.length === 1 && r.errors[0].includes("not declared") && eq(r.bindings, {}));
r = resolveSources({ sources: { state: "control:sequence" } }, seqWidget, [...SOURCES, { id: "control:sequence", type: "control" }]);
check("resolve: missing default of an optional role is silent", eq(r, { bindings: { state: "control:sequence" }, errors: [] }));

const schema = { type: "object", properties: {
  unit: { type: "string", default: "" }, digits: { type: "integer", minimum: 0, maximum: 6, default: 1 },
  mode: { type: "string", enum: ["a", "b"] }, on: { type: "boolean" } } };
check("props: defaults", eq(applyProps(schema, {}).props, { unit: "", digits: 1 }));
check("props: kept", eq(applyProps(schema, { digits: 3, mode: "a" }).props, { unit: "", digits: 3, mode: "a" }));
check("props: unknown", applyProps(schema, { x: 1 }).errors.length === 1);
check("props: type", applyProps(schema, { digits: 1.5 }).errors.length === 1);
check("props: min and max", applyProps(schema, { digits: -1 }).errors.length === 1 && applyProps(schema, { digits: 9 }).errors.length === 1);
check("props: enum", applyProps(schema, { mode: "c" }).errors.length === 1);
check("props: wrong value falls back on the default", applyProps(schema, { digits: 9 }).props.digits === undefined);
check("props: no schema", applyProps(undefined, {}).errors.length === 0);

check("grid placement", eq(gridPlacement({ x: 2, y: 0, w: 3, h: 4 }), { gridColumn: "3 / span 3", gridRow: "1 / span 4" }));

if (failed) throw new Error(failed + " check(s) failed");
print("all passed");
