import { registerWidget } from "../sdk/widget.js";
import { ControlWidget } from "./control-base.js";

/** Button that sets a control to a fixed value (an action: reset, trigger, preset). */
export class ButtonWidget extends ControlWidget {
  static manifest = {
    type: "button", label: "Bouton", apiVersion: 1,
    description: "Envoie une valeur fixe à un contrôle.",
    accepts: ["control"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Texte du bouton (sinon le libellé du contrôle)." },
      value: { type: "number", description: "Valeur envoyée (défaut : maximum du contrôle)." } } },
    size: { w: 2, h: 2, minW: 1, minH: 1 },
  };

  build(row) {
    this.btn = document.createElement("button");
    this.btn.textContent = this.label;
    row.appendChild(this.btn);
    this.btn.addEventListener("click", () => {
      const v = this.props.value ?? this.meta_.max;
      // the same value twice must still be sent: forget what was sent last
      this.tracker.sent = undefined;
      this.tracker.user(v, true);
    });
  }

  show() {
    this.btn.disabled = this.tracker.sending;
  }
}
registerWidget(ButtonWidget);
