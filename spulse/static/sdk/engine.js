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

export { buildWidget };

/** The layout as saved: the widgets as they are now on the page, without the ids the engine generated. */
export function layoutToSave(layout, entries, generated) {
  const widgets = [...entries.values()].map(e => {
    if (!generated.has(e.id)) return e;
    const { id, ...rest } = e;
    return rest;
  });
  return { ...layout, widgets };
}

/** Display the layout in `root`. Returns `{conn, entries, inspector, close}`.
 *
 * The page follows the layout file: when it changes on disk (`/api/layout/info` gives its version), the
 * widgets are built again from it. The settings panel can save the page to that file. */
export async function mount(root, opts = {}) {
  injectTheme(opts.theme);
  const server = opts.server || location.origin;
  const conn = await new Connection(server).open();
  conn.onRestart = () => location.reload();
  const getJSON = async path => (await fetch(server + path, { cache: "no-store" })).json();
  let layout = opts.layout || await getJSON("/api/layout");
  let info = opts.layout ? null : await getJSON("/api/layout/info").catch(() => null);

  const host = document.createElement("spulse-dashboard");
  const entries = new Map(), elements = new Map(), originals = new Map(), generated = new Set();
  let selected = null;
  const place = (entry, el) => { Object.assign(el.style, gridPlacement(entry)); el.classList.toggle("sp-selected", entry.id === selected); };

  function render() {
    const grid = layout.grid || {};
    host.style.gridTemplateColumns = `repeat(${grid.cols || 12}, minmax(0, 1fr))`;
    host.style.gridAutoRows = `${grid.rowHeight || 40}px`;
    host.style.gap = `${grid.gap ?? 8}px`;
    if (layout.title) document.title = layout.title;
    for (const el of elements.values()) el.remove();
    entries.clear(); elements.clear(); originals.clear(); generated.clear();
    layout.widgets.forEach((raw, i) => {
      const entry = { id: `w${i}`, ...raw };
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
    entries.set(entry.id, entry);
    const old = elements.get(entry.id);
    const el = buildWidget(conn, entry, conn.sources);
    place(entry, el);
    old.replaceWith(el);
    elements.set(entry.id, el);
    return el.problems;
  }

  const toast = createToast();

  /** Write every change made on the page to the layout file. */
  async function save() {
    const next = layoutToSave(layout, entries, generated);
    const r = await fetch(server + "/api/layout", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(next) });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
    info = body;
    layout = next;
    for (const [id, e] of entries) originals.set(id, e);
    toast.show(`Saved to ${body.path}`);
    return body;
  }

  // Settings panel of a widget: opened by the gear of its frame.
  const inspector = createInspector({
    sources: conn.sources,
    onChange: entry => rebuild(entry),
    onClose: () => { selected = null; for (const [id, el] of elements) place(entries.get(id), el); },
    saveInfo: () => info,
    onSave: save,
    onCopy: entry => toast.show(copyText(JSON.stringify(entry)) ? "Widget JSON copied" : "Copy refused by the browser"),
  });
  host.addEventListener("spulse-settings", ev => {
    const entry = entries.get(ev.detail.id);
    const cls = entry && widgetClass(entry.type);
    if (!cls) return;
    selected = entry.id;
    for (const [id, el] of elements) place(entries.get(id), el);
    inspector.open(entry, cls.manifest, originals.get(entry.id));
  });

  root.replaceChildren(host);
  // The page works over HTTP polling when the WebSocket is not available (port taken, firewall...):
  // slower and without live signals. Say so rather than look broken.
  const chip = document.createElement("div");
  chip.style.cssText = "position:fixed;right:10px;bottom:10px;padding:4px 10px;border-radius:999px;font:11px system-ui,sans-serif;" +
    "background:var(--sp-panel);color:var(--sp-bad);border:1px solid var(--sp-bad);display:none;z-index:10";
  chip.textContent = "WebSocket unavailable: polling once a second";
  chip.setAttribute("role", "status");
  document.body.appendChild(chip);
  const showStatus = s => { chip.style.display = s === "http" ? "block" : "none"; };
  conn.onStatus = showStatus;
  showStatus(conn.status);

  // Follow the layout file: reload the widgets when it changed on disk, say so when it is broken.
  let lastError = info && info.error;
  const follow = info && setInterval(async () => {
    let next;
    try { next = await getJSON("/api/layout/info"); } catch { return; }
    if (next.error && next.error !== lastError) toast.show(`Layout file not loaded, the page keeps the previous one: ${next.error}`, true);
    lastError = next.error;
    if (next.version === info.version) { info = next; return; }
    info = next;
    if (next.error) return;
    try { layout = await getJSON("/api/layout"); } catch { return; }
    inspector.close();
    render();
    toast.show("Layout reloaded from " + (next.path || "the server"));
  }, opts.followPeriod || 1500);

  return { conn, entries, inspector, save, close: () => {
    clearInterval(follow); root.replaceChildren(); chip.remove(); toast.remove(); inspector.destroy(); conn.close();
  } };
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
  el.style.cssText = "position:fixed;left:50%;bottom:14px;transform:translateX(-50%);max-width:min(640px,90vw);padding:6px 14px;" +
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
