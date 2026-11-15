import { Widget, registerWidget } from "../sdk/widget.js";

const STOPPED = 0, RUNNING = 1, PAUSED = 2;
const LABELS = { [STOPPED]: "Stopped", [RUNNING]: "Running", [PAUSED]: "Paused" };

const ICONS = {
  play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>',
  pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h4v14H7zM13 5h4v14h-4z"/></svg>',
  stop: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6h12v12H6z"/></svg>',
  reset: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5V2L7 6l5 4V7a6 6 0 1 1-6 6H4a8 8 0 1 0 8-8z"/></svg>',
  confirm: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/></svg><span>Confirm</span>',
};

const CSS = `
.sp-seq{display:flex;align-items:center;gap:6px;padding:6px 10px;height:100%;box-sizing:border-box;font-size:12px}
.sp-seq .bar{display:inline-flex;align-items:center;gap:2px;padding:3px;border-radius:999px;background:var(--sp-panel-2);border:1px solid var(--sp-line)}
.sp-seq button{display:inline-grid;place-items:center;width:34px;height:34px;padding:0;border:0;border-radius:50%;
  background:transparent;color:var(--sp-text);cursor:pointer}
.sp-seq button svg{width:20px;height:20px;fill:currentColor}
.sp-seq button.main{background:var(--sp-accent);color:#fff;width:38px;height:38px}
.sp-seq button:hover:not(:disabled){background:var(--sp-line)}
.sp-seq button.main:hover:not(:disabled){filter:brightness(1.1);background:var(--sp-accent)}
.sp-seq button:focus-visible{outline:2px solid var(--sp-accent);outline-offset:2px}
.sp-seq button:disabled{opacity:.35;cursor:default}
.sp-seq button.confirm,.sp-seq button.confirm:hover:not(:disabled){background:var(--sp-bad);color:#fff;width:auto;padding:0 12px 0 8px;
  border-radius:17px;gap:4px;grid-auto-flow:column;font:600 12px system-ui,sans-serif}
.sp-seq .state{display:inline-flex;align-items:center;gap:6px;margin-left:6px;color:var(--sp-muted);font-weight:600;white-space:nowrap}
.sp-seq .state i{width:8px;height:8px;border-radius:50%;background:#9aa3ad}
.sp-seq .state.running i{background:#22a06b;box-shadow:0 0 0 3px rgba(34,160,107,.2)}
.sp-seq .state.paused i{background:#e0a100}
.sp-seq .state.stopped i{background:var(--sp-bad)}
`;

/**
 * Start / pause / stop and statistics reset. Works with `monitor.add_run_control()`: the loop
 * running the sequence must call `run.gate()` between batches, or nothing happens.
 */
export class SequenceControl extends Widget {
  static manifest = {
    type: "sequence-control", label: "Contrôle de séquence", apiVersion: 1,
    description: "Pause, reprise, arrêt et remise à zéro des statistiques (demande monitor.add_run_control()).",
    sources: {
      state: { accepts: ["control"], default: "control:sequence", label: "État" },
      reset: { accepts: ["control"], default: "control:sequence_reset", required: false, label: "Remise à zéro" },
    },
    props: { type: "object", properties: {
      confirmStop: { type: "boolean", default: true, description: "Demander une confirmation avant l'arrêt, qui est définitif." } } },
    size: { w: 5, h: 2, minW: 3, minH: 1 },
  };

  onMount() {
    if (!document.getElementById("spulse-seq-css")) {
      const s = document.createElement("style");
      s.id = "spulse-seq-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    const root = document.createElement("div");
    root.className = "sp-seq";
    const bar = document.createElement("div");
    bar.className = "bar";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Sequence control");
    this.toggle = this._button("toggle", "main", () => this._set("state", this.state === PAUSED ? RUNNING : PAUSED));
    this.stopBtn = this._button("stop", "", () => this._stop());
    this.resetBtn = this._button("reset", "", () => this._set("reset", 1));
    bar.append(this.toggle, this.stopBtn);
    if (this.bindings.reset) bar.appendChild(this.resetBtn);
    this.pill = document.createElement("span");
    this.pill.className = "state";
    this.pill.innerHTML = "<i></i><span></span>";
    root.append(bar, this.pill);
    this.body.appendChild(root);
  }

  _button(action, cls, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.dataset.action = action;
    if (cls) b.className = cls;
    b.addEventListener("click", onClick);
    return b;
  }

  _face(button, icon, label) {
    if (button.dataset.icon !== icon) { button.innerHTML = ICONS[icon]; button.dataset.icon = icon; }
    button.title = label;
    button.setAttribute("aria-label", label);
  }

  onData(value, role) {
    if (role === "state") { this.state = value; this.clearErrors(); }
    this.requestRender();
  }

  async _set(role, value) {
    try { await this.setControl(role, value); this.clearErrors(); }
    catch (e) { this.showError(e.message); }
  }

  _stop() {
    if (this.props.confirmStop && !this._confirming) {
      this._confirming = true;
      this._confirmTimer = setTimeout(() => this._endConfirm(), 3000);
      this.requestRender();
      return;
    }
    this._endConfirm();
    this._set("state", STOPPED);
  }

  _endConfirm() {
    clearTimeout(this._confirmTimer);
    this._confirming = false;
    this.requestRender();
  }

  render() {
    const s = this.state;
    this.pill.className = "state " + (LABELS[s] || "").toLowerCase();
    this.pill.lastChild.textContent = LABELS[s] || "–";
    const off = s === STOPPED || s === undefined;
    this._face(this.toggle, s === PAUSED ? "play" : "pause", s === PAUSED ? "Resume" : "Pause");
    this._face(this.stopBtn, this._confirming ? "confirm" : "stop", this._confirming ? "Confirm stop (final)" : "Stop");
    this.stopBtn.classList.toggle("confirm", !!this._confirming);
    this._face(this.resetBtn, "reset", "Reset statistics");
    this.toggle.disabled = this.stopBtn.disabled = this.resetBtn.disabled = off;
    if (off) this._confirming = false;
  }
}
registerWidget(SequenceControl);
