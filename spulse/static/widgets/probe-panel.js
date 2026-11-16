import { buildWidget } from "../sdk/build.js";
import { widgetClass } from "../sdk/widget.js";

const CSS = `
.sp-graph-split{display:flex;height:100%;min-width:0}
.sp-graph-main{flex:1 1 0;min-width:0;height:100%;position:relative}
.sp-graph-handle{display:none;flex:0 0 7px;margin:0 -3px;z-index:3;cursor:col-resize;touch-action:none;background:transparent;position:relative}
.sp-graph-handle::after{content:"";position:absolute;left:3px;top:0;bottom:0;width:1px;background:var(--sp-line)}
.sp-graph-handle:hover::after,.sp-graph-handle:focus-visible::after,.sp-graph-handle.drag::after{left:2px;width:3px;background:var(--sp-accent)}
.sp-graph-handle:focus-visible{outline:none}
.sp-graph-split:has(.sp-graph-dock.has-panels) .sp-graph-handle{display:block}
.sp-graph-dock{display:none;flex:0 0 clamp(300px,42%,560px);min-width:0;height:100%;flex-direction:column;border-left:1px solid var(--sp-line);
  background:var(--sp-panel-2);overflow-y:auto}
.sp-graph-dock.has-panels{display:flex}
.sp-tabs{display:none;flex:0 0 auto;gap:2px;padding:4px 6px 0;border-bottom:1px solid var(--sp-line);overflow-x:auto;background:var(--sp-panel-2);
  font:12px system-ui,-apple-system,"Segoe UI",sans-serif}
.sp-graph-dock.tabbed .sp-tabs{display:flex}
.sp-tabs .tab{display:flex;align-items:center;gap:2px;flex:0 0 auto;max-width:180px;border:1px solid var(--sp-line);border-bottom:0;border-radius:6px 6px 0 0;
  background:var(--sp-panel-2);color:var(--sp-muted)}
.sp-tabs .tab.active{background:var(--sp-panel);color:var(--sp-text);border-bottom:1px solid var(--sp-panel);margin-bottom:-1px}
.sp-tabs .tab button{font:inherit;color:inherit;background:transparent;border:0;cursor:pointer;padding:4px 6px}
.sp-tabs .tab button.label{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding-right:2px}
.sp-tabs .tab button.x{font-size:14px;line-height:1;padding:4px 5px}
.sp-tabs .tab button:hover{color:var(--sp-text)}
.sp-tabs .tab button:focus-visible{outline:2px solid var(--sp-accent);outline-offset:-2px;border-radius:4px}
.sp-graph-dock.tabbed .sp-probe-panel{display:none;min-height:0}
.sp-graph-dock.tabbed .sp-probe-panel.active{display:flex}
.sp-probe-panel{flex:1 1 0;min-height:200px;display:flex;flex-direction:column;background:var(--sp-panel);border-bottom:1px solid var(--sp-line);
  font:12px system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--sp-text)}
.sp-probe-panel:last-child{border-bottom:0}
.sp-probe-panel header{display:flex;align-items:center;gap:6px;padding:5px 8px;border-bottom:1px solid var(--sp-line)}
.sp-probe-panel header b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sp-probe-panel header .sub{color:var(--sp-muted);font-weight:400}
.sp-probe-panel select,.sp-probe-panel button{font:inherit;padding:2px 6px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text)}
.sp-probe-panel button{cursor:pointer;border:0;background:transparent;font-size:16px;line-height:1;padding:0 4px}
.sp-probe-panel button.pin{font-size:11px;font-weight:600;padding:2px 6px;border:1px solid var(--sp-line);border-radius:6px;color:var(--sp-muted)}
.sp-probe-panel button.pin:hover{color:var(--sp-text);border-color:var(--sp-accent)}
.sp-probe-panel .view{flex:1;min-height:0;position:relative;display:flex}
.sp-probe-panel .view > .spulse-widget{flex:1;border:0;border-radius:0}
`;

/** The viewers a probe offers, by kind of source; the first one is shown first, like an oscilloscope probe shows the signal in time. */
export const VIEWERS = {
  complex_vector: ["iq-time", "constellation", "periodogram", "waterfall", "histogram", "socket-table"],
  vector: ["iq-time", "periodogram", "waterfall", "histogram", "socket-table"],
};
const LABELS = { constellation: "Constellation", periodogram: "Spectrum", waterfall: "Waterfall", "iq-time": "Time", histogram: "Histogram", "socket-table": "Table" };

const WIDTH_KEY = "spulse.dockWidth";
const MIN_DOCK = 240, MIN_MAIN = 160;

