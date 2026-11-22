// Pure logic of the SPUlse view of the editor (vscode/lib/tree.js): no editor.
// Run: node tests/js/tree_test.js   (see tests/test_js.py)
"use strict";
const { buildTree, formatDuration, formatShare, taskLabel, breakpointName, resolveBreakpointName, matchingBreakpoints, nextBreakpoints, planBreakpointSync, sessionBreakpoints, taskSourceTarget } = require("../../vscode/lib/tree.js");

let failures = 0;
function check(name, cond, extra) {
  if (!cond) { failures++; console.log("FAIL " + name + (extra ? " " + JSON.stringify(extra) : "")); }
}

// durations and shares
check("seconds", formatDuration(1.5) === "1.50 s", formatDuration(1.5));
check("milliseconds", formatDuration(0.0034) === "3.40 ms", formatDuration(0.0034));
check("microseconds", formatDuration(5.6e-5) === "56.0 µs", formatDuration(5.6e-5));
check("nanoseconds", formatDuration(7.8e-8) === "78 ns", formatDuration(7.8e-8));
check("no duration", formatDuration(null) === "" && formatDuration(NaN) === "");
check("share", formatShare(0.31945) === "31.9 %", formatShare(0.31945));
check("no share", formatShare(undefined) === "");
check("task label", taskLabel({ module: "Tone source", name: "generate tone" }) === "Tone source.generate tone");
check("task label without module", taskLabel({ name: "x" }) === "x");

// a sequence like examples/signals.py: two chains and a tap task (1 and 4) inserted by each probe
const graph = {
  tasks: [
    { id: 0, name: "generate tone", module: "Tone source" }, { id: 1, name: "observe", module: "Tap tone" },
    { id: 2, name: "send", module: "Sink_NO" }, { id: 3, name: "generate qpsk", module: "QPSK source" },
    { id: 4, name: "observe", module: "Tap qpsk" }, { id: 5, name: "send", module: "Sink_NO" },
  ],
  probes: [
    { id: "tap:tone", name: "tone", task: 0, socket: "out", tap_task: 1, every: 5, fps: 20, dtype: "float32", elmts: 2048 },
    { id: "tap:qpsk", name: "qpsk", task: 3, socket: "out", tap_task: 4, every: 5, fps: 20, dtype: "float32", elmts: 2048 },
  ],
};
const stats = { tasks: [
  { id: 0, share: 0.3, avg_duration: 3e-5, calls_per_sec: 758.4 }, { id: 1, share: 0.9, avg_duration: 1e-7, calls_per_sec: 758.4 },
  { id: 2, share: 0.01, avg_duration: 4e-8, calls_per_sec: 758.4 }, { id: 3, share: 0.6, avg_duration: 6e-5, calls_per_sec: 758.4 },
  { id: 5, share: 0.02, avg_duration: 5e-8, calls_per_sec: 758.4 },
] };
const breakpoints = [
  { id: 1, task: 0, when: "before", condition: "frame > 3", enabled: true, hits: 0, error: null },
  { id: 2, task: 2, when: "after", condition: "", enabled: false, hits: 1, error: null },
  { id: 3, task: 3, when: "after", condition: "x[10] > 0", enabled: true, hits: 4, error: "index out of range" },
];

const tree = buildTree({ graph, stats, breakpoints, taps: [{ name: "tone", enabled: true }, { name: "qpsk", enabled: false }] });
const [tasks, bps, probes] = tree;
check("three groups", tree.map((g) => g.id).join() === "tasks,breakpoints,probes", tree.map((g) => g.id));

