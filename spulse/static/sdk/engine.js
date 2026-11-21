/*
 * Rendering engine: reads a layout, places the widgets on a grid, binds them to sources.
 *
 *   import { mount } from "/spulse/sdk/engine.js";
 *   mount(document.getElementById("app"));
 */
import { Connection } from "./connection.js";
import { widgetClass, widgetTypes } from "./widget.js";
import { buildWidget } from "./build.js";
import { gridPlacement } from "./logic.js";
import { arrange, borders, dragRect, moveBorder, resizeCorner } from "./arrange.js";
import { createInspector } from "./inspector.js";
import { carryGraphProps, layoutToSave, newEntry, pinnedEntry, tabFromHash } from "./usage-logic.js";
import "../widgets/builtin.js";
import { widgetFor } from "../widgets/controls.js";

const THEME_CSS = `
:root{--sp-bg:#f6f7f9;--sp-panel:#fff;--sp-panel-2:#f0f2f5;--sp-line:#e2e5ea;--sp-text:#1b1f24;--sp-muted:#69717d;
  --sp-accent:#2f6fde;--sp-bad:#c43a3a;--sp-bad-bg:#fdf0f0}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--sp-bg:#0f1217;--sp-panel:#171b22;--sp-panel-2:#1d222b;
  --sp-line:#2a313c;--sp-text:#e6e9ee;--sp-muted:#8a94a3;--sp-accent:#6aa0ff;--sp-bad:#ff8a8a;--sp-bad-bg:#2a1a1a}}
:root[data-theme="dark"]{--sp-bg:#0f1217;--sp-panel:#171b22;--sp-panel-2:#1d222b;--sp-line:#2a313c;--sp-text:#e6e9ee;
  --sp-muted:#8a94a3;--sp-accent:#6aa0ff;--sp-bad:#ff8a8a;--sp-bad-bg:#2a1a1a}
body{background:var(--sp-bg);color:var(--sp-text);margin:0}
`;

function injectTheme(theme) {
  if (!document.getElementById("spulse-theme-css")) {
    const s = document.createElement("style");
    s.id = "spulse-theme-css";
    s.textContent = THEME_CSS;
    document.head.appendChild(s);
  }
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
}

export { buildWidget, layoutToSave, pinnedEntry };

/** Display the layout in `root`. Returns `{conn, entries, inspector, close}`.
 *
 * The page follows the layout file: when it changes on disk (`/api/layout/info` gives its version), the
 * widgets are built again from it. The settings panel can save the page to that file. */
/** A widget that floats over the page (prop `floating`, e.g. the sequence control) is not a cell of the grid: arranging ignores it. */
const isFloating = e => (e.props && e.props.floating !== undefined ? !!e.props.floating
  : !!(widgetClass(e.type)?.manifest.props?.properties?.floating?.default));
const gridOnly = list => [...list].filter(e => !isFloating(e));
/** The region of a widget: "main" (the grid), "side" (column on the left) or "right" (column on the right). */
const regionOf = e => (e.region === "side" || e.region === "right" ? e.region : "main");

