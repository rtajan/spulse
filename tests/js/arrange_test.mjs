// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { arrange, borders, clampRect, dragRect, moveBorder, overlaps, resizeCorner } from "../../spulse/static/sdk/arrange.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

check("clamp: inside the grid", eq(clampRect({ x: 10, y: -3, w: 5, h: 0 }, 12), { x: 7, y: 0, w: 5, h: 1 }));
check("clamp: wider than the grid", eq(clampRect({ x: 3, y: 1, w: 20, h: 2 }, 12), { x: 0, y: 1, w: 12, h: 2 }));
check("overlaps", overlaps({ x: 0, y: 0, w: 4, h: 2 }, { x: 3, y: 1, w: 4, h: 2 }));
check("touching is not overlapping", !overlaps({ x: 0, y: 0, w: 4, h: 2 }, { x: 4, y: 0, w: 4, h: 2 }) && !overlaps({ x: 0, y: 0, w: 4, h: 2 }, { x: 0, y: 2, w: 4, h: 2 }));

const page = () => [
  { id: "a", x: 0, y: 0, w: 6, h: 4 },
  { id: "b", x: 6, y: 0, w: 6, h: 4 },
  { id: "c", x: 0, y: 4, w: 12, h: 4 },
];
check("no change: nothing returned", eq(arrange(page(), "a", { x: 0, y: 0, w: 6, h: 4 }, 12), {}));
check("free move: only the moved widget changes", eq(arrange([{ id: "a", x: 0, y: 0, w: 2, h: 2 }], "a", { x: 5, y: 3, w: 2, h: 2 }, 12), { a: { x: 5, y: 3, w: 2, h: 2 } }));
const pushed = arrange(page(), "a", { x: 3, y: 0, w: 6, h: 4 }, 12);
check("landing on b pushes b under a", eq(pushed.b, { x: 6, y: 4, w: 6, h: 4 }));
check("... and the push goes on to c", eq(pushed.c, { x: 0, y: 8, w: 12, h: 4 }));
check("the moved widget is reported", eq(pushed.a, { x: 3, y: 0, w: 6, h: 4 }));
const grown = arrange(page(), "a", { x: 0, y: 0, w: 6, h: 6 }, 12);
check("growing a pushes c only", eq(Object.keys(grown).sort(), ["a", "c"]) && grown.c.y === 6);

// the result never overlaps and stays in the grid
const all = page().map(r => ({ ...r, ...(pushed[r.id] || {}) }));
let clean = true;
for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) if (overlaps(all[i], all[j])) clean = false;
check("no overlap after a push", clean && all.every(r => r.x >= 0 && r.x + r.w <= 12));

check("move by pointer", eq(dragRect({ x: 2, y: 3, w: 4, h: 5 }, 105, -45, 100, 50, "move"), { x: 3, y: 2, w: 4, h: 5 }));
check("resize by pointer", eq(dragRect({ x: 2, y: 3, w: 4, h: 5 }, 210, 60, 100, 50, "resize"), { x: 2, y: 3, w: 6, h: 6 }));
check("resize below one cell is clamped", eq(clampRect(dragRect({ x: 0, y: 0, w: 2, h: 2 }, -500, -500, 100, 50, "resize"), 12), { x: 0, y: 0, w: 1, h: 1 }));


// borders
const col = () => [
  { id: "graph", x: 0, y: 2, w: 7, h: 24 },
  { id: "list", x: 7, y: 2, w: 5, h: 7 },
  { id: "values", x: 7, y: 9, w: 5, h: 11 },
  { id: "bp", x: 7, y: 20, w: 5, h: 6 },
  { id: "bar", x: 0, y: 0, w: 12, h: 2 },
];
const bs = borders(col());
const hb = bs.filter(b => b.kind === "h" && b.at === 9)[0], vb = bs.filter(b => b.kind === "v" && b.at === 7)[0];
check("a border between two stacked widgets", hb && eq(hb.a, ["list"]) && eq(hb.b, ["values"]) && hb.from === 7 && hb.to === 12);
check("the border between the columns joins the whole column", vb && eq(vb.a, ["graph"]) && eq([...vb.b].sort(), ["bp", "list", "values"]));
check("a full-width bar has a border with what starts under it", bs.some(b => b.kind === "h" && b.at === 2 && eq(b.a, ["bar"]) && eq([...b.b].sort(), ["graph", "list"])));
const down = moveBorder(col(), hb, 2);
check("dragging a border down: the upper grows, the lower shrinks and follows", eq(down.list, { x: 7, y: 2, w: 5, h: 9 }) && eq(down.values, { x: 7, y: 11, w: 5, h: 9 }) && Object.keys(down).length === 2);
check("a widget keeps one cell", moveBorder(col(), hb, 50).values.h === 1 && moveBorder(col(), hb, -50).list.h === 1);
const wide = moveBorder(col(), vb, -2);
check("dragging the border of a column resizes all of it", eq(wide.graph, { x: 0, y: 2, w: 5, h: 24 }) && wide.list.x === 5 && wide.list.w === 7 && wide.bp.x === 5 && wide.values.w === 7 && !wide.bar);
check("a border moved by zero changes nothing", eq(moveBorder(col(), hb, 0), {}));

// the corner: what is below adapts
const corner = resizeCorner(col(), "list", { x: 7, y: 2, w: 5, h: 9 }, 12);
check("growing a widget takes the rows of the one below", eq(corner.list, { x: 7, y: 2, w: 5, h: 9 }) && eq(corner.values, { x: 7, y: 11, w: 5, h: 9 }) && !corner.bp);
check("shrinking it gives them", eq(resizeCorner(col(), "list", { x: 7, y: 2, w: 5, h: 4 }, 12).values, { x: 7, y: 6, w: 5, h: 14 }));
check("the one below keeps one cell", resizeCorner(col(), "list", { x: 7, y: 2, w: 5, h: 40 }, 12).values.h === 1);
const free = resizeCorner([{ id: "a", x: 0, y: 0, w: 4, h: 4 }], "a", { x: 0, y: 0, w: 6, h: 7 }, 12);
check("with nothing below, it grows", eq(free.a, { x: 0, y: 0, w: 6, h: 7 }));
const wider = resizeCorner(col(), "graph", { x: 0, y: 2, w: 9, h: 24 }, 12);
check("wider: what is in the way is pushed down", wider.graph.w === 9 && wider.list.y >= 26);

print(failed ? `${failed} FAILED` : "all passed");
