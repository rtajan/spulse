// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { flowValues, pushFlow } from "../../spulse/static/sdk/flow-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }

const snap = { buffers: [{ stages: [0, 1], size: 2048, level: 512 }, { stages: [1, 2], size: null, level: 3 }],
  tasks: [{ id: 3, stopped: 0 }, { id: 4, stopped: 2, stopped_per_sec: 1, stopped_ratio: 1e-5 }, { id: 7, stopped: 100, stopped_per_sec: 36000, stopped_ratio: 0.97 }, { id: 9 }] };
const b = flowValues(snap, "buffers");
check("buffers in % of their size, the level when the size is unknown", b["buffer 0→1"] === 25 && b["buffer 1→2"] === 3);
check("stopped: only the tasks that stopped frames", JSON.stringify(flowValues(snap, "stopped")) === '{"#7":36000}');
check("ratio in %", Math.abs(flowValues(snap, "ratio")["#7"] - 97) < 1e-9);
const s = new Map();
pushFlow(s, snap, "buffers", 0, 10);
pushFlow(s, { buffers: [{ stages: [1, 2], size: 4, level: 2 }] }, "buffers", 5, 10);
check("a series keeps its order", s.get("buffer 0→1").order === 0 && s.get("buffer 1→2").order === 1 && s.get("buffer 1→2").points.length === 2);
pushFlow(s, { buffers: [{ stages: [1, 2], size: 4, level: 4 }] }, "buffers", 12, 10);
check("points older than the window go, then the series", !s.has("buffer 0→1") && s.get("buffer 1→2").points.length === 2);
pushFlow(s, { buffers: [{ stages: [2, 3], size: 4, level: 1 }] }, "buffers", 13, 10);
check("a new series takes the next order, not a freed one", s.get("buffer 2→3").order === 2);

print(failed ? `${failed} failed` : "all passed");
