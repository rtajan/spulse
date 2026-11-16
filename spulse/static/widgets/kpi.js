import { Widget, registerWidget } from "../sdk/widget.js";
import { formatNumber, withUnit, sparklinePoints } from "../sdk/format.js";

const CSS = `
.sp-kpi{display:flex;flex-direction:column;justify-content:center;gap:2px;height:100%;padding:8px 12px;box-sizing:border-box}
.sp-kpi .k{color:var(--sp-muted);font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.03em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sp-kpi .v{font:600 24px/1.1 ui-monospace,Menlo,monospace;white-space:nowrap}
.sp-kpi .v small{font-size:12px;font-weight:400;color:var(--sp-muted);margin-left:4px}
.sp-kpi svg{width:100%;height:28px;margin-top:2px;display:block}
.sp-kpi polyline{fill:none;stroke:var(--sp-accent);stroke-width:1.5;vector-effect:non-scaling-stroke}
`;

/** Big number with its recent history, for any scalar source. */
export class KpiWidget extends Widget {
  static manifest = {
    type: "kpi", label: "KPI tile", apiVersion: 1,
    description: "Value of a quantity and its recent history.",
    accepts: ["scalar"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Label (defaults to the source's)." },
      unit: { type: "string", description: "Unit (defaults to the source's)." },
      digits: { type: "integer", minimum: 0, maximum: 6, default: 1, description: "Decimals." },
      history: { type: "integer", minimum: 0, maximum: 600, default: 60, description: "Values kept for the curve (0: no curve)." } } },
    size: { w: 3, h: 2, minW: 2, minH: 2 },
  };

  onMount() {
    if (!document.getElementById("spulse-kpi-css")) {
      const s = document.createElement("style");
      s.id = "spulse-kpi-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.history = [];
    const root = document.createElement("div");
    root.className = "sp-kpi";
    this.k = document.createElement("div");
    this.k.className = "k";
    this.v = document.createElement("div");
    this.v.className = "v";
    root.append(this.k, this.v);
    if (this.props.history > 0) {
      this.svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      this.svg.setAttribute("viewBox", "0 0 100 28");
      this.svg.setAttribute("preserveAspectRatio", "none");
      this.line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
      this.svg.appendChild(this.line);
      root.appendChild(this.svg);
    }
    this.body.appendChild(root);
  }

  onData(value) {
    if (typeof value === "number" && Number.isFinite(value)) {
      this.history.push(value);
      if (this.history.length > this.props.history) this.history.splice(0, this.history.length - this.props.history);
    }
    this.last = value;
    this.requestRender();
  }

  render() {
    const m = this.meta("source");
    this.k.textContent = this.props.label || m.label || this.bindings.source || "";
    const unit = this.props.unit ?? m.unit ?? "";
    this.v.innerHTML = "";
    this.v.append(formatNumber(this.last, this.props.digits));
    if (unit) { const u = document.createElement("small"); u.textContent = unit; this.v.appendChild(u); }
    if (this.line) this.line.setAttribute("points", sparklinePoints(this.history, 100, 28));
  }
}
registerWidget(KpiWidget);
