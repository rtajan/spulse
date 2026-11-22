// Pure logic of the SPUlse view of the editor (vscode/lib/tree.js): no editor.
// Run: node tests/js/tree_test.js   (see tests/test_js.py)
"use strict";
const { buildTree, formatDuration, formatShare, taskLabel } = require("../../vscode/lib/tree.js");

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
check("heaviest first", tasks.children.map((n) => n.id).join() === "task:3,task:0,task:5,task:2", tasks.children.map((n) => n.id));
check("share and duration shown", tasks.children[0].description === "#3 · 60.0 % · 60.0 µs", tasks.children[0].description);
check("tooltip", tasks.children[0].tooltip.includes("#3 QPSK source.generate qpsk") && tasks.children[0].tooltip.includes("758 calls/s"), tasks.children[0].tooltip);

check("breakpoint before", bps.children[0].label === "before Tone source.generate tone", bps.children[0].label);
check("condition and hits", bps.children[0].description === "frame > 3 · 0 hits", bps.children[0].description);
check("disabled", bps.children[1].icon === "debug-breakpoint-disabled" && bps.children[1].description === "disabled · 1 hit", bps.children[1]);
check("after has no prefix", bps.children[1].label === "Sink_NO.send", bps.children[1].label);
check("error shown", bps.children[2].icon === "error" && bps.children[2].description === "error: index out of range", bps.children[2]);

check("probes", probes.children.map((n) => n.label).join() === "tone,qpsk");
check("live probe", probes.children[0].description === "task #0 · out · live" && probes.children[0].icon === "eye", probes.children[0]);
check("idle probe", probes.children[1].description === "task #3 · out" && probes.children[1].icon === "eye-closed", probes.children[1]);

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

console.log(failures ? failures + " FAILED" : "all passed");
process.exit(failures ? 1 : 0);