check("tap tasks are hidden", !tasks.children.some((n) => n.label.startsWith("Tap ")), tasks.children.map((n) => n.label));
check("four tasks", tasks.children.length === 4 && tasks.description === "4", tasks.description);
check("tasks carry their id for the actions", tasks.children.every((n) => n.kind === "task" && n.contextValue === "task" && typeof n.taskId === "number"));
check("heaviest first", tasks.children.map((n) => n.id).join() === "task:3,task:0,task:5,task:2", tasks.children.map((n) => n.id));
check("share, duration and breakpoint shown", tasks.children[0].description === "#3 · 60.0 % · 60.0 µs · ● after", tasks.children[0].description);
check("a breakpoint before", tasks.children[1].description.endsWith("· ● before"), tasks.children[1].description);
check("a disabled breakpoint is hollow", tasks.children[3].description.endsWith("· ○ after"), tasks.children[3].description);
check("no breakpoint, no mark", !tasks.children[2].description.includes("●") && !tasks.children[2].description.includes("○"), tasks.children[2].description);
check("tooltip", tasks.children[0].tooltip.includes("#3 QPSK source.generate qpsk") && tasks.children[0].tooltip.includes("758 calls/s"), tasks.children[0].tooltip);

check("breakpoint before", bps.children[0].label === "before Tone source.generate tone", bps.children[0].label);
check("condition and hits", bps.children[0].description === "frame > 3 · 0 hits", bps.children[0].description);
check("breakpoint nodes carry what an action needs", bps.children[0].kind === "breakpoint" && bps.children[0].taskId === 0 && bps.children[0].when === "before" && bps.children[0].enabled === true && bps.children[0].contextValue === "breakpoint", bps.children[0]);
check("disabled", bps.children[1].icon === "debug-breakpoint-disabled" && bps.children[1].description === "disabled · 1 hit", bps.children[1]);
check("after has no prefix", bps.children[1].label === "Sink_NO.send", bps.children[1].label);
check("error shown", bps.children[2].icon === "error" && bps.children[2].description === "error: index out of range", bps.children[2]);

check("probes", probes.children.map((n) => n.label).join() === "tone,qpsk");
check("live probe", probes.children[0].description === "task #0 · out · live" && probes.children[0].icon === "eye", probes.children[0]);
check("idle probe", probes.children[1].description === "task #3 · out" && probes.children[1].icon === "eye-closed", probes.children[1]);

// names of function breakpoints: "Module.task", "#id" when two tasks share a name; the same reading as the debug adapter
check("unique name", breakpointName(graph, 0, "after") === "Tone source.generate tone" && breakpointName(graph, 0, "before") === "before Tone source.generate tone");
check("shared name uses the number", breakpointName(graph, 2, "after") === "#2" && breakpointName(graph, 5, "before") === "before #5", [breakpointName(graph, 2, "after"), breakpointName(graph, 5, "before")]);
check("unknown task", breakpointName(graph, 99, "after") === null && breakpointName(graph, 1, "after") === null);   // 1 is the task of a probe
const r1 = resolveBreakpointName(graph, "before generate tone");
check("short name", r1 && r1.task === 0 && r1.when === "before", r1);
check("number", resolveBreakpointName(graph, " #5 ").task === 5 && resolveBreakpointName(graph, "after #5").when === "after");
check("ambiguous or unknown names are refused", resolveBreakpointName(graph, "Sink_NO.send") === null && resolveBreakpointName(graph, "nope") === null && resolveBreakpointName(graph, "#42") === null);
check("the name given matches back", [[0, "before"], [0, "after"], [2, "after"], [5, "before"]].every(([t, w]) => { const r = resolveBreakpointName(graph, breakpointName(graph, t, w)); return r && r.task === t && r.when === w; }));
check("matching function breakpoints", matchingBreakpoints(graph, ["x", "before generate tone", "before Tone source.generate tone", "generate tone", "#2"], 0, "before").join() === "1,2", matchingBreakpoints(graph, ["x", "before generate tone", "before Tone source.generate tone", "generate tone", "#2"], 0, "before"));

