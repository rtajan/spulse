import { registerWidget } from "../sdk/widget.js";
import { decimalsOf, withUnit } from "../sdk/format.js";
import { ControlWidget } from "./control-base.js";

/** Slider on a control. A `live` control is sent while the slider moves, the others once it is released. */
export class SliderWidget extends ControlWidget {
  static manifest = {
    type: "slider", label: "Curseur", apiVersion: 1,
    description: "Règle un contrôle entre ses bornes.",
    accepts: ["control"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Libellé (sinon celui du contrôle)." } } },
    size: { w: 4, h: 2, minW: 2, minH: 1 },
  };

  build(row) {
    const m = this.meta_;
    this.decimals = decimalsOf(m.step);
    const k = document.createElement("span");
    k.className = "k";
    k.textContent = this.label;
    this.input = document.createElement("input");
    Object.assign(this.input, { type: "range", min: m.min, max: m.max, step: m.step || "any" });
    this.input.setAttribute("aria-label", this.label);
    this.out = document.createElement("span");
    this.out.className = "val";
    row.append(k, this.input, this.out);
    this.input.addEventListener("pointerdown", () => this.tracker.hold());
    this.input.addEventListener("input", () => this.tracker.user(+this.input.value, !!m.live));
    this.input.addEventListener("change", () => this.tracker.user(+this.input.value, true));
  }

  show() {
    const v = this.tracker.shown;
    if (+this.input.value !== v) this.input.value = v;
    this.out.textContent = withUnit(v.toFixed(this.decimals), this.meta_.unit);
  }
}
registerWidget(SliderWidget);
