/*
 * Logic of the page without the DOM (tested by tests/js/usage_test.mjs): what is saved, where a pinned
 * widget goes, which key does what.
 */

/** The layout as saved: the widgets as they are now on the page, without the ids the engine generated. */
export function layoutToSave(layout, entries, generated, active = 0) {
  const widgets = [...entries.values()].map(e => {
    if (!generated.has(e.id)) return e;
    const { id, ...rest } = e;
    return rest;
  });
  if (!layout.tabs) return { ...layout, widgets };
  // with tabs, `entries` holds the tab on show: the others keep what the layout says
  return { ...layout, tabs: layout.tabs.map((t, i) => (i === active ? { ...t, widgets } : t)) };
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

