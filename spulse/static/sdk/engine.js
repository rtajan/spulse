/*
 * Rendering engine: reads a layout, places the widgets on a grid, binds them to sources.
 *
 *   import { mount } from "/spulse/sdk/engine.js";
 *   mount(document.getElementById("app"));
 */
import { Connection } from "./connection.js";
import { Widget, widgetClass, Placeholder } from "./widget.js";
import { applyProps, resolveSources, gridPlacement } from "./logic.js";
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

function placeholder(conn, entry, message) {
  const el = new Placeholder().init({ conn, id: entry.id, title: entry.title || entry.type });
  el.showError(message);
  return el;
}

/**
 * Build a widget element for one layout entry. Problems with its type, sources or
 * properties are shown in its own frame and never stop the other widgets.
 */
export function buildWidget(conn, entry, sources) {
  const cls = widgetClass(entry.type);
  if (!cls) return placeholder(conn, entry, `unknown widget type "${entry.type}"`);
  const manifest = cls.manifest;
  const { bindings, errors: srcErrors } = resolveSources(entry, manifest, sources);
  const { props, errors: propErrors } = applyProps(manifest.props, entry.props);
  const el = new cls().init({ conn, id: entry.id, title: entry.title, props, bindings });
  for (const e of [...srcErrors, ...propErrors]) el.showError(e);
  return el;
}

/** Display the layout in `root`. Returns `{conn, close}`. */
export async function mount(root, opts = {}) {
  injectTheme(opts.theme);
  const server = opts.server || location.origin;
  const conn = await new Connection(server).open();
  conn.onRestart = () => location.reload();
  const layout = opts.layout || await (await fetch(server + "/api/layout", { cache: "no-store" })).json();

  const grid = layout.grid || {};
  const host = document.createElement("spulse-dashboard");
  host.style.gridTemplateColumns = `repeat(${grid.cols || 12}, minmax(0, 1fr))`;
  host.style.gridAutoRows = `${grid.rowHeight || 40}px`;
  host.style.gap = `${grid.gap ?? 8}px`;
  if (layout.title) document.title = layout.title;

  layout.widgets.forEach((entry, i) => {
    const el = buildWidget(conn, { id: `w${i}`, ...entry }, conn.sources);
    Object.assign(el.style, gridPlacement(entry));
    host.appendChild(el);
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
  return { conn, close: () => { root.replaceChildren(); chip.remove(); conn.close(); } };
}
