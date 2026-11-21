// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { carryGraphProps, layoutToSave, newEntry, pinnedEntry, shortcutFor, SHORTCUTS } from "../../spulse/static/sdk/usage-logic.js";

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

// the side column
const withSide = { tabs: [{ title: "A", widgets: [], side: { title: "Debugger", width: 380 } }, { title: "B", widgets: [] }] };
const sideEntries = new Map([["a", { id: "a", type: "graph", x: 0, y: 0, w: 1, h: 4, region: "side" }], ["b", { id: "b", type: "top", x: 0, y: 0, w: 12, h: 4 }]]);
const savedSide = layoutToSave(withSide, sideEntries, new Set(), 0, { side: { width: 420, collapsed: true }, right: { width: 300, collapsed: false } });
check("the side column state is saved with the tab that has one", eq(savedSide.tabs[0].side, { title: "Debugger", width: 420, collapsed: true }));
check("a column nobody uses is not added", savedSide.tabs[0].right === undefined)
check("a widget keeps its region", savedSide.tabs[0].widgets[0].region === "side" && savedSide.tabs[0].widgets[1].region === undefined);
check("another tab is left as it was", eq(savedSide.tabs[1], { title: "B", widgets: [] }));
check("without a side column nothing is added", layoutToSave({ widgets: [] }, new Map([["b", { id: "b", type: "top", x: 0, y: 0, w: 1, h: 1 }]]), new Set(), 0, { side: { width: 380, collapsed: false } }).side === undefined);

// a widget that had nothing to show comes back where it was, and what moved up goes down again
const parkedSave = layoutToSave({ widgets: [] }, new Map([["g", { id: "g", type: "graph", x: 0, y: 0, w: 12, h: 8 }], ["s", { id: "s", type: "x", region: "side", x: 0, y: 0, w: 1, h: 4 }]]),
  new Set(), 0, null, [{ raw: { id: "c", type: "controls", x: 0, y: 0, w: 12, h: 2 }, y: 0, h: 2 }]);
check("the parked widget is back, first", parkedSave.widgets[0].id === "c");
const parkedFloat = layoutToSave({ widgets: [] }, new Map([["r", { id: "r", type: "sequence-control", x: 0, y: 0, w: 7, h: 2, props: { floating: true } }], ["g", { id: "g", type: "graph", x: 0, y: 0, w: 12, h: 8 }]]),
  new Set(), 0, null, [{ raw: { id: "c", type: "controls", x: 0, y: 0, w: 12, h: 2 }, y: 0, h: 2 }]);
check("a floating widget does not move down with the grid", parkedFloat.widgets.find(w => w.id === "r").y === 0 && parkedFloat.widgets.find(w => w.id === "g").y === 2);
check("what was moved up goes down again, a widget of a column does not move", parkedSave.widgets[1].y === 2 && parkedSave.widgets[2].y === 0);

// a floating widget of another tab is saved back in its own tab
const two = { tabs: [{ title: "A", widgets: [{ id: "run", type: "sequence-control", x: 0, y: 0, w: 7, h: 2, props: { floating: true } }] }, { title: "B", widgets: [{ id: "g", type: "graph", x: 0, y: 0, w: 12, h: 4 }] }] };
const shownB = new Map([["g", { id: "g", type: "graph", x: 0, y: 0, w: 12, h: 4 }], ["run", { id: "run", type: "sequence-control", x: 1, y: 0, w: 7, h: 2, props: { floating: false }, home: 0 }]]);
const savedTwo = layoutToSave(two, shownB, new Set(), 1);
check("a widget lent to this tab does not stay in it", savedTwo.tabs[1].widgets.length === 1 && savedTwo.tabs[1].widgets[0].id === "g");
check("... it goes back to its tab, edited, without `home`", eq(savedTwo.tabs[0].widgets[0], { id: "run", type: "sequence-control", x: 1, y: 0, w: 7, h: 2, props: { floating: false } }));

// a new widget
const man = { type: "kpi", size: { w: 3, h: 2 } };
check("a new widget goes under everything at its usual size", eq(newEntry([{ id: "a", x: 0, y: 0, w: 6, h: 4 }, { id: "b", x: 6, y: 1, w: 6, h: 9 }], 12, man), { id: "kpi", type: "kpi", x: 0, y: 10, w: 3, h: 2 }));
check("its id is numbered when taken", newEntry([{ id: "kpi", x: 0, y: 0, w: 3, h: 2 }, { id: "kpi_2", x: 3, y: 0, w: 3, h: 2 }], 12, man).id === "kpi_3");
check("without a size: 6 x 8, within the columns", eq(newEntry([], 4, { type: "t" }), { id: "t", type: "t", x: 0, y: 0, w: 4, h: 8 }));

// the graph keeps its display properties when the tab changes
const tabbed = { tabs: [
  { id: "a", widgets: [{ id: "g", type: "graph", props: { direction: "TB", sockets: false } }] },
  { id: "b", widgets: [{ id: "g2", type: "graph" }, { id: "t", type: "top" }] },
] };
const carried = carryGraphProps(tabbed, 0, 1);
check("graph props follow to the other tab", eq(carried.tabs[1].widgets[0].props, { direction: "TB", sockets: false }));
check("other widgets are untouched", eq(carried.tabs[1].widgets[1], { id: "t", type: "top" }));
check("no graph in the source: unchanged", carryGraphProps(tabbed, 1, 0).tabs[0] === tabbed.tabs[0] || eq(carryGraphProps(tabbed, 1, 0).tabs[0].widgets[0].props, {}));

print(failed ? `${failed} FAILED` : "all passed");
