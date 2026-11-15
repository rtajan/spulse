import { registerWidget } from "../sdk/widget.js";
import { ControlWidget } from "./control-base.js";

/** Numeric field on a control: the value is sent on Enter or when the field loses focus. */
export class FieldWidget extends ControlWidget {
  static manifest = {
    type: "field", label: "Champ numérique", apiVersion: 1,
    description: "Saisie d'une valeur de contrôle au clavier.",
    accepts: ["control"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Libellé (sinon celui du contrôle)." } } },
    size: { w: 3, h: 2, minW: 2, minH: 1 },
  };

  build(row) {
    const m = this.meta_;
    const k = document.createElement("span");
    k.className = "k";
    k.textContent = this.label;
    this.input = document.createElement("input");
    Object.assign(this.input, { type: "number", min: m.min, max: m.max, step: m.step || "any" });
    this.input.setAttribute("aria-label", this.label);
    this.input.style.width = "90px";
    this.unit = document.createElement("span");
    this.unit.className = "hint";
    this.unit.textContent = m.unit || "";
    row.append(k, this.input, this.unit);
    this.input.addEventListener("keydown", e => { if (e.key === "Enter") this.input.blur(); });
    this.input.addEventListener("change", () => {
      if (this.input.value === "" || !Number.isFinite(+this.input.value)) { this.requestRender(); return; }
      this.tracker.user(+this.input.value, true);
    });
  }

  show() {
    // do not overwrite what the user is typing
    if (document.activeElement !== this.input) this.input.value = this.tracker.shown;
  }
}
registerWidget(FieldWidget);
