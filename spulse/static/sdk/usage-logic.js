/*
 * Logic of the page without the DOM (tested by tests/js/usage_test.mjs): what is saved, where a pinned
 * widget goes, which key does what.
 */

/**
 * The layout as saved: the widgets as they are now on the page, without the ids the engine generated. `columns`
 * (`{side: {width, collapsed}, right: {...}}`) is what the side columns look like now; each goes to the page that has it.
 * `parked` are widgets the page did not build because they had nothing to show (`{raw, y, h}`): they go back where they were,
 * and what was moved up to fill their place goes down again.
 */
export function layoutToSave(layout, entries, generated, active = 0, columns = null, parked = []) {
  // a floating widget of another tab (`home`) is shown on this one: it is saved back in the tab it belongs to
  const mine = [...entries.values()].filter(e => e.home === undefined);
  const lent = [...entries.values()].filter(e => e.home !== undefined);
  let widgets = mine.map(e => {
    if (!generated.has(e.id)) return e;
    const { id, ...rest } = e;
    return rest;
  });
  for (const p of [...parked].reverse()) {
    if (!p.floats) widgets = widgets.map(w => ((w.region === undefined || w.region === "main") && !(w.props && w.props.floating === true) && w.y >= p.y ? { ...w, y: w.y + p.h } : w));   // a floating widget is not in the grid: it was not moved up
    widgets.unshift(p.raw);
  }
  const page = t => {
    const out = { ...t, widgets };
    for (const name of ["side", "right"]) {
      if (columns && columns[name] && (t[name] || widgets.some(w => w.region === name))) out[name] = { ...t[name], ...columns[name] };
    }
    return out;
  };
  if (!layout.tabs) return page(layout);
  // with tabs, `entries` holds the tab on show: the others keep what the layout says
  return { ...layout, tabs: layout.tabs.map((t, i) => {
    if (i === active) return page(t);
    const back = lent.filter(e => e.home === i);
    if (!back.length) return t;
    return { ...t, widgets: t.widgets.map(w => { const e = back.find(b => b.id === w.id); if (!e) return w; const { home, ...rest } = e; return rest; }) };
  }) };
}

/**
 * The graph keeps its display properties when you change tab: the graphs of tab `to` take the props of the first graph of tab `from`
 * (direction, mode, sockets, operators...). Returns the layout unchanged when either tab has no graph.
 */
export function carryGraphProps(layout, from, to) {
  if (!layout.tabs || from === to) return layout;
  const src = (layout.tabs[from]?.widgets || []).find(w => w.type === "graph");
  if (!src || !layout.tabs[to]) return layout;
  const props = src.props || {};
  return { ...layout, tabs: layout.tabs.map((t, i) => (i !== to ? t : { ...t, widgets: t.widgets.map(w => (w.type === "graph" ? { ...w, props: { ...props } } : w)) })) };
}

/** The tab to show for an address hash (`#debugger`): its index, else `fallback`. A tab is named by its `id`, else its title. */
export function tabFromHash(tabs, hash, fallback = 0) {
  const name = decodeURIComponent(String(hash || "").replace(/^#/, ""));
  const i = tabs.findIndex(t => (t.id || t.title) === name);
  return i >= 0 ? i : fallback;
}

/** Where a pinned widget goes: under everything, at the left, `w` columns wide. */
export function pinnedEntry(entries, cols, detail, w = 6, h = 7) {
  const bottom = Math.max(0, ...[...entries].map(e => e.y + e.h));
  const ids = new Set([...entries].map(e => e.id));
  const base = "pin_" + String(detail.title || detail.source || "probe").replace(/[^A-Za-z0-9_-]+/g, "_").replace(/^_+|_+$/g, "");
  let id = base, k = 2;
  while (ids.has(id)) id = `${base}_${k++}`;
  const entry = { id, type: detail.type, x: 0, y: bottom, w: Math.min(w, cols), h, source: detail.source };
  if (detail.title) entry.title = detail.title;
  if (detail.props && Object.keys(detail.props).length) entry.props = { ...detail.props };
  return entry;
}

/** A new widget of `manifest`'s type, under everything, at its usual size; the id is the type, numbered when taken. */
export function newEntry(entries, cols, manifest) {
  const bottom = Math.max(0, ...[...entries].map(e => e.y + e.h));
  const ids = new Set([...entries].map(e => e.id));
  let id = manifest.type, k = 2;
  while (ids.has(id)) id = `${manifest.type}_${k++}`;
  const size = manifest.size || {};
  return { id, type: manifest.type, x: 0, y: bottom, w: Math.min(size.w || 6, cols), h: size.h || 8 };
}

/** The keyboard shortcuts: [keys, what they do]. Shown by "?". */
export const SHORTCUTS = [
  [["Space"], "pause / resume"],
  [["→"], "next task (paused)"],
  [["Shift", "→"], "rest of the frame (paused)"],
  [["N"], "run N frames, then pause"],
  [["?"], "show or hide this help"],
];

/** The action of a key press, or null: ignores typing in a field and keys with Ctrl, Cmd or Alt. `clicked`: the
 * focused element got the focus from a mouse click (not from the keyboard). */
export function shortcutFor(ev, clicked = false) {
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return null;
  const t = ev.target, tag = t && t.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (t && t.isContentEditable)) return null;
  if (ev.key === "?") return "help";
  if (ev.key === "Escape") return "close-help";
  if (tag === "BUTTON" || (t && t.getAttribute && t.getAttribute("role") === "button")) {
    // a button reached with the keyboard handles Space and Enter itself; one that only kept the focus after a
    // mouse click does not: Space is the shortcut (the caller blurs the button)
    if ((ev.key === " " || ev.key === "Enter") && !clicked) return null;
  }
  if (ev.key === " ") return "toggle";
  if (ev.key === "ArrowRight") return ev.shiftKey ? "step-frame" : "step-task";
  if (ev.key === "n" || ev.key === "N") return "run-n";
  return null;
}

