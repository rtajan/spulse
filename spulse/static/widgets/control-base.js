import { Widget } from "../sdk/widget.js";
import { ControlTracker } from "../sdk/control.js";

const CSS = `
.sp-ctl{display:flex;align-items:center;gap:10px;padding:8px 12px;font-size:12px;height:100%;box-sizing:border-box;flex-wrap:wrap}
.sp-ctl .k{color:var(--sp-muted);font-weight:600;white-space:nowrap}
.sp-ctl .val{min-width:56px;text-align:right;white-space:nowrap;font:12px ui-monospace,Menlo,monospace}
.sp-ctl .hint{color:var(--sp-muted);font-size:11px}
.sp-ctl.busy .val{color:var(--sp-accent)}
.sp-ctl.failed .val,.sp-ctl.failed .hint{color:var(--sp-bad)}
.sp-ctl input[type=range]{flex:1;min-width:80px;margin:0;accent-color:var(--sp-accent);cursor:pointer}
.sp-ctl input[type=number],.sp-ctl select{font:inherit;padding:4px 8px;border-radius:8px;border:1px solid var(--sp-line);
  background:var(--sp-panel-2);color:var(--sp-text);min-width:0}
.sp-ctl button{font:inherit;padding:6px 14px;border-radius:8px;border:1px solid var(--sp-line);background:var(--sp-panel-2);
  color:var(--sp-text);cursor:pointer}
.sp-ctl button:hover{border-color:var(--sp-accent)}
.sp-ctl .switch{position:relative;width:38px;height:22px;border-radius:11px;background:var(--sp-line);border:0;padding:0;cursor:pointer}
.sp-ctl .switch::after{content:"";position:absolute;top:3px;left:3px;width:16px;height:16px;border-radius:50%;background:#fff;transition:left .12s}
.sp-ctl .switch[aria-checked=true]{background:var(--sp-accent)}
.sp-ctl .switch[aria-checked=true]::after{left:19px}
`;

function injectCSS() {
  if (document.getElementById("spulse-ctl-css")) return;
  const s = document.createElement("style");
  s.id = "spulse-ctl-css";
  s.textContent = CSS;
  document.head.appendChild(s);
}

/**
 * Base of the control widgets. A subclass implements `build(row)` (create the inputs in `row`,
 * call `this.tracker.user(value)` on user actions) and `show()` (put `this.tracker.shown` on
 * the inputs). The source is a `control`; its metadata give label, unit, bounds and step.
 */
export class ControlWidget extends Widget {
  onMount() {
    injectCSS();
    this.meta_ = this.meta("source");
    this.tracker = new ControlTracker({
      send: v => this.setControl("source", v),
      onChange: () => this.requestRender(),
    });
    this.row = document.createElement("div");
    this.row.className = "sp-ctl";
    this.body.appendChild(this.row);
    if (!this.bindings.source) return;
    this.build(this.row);
    this.hint = document.createElement("span");
    this.hint.className = "hint";
    this.row.appendChild(this.hint);
    // released anywhere, even outside the widget or the window
    this._release = () => this.tracker.release();
    for (const ev of ["pointerup", "pointercancel", "mouseup", "touchend", "blur"]) {
      window.addEventListener(ev, this._release, true);
    }
  }

  disconnectedCallback() {
    if (this._release) {
      for (const ev of ["pointerup", "pointercancel", "mouseup", "touchend", "blur"]) {
        window.removeEventListener(ev, this._release, true);
      }
    }
    super.disconnectedCallback();
  }

  /** The label of the control: the title of the widget is used by the frame, so the row shows the control's own. */
  get label() { return this.props.label || this.meta_.label || this.meta_.name || this.bindings.source; }

  onData(value) { this.tracker.incoming(value); }

  render() {
    if (!this.bindings.source || this.tracker.shown === undefined) return;
    this.row.classList.toggle("busy", this.tracker.busy);
    this.row.classList.toggle("failed", !!this.tracker.error);
    this.hint.textContent = this.tracker.error ? "not applied: " + this.tracker.error : (this.meta_.hint || "");
    this.show();
  }

  build(row) {}
  show() {}
}