// without a debug session: the list to send to the monitor
const cur = [{ id: 4, task: 0, when: "before", socket: null, condition: "frame > 3", enabled: true, hits: 7 }, { id: 5, task: 2, when: "after", socket: 1, condition: "", enabled: false }];
let nb = nextBreakpoints(cur, { type: "toggle", task: 3, when: "before" });
check("toggle adds", nb.length === 3 && nb[2].task === 3 && nb[2].when === "before" && nb[2].enabled === true && nb[2].id === undefined, nb);
check("the others are sent back with their ids and conditions", nb[0].id === 4 && nb[0].condition === "frame > 3" && nb[1].socket === 1 && nb[1].enabled === false && nb[0].hits === undefined, nb);
nb = nextBreakpoints(cur, { type: "toggle", task: 0, when: "before" });
check("toggle removes", nb.length === 1 && nb[0].id === 5, nb);
nb = nextBreakpoints(cur, { type: "toggle", task: 0, when: "after" });
check("another moment on the same task is another breakpoint", nb.length === 3, nb);
check("remove", nextBreakpoints(cur, { type: "remove", id: 5 }).map((b) => b.id).join() === "4");
nb = nextBreakpoints(cur, { type: "enable", id: 5 });
check("enable flips", nb[1].enabled === true && nb[0].enabled === true, nb);
check("enable flips back", nextBreakpoints(nb, { type: "enable", id: 5 })[1].enabled === false);
check("nothing to start from", nextBreakpoints(null, { type: "toggle", task: 0, when: "after" }).length === 1);
check("the input is not changed", cur.length === 2 && cur[1].enabled === false && cur[0].hits === 7);

// the monitor changed behind the editor's back: what to do to the editor's function breakpoints
const srv = (task, when, condition = "", enabled = true) => ({ task, when, condition, enabled });
const fb = (functionName, condition = "", enabled = true) => ({ functionName, condition, enabled });
let plan = planBreakpointSync(graph, [srv(2, "after")], [fb("before #2")]);
check("before became after on the page: the editor follows", plan.remove.join() === "0" && plan.add.length === 1 && plan.add[0].name === "#2", plan);
plan = planBreakpointSync(graph, [srv(0, "before", "frame > 3"), srv(2, "after")], [fb("before generate tone", "frame > 3"), fb("#2")]);
check("they agree under other spellings: nothing to do", plan.remove.length === 0 && plan.add.length === 0, plan);
plan = planBreakpointSync(graph, [], [fb("before #5"), fb("Tone source.generate tone")]);
check("removed on the page: removed in the editor", plan.remove.join() === "0,1" && plan.add.length === 0, plan);
plan = planBreakpointSync(graph, [srv(3, "before", "x[0] == 0")], []);
check("added on the page: added in the editor, with its condition", plan.add.length === 1 && plan.add[0].name === "before QPSK source.generate qpsk" && plan.add[0].condition === "x[0] == 0", plan);
plan = planBreakpointSync(graph, [srv(0, "before", "frame > 3")], [fb("before generate tone", "frame > 5")]);
check("a condition changed on the page", plan.remove.join() === "0" && plan.add[0].condition === "frame > 3", plan);
plan = planBreakpointSync(graph, [srv(0, "after")], [fb("generate tone", "", false)]);
check("a disabled editor breakpoint is left alone and does not count", plan.remove.length === 0 && plan.add.length === 1, plan);
plan = planBreakpointSync(graph, [srv(0, "after", "", false)], []);
check("a disabled breakpoint of the monitor is not copied", plan.add.length === 0 && plan.remove.length === 0, plan);
plan = planBreakpointSync(graph, [srv(0, "after")], [fb("Sink_NO.send"), fb("nope")]);
check("a name for no single task (the editor shows it unverified) is left alone", plan.remove.length === 0 && plan.add.length === 1, plan);
plan = planBreakpointSync(graph, [srv(0, "after"), srv(0, "after")], [fb("generate tone")]);
check("two equal breakpoints count twice", plan.remove.length === 0 && plan.add.length === 1, plan);
check("nothing at all", JSON.stringify(planBreakpointSync(graph, null, null)) === '{"remove":[],"add":[]}');

