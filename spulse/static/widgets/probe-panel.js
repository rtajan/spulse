import { buildWidget } from "../sdk/build.js";

const CSS = `
.sp-graph-split{display:flex;height:100%;min-width:0}
.sp-graph-main{flex:1 1 0;min-width:0;height:100%;position:relative}
.sp-graph-dock{display:none;flex:0 0 clamp(300px,42%,560px);min-width:0;height:100%;flex-direction:column;border-left:1px solid var(--sp-line);
  background:var(--sp-panel-2);overflow-y:auto}
.sp-graph-dock.has-panels{display:flex}
.sp-probe-panel{flex:1 1 0;min-height:200px;display:flex;flex-direction:column;background:var(--sp-panel);border-bottom:1px solid var(--sp-line);
  font:12px system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--sp-text)}
.sp-probe-panel:last-child{border-bottom:0}
.sp-probe-panel:first-child header{padding-right:34px}  /* room for the settings gear of the widget, at the top right */
.sp-probe-panel header{display:flex;align-items:center;gap:6px;padding:5px 8px;border-bottom:1px solid var(--sp-line)}
.sp-probe-panel header b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sp-probe-panel header .sub{color:var(--sp-muted);font-weight:400}
.sp-probe-panel select,.sp-probe-panel button{font:inherit;padding:2px 6px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text)}
.sp-probe-panel button{cursor:pointer;border:0;background:transparent;font-size:16px;line-height:1;padding:0 4px}
.sp-probe-panel button.pin{font-size:11px;font-weight:600;padding:2px 6px;border:1px solid var(--sp-line);border-radius:6px;color:var(--sp-muted)}
.sp-probe-panel button.pin:hover{color:var(--sp-text);border-color:var(--sp-accent)}
.sp-probe-panel .view{flex:1;min-height:0;position:relative;display:flex}
.sp-probe-panel .view > .spulse-widget{flex:1;border:0;border-radius:0}
.sp-probe-panel .view .sp-gear{display:none}
`;

/** The viewers a probe offers, by kind of source; the first one is shown first, like an oscilloscope probe shows the signal in time. */
export const VIEWERS = {
  complex_vector: ["iq-time", "constellation", "periodogram", "waterfall", "socket-table"],
  vector: ["iq-time", "periodogram", "waterfall", "socket-table"],
};
const LABELS = { constellation: "Constellation", periodogram: "Spectrum", waterfall: "Waterfall", "iq-time": "Time", "socket-table": "Table" };

/** The split of the graph widget: the graph on the left, a dock for the probe panels on the right. */
export function createSplit(body) {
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
  split.append(main, dock);
  body.appendChild(split);
  return { main, dock };
}

/**
 * A panel of the dock that shows the source of a probe with a signal widget. The panels of the open probes
 * are stacked in the dock, which appears with the first one and goes away with the last. While a panel is
 * open its widget is subscribed, so the tap copies; closing it stops the tap.
 */
export class ProbePanel {
  constructor({ dock, conn, probe, onClose }) {
    this.dock = dock; this.conn = conn; this.probe = probe; this.onClose = onClose;
    this.viewers = VIEWERS[probe.type] || ["socket-table"];
    this.type = this.viewers[0];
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
    this.select.addEventListener("change", () => { this.type = this.select.value; this.show(); });
    // Pin: the page gets a widget showing this probe with this viewer (engine.js listens to "spulse-pin")
    const pin = document.createElement("button");
    pin.type = "button"; pin.className = "pin"; pin.textContent = "Pin";
    pin.title = "Add this view to the page (then Save layout to keep it)";
    pin.setAttribute("aria-label", `Pin ${probe.name} to the page`);
    pin.addEventListener("click", () => this.el.dispatchEvent(new CustomEvent("spulse-pin", { bubbles: true,
      detail: { type: this.type, source: probe.id, title: probe.name } })));
    const close = document.createElement("button");
    close.type = "button"; close.className = "close"; close.textContent = "×"; close.title = "Stop observing"; close.setAttribute("aria-label", `Stop observing ${probe.name}`);
    close.addEventListener("click", () => this.close());
    head.append(title, this.select, pin, close);
    this.view = document.createElement("div");
    this.view.className = "view";
    this.el.append(head, this.view);
    this.el.addEventListener("keydown", e => { if (e.key === "Escape") this.close(); });
    dock.appendChild(this.el);
    dock.classList.add("has-panels");
    this.show();
  }

  show() {
    const widget = buildWidget(this.conn, { id: "probe-" + this.probe.name, type: this.type, source: this.probe.id }, this.conn.sources);
    this.view.replaceChildren(widget);
  }

  close() {
    this.el.remove();
    if (!this.dock.children.length) this.dock.classList.remove("has-panels");
    this.onClose(this.probe);
  }
}
