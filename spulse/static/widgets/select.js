import { registerWidget } from "../sdk/widget.js";
import { ControlWidget } from "./control-base.js";

/** Drop-down list on a control. Options come from `props.options`, or from the bounds and step of the control. */
export class SelectWidget extends ControlWidget {
  static manifest = {
    type: "select", label: "Dropdown", apiVersion: 1,
    description: "Picks a control's value from a list.",
    accepts: ["control"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Label (defaults to the control's)." },
      options: { type: "array", description: "List of {value, label}; otherwise one entry per step between min and max (50 at most)." } } },
    size: { w: 3, h: 2, minW: 2, minH: 1 },
  };

  options() {
    if (this.props.options) {
      const bad = this.props.options.find(o => !o || typeof o.value !== "number");
      if (bad !== undefined) throw new Error("options must be a list of {value: number, label: string}");
      return this.props.options.map(o => ({ value: o.value, label: o.label ?? String(o.value) }));
    }
    const { min, max, step } = this.meta_;
    if (!step || (max - min) / step > 49) throw new Error("too many values: give props.options");
    const out = [];
    for (let v = min; v <= max + 1e-9; v += step) out.push({ value: +v.toFixed(9), label: String(+v.toFixed(9)) });
    return out;
  }

  build(row) {
    const k = document.createElement("span");
    k.className = "k";
    k.textContent = this.label;
    this.select = document.createElement("select");
    this.select.setAttribute("aria-label", this.label);
    for (const o of this.options()) {
      const opt = document.createElement("option");
      opt.value = String(o.value);
      opt.textContent = o.label + (this.meta_.unit ? " " + this.meta_.unit : "");
      this.select.appendChild(opt);
    }
    row.append(k, this.select);
    this.select.addEventListener("change", () => this.tracker.user(+this.select.value, true));
  }

  show() {
    this.select.value = String(this.tracker.shown);
  }
}
registerWidget(SelectWidget);