export async function mount(root, opts = {}) {
  injectTheme(opts.theme);
  const server = opts.server || location.origin;
  const conn = await new Connection(server).open();
  conn.onRestart = () => location.reload();
  conn.settings = await fetch(server + "/api/settings", { cache: "no-store" }).then(r => r.json()).catch(() => null);   // spulse/settings.py
  if (!opts.theme && conn.settings) injectTheme(conn.settings.values["page.theme"]);
  const getJSON = async path => (await fetch(server + path, { cache: "no-store" })).json();
  let layout = opts.layout || await getJSON("/api/layout");
  let info = opts.layout ? null : await getJSON("/api/layout/info").catch(() => null);

  const host = document.createElement("spulse-dashboard");        // the grid
  const page = document.createElement("div");
  page.className = "sp-page";
  let layoutDirty = () => {};   // set below: a change of width counts as an unsaved change
  /**
   * A column beside the grid, like the side bars of VS Code: `side` on the left, `right` on the right. It is a grid of one
   * column, folds into a rail, and its edge is dragged to change its width (down to nothing: it folds).
   */
  function makeColumn(name, onRight) {
    const col = { name, host: document.createElement("spulse-dashboard"), width: 380, folded: false };
    col.el = document.createElement("aside");
    col.el.className = "sp-side" + (onRight ? " sp-right" : "");
    const head = document.createElement("div");
    head.className = "sp-side-head";
    col.title = document.createElement("span");
    const fold = document.createElement("button");
    fold.type = "button"; fold.className = "sp-fold"; fold.textContent = onRight ? "›" : "‹"; fold.title = "Fold the column";
    fold.setAttribute("aria-label", `Fold the ${name} column`);
    head.append(col.title, fold);
    col.el.append(head, col.host);
    col.rail = document.createElement("div");   // what is left of the column when it is folded
    col.rail.className = "sp-rail" + (onRight ? " sp-right" : "");
    const unfold = document.createElement("button");
    unfold.type = "button"; unfold.className = "sp-fold"; unfold.textContent = onRight ? "‹" : "›"; unfold.title = "Show the column";
    unfold.setAttribute("aria-label", `Show the ${name} column`);
    col.railTitle = document.createElement("span");
    col.rail.append(unfold, col.railTitle);
    col.sizer = document.createElement("div");   // drag to change the width of the column
    col.sizer.className = "sp-sizer"; col.sizer.title = "Drag to resize the column (to the edge: folds it)";
    col.present = false;
    col.key = () => `spulse-fold:${name}:` + (layout.tabs ? (layout.tabs[active].id || layout.tabs[active].title) : "page");
    col.info = () => ({ width: col.width, collapsed: col.folded });
    /** Show the column folded or not (a choice of this browser, remembered; the layout says how it starts). */
    col.show = folded => {
      col.folded = folded;
      col.el.style.display = folded ? "none" : "";
      col.sizer.style.display = folded ? "none" : "";
      col.rail.style.display = folded ? "flex" : "none";
      col.el.style.width = col.width + "px";
      try { localStorage.setItem(col.key(), folded ? "1" : "0"); } catch { /* not remembered */ }
      requestAnimationFrame(drawBorders);
    };
    col.hide = () => { col.present = false; col.el.style.display = col.sizer.style.display = col.rail.style.display = "none"; };
    fold.addEventListener("click", () => col.show(true));
    unfold.addEventListener("click", () => col.show(false));
    col.sizer.addEventListener("dblclick", () => col.show(true));
    col.sizer.addEventListener("pointerdown", ev => {
      if (ev.button !== 0) return;
      ev.preventDefault();
      const x0 = ev.clientX, w0 = col.el.getBoundingClientRect().width;
      document.body.classList.add("sp-dragging");
      try { col.sizer.setPointerCapture(ev.pointerId); } catch { /* synthetic event */ }
      let w = w0;
      const move = e => {
        w = Math.max(0, Math.min(900, Math.round(w0 + (onRight ? x0 - e.clientX : e.clientX - x0))));
        col.el.style.width = w + "px";
        col.el.style.overflow = w < 160 ? "hidden" : "";
      };
      const up = () => {
        col.sizer.removeEventListener("pointermove", move);
        col.sizer.removeEventListener("pointerup", up);
        document.body.classList.remove("sp-dragging");
        col.el.style.overflow = "";
        if (w < 90) { col.el.style.width = col.width + "px"; col.show(true); }   // pulled to the edge: folded, it comes back as it was
        else if (w !== Math.round(w0)) { col.width = Math.max(160, w); col.el.style.width = col.width + "px"; layoutDirty(); }
        drawBorders();
      };
      col.sizer.addEventListener("pointermove", move);
      col.sizer.addEventListener("pointerup", up);
    });
    return col;
  }
  const columns = { side: makeColumn("side", false), right: makeColumn("right", true) };
  page.append(columns.side.el, columns.side.rail, columns.side.sizer, host, columns.right.sizer, columns.right.rail, columns.right.el);
  /** The part of the page a widget is in: the grid ("main"), the column on the left ("side") or on the right ("right"). */
  const hostOf = entry => (columns[regionOf(entry)] ? columns[regionOf(entry)].host : host);
  const colsOf = entry => (columns[regionOf(entry)] ? 1 : (layout.grid || {}).cols || 12);
  const columnsInfo = () => Object.fromEntries(Object.entries(columns).map(([n, c]) => [n, c.info()]));
  let parked = [];   // widgets of the tab that were not built because they had nothing to show
  const entries = new Map(), elements = new Map(), originals = new Map(), generated = new Set();
  let selected = null;
  const place = (entry, el) => { Object.assign(el.style, gridPlacement(entry)); el.classList.toggle("sp-selected", entry.id === selected); };

  let active = layout.tabs ? tabFromHash(layout.tabs, location.hash) : 0;   // the tab on show (layouts with tabs)
  const bar = document.createElement("div");
  bar.className = "sp-tabs";
  bar.setAttribute("role", "tablist");
  bar.style.cssText = "display:flex;gap:2px;padding:6px 8px 0;border-bottom:1px solid var(--sp-line);" +
    "font:13px system-ui,-apple-system,sans-serif;position:sticky;top:0;z-index:5;background:var(--sp-bg)";
  /** The tab bar: only for a layout with tabs. */
  function drawTabs() {
    bar.replaceChildren();
    bar.style.display = "flex";
    (layout.tabs || []).forEach((t, i) => {
      const b = document.createElement("button");
      b.type = "button"; b.setAttribute("role", "tab"); b.textContent = t.title; b.dataset.tab = t.id || t.title;
      b.setAttribute("aria-selected", i === active ? "true" : "false");
      b.style.cssText = "border:0;border-bottom:2px solid " + (i === active ? "var(--sp-accent)" : "transparent") + ";background:none;" +
        "padding:6px 14px;cursor:pointer;font:inherit;color:" + (i === active ? "var(--sp-text)" : "var(--sp-muted)") +
        ";font-weight:" + (i === active ? "600" : "400");
      b.addEventListener("click", () => showTab(i));
      bar.appendChild(b);
    });
  }
  /** Show another tab: the widgets of the one left are dropped (they stop observing), its edits are kept in the layout. */
  function showTab(i) {
    if (!layout.tabs || i === active) return;
    layout = layoutToSave(layout, entries, generated, active, columnsInfo(), parked);
    layout = carryGraphProps(layout, active, i);   // the graph keeps its display properties from one tab to the other
    active = i;
    history.replaceState(null, "", "#" + encodeURIComponent(layout.tabs[i].id || layout.tabs[i].title));
    inspector.close();
    render();
  }

  let dirty = false;   // changes made on the page and not saved
  layoutDirty = () => { dirty = true; status.update(); };

  // Compose the page: right-click the background of the page (not a widget) for a menu to add a widget, save or put the saved page back.
  const menu = document.createElement("div");
  menu.className = "sp-menu"; menu.hidden = true;
  menu.style.cssText = "position:fixed;z-index:50;max-height:70vh;overflow:auto;min-width:240px;padding:4px;border-radius:8px;font:13px system-ui,-apple-system,sans-serif;" +
    "background:var(--sp-panel);color:var(--sp-text);border:1px solid var(--sp-line);box-shadow:0 8px 24px rgba(0,0,0,.25)";
  document.body.appendChild(menu);
  const closeMenu = () => { menu.hidden = true; };
  document.addEventListener("click", closeMenu);
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeMenu(); });
  window.addEventListener("scroll", closeMenu, true);
  const menuItem = (text, fn, { disabled = false, title = "", type = "" } = {}) => {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = text; b.disabled = disabled; if (title) b.title = title; if (type) b.dataset.type = type;
    b.style.cssText = "display:block;width:100%;text-align:left;border:0;background:none;color:inherit;font:inherit;padding:5px 8px;border-radius:6px;" +
      "cursor:" + (disabled ? "default" : "pointer") + ";opacity:" + (disabled ? ".45" : "1");
    if (!disabled) {
      b.addEventListener("mouseenter", () => { b.style.background = "var(--sp-panel-2)"; });
      b.addEventListener("mouseleave", () => { b.style.background = "none"; });
      b.addEventListener("click", () => { closeMenu(); fn(); });
    }
    menu.appendChild(b);
  };
  const menuLabel = text => {
    const l = document.createElement("div");
    l.textContent = text;
    l.style.cssText = "padding:6px 8px 2px;font:600 11px system-ui,sans-serif;text-transform:uppercase;letter-spacing:.05em;color:var(--sp-muted)";
    menu.appendChild(l);
  };
  function openMenu(x, y) {
    menu.replaceChildren();
    menuItem("Save the page", () => save().catch(e => toast.show(`Not saved: ${e.message}`, true)), { disabled: !dirty, title: "Write the page to the layout file" });
    menuItem("Reset to the saved page", () => resetPage(), { disabled: !dirty, title: "Throw away the changes made on the page" });
    menuLabel("Add a widget");
    const addable = widgetTypes().filter(m => !Object.values(m.sources || {}).some(src => src.required !== false && !src.default))   // a widget that needs a source nobody gave it cannot start empty
      .sort((a, b) => String(a.label || a.type).localeCompare(String(b.label || b.type)));
    for (const m of addable) menuItem(m.label || m.type, () => addWidget(m), { title: m.description || "", type: m.type });
    menu.hidden = false;
    const r = menu.getBoundingClientRect();
    menu.style.left = Math.max(4, Math.min(x, window.innerWidth - r.width - 4)) + "px";
    menu.style.top = Math.max(4, Math.min(y, window.innerHeight - r.height - 4)) + "px";
  }
  const onContext = ev => {
    if (ev.target.closest && ev.target.closest(".spulse-widget, .sp-split, .sp-sizer")) return;   // a widget has its own menu (the graph) or the browser's
    ev.preventDefault();
    openMenu(ev.clientX, ev.clientY);
  };
  page.addEventListener("contextmenu", onContext);
  bar.addEventListener("contextmenu", onContext);
  function addWidget(manifest) {
    const entry = newEntry(gridOnly(entries.values()).filter(e => regionOf(e) === "main"), (layout.grid || {}).cols || 12, manifest);
    const el = buildWidget(conn, entry, conn.sources);
    place(entry, el);
    addHandles(el, entry.id);
    entries.set(entry.id, entry);
    originals.set(entry.id, entry);
    elements.set(entry.id, el);
    hostOf(entry).appendChild(el);
    drawBorders();
    dirty = true; status.update();
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    toast.show(`Added ${manifest.label || manifest.type}${el.problems.length ? `: ${el.problems[0]}` : ""}`, el.problems.length > 0);
  }
  function removeWidget(id) {
    const el = elements.get(id);
    if (!el) return;
    inspector.close();
    el.remove();
    entries.delete(id); elements.delete(id); originals.delete(id); generated.delete(id);
    drawBorders();
    dirty = true; status.update();
    toast.show("Removed from the page (Reset puts the saved page back)");
  }
  async function resetPage() {
    try { layout = await getJSON("/api/layout"); } catch (e) { toast.show(`Not reloaded: ${e.message}`, true); return; }
    inspector.close();
    render();
    status.update();
    toast.show("Saved layout shown again");
  }

  /** Handles to move (top left, or the title bar) and resize (bottom right) a widget on the grid. */
  function addHandles(el, id) {
    const grip = document.createElement("div");
    grip.className = "sp-grip"; grip.textContent = "⠿"; grip.title = "Drag to move";
    const corner = document.createElement("div");
    corner.className = "sp-resize"; corner.title = "Drag to resize";
    const del = document.createElement("div");   // not a <button>: it comes before the widget's own buttons in the page
    del.setAttribute("role", "button"); del.tabIndex = 0; del.setAttribute("aria-label", "Remove from the page");
    del.className = "sp-remove"; del.textContent = "✕"; del.title = "Remove from the page";
    del.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); removeWidget(id); } });
    el.append(grip, corner, del);
    del.addEventListener("click", () => removeWidget(id));
    grip.addEventListener("pointerdown", ev => startDrag(ev, id, "move", grip));
    corner.addEventListener("pointerdown", ev => startDrag(ev, id, "resize", corner));
  }
  /** The size of a grid cell plus the gap, in pixels, and the padding of the page. */
  function metrics(region = "main") {
    const grid = layout.grid || {}, gap = grid.gap ?? 8, h = columns[region] ? columns[region].host : host, cols = columns[region] ? 1 : grid.cols || 12;
    const box = h.getBoundingClientRect();
    const pad = parseFloat(getComputedStyle(h).paddingLeft) || 0;
    return { cols, gap, pad, stepX: (box.width - 2 * pad + gap) / cols, stepY: (h._rowPx || grid.rowHeight || 40) + gap };
  }
  /**
   * One gesture: the page follows the pointer cell by cell, Escape cancels. `compute(dx, dy, rects, m)` gives the changes
   * (`{id: {x, y, w, h}}`) from the start of the gesture, so going back gives every widget its place back.
   */
  function gesture(ev, handle, el, compute, region = "main") {
    if (ev.button !== 0) return;
    ev.preventDefault();
    inspector.close();
    const m = metrics(region), before = new Map(entries), x0 = ev.clientX, y0 = ev.clientY;
    if (el) el.classList.add("sp-arranging");
    document.body.classList.add("sp-dragging");
    for (const b of splitEls) b.style.display = "none";
    try { handle.setPointerCapture(ev.pointerId); } catch { /* no active pointer (a synthetic event): the handle still gets the events */ }
    const onMove = e => {
      const changes = compute(e.clientX - x0, e.clientY - y0, gridOnly(before.values()).filter(r => regionOf(r) === region), m);
      for (const [k, e0] of before) {
        const next = changes[k] ? { ...e0, ...changes[k] } : e0;
        entries.set(k, next);
        place(next, elements.get(k));
      }
    };
    const finish = commit => {
      handle.removeEventListener("pointermove", onMove);
      handle.removeEventListener("pointerup", onUp);
      handle.removeEventListener("pointercancel", onCancel);
      document.removeEventListener("keydown", onKey, true);
      if (el) el.classList.remove("sp-arranging");
      document.body.classList.remove("sp-dragging");
      if (!commit) for (const [k, e] of before) { entries.set(k, e); place(e, elements.get(k)); }
      else if ([...entries].some(([k, e]) => e !== before.get(k))) { dirty = true; status.update(); }
      drawBorders();
    };
    const onUp = () => finish(true), onCancel = () => finish(false);
    const onKey = e => { if (e.key === "Escape") { e.stopPropagation(); finish(false); } };
    handle.addEventListener("pointermove", onMove);
    handle.addEventListener("pointerup", onUp);
    handle.addEventListener("pointercancel", onCancel);
    document.addEventListener("keydown", onKey, true);
  }
  /** Move (grip) or resize (corner) one widget. Resizing takes or gives rows to the widgets right below. */
  function startDrag(ev, id, mode, handle) {
    if (!entries.has(id)) return;
    gesture(ev, handle, elements.get(id), (dx, dy, rects, m) => {
      const target = dragRect(rects.find(r => r.id === id), dx, dy, m.stepX, m.stepY, mode);
      return mode === "resize" ? resizeCorner(rects, id, target, m.cols) : arrange(rects, id, target, m.cols);
    }, regionOf(entries.get(id)));
  }

  // The page fits the window (`grid.fit`, on by default): it does not scroll, the rows of each region stretch to fill its height, and
  // the widgets that hold a table scroll inside their frame. With `fit: false` the rows have the height `grid.rowHeight` and the page scrolls.
  const fitOn = () => (layout.grid || {}).fit !== false;
  function fitPage() {
    page.classList.toggle("sp-fit", fitOn());
    const lock = fitOn() ? "hidden" : "";
    document.documentElement.style.overflow = lock; document.body.style.overflow = lock;
    page.style.paddingBottom = fitOn() ? "0" : "28px";   // room for the status bar
    page.style.height = fitOn() ? Math.max(240, window.innerHeight - page.getBoundingClientRect().top - 28) + "px" : "";
  }
  function fitRows() {
    const grid = layout.grid || {}, gap = grid.gap ?? 8;
    for (const region of ["main", "side", "right"]) {
      const h = columns[region] ? columns[region].host : host;
      if (!fitOn()) { h.style.gridTemplateRows = ""; h._rowPx = grid.rowHeight || 40; h.style.gridAutoRows = h._rowPx + "px"; continue; }
      const rects = gridOnly(entries.values()).filter(e => regionOf(e) === region);
      const rows = Math.max(1, ...rects.map(e => e.y + e.h));
      const cs = getComputedStyle(h), pad = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
      h.style.gridTemplateRows = `repeat(${rows}, minmax(14px, 1fr))`;
      h._rowPx = Math.max(14, (h.clientHeight - pad - (rows - 1) * gap) / rows);
      h.style.gridAutoRows = h._rowPx + "px";   // rows added while a widget is dragged past the bottom
    }
  }
  window.addEventListener("resize", () => { fitPage(); drawBorders(); });

  // The borders between widgets: a strip in the gap, to drag a whole column (vertical) or the boundary of two stacked widgets (horizontal).
  let splitEls = [];
  function drawBorders() {
    if (document.body.classList.contains("sp-dragging")) return;   // a gesture is on: they come back at its end
    fitRows();
    for (const b of splitEls) b.remove();
    splitEls = [];
    for (const region of ["main", "side", "right"]) {
      const h = columns[region] ? columns[region].host : host, rects = gridOnly(entries.values()).filter(e => regionOf(e) === region);
      if (!rects.length || (columns[region] && columns[region].el.style.display === "none")) continue;
      const m = metrics(region), thick = Math.max(m.gap, 6);
      for (const b of borders(rects)) {
        const el = document.createElement("div");
        const along = b.kind === "h";   // a horizontal border runs along x, and moves along y
        el.className = "sp-split sp-split-" + b.kind;
        el.title = along ? "Drag to resize the widgets above and below" : "Drag to resize the columns on both sides";
        const line = (along ? m.stepY : m.stepX) * b.at + m.pad - m.gap / 2 - thick / 2;
        const from = (along ? m.stepX : m.stepY) * b.from + m.pad, to = (along ? m.stepX : m.stepY) * b.to + m.pad - m.gap;
        Object.assign(el.style, along
          ? { left: from + "px", width: (to - from) + "px", top: line + "px", height: thick + "px" }
          : { top: from + "px", height: (to - from) + "px", left: line + "px", width: thick + "px" });
        el.addEventListener("pointerdown", ev => gesture(ev, el, null, (dx, dy, rects2, m2) => {
          const live = borders(rects2).find(x => x.kind === b.kind && x.at === b.at && x.a.some(i => b.a.includes(i)));
          return live ? moveBorder(rects2, live, along ? dy / m2.stepY : dx / m2.stepX) : {};
        }, region));
        h.appendChild(el);
        splitEls.push(el);
      }
    }
  }
  new ResizeObserver(() => drawBorders()).observe(host);
  for (const c of Object.values(columns)) new ResizeObserver(() => drawBorders()).observe(c.host);

  function render() {
    dirty = false;
    const grid = layout.grid || {};
    host.style.gridTemplateColumns = `repeat(${grid.cols || 12}, minmax(0, 1fr))`;
    for (const c of Object.values(columns)) c.host.style.gridTemplateColumns = "minmax(0, 1fr)";
    for (const h of [host, ...Object.values(columns).map(c => c.host)]) { h.style.gridAutoRows = `${grid.rowHeight || 40}px`; h.style.gap = `${grid.gap ?? 8}px`; }
    if (layout.title) document.title = layout.title;
    // A floating widget (the sequence control) is on every tab and stays the same widget when you switch: it is not built again.
    const sig = e => JSON.stringify(Object.entries({ ...e, home: undefined }).filter(([, v]) => v !== undefined).sort(([x], [y]) => (x < y ? -1 : 1)));
    const previous = new Map();
    for (const [id, el] of elements) { const e = entries.get(id); if (e && isFloating(e)) previous.set(id, { el, sig: sig(e) }); }
    const reused = new Map();
    for (const b of splitEls) b.remove();
    splitEls = [];
    entries.clear(); originals.clear(); generated.clear();
    if (layout.tabs && active >= layout.tabs.length) active = 0;
    drawTabs();
    const tab = layout.tabs ? layout.tabs[active] : layout;
    // The controls widget has nothing to show when the script declared no control nor quantity: it is not built, and what is
    // under it moves up (it comes back where it was when the page is saved).
    // In VS Code (`?host=vscode`) the debug toolbar of the editor drives the sequence: the sequence-control widget is not built either.
    parked = tab.widgets.filter(w => (w.type === "controls" && !(w.region in columns) && !conn.sources.some(src => widgetFor(src)))
        || (opts.host === "vscode" && w.type === "sequence-control"))
      .map(raw => ({ raw, y: raw.y, h: raw.h, floats: isFloating(raw) }));
    const shown = tab.widgets.filter(w => !parked.some(p => p.raw === w)).map(w => {
      const up = (w.region in columns) ? 0 : parked.filter(p => !p.floats && w.y >= p.y + p.h).reduce((n, p) => n + p.h, 0);
      return up ? { ...w, y: w.y - up } : w;
    });
    // the floating widgets of the other tabs, shown here too (they belong to the tab that declares them)
    const foreign = !layout.tabs ? [] : layout.tabs.flatMap((t, i) => (i === active ? [] : t.widgets.filter(w => w.id !== undefined && isFloating(w) && !(w.region in columns) && !(opts.host === "vscode" && w.type === "sequence-control"))
      .filter(w => !shown.some(o => o.id === w.id)).map(raw => ({ raw, home: i }))));
    const toBuild = [...shown.map(raw => ({ raw })), ...foreign];
    for (const { raw } of toBuild) if (raw.id !== undefined && previous.has(raw.id) && previous.get(raw.id).sig === sig(raw)) reused.set(raw.id, previous.get(raw.id).el);
    for (const [id, el] of elements) if (!reused.has(id)) el.remove();
    elements.clear();
    for (const [name, c] of Object.entries(columns)) {
      c.present = !!tab[name] || shown.some(w => w.region === name);
      const cfg = tab[name] || {};
      c.width = cfg.width || 380;
      c.title.textContent = c.railTitle.textContent = cfg.title || (name === "side" ? "Side" : "Right");
    }
    toBuild.forEach(({ raw, home }, i) => {
      const entry = { id: layout.tabs ? `t${active}w${i}` : `w${i}`, ...raw };
      if (home !== undefined) entry.home = home;
      if (columns[raw.region]) { entry.x = 0; entry.w = 1; }   // a column has one grid column
      if (raw.id === undefined) generated.add(entry.id);
      let el = reused.get(entry.id);
      if (el) place(entry, el);
      else {
        el = buildWidget(conn, entry, conn.sources);
        place(entry, el);
        addHandles(el, entry.id);
        hostOf(entry).appendChild(el);
      }
      entries.set(entry.id, entry);
      originals.set(entry.id, entry);
      elements.set(entry.id, el);
    });
    for (const [name, c] of Object.entries(columns)) {
      let folded = !!(tab[name] || {}).collapsed;
      try { const v = localStorage.getItem(c.key()); if (v !== null) folded = v === "1"; } catch { /* the layout says */ }
      if (c.present) c.show(folded); else c.hide();
    }
    fitPage();
    drawBorders();
    window.dispatchEvent(new Event("spulse-rendered"));   // a floating widget places itself again (over the graph of this tab)
  }
  render();

  /** Put the edited entry of a widget on the page: the widget is built again from it. */
  function rebuild(entry) {
    dirty = true; status.update();
    const was = entries.get(entry.id);
    entries.set(entry.id, entry);
    const old = elements.get(entry.id);
    const el = buildWidget(conn, entry, conn.sources);
    place(entry, el);
    addHandles(el, entry.id);
    old.replaceWith(el);
    elements.set(entry.id, el);
    if (was && isFloating(was) !== isFloating(entry)) {   // pinned again: back to its cells, what is there moves down
      const others = gridOnly(entries.values());
      const changes = isFloating(entry) ? {} : arrange(others.filter(e => regionOf(e) === regionOf(entry)), entry.id, entry, colsOf(entry));
      for (const [k, r] of Object.entries(changes)) { entries.set(k, { ...entries.get(k), ...r }); place(entries.get(k), elements.get(k)); }
      drawBorders();
    }
    return el.problems;
  }

  const toast = createToast();
  const status = createStatusBar(conn, () => ({ info, dirty }));

  /** Write every change made on the page to the layout file. */
  async function save() {
    const next = layoutToSave(layout, entries, generated, active, columnsInfo(), parked);
    const r = await fetch(server + "/api/layout", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(next) });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
    info = body;
    layout = next;
    dirty = false; status.update();
    for (const [id, e] of entries) originals.set(id, e);
    toast.show(`Saved to ${body.path}`);
    return body;
  }

  /** "Save as default": the properties set on this widget become the default of every widget of its type (project settings file). */
  async function onSaveDefaults(entry) {
    const set = Object.fromEntries(Object.entries(entry.props || {}).map(([k, v]) => [`${entry.type}.${k}`, v]));
    if (!Object.keys(set).length) throw new Error("no property set on this widget");
    const r = await fetch(server + "/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ set }) });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
    conn.settings = body;
    return `${Object.keys(set).join(", ")} saved to ${body.path}`;
  }

  // Settings panel of a widget: opened by the gear of its frame.
  let panelTarget = null;  // set while the settings panel edits a probe panel of the graph, not a widget of the page
  const inspector = createInspector({
    sources: conn.sources,
    onChange: entry => panelTarget ? panelTarget.onChange(entry) : rebuild(entry),
    onClose: () => { panelTarget = null; selected = null; for (const [id, el] of elements) place(entries.get(id), el); },
    saveInfo: () => info,
    onSave: save,
    onCopy: entry => toast.show(copyText(JSON.stringify(entry)) ? "Widget JSON copied" : "Copy refused by the browser"),
    onSaveDefaults,
  });
  page.addEventListener("spulse-settings", ev => {
    const entry = entries.get(ev.detail.id);
    const cls = entry && widgetClass(entry.type);
    if (!cls) return;
    panelTarget = null;
    selected = entry.id;
    for (const [id, el] of elements) place(entries.get(id), el);
    inspector.open(entry, cls.manifest, originals.get(entry.id));
  });

  // A widget changed its own properties (the explorer keeps how each socket is read): the page keeps them for "Save layout"
  page.addEventListener("spulse-props", ev => {
    const entry = entries.get(ev.detail.id);
    if (!entry) return;
    const props = { ...ev.detail.props };
    for (const k of Object.keys(props)) if (props[k] === undefined || (typeof props[k] === "object" && props[k] !== null && !Object.keys(props[k]).length)) delete props[k];
    entries.set(entry.id, { ...entry, props });
    dirty = true; status.update();
  });

  // The gear of a widget in a probe panel of the graph: the same settings panel, applied to the probe panel
  page.addEventListener("spulse-panel-settings", ev => {
    const { entry, manifest, original, onChange } = ev.detail;
    inspector.close();  // starts the form again: the viewer of the panel may have changed since
    panelTarget = { onChange };
    selected = null;
    for (const [id, el] of elements) place(entries.get(id), el);
    inspector.open(entry, manifest, original);
  });

  // A probe panel of the graph asks to become a widget of the page ("Pin").
  page.addEventListener("spulse-pin", ev => {
    const entry = pinnedEntry(gridOnly(entries.values()).filter(e => regionOf(e) === "main"), (layout.grid || {}).cols || 12, ev.detail);
    const el = buildWidget(conn, entry, conn.sources);
    place(entry, el);
    addHandles(el, entry.id);
    entries.set(entry.id, entry);
    originals.set(entry.id, entry);
    elements.set(entry.id, el);
    hostOf(entry).appendChild(el);
    drawBorders();
    dirty = true; status.update();
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    toast.show(info && info.writable ? `Pinned ${entry.title || entry.id}: Save layout (gear) to keep it` : `Pinned ${entry.title || entry.id}`);
  });

  root.replaceChildren(bar, page);
  fitPage(); drawBorders();   // now that the page is in the document
  conn.onStatus = () => status.update();
  status.update();

  // Follow the layout file: reload the widgets when it changed on disk, say so when it is broken.
  let lastError = info && info.error;
  const follow = info && setInterval(async () => {
    let next;
    try { next = await getJSON("/api/layout/info"); } catch { return; }
    if (next.error && next.error !== lastError) toast.show(`Layout file not loaded, the page keeps the previous one: ${next.error}`, true);
    lastError = next.error;
    if (next.version === info.version) { info = next; return; }
    info = next;
    status.update();
    if (next.error) return;
    try { layout = await getJSON("/api/layout"); } catch { return; }
    inspector.close();
    render();
    status.update();
    toast.show("Layout reloaded from " + (next.path || "the server"));
  }, opts.followPeriod || 1500);

  return { conn, entries, inspector, save, close: () => {
    clearInterval(follow); root.replaceChildren(); status.remove(); toast.remove(); inspector.destroy(); conn.close();
  } };
}

