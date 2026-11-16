import { registerWidget } from "../sdk/widget.js";
import { ControlWidget } from "./control-base.js";

/** Button that sets a control to a fixed value (an action: reset, trigger, preset). */
export class ButtonWidget extends ControlWidget {
  static manifest = {
    type: "button", label: "Button", apiVersion: 1,
    description: "Sends a fixed value to a control.",
    accepts: ["control"],
    props: { type: "object", properties: {
      label: { type: "string", description: "Button text (defaults to the control's label)." },
      value: { type: "number", description: "Value sent (default: the control's maximum)." } } },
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
