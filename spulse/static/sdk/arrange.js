/**
 * Moving and resizing widgets on the grid: the logic, without DOM (tested by tests/js/arrange_test.mjs).
 * `rects` is a list of `{id, x, y, w, h}` in grid cells.
 */

/** A rectangle kept inside the grid: at least one cell, never wider than `cols`, never left of 0 or above 0. */
export function clampRect(r, cols) {
  const w = Math.max(1, Math.min(Math.round(r.w), cols));
  const h = Math.max(1, Math.round(r.h));
  const x = Math.max(0, Math.min(Math.round(r.x), cols - w));
  const y = Math.max(0, Math.round(r.y));
  return { x, y, w, h };
}

/** Whether two rectangles share at least one cell (touching is not overlapping). */
export function overlaps(a, b) {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

/**
 * Put widget `id` at `rect` (clamped to the grid). The widgets it lands on are pushed down, just enough to stop
 * overlapping, in reading order, so the others keep their relative layout. Returns `{id: {x, y, w, h}}` for the
 * widgets whose rectangle changed, the moved one included; `{}` when nothing changes.
 */
export function arrange(rects, id, rect, cols) {
  const moved = { id, ...clampRect(rect, cols) };
  const fixed = [moved];
  const others = rects.filter(r => r.id !== id).sort((a, b) => a.y - b.y || a.x - b.x);
  for (const r of others) {
    const next = { ...r };
    for (let hit = fixed.find(f => overlaps(f, next)); hit; hit = fixed.find(f => overlaps(f, next))) next.y = hit.y + hit.h;
    fixed.push(next);
  }
  const before = new Map(rects.map(r => [r.id, r]));
  const changed = {};
  for (const f of fixed) {
    const b = before.get(f.id);
    if (!b || b.x !== f.x || b.y !== f.y || b.w !== f.w || b.h !== f.h) changed[f.id] = { x: f.x, y: f.y, w: f.w, h: f.h };
  }
  return changed;
}

/**
 * The cell a pointer movement leads to. `start` is the rectangle when the gesture began, `dx` / `dy` the movement in
 * pixels, `stepX` / `stepY` the size of a cell plus the gap. `mode` is "move" or "resize" (the bottom-right corner).
 */
export function dragRect(start, dx, dy, stepX, stepY, mode) {
  const cx = Math.round(dx / stepX), cy = Math.round(dy / stepY);
  return mode === "resize"
    ? { x: start.x, y: start.y, w: start.w + cx, h: start.h + cy }
    : { x: start.x + cx, y: start.y + cy, w: start.w, h: start.h };
}

// --- borders between widgets ---------------------------------------------------------------------------------------

const AXES = {
  // "h": a horizontal border (between widgets stacked in a column), moved up or down; "v": a vertical border (between columns)
  h: { pos: "y", size: "h", cross: "x", crossSize: "w" },
  v: { pos: "x", size: "w", cross: "y", crossSize: "h" },
};
const span = (r, a) => [r[a.cross], r[a.cross] + r[a.crossSize]];
const touch = (a, b) => Math.min(a[1], b[1]) > Math.max(a[0], b[0]);

/**
 * Every border where widgets end on one side and start on the other. `kind` is "h" or "v", `at` the line in cells (a
 * row or column index), `a` the ids ending there (above or left of it), `b` the ids starting there, `from` / `to` the
 * extent of the border along the other axis. Widgets that touch along the same border are one border (a whole column
 * is moved by dragging any part of its border); a gap in the chain makes two.
 */
export function borders(rects) {
  const out = [];
  for (const kind of ["h", "v"]) {
    const ax = AXES[kind];
    const lines = new Map();
    for (const r of rects) {
      for (const at of [r[ax.pos] + r[ax.size], r[ax.pos]]) {
        if (!lines.has(at)) lines.set(at, []);
      }
    }
    for (const [at, _] of lines) {
      const ends = rects.filter(r => r[ax.pos] + r[ax.size] === at), starts = rects.filter(r => r[ax.pos] === at);
      // union-find over the widgets of both sides that touch each other
      const nodes = [...ends.map(r => ({ r, side: "a" })), ...starts.map(r => ({ r, side: "b" }))];
      const parent = nodes.map((_, i) => i);
      const find = i => (parent[i] === i ? i : (parent[i] = find(parent[i])));
      for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
        if (nodes[i].side !== nodes[j].side && touch(span(nodes[i].r, ax), span(nodes[j].r, ax))) parent[find(i)] = find(j);
      }
      const groups = new Map();
      nodes.forEach((n, i) => { const k = find(i); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(n); });
      for (const g of groups.values()) {
        const a = g.filter(n => n.side === "a").map(n => n.r), b = g.filter(n => n.side === "b").map(n => n.r);
        if (!a.length || !b.length) continue;
        const spans = g.map(n => span(n.r, ax));
        out.push({ kind, at, a: a.map(r => r.id), b: b.map(r => r.id), from: Math.min(...spans.map(s => s[0])), to: Math.max(...spans.map(s => s[1])) });
      }
    }
  }
  return out;
}

