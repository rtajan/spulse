// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { layoutToSave, pinnedEntry, shortcutFor, SHORTCUTS } from "../../spulse/static/sdk/usage-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// saving: the widgets as they are, without the ids the engine generated
const layout = { version: 1, title: "T", grid: { cols: 12 }, widgets: [] };
const entries = new Map([
  ["graph", { id: "graph", type: "graph", x: 0, y: 0, w: 6, h: 4 }],
  ["w1", { id: "w1", type: "kpi", x: 6, y: 0, w: 3, h: 2, source: "scalar:a", title: "edited" }],
]);
const saved = layoutToSave(layout, entries, new Set(["w1"]));
check("save keeps the page fields", saved.title === "T" && eq(saved.grid, { cols: 12 }));
check("save keeps the given ids, drops the generated ones", saved.widgets[0].id === "graph" && !("id" in saved.widgets[1]));
check("save keeps the edits", saved.widgets[1].title === "edited");

// pinning: under everything, at the left, a unique id
const pinned = pinnedEntry(entries.values(), 12, { type: "periodogram", source: "tap:iq raw", title: "iq raw" });
check("pinned under the lowest widget", pinned.y === 4 && pinned.x === 0 && pinned.w === 6 && pinned.h === 7);
check("pinned id follows the schema", /^[A-Za-z][A-Za-z0-9_-]*$/.test(pinned.id) && pinned.id === "pin_iq_raw");
check("pinned source and viewer", pinned.source === "tap:iq raw" && pinned.type === "periodogram" && pinned.title === "iq raw");
const again = pinnedEntry([...entries.values(), pinned], 12, { type: "iq-time", source: "tap:iq raw", title: "iq raw" });
check("pinning twice gives another id, below", again.id === "pin_iq_raw_2" && again.y === 11);
check("pinned keeps the settings of the panel", eq(pinnedEntry([], 12, { type: "periodogram", source: "tap:x", props: { nfft: 256 } }).props, { nfft: 256 }) && !("props" in pinned));
check("pinned in a narrow grid", pinnedEntry([], 4, { type: "iq-time", source: "tap:x" }).w === 4);

// keyboard
const key = (k, extra = {}) => ({ key: k, target: { tagName: extra.tag || "BODY", getAttribute: () => extra.role || null }, shiftKey: !!extra.shift, ...extra });
check("space toggles", shortcutFor(key(" ")) === "toggle");
check("arrow steps a task, shift+arrow the frame", shortcutFor(key("ArrowRight")) === "step-task" && shortcutFor(key("ArrowRight", { shift: true })) === "step-frame");
check("N runs N frames", shortcutFor(key("n")) === "run-n" && shortcutFor(key("N")) === "run-n");
check("? helps", shortcutFor(key("?")) === "help");
check("typing in a field is not a shortcut", shortcutFor(key(" ", { tag: "INPUT" })) === null && shortcutFor(key("n", { tag: "TEXTAREA" })) === null);
check("a focused button keeps space and enter", shortcutFor(key(" ", { tag: "BUTTON" })) === null && shortcutFor(key(" ", { role: "button" })) === null);
check("a button that kept the focus after a click does not take space", shortcutFor(key(" ", { tag: "BUTTON" }), true) === "toggle");
check("with ctrl, cmd or alt: not a shortcut", shortcutFor(key("n", { metaKey: true })) === null && shortcutFor(key("ArrowRight", { ctrlKey: true })) === null);
check("the help lists every shortcut", SHORTCUTS.length === 5);

print(failed ? `${failed} FAILED` : "all passed");