/**
 * The status line, at the bottom left: the link to the server (live over WebSocket, or polling over HTTP: slower and
 * without live signals), the state of the sequence, and the layout file with a dot when the page has unsaved changes.
 */
function createStatusBar(conn, state) {
  const bar = document.createElement("div");
  bar.className = "sp-status";
  bar.setAttribute("role", "status");
  bar.style.cssText = "position:fixed;left:0;right:0;bottom:0;display:flex;gap:14px;align-items:center;padding:4px 12px;z-index:10;" +
    "font:11px system-ui,-apple-system,sans-serif;color:var(--sp-muted);background:var(--sp-panel);border-top:1px solid var(--sp-line)";
  const item = () => { const s = document.createElement("span"); bar.appendChild(s); return s; };
  const link = item(), seq = item(), file = item(), keys = item();
  document.body.appendChild(bar);
  const NAMES = { 0: "stopped", 1: "running", 2: "paused" };
  let seqState;
  const hasSeq = conn.sources.some(s => s.id === "control:sequence");
  const unsub = hasSeq ? conn.subscribe("control:sequence", v => { seqState = v; update(); }) : null;
  function update() {
    const http = conn.status === "http";
    link.textContent = http ? "● polling (WebSocket unavailable)" : "● live";
    link.style.color = http ? "var(--sp-bad)" : "";
    link.title = http ? "The WebSocket port is not reachable: the page polls once a second, signals are not live" : "Connected over WebSocket";
    seq.textContent = hasSeq && seqState !== undefined ? "sequence " + (NAMES[seqState] || seqState) : "";
    const { info, dirty } = state();
    const name = info && info.path ? info.path.split(/[\\/]/).pop() : null;
    file.textContent = name ? `layout ${name}${info.auto && !info.exists ? " (not saved yet)" : ""}${dirty ? " •" : ""}`
      : (info && info.auto ? "automatic layout" : "");
    file.title = dirty ? "Changes made on the page are not saved (gear → Save layout)" : (info && info.path) || "";
    file.style.color = dirty ? "var(--sp-text)" : "";
    keys.textContent = hasSeq ? "? keyboard" : "";
    keys.style.marginLeft = "auto";
  }
  return { update, remove() { if (unsub) unsub(); bar.remove(); } };
}

function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(text); return true; }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.style.cssText = "position:fixed;opacity:0";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { ok = false; }
  ta.remove();
  return ok;
}

/** A short message at the bottom of the page (saved, reloaded, broken file). */
function createToast() {
  const el = document.createElement("div");
  el.setAttribute("role", "status");
  el.style.cssText = "position:fixed;left:50%;bottom:36px;transform:translateX(-50%);max-width:min(640px,90vw);padding:6px 14px;" +
    "border-radius:10px;font:12px system-ui,sans-serif;background:var(--sp-panel);color:var(--sp-text);border:1px solid var(--sp-line);" +
    "box-shadow:0 4px 18px rgba(0,0,0,.18);z-index:30;display:none;word-break:break-word";
  document.body.appendChild(el);
  let t;
  return {
    show(text, bad = false) {
      el.textContent = text;
      el.style.color = bad ? "var(--sp-bad)" : "var(--sp-text)";
      el.style.borderColor = bad ? "var(--sp-bad)" : "var(--sp-line)";
      el.style.display = "block";
      clearTimeout(t);
      t = setTimeout(() => { el.style.display = "none"; }, bad ? 8000 : 3000);
    },
    remove() { clearTimeout(t); el.remove(); },
  };
}