/**
 * Move a border by `d` cells: the widgets ending at it grow by `d`, those starting at it shrink by `d` and follow, each
 * keeping at least one cell, so `d` is limited. Returns `{id: {x, y, w, h}}` of the widgets that changed (`{}` for none).
 */
export function moveBorder(rects, border, d) {
  const ax = AXES[border.kind], byId = new Map(rects.map(r => [r.id, r]));
  const room = Math.min(...border.a.map(id => byId.get(id)[ax.size] - 1), Infinity);       // how far the line can go back
  const free = Math.min(...border.b.map(id => byId.get(id)[ax.size] - 1), Infinity);       // ... and forward
  const k = Math.max(-room, Math.min(free, Math.round(d)));
  if (!k) return {};
  const changed = {};
  for (const id of border.a) { const r = byId.get(id); changed[id] = { x: r.x, y: r.y, w: r.w, h: r.h, [ax.size]: r[ax.size] + k }; }
  for (const id of border.b) { const r = byId.get(id); changed[id] = { x: r.x, y: r.y, w: r.w, h: r.h, [ax.pos]: r[ax.pos] + k, [ax.size]: r[ax.size] - k }; }
  return changed;
}

/**
 * Resize widget `id` from its bottom-right corner to `target` ({x, y, w, h}). The height follows the widgets right below
 * it (they give or take the rows, down to one); with nothing below, the widget just grows. The width goes through
 * `arrange` (what is in the way is pushed down). Returns the changed rectangles like `arrange`.
 */
export function resizeCorner(rects, id, target, cols) {
  const me = rects.find(r => r.id === id);
  let list = rects.map(r => ({ ...r }));
  const dh = target.h - me.h;
  const below = rects.filter(r => r.id !== id && r.y === me.y + me.h && touch(span(r, AXES.h), span(me, AXES.h)));
  if (below.length && dh) {
    const k = Math.max(1 - me.h, Math.min(Math.min(...below.map(r => r.h - 1)), dh));
    list = list.map(r => (r.id === id ? { ...r, h: r.h + k } : below.some(b => b.id === r.id) ? { ...r, y: r.y + k, h: r.h - k } : r));
    target = { ...target, h: me.h + k };
  }
  const grown = list.find(r => r.id === id);
  const pushed = arrange(list, id, { x: grown.x, y: grown.y, w: target.w, h: below.length ? grown.h : target.h }, cols);
  const final = new Map(list.map(r => [r.id, { ...r, ...(pushed[r.id] || {}) }]));
  const changed = {};
  for (const r of rects) {
    const f = final.get(r.id);
    if (f.x !== r.x || f.y !== r.y || f.w !== r.w || f.h !== r.h) changed[r.id] = { x: f.x, y: f.y, w: f.w, h: f.h };
  }
  return changed;
}
