import { Widget, registerWidget } from "../sdk/widget.js";
import { buildWidget } from "../sdk/build.js";

const CSS = `
.sp-controls{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px;padding:8px;box-sizing:border-box;align-content:start}
.sp-controls > *{height:64px;min-width:0}
.sp-controls .none{grid-column:1/-1;color:var(--sp-muted);font-size:12px;padding:6px 4px}
`;

/** Controls and quantities of the sequence that SPUlse itself does not show (sequence control, debug): the script's own. */
const INTERNAL = /^control:(sequence|sequence_reset|structures|debug_.*)$/;

/** The widget type that suits a source: a gauge for a bounded quantity, a tile for the others, a slider, toggle or button for a control. */
export function widgetFor(source) {
  if (source.type === "scalar") return "min" in source && "max" in source ? "gauge" : "kpi";
  if (source.type !== "control" || INTERNAL.test(source.id)) return null;
  if (source.momentary) return "button";
  return source.min === 0 && source.max === 1 && source.step === 1 ? "toggle" : "slider";
}

/**
 * Every control and quantity the script declared (`add_control`, `add_scalar`, `add_rate`), each in the widget that suits it.
 * Independent of the chain: the page does not need to know what the script declared.
 */
export class ControlsWidget extends Widget {
  static manifest = {
    type: "controls", label: "Controls", apiVersion: 1,
    description: "Every control and quantity declared by the script: sliders, toggles, buttons, gauges and tiles.",
    sources: {},
    props: { type: "object", properties: {} },
    size: { w: 12, h: 3, minW: 3, minH: 2 },
  };

  onMount() {
    if (!document.getElementById("spulse-controls-css")) {
      const s = document.createElement("style");
      s.id = "spulse-controls-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    const grid = document.createElement("div");
    grid.className = "sp-controls";
    this.body.appendChild(grid);
    let n = 0;
    const quantities = this.conn.sources.filter(s => s.type === "scalar"), commands = this.conn.sources.filter(s => s.type !== "scalar");
    for (const source of [...quantities, ...commands]) {   // the quantities first, then what can be set
      const type = widgetFor(source);
      if (!type) continue;
      grid.appendChild(buildWidget(this.conn, { id: `${this.widgetId}_${n++}`, type, source: source.id }, this.conn.sources));
    }
    if (!n) {
      const none = document.createElement("div");
      none.className = "none";
      none.textContent = "The script declares no control or quantity (add_control, add_scalar, add_rate).";
      grid.appendChild(none);
    }
  }
}
registerWidget(ControlsWidget);
