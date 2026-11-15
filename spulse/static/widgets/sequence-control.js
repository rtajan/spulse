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

const STEP_ICONS = {
  task: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 5v14l9-7zM17 5h2v14h-2z"/></svg>',
  frame: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5v14l8-7zM12 5v14l8-7z"/></svg>',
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
.sp-seq .dbg{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-left:4px;padding-left:10px;border-left:1px solid var(--sp-line)}
.sp-seq .dbg .bar button.txt{width:auto;min-width:34px;padding:0 10px;border-radius:17px;font:600 12px system-ui,sans-serif}
.sp-seq .dbg input{width:56px;font:inherit;padding:4px 6px;border-radius:8px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text)}
.sp-seq .dbg .pos{color:var(--sp-muted);white-space:nowrap}
.sp-seq .dbg .pos b{color:var(--sp-text);font-weight:600}
.sp-seq .dbg .warn{color:var(--sp-bad);font-size:11px}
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
    description: "Pause, reprise, arrêt, remise à zéro des statistiques et, en pause, pas à pas (demande monitor.add_run_control()).",
    sources: {
      state: { accepts: ["control"], default: "control:sequence", label: "État" },
      reset: { accepts: ["control"], default: "control:sequence_reset", required: false, label: "Remise à zéro" },
      debug: { accepts: ["state"], default: "state:debug", required: false, label: "Position (debug)" },
      step: { accepts: ["control"], default: "control:debug_step", required: false, label: "Pas à pas" },
      count: { accepts: ["control"], default: "control:debug_count", required: false, label: "Trames par exécution" },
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
    if (this.bindings.debug && this.bindings.step) this._buildDebug(root);
    this.body.appendChild(root);
  }

  /** Step by step: next task, rest of the frame, N frames; the position of the sequence. Only while paused. */
  _buildDebug(root) {
    const box = document.createElement("div");
    box.className = "dbg";
    const bar = document.createElement("div");
    bar.className = "bar";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Step by step");
    this.stepTask = this._button("step-task", "", () => this._set("step", 1));
    this.stepFrame = this._button("step-frame", "", () => this._set("step", 2));
    this.runN = this._button("run-n", "txt", () => this._runN());
    this.runN.textContent = "×N";
    this.runN.title = "Run N frames, then pause";
    this.runN.setAttribute("aria-label", "Run N frames");
    this.stepTask.innerHTML = STEP_ICONS.task; this.stepTask.title = "Next task"; this.stepTask.setAttribute("aria-label", "Next task");
    this.stepFrame.innerHTML = STEP_ICONS.frame; this.stepFrame.title = "Rest of the frame"; this.stepFrame.setAttribute("aria-label", "Rest of the frame");
    bar.append(this.stepTask, this.stepFrame, this.runN);
    this.countInput = document.createElement("input");
    this.countInput.type = "number"; this.countInput.min = 1; this.countInput.max = 10000; this.countInput.value = 10;
    this.countInput.setAttribute("aria-label", "Number of frames");
    this.countInput.title = "Frames for ×N";
    this.pos = document.createElement("span");
    this.pos.className = "pos";
    this.warn = document.createElement("span");
    this.warn.className = "warn";
    box.append(bar, this.countInput, this.pos, this.warn);
    root.appendChild(box);
  }

  async _runN() {
    const n = Math.max(1, Math.min(10000, Math.round(+this.countInput.value) || 1));
    try { await this.setControl("count", n); await this.setControl("step", 3); this.clearErrors(); }
    catch (e) { this.showError(e.message); }
  }

  _task(id) {
    const t = (this.meta("debug").tasks || []).find(x => x.id === id);
    return t ? `${t.module} · ${t.name} #${t.id}` : `#${id}`;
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
    if (role === "debug") this.dbg = value;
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

  _renderDebug(s) {
    const d = this.dbg;
    const ready = s === PAUSED && !!d && d.can_step;       // stepping is for a paused sequence whose loop calls run.exec
    for (const b of [this.stepTask, this.stepFrame, this.runN]) b.disabled = !ready;
    this.countInput.disabled = !ready;
    if (!d) { this.pos.textContent = ""; return; }
    this.pos.innerHTML = "";
    const add = (text, strong) => { const e = strong ? document.createElement("b") : document.createTextNode(text); if (strong) e.textContent = text; this.pos.appendChild(e); };
    add("frame "); add(String(d.frame), true);
    add(d.mid_frame ? " · next " : " · next frame starts with "); add(this._task(d.next), true);
    if (d.last !== null && d.last !== undefined) { add(" · ran "); add(this._task(d.last), true); }
    this.warn.textContent = d.error || (!d.can_step ? "stepping starts when the loop calls run.exec()" : (s !== PAUSED ? "pause to step" : ""));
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
    if (this.stepTask) this._renderDebug(s);
    if (off) this._confirming = false;
  }
}
registerWidget(SequenceControl);
