/*
 * Rendering engine: reads a layout, places the widgets on a grid, binds them to sources.
 *
 *   import { mount } from "/spulse/sdk/engine.js";
 *   mount(document.getElementById("app"));
 */
import { Connection } from "./connection.js";
import { widgetClass } from "./widget.js";
import { buildWidget } from "./build.js";
import { gridPlacement } from "./logic.js";
import { createInspector } from "./inspector.js";
import { layoutToSave, pinnedEntry, tabFromHash } from "./usage-logic.js";
import "../widgets/builtin.js";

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

  const host = document.createElement("spulse-dashboard");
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
    bar.style.display = layout.tabs ? "flex" : "none";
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
    layout = layoutToSave(layout, entries, generated, active);
    active = i;
    history.replaceState(null, "", "#" + encodeURIComponent(layout.tabs[i].id || layout.tabs[i].title));
    inspector.close();
    render();
  }

  let dirty = false;   // changes made on the page and not saved
  function render() {
    dirty = false;
    const grid = layout.grid || {};
    host.style.gridTemplateColumns = `repeat(${grid.cols || 12}, minmax(0, 1fr))`;
    host.style.gridAutoRows = `${grid.rowHeight || 40}px`;
    host.style.gap = `${grid.gap ?? 8}px`;
    if (layout.title) document.title = layout.title;
    for (const el of elements.values()) el.remove();
    entries.clear(); elements.clear(); originals.clear(); generated.clear();
    if (layout.tabs && active >= layout.tabs.length) active = 0;
    drawTabs();
    const shown = layout.tabs ? layout.tabs[active].widgets : layout.widgets;
    shown.forEach((raw, i) => {
      const entry = { id: layout.tabs ? `t${active}w${i}` : `w${i}`, ...raw };
      if (raw.id === undefined) generated.add(entry.id);
      const el = buildWidget(conn, entry, conn.sources);
      place(entry, el);
      entries.set(entry.id, entry);
      originals.set(entry.id, entry);
      elements.set(entry.id, el);
      host.appendChild(el);
    });
  }
  render();

  /** Put the edited entry of a widget on the page: the widget is built again from it. */
  function rebuild(entry) {
    dirty = true; status.update();
    entries.set(entry.id, entry);
    const old = elements.get(entry.id);
    const el = buildWidget(conn, entry, conn.sources);
    place(entry, el);
    old.replaceWith(el);
    elements.set(entry.id, el);
    return el.problems;
  }

  const toast = createToast();
  const status = createStatusBar(conn, () => ({ info, dirty }));

  /** Write every change made on the page to the layout file. */
  async function save() {
    const next = layoutToSave(layout, entries, generated, active);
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
  host.addEventListener("spulse-settings", ev => {
    const entry = entries.get(ev.detail.id);
    const cls = entry && widgetClass(entry.type);
    if (!cls) return;
    panelTarget = null;
    selected = entry.id;
    for (const [id, el] of elements) place(entries.get(id), el);
    inspector.open(entry, cls.manifest, originals.get(entry.id));
  });

  // A widget changed its own properties (the explorer keeps how each socket is read): the page keeps them for "Save layout"
  host.addEventListener("spulse-props", ev => {
    const entry = entries.get(ev.detail.id);
    if (!entry) return;
    const props = { ...ev.detail.props };
    for (const k of Object.keys(props)) if (props[k] === undefined || (typeof props[k] === "object" && props[k] !== null && !Object.keys(props[k]).length)) delete props[k];
    entries.set(entry.id, { ...entry, props });
    dirty = true; status.update();
  });

  // The gear of a widget in a probe panel of the graph: the same settings panel, applied to the probe panel
  host.addEventListener("spulse-panel-settings", ev => {
    const { entry, manifest, original, onChange } = ev.detail;
    inspector.close();  // starts the form again: the viewer of the panel may have changed since
    panelTarget = { onChange };
    selected = null;
    for (const [id, el] of elements) place(entries.get(id), el);
    inspector.open(entry, manifest, original);
  });

  // A probe panel of the graph asks to become a widget of the page ("Pin").
  host.addEventListener("spulse-pin", ev => {
    const entry = pinnedEntry(entries.values(), (layout.grid || {}).cols || 12, ev.detail);
    const el = buildWidget(conn, entry, conn.sources);
    place(entry, el);
    entries.set(entry.id, entry);
    originals.set(entry.id, entry);
    elements.set(entry.id, el);
    host.appendChild(el);
    dirty = true; status.update();
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    toast.show(info && info.writable ? `Pinned ${entry.title || entry.id}: Save layout (gear) to keep it` : `Pinned ${entry.title || entry.id}`);
  });

  root.replaceChildren(bar, host);
  host.style.paddingBottom = "28px";  // room for the status bar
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