// at the end of a session: the function breakpoints of the editor that belong to it
const names = ["before generate tone", "Sink_NO.send", "#5", "after #42", "main", "std::vector<int>::push_back", "Tone source.generate tone", ""];
check("the ones that name a task, even a shared name", sessionBreakpoints(graph, names).join() === "0,1,2,6", sessionBreakpoints(graph, names));
check("nothing without a graph or names", sessionBreakpoints(graph, null).length === 0 && sessionBreakpoints({ tasks: [] }, ["x"]).length === 0);

// paused: nothing ran in the last window (every share is 0), the whole run decides
const pausedStats = { tasks: [
  { id: 0, share: 0, total_duration: 3, avg_duration: 3e-5, calls_per_sec: 0 }, { id: 1, share: 0, total_duration: 9, avg_duration: 1e-7, calls_per_sec: 0 },
  { id: 2, share: 0, total_duration: 1, avg_duration: 4e-8, calls_per_sec: 0 }, { id: 3, share: 0, total_duration: 6, avg_duration: 6e-5, calls_per_sec: 0 },
  { id: 5, share: 0, total_duration: 0, avg_duration: 5e-8, calls_per_sec: 0 },
] };
const paused = buildTree({ graph, stats: pausedStats, breakpoints: [], taps: [] })[0].children;
check("paused: whole run shares, tap task left out of the total", paused[0].id === "task:3" && paused[0].description.startsWith("#3 · 60.0 %"), paused[0]);
check("paused: says so", paused[0].tooltip.includes("(whole run)"), paused[0].tooltip);
check("running: says last window", tasks.children[0].tooltip.includes("(last window)"), tasks.children[0].tooltip);

// before the first sample, no tap answer, no breakpoint: groups exist and nothing throws
const early = buildTree({ graph, stats: null, breakpoints: [], taps: null });
check("no stats: graph order", early[0].children.map((n) => n.id).join() === "task:0,task:2,task:3,task:5", early[0].children.map((n) => n.id));
check("no stats: only the id", early[0].children[0].description === "#0", early[0].children[0].description);
check("empty group is not expanded", early[1].children.length === 0 && early[1].expanded === false);
check("probes without taps answer", early[2].children.every((n) => n.icon === "eye-closed"));
check("no graph: nothing", buildTree({ graph: null }).length === 0);
check("breakpoint on an unknown task", buildTree({ graph, breakpoints: [{ id: 9, task: 42, when: "after", enabled: true, hits: 0 }] })[1].children[0].label === "#42");

// the code of a task
const isFile = (p) => p === "/w/a.py" || p === "/w/src/gen.py";
const join = (a, b) => a + "/" + b;
const py = { kind: "python", file: "/w/a.py", line: 12, name: "generate" };
check("source: absolute file", JSON.stringify(taskSourceTarget(py, ["/w"], isFile, join)) === '{"file":"/w/a.py","line":12,"name":"generate"}', taskSourceTarget(py, ["/w"], isFile, join));
check("source: relative to a folder", taskSourceTarget({ ...py, file: "src/gen.py" }, ["/x", "/w"], isFile, join).file === "/w/src/gen.py");
check("source: windows path is absolute", taskSourceTarget({ ...py, file: "C:\\w\\a.py" }, ["/w"], () => true, join).file === "C:\\w\\a.py");
check("source: a file that is not there", /cannot be opened/.test(taskSourceTarget({ ...py, file: "<stdin>" }, ["/w"], isFile, join).error));
check("source: native task says why", taskSourceTarget({ error: "Sink_NO.send: native code" }, ["/w"], isFile, join).error === "Sink_NO.send: native code");
check("source: no answer", taskSourceTarget(null, [], isFile, join).error === "no answer from SPUlse");
check("source: a line is at least 1", taskSourceTarget({ ...py, line: 0 }, ["/w"], isFile, join).line === 1);

console.log(failures ? failures + " FAILED" : "all passed");
process.exit(failures ? 1 : 0);