/** Make the handle resize the dock: by dragging, with the arrow keys; double-click goes back to the default width. */
function enableResize(split, handle, dock) {
  const limits = () => [MIN_DOCK, Math.max(MIN_DOCK, split.clientWidth - MIN_MAIN)];
  const set = (px, save = true) => {
    const [lo, hi] = limits();
    const w = Math.round(Math.min(hi, Math.max(lo, px)));
    dock.style.flexBasis = w + "px";
    handle.setAttribute("aria-valuenow", String(w));
    if (save) try { localStorage.setItem(WIDTH_KEY, String(w)); } catch { /* storage may be blocked */ }
    return w;
  };
  try { const w = +localStorage.getItem(WIDTH_KEY); if (w > 0) dock.style.flexBasis = w + "px"; } catch { /* ignore */ }
  handle.addEventListener("pointerdown", e => {
    handle.setPointerCapture(e.pointerId);
    handle.classList.add("drag");
    const move = ev => set(split.getBoundingClientRect().right - ev.clientX);
    const up = () => {
      handle.classList.remove("drag");
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.removeEventListener("pointercancel", up);
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
    handle.addEventListener("pointercancel", up);
    e.preventDefault();
  });
  handle.addEventListener("keydown", e => {
    const step = e.shiftKey ? 80 : 20;
    if (e.key === "ArrowLeft") set(dock.getBoundingClientRect().width + step);
    else if (e.key === "ArrowRight") set(dock.getBoundingClientRect().width - step);
    else return;
    e.preventDefault();
  });
  handle.addEventListener("dblclick", () => {
    dock.style.flexBasis = "";
    handle.removeAttribute("aria-valuenow");
    try { localStorage.removeItem(WIDTH_KEY); } catch { /* ignore */ }
  });
}

/** The split of the graph widget: the graph on the left, a dock for the probe panels on the right. */
export function createSplit(body, { tabs = true } = {}) {
  if (!document.getElementById("spulse-probe-css")) {
    const s = document.createElement("style");
    s.id = "spulse-probe-css";
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  const split = document.createElement("div");
  split.className = "sp-graph-split";
  const main = document.createElement("div");
  main.className = "sp-graph-main";
  const dock = document.createElement("div");
  dock.className = "sp-graph-dock";
  dock.setAttribute("role", "region");
  dock.setAttribute("aria-label", "Observed probes");
  const handle = document.createElement("div");
  handle.className = "sp-graph-handle";
  handle.setAttribute("role", "separator");
  handle.setAttribute("aria-orientation", "vertical");
  handle.setAttribute("aria-label", "Width of the probe panels (arrows to resize, double-click to reset)");
  handle.tabIndex = 0;
  handle.title = "Drag to resize, double-click to reset";
  split.append(main, handle, dock);
  body.appendChild(split);
  enableResize(split, handle, dock);
  dock._tabs = new DockTabs(dock, tabs);
  return { main, dock };
}

/**
 * The open panels of a dock. As tabs (the default) one panel shows at a time, with a strip of tabs to move between them
 * (click, or the arrow keys, Home and End on a tab); the one just opened is shown, and a panel that is not shown
 * is not subscribed, so its tap stops copying until its tab is chosen. Stacked (`tabs: false`), every panel shows.
 */
class DockTabs {
  constructor(dock, tabbed) {
    this.dock = dock; this.tabbed = tabbed; this.panels = []; this.active = null;
    this.bar = document.createElement("div");
    this.bar.className = "sp-tabs";
    this.bar.setAttribute("role", "tablist");
    this.bar.setAttribute("aria-label", "Observed probes");
    dock.classList.toggle("tabbed", tabbed);
    dock.prepend(this.bar);
  }

  add(panel) {
    this.panels.push(panel);
    this.dock.classList.add("has-panels");
    this.activate(panel);
  }

  remove(panel) {
    const k = this.panels.indexOf(panel);
    if (k < 0) return;
    this.panels.splice(k, 1);
    if (!this.panels.length) { this.active = null; this.dock.classList.remove("has-panels"); }
    else if (this.active === panel) this.activate(this.panels[Math.min(k, this.panels.length - 1)]);
    this.render();
  }

  activate(panel) {
    if (!this.tabbed) { this.active = panel; panel.setActive(true); this.render(); return; }
    for (const p of this.panels) if (p !== panel) p.setActive(false);
    this.active = panel;
    panel.setActive(true);
    this.render();
  }

  render() {
    this.bar.replaceChildren();
    if (!this.tabbed) return;
    for (const p of this.panels) {
      const tab = document.createElement("div");
      const on = p === this.active;
      tab.className = "tab" + (on ? " active" : "");
      const label = document.createElement("button");
      label.type = "button"; label.className = "label"; label.textContent = p.probe.name;
      label.title = `${p.probe.name} (${p.probe.type.replace("_", " ")})`;
      label.setAttribute("role", "tab");
      label.setAttribute("aria-selected", String(on));
      label.tabIndex = on ? 0 : -1;
      label.addEventListener("click", () => this.activate(p));
      label.addEventListener("keydown", e => {
        const k = this.panels.indexOf(p), n = this.panels.length;
        const to = e.key === "ArrowRight" ? (k + 1) % n : e.key === "ArrowLeft" ? (k + n - 1) % n : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : null;
        if (to === null) return;
        e.preventDefault();
        this.activate(this.panels[to]);
        this.bar.querySelectorAll('[role="tab"]')[to].focus();
      });
      const x = document.createElement("button");
      x.type = "button"; x.className = "x"; x.textContent = "×"; x.title = "Stop observing"; x.setAttribute("aria-label", `Close ${p.probe.name}`);
      x.addEventListener("click", () => p.close());
      tab.append(label, x);
      this.bar.appendChild(tab);
    }
  }
}

/**
 * A panel of the dock that shows the source of a probe with a signal widget. The panels of the open probes
 * are tabs of the dock (or stacked in it), which appears with the first one and goes away with the last. While a panel is
 * open its widget is subscribed, so the tap copies; closing it stops the tap.
 */
export class ProbePanel {
  constructor({ dock, conn, probe, onClose }) {
    this.dock = dock; this.conn = conn; this.probe = probe; this.onClose = onClose;
    this.viewers = VIEWERS[probe.type] || ["socket-table"];
    this.entry = { id: "probe-" + probe.name, type: this.viewers[0], source: probe.id, props: {} };
    this.el = document.createElement("section");
    this.el.className = "sp-probe-panel";
    this.el.setAttribute("aria-label", `Probe ${probe.name}`);
    const head = document.createElement("header");
    const title = document.createElement("b");
    title.textContent = probe.name + " ";
    const sub = document.createElement("span");
    sub.className = "sub";
    sub.textContent = probe.type.replace("_", " ");
    title.appendChild(sub);
    this.select = document.createElement("select");
    this.select.setAttribute("aria-label", `Viewer of ${probe.name}`);
    for (const v of this.viewers) {
      const o = document.createElement("option");
      o.value = v; o.textContent = LABELS[v] || v;
      this.select.appendChild(o);
    }
    this.select.addEventListener("change", () => {
      // the settings that the new viewer does not know are left behind (the periodogram has `avg`, the waterfall not)
      const known = (widgetClass(this.select.value)?.manifest.props || {}).properties || {};
      const props = Object.fromEntries(Object.entries(this.entry.props || {}).filter(([k]) => k in known));
      this.entry = { ...this.entry, type: this.select.value, props };
      this.show();
    });
    // Pin: the page gets a widget showing this probe with this viewer (engine.js listens to "spulse-pin")
    const pin = document.createElement("button");
    pin.type = "button"; pin.className = "pin"; pin.textContent = "Pin";
    pin.title = "Add this view to the page (then Save layout to keep it)";
    pin.setAttribute("aria-label", `Pin ${probe.name} to the page`);
    pin.addEventListener("click", () => this.el.dispatchEvent(new CustomEvent("spulse-pin", { bubbles: true,
      detail: { type: this.entry.type, source: this.entry.source, title: this.entry.title || probe.name, props: this.entry.props } })));
    const close = document.createElement("button");
    close.type = "button"; close.className = "close"; close.textContent = "×"; close.title = "Stop observing"; close.setAttribute("aria-label", `Stop observing ${probe.name}`);
    close.addEventListener("click", () => this.close());
    head.append(title, this.select, pin, close);
    this.view = document.createElement("div");
    this.view.className = "view";
    this.el.append(head, this.view);
    this.el.addEventListener("keydown", e => { if (e.key === "Escape" && !e.defaultPrevented) this.close(); });
    // The gear of the widget of this panel: the page opens its settings panel on the entry of the panel
    this.el.addEventListener("spulse-settings", ev => {
      ev.stopPropagation();
      const cls = widgetClass(this.entry.type);
      if (!cls) return;
      this.el.dispatchEvent(new CustomEvent("spulse-panel-settings", { bubbles: true, detail: {
        entry: this.entry, manifest: cls.manifest, original: { ...this.entry, props: {} },
        onChange: next => this.apply(next),
      } }));
    });
    this.active = false;
    dock.appendChild(this.el);
    dock._tabs.add(this);   // shows it (and hides the others, as tabs)
  }

  /** Shown or hidden by the dock. A hidden panel has no widget: it is not subscribed and its tap stops copying. */
  setActive(on) {
    this.active = on;
    this.el.classList.toggle("active", on);
    if (on) this.show(); else this.view.replaceChildren();
  }

  show() {
    const widget = buildWidget(this.conn, this.entry, this.conn.sources);
    this.view.replaceChildren(widget);
    return widget.problems;
  }

  /** The settings panel changed the entry of this panel: show the widget again with it. */
  apply(next) {
    this.entry = { ...next, id: this.entry.id };
    if (this.select.value !== this.entry.type) this.select.value = this.entry.type;
    return this.show();
  }

  close() {
    this.el.remove();
    this.dock._tabs.remove(this);
    this.onClose(this.probe);
  }
}
