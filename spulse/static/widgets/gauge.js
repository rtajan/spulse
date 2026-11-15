import { Widget, registerWidget } from "../sdk/widget.js";
import { formatNumber, fraction } from "../sdk/format.js";

const CSS = `
.sp-gauge{display:flex;flex-direction:column;justify-content:center;gap:6px;height:100%;padding:8px 12px;box-sizing:border-box}
.sp-gauge .top{display:flex;align-items:baseline;justify-content:space-between;gap:8px}
.sp-gauge .k{color:var(--sp-muted);font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.03em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sp-gauge .v{font:600 18px/1.1 ui-monospace,Menlo,monospace;white-space:nowrap}
.sp-gauge .bar{height:10px;border-radius:5px;background:var(--sp-line);overflow:hidden}
.sp-gauge .bar i{display:block;height:100%;width:0;border-radius:5px;background:var(--sp-accent);transition:width .25s}
.sp-gauge .bar i.warn{background:#e0a100}
.sp-gauge .bar i.alarm{background:var(--sp-bad)}
.sp-gauge .range{display:flex;justify-content:space-between;color:var(--sp-muted);font-size:10px}
`;

/** Level of a scalar between a minimum and a maximum (FIFO fill, load...), colored past two thresholds. */
export class GaugeWidget extends Widget {
  static manifest = {
    type: "gauge", label: "Jauge", apiVersion: 1,
    description: "Niveau d'une grandeur entre deux bornes, avec seuils d'alerte.",
    accepts: ["scalar"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Libellé (sinon celui de la source)." },
      unit: { type: "string", description: "Unité (sinon celle de la source)." },
      min: { type: "number", description: "Borne basse (sinon celle de la source, sinon 0)." },
      max: { type: "number", description: "Borne haute (sinon celle de la source, sinon 100)." },
      warn: { type: "number", description: "Au-delà : orange." },
      alarm: { type: "number", description: "Au-delà : rouge." },
      digits: { type: "integer", minimum: 0, maximum: 6, default: 0, description: "Décimales." } } },
    size: { w: 3, h: 2, minW: 2, minH: 2 },
  };

  onMount() {
    if (!document.getElementById("spulse-gauge-css")) {
      const s = document.createElement("style");
      s.id = "spulse-gauge-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    const root = document.createElement("div");
    root.className = "sp-gauge";
    root.innerHTML = '<div class="top"><span class="k"></span><span class="v"></span></div>' +
      '<div class="bar"><i></i></div><div class="range"><span></span><span></span></div>';
    this.body.appendChild(root);
    this.q = s => root.querySelector(s);
    this.rangeEls = root.querySelectorAll(".range span");
  }

  onData(value) { this.last = value; this.requestRender(); }

  render() {
    const m = this.meta("source");
    const min = this.props.min ?? m.min ?? 0, max = this.props.max ?? m.max ?? 100;
    const unit = this.props.unit ?? m.unit ?? "";
    const d = this.props.digits;
    this.q(".k").textContent = this.props.label || m.label || this.bindings.source || "";
    this.q(".v").textContent = formatNumber(this.last, d) + (unit ? " " + unit : "");
    const bar = this.q(".bar i");
    bar.style.width = (fraction(this.last, min, max) * 100).toFixed(1) + "%";
    const v = this.last;
    bar.className = this.props.alarm !== undefined && v >= this.props.alarm ? "alarm"
      : this.props.warn !== undefined && v >= this.props.warn ? "warn" : "";
    const [lo, hi] = this.rangeEls;
    lo.textContent = formatNumber(min, d);
    hi.textContent = formatNumber(max, d);
  }
}
registerWidget(GaugeWidget);
