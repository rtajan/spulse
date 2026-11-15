import { registerWidget } from "../sdk/widget.js";
import { ControlWidget } from "./control-base.js";

/** Switch on a control with two values (by default its minimum and maximum). */
export class ToggleWidget extends ControlWidget {
  static manifest = {
    type: "toggle", label: "Interrupteur", apiVersion: 1,
    description: "Bascule un contrôle entre deux valeurs.",
    accepts: ["control"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Libellé (sinon celui du contrôle)." },
      on: { type: "number", description: "Valeur « allumé » (défaut : maximum du contrôle)." },
      off: { type: "number", description: "Valeur « éteint » (défaut : minimum du contrôle)." } } },
    size: { w: 3, h: 2, minW: 2, minH: 1 },
  };

  build(row) {
    const m = this.meta_;
    this.on = this.props.on ?? m.max;
    this.off = this.props.off ?? m.min;
    const k = document.createElement("span");
    k.className = "k";
    k.textContent = this.label;
    this.sw = document.createElement("button");
    this.sw.className = "switch";
    this.sw.setAttribute("role", "switch");
    this.sw.setAttribute("aria-label", this.label);
    row.append(k, this.sw);
    this.sw.addEventListener("click", () => this.tracker.user(this.tracker.shown === this.on ? this.off : this.on, true));
  }

  show() {
    this.sw.setAttribute("aria-checked", String(this.tracker.shown === this.on));
  }
}
registerWidget(ToggleWidget);
