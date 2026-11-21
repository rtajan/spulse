import { Widget, registerWidget } from "../sdk/widget.js";
import { formatNumber } from "../sdk/format.js";
import { ledState } from "../sdk/analysis-logic.js";

const CSS = `
.sp-led{display:flex;align-items:center;gap:10px;height:100%;padding:6px 12px;box-sizing:border-box}
.sp-led .dot{flex:none;width:18px;height:18px;border-radius:50%;background:var(--sp-line);box-shadow:inset 0 0 0 1px rgba(0,0,0,.15)}
.sp-led.ok .dot{background:#2e9d5b}.sp-led.warn .dot{background:#e0a100}.sp-led.bad .dot{background:var(--sp-bad)}
.sp-led .txt{min-width:0;display:flex;flex-direction:column}
.sp-led .k{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sp-led .v{color:var(--sp-muted);font:11px ui-monospace,Menlo,monospace;white-space:nowrap}
`;

const WORDS = { ok: "OK", warn: "warning", bad: "alert", none: "no value" };

/** A coloured pastille for a quantity or a 0/1 control: green, orange or red against two thresholds (the state is also written, not only coloured). */
export class StatusLed extends Widget {
  static manifest = {
    type: "status-led", label: "Status LED", apiVersion: 1,
    description: "A green, orange or red pastille for a quantity or a 0/1 control, against two thresholds.",
    accepts: ["scalar", "control"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Label (defaults to the source's)." },
      good: { type: "number", description: "Green from this value (a control defaults to 0.5, so that on is green; a quantity has none and stays grey without it)." },
      warn: { type: "number", description: "Orange from this value, between good and bad (optional)." },
      direction: { type: "string", enum: ["above", "below"], default: "above", description: "above: a higher value is better (SNR); below: a lower one is (error rate)." },
      digits: { type: "integer", minimum: 0, maximum: 6, default: 1, description: "Decimals of the value." },
      showValue: { type: "boolean", default: true, description: "Show the value under the label." } } },
    size: { w: 3, h: 2, minW: 2, minH: 1 },
  };

  onMount() {
    if (!document.getElementById("spulse-led-css")) {
      const s = document.createElement("style");
      s.id = "spulse-led-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.root = document.createElement("div");
    this.root.className = "sp-led none";
    this.root.setAttribute("role", "status");
    this.root.innerHTML = '<span class="dot"></span><span class="txt"><span class="k"></span><span class="v"></span></span>';
    this.body.appendChild(this.root);
  }

  onData(value) { this.last = value; this.requestRender(); }

  render() {
    const m = this.meta("source"), p = this.props;
    const good = p.good ?? (m.type === "control" ? 0.5 : undefined);
    const state = ledState(this.last, { good, warn: p.warn, direction: p.direction });
    const label = p.label || m.label || this.bindings.source || "";
    this.root.className = "sp-led " + state;
    this.root.querySelector(".k").textContent = label;
    this.root.querySelector(".v").textContent = (p.showValue ? `${formatNumber(this.last, p.digits)}${m.unit ? " " + m.unit : ""} · ` : "") + WORDS[state];
    this.root.setAttribute("aria-label", `${label}: ${WORDS[state]}`);
  }
}
registerWidget(StatusLed);
