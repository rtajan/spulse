import { Widget, registerWidget } from "../sdk/widget.js";
import { SHORTCUTS, shortcutFor } from "../sdk/usage-logic.js";

const STOPPED = 0, RUNNING = 1, PAUSED = 2;
const LABELS = { [STOPPED]: "Stopped", [RUNNING]: "Running", [PAUSED]: "Paused" };
const QUIT_TITLE = "Quit SPUlse: ends the program and frees its port";

// Flat icons in the manner of the VS Code debug toolbar (continue, pause, step over, step out, restart, stop).
const svg = body => `<svg viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
const STROKE = 'fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"';
const ICONS = {
  play: svg('<path d="M5 4h2.6v16H5zM10.5 4.2 20 12l-9.5 7.8z"/>'),
  pause: svg('<path d="M6 4h4v16H6zM14 4h4v16h-4z"/>'),
  stop: svg('<path d="M5.5 5.5h13v13h-13z"/>'),
  reset: svg(`<path ${STROKE} d="M19 12a7 7 0 1 1-2.1-5"/><path d="M20.5 3v6.5H14z"/>`),
  quit: svg(`<path ${STROKE} d="M12 3.5v8"/><path ${STROKE} d="M7.2 6.6a7.5 7.5 0 1 0 9.6 0"/>`),   // the power symbol: the second press of the square
  confirm: svg('<path d="M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/>') + "<span>Confirm</span>",
};

const STEP_ICONS = {   // next task: step over; rest of the frame: step out
  task: svg(`<path ${STROKE} d="M4.5 13.5a7.5 7.5 0 0 1 14.2-3.4"/><path d="M21 4.5v7h-7z"/><circle cx="12" cy="19.5" r="2.3"/>`),
  frame: svg(`<path ${STROKE} d="M12 16V4.5M6.5 10 12 4.5l5.5 5.5"/><circle cx="12" cy="19.5" r="2.3"/>`),
};

const CSS = `
.sp-seq{--ic-blue:#007acc;--ic-green:#388a34;--ic-red:#a1260d;display:flex;flex-direction:column;justify-content:center;gap:5px;
  padding:6px 10px;height:100%;box-sizing:border-box;font-size:12px;min-width:0}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .sp-seq{--ic-blue:#75beff;--ic-green:#89d185;--ic-red:#f48771}}
:root[data-theme="dark"] .sp-seq{--ic-blue:#75beff;--ic-green:#89d185;--ic-red:#f48771}
.sp-seq .row{display:flex;align-items:center;flex-wrap:wrap;gap:4px 10px;min-width:0}
.sp-seq .tb{display:inline-flex;align-items:center;gap:1px;padding:2px 4px;border-radius:6px;flex:none;
  background:var(--sp-panel-2);border:1px solid var(--sp-line);box-shadow:0 1px 3px rgba(0,0,0,.12)}
.sp-seq .tb .sep{width:1px;height:16px;margin:0 4px;background:var(--sp-line)}
.sp-seq button{display:inline-grid;place-items:center;width:28px;height:28px;padding:0;border:0;border-radius:5px;
  background:transparent;color:var(--sp-text);cursor:pointer}
.sp-seq button svg{width:18px;height:18px;fill:currentColor}
.sp-seq button[data-action=toggle],.sp-seq button[data-action=step-task],.sp-seq button[data-action=step-frame],.sp-seq button[data-action=run-n]{color:var(--ic-blue)}
.sp-seq button[data-action=reset]{color:var(--ic-green)}
.sp-seq button[data-action=stop]{color:var(--ic-red)}
.sp-seq button:hover:not(:disabled){background:color-mix(in srgb,var(--sp-text) 12%,transparent)}
.sp-seq button:active:not(:disabled){background:color-mix(in srgb,var(--sp-text) 20%,transparent)}
.sp-seq button:focus-visible{outline:1px solid var(--sp-accent);outline-offset:1px}
.sp-seq button:disabled{opacity:.35;cursor:default}
.sp-seq button.txt{width:auto;min-width:28px;padding:0 6px;font:600 12px system-ui,sans-serif}
.sp-seq button.confirm,.sp-seq button.confirm:hover:not(:disabled){background:var(--sp-bad);color:#fff;width:auto;padding:0 10px 0 6px;
  gap:4px;grid-auto-flow:column;font:600 12px system-ui,sans-serif}
.sp-seq button.confirm svg{width:16px;height:16px}
.sp-seq .tb input{width:46px;height:22px;margin-left:2px;font:inherit;padding:0 4px;border-radius:4px;border:1px solid var(--sp-line);
  background:var(--sp-panel);color:var(--sp-text);box-sizing:border-box}
.sp-seq .state{display:inline-flex;align-items:center;gap:6px;color:var(--sp-muted);font-weight:600;white-space:nowrap}
.sp-seq .state i{width:8px;height:8px;border-radius:50%;background:#9aa3ad}
.sp-seq button.keys{color:var(--sp-muted);font:600 14px system-ui,sans-serif}
.sp-seq .grab{display:none;place-items:center;width:14px;height:28px;margin-right:2px;color:var(--sp-muted);cursor:grab;touch-action:none;user-select:none;font-size:13px}
.sp-seq .grab:active{cursor:grabbing}
.sp-floating .sp-seq .grab{display:inline-grid}
.spulse-widget.sp-floating{grid-column:auto!important;grid-row:auto!important;position:absolute;z-index:30;top:0;left:0;visibility:hidden;width:max-content;max-width:calc(100% - 16px);height:auto;
  overflow:visible;border-radius:8px;box-shadow:0 4px 14px rgba(0,0,0,.28)}
.sp-floating > .sp-grip,.sp-floating > .sp-resize,.sp-floating > .sp-remove{display:none}
.sp-floating .sp-body{overflow:visible}
.sp-floating .sp-seq{height:auto;padding:3px 30px 3px 6px}
.sp-floating .sp-seq .tb{border:0;box-shadow:none;background:transparent}
.sp-keys{position:fixed;inset:0;z-index:40;display:grid;place-items:center;background:rgba(0,0,0,.35)}
.sp-keys[hidden]{display:none}
.sp-keys div{background:var(--sp-panel);color:var(--sp-text);border:1px solid var(--sp-line);border-radius:12px;padding:16px 20px;min-width:280px;
  font:13px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;box-shadow:0 10px 40px rgba(0,0,0,.3)}
.sp-keys h3{margin:0 0 8px;font-size:14px}
.sp-keys table{border-collapse:collapse}
.sp-keys td{padding:3px 12px 3px 0;vertical-align:top}
.sp-keys kbd{display:inline-block;min-width:16px;padding:1px 6px;border-radius:5px;border:1px solid var(--sp-line);background:var(--sp-panel-2);
  font:600 12px ui-monospace,Menlo,monospace;text-align:center}
.sp-keys p{margin:10px 0 0;color:var(--sp-muted);font-size:12px}
.sp-seq .state.running i{background:#22a06b;box-shadow:0 0 0 3px rgba(34,160,107,.2)}
.sp-seq .state.paused i{background:#e0a100}
.sp-seq .state.stopped i{background:var(--sp-bad)}
`;

let keyOwner = null;  // the sequence control that answers the keyboard: the first one on the page

/**
 * Start / pause / stop and statistics reset. Works with `monitor.add_run_control()`: the loop
 * running the sequence must call `run.gate()` between batches, or nothing happens.
 */
export class SequenceControl extends Widget {
  static manifest = {
    type: "sequence-control", label: "Sequence control", apiVersion: 1,
    description: "Pause, resume, stop, statistics reset and, while paused, step by step (needs monitor.add_run_control()).",
    sources: {
      state: { accepts: ["control"], default: "control:sequence", label: "State" },
      reset: { accepts: ["control"], default: "control:sequence_reset", required: false, label: "Reset" },
      debug: { accepts: ["state"], default: "state:debug", required: false, label: "Position (debug)" },
      step: { accepts: ["control"], default: "control:debug_step", required: false, label: "Step by step" },
      count: { accepts: ["control"], default: "control:debug_count", required: false, label: "Frames per run" },
    },
    props: { type: "object", properties: {
      confirmStop: { type: "boolean", default: false, description: "Ask for confirmation before stopping, and before quitting (the square, pressed again on a stopped sequence, ends the program). A stopped sequence can be started again when SPUlse runs it; the stop is final for a script that runs its own loop." },
      floating: { type: "boolean", default: false, description: "Float over the graph, like the debug toolbar of VS Code floats over the editor: out of the grid, at the top centre of the graph, and you can drag it by its left handle. Off: it is a widget of the grid, which you move and resize like the others." } } },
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
    const row = document.createElement("div");
    row.className = "row";
    const tb = document.createElement("div");   // one toolbar, like the debug toolbar of VS Code: run, steps, then reset and stop
    tb.className = "tb";
    tb.setAttribute("role", "toolbar");
    tb.setAttribute("aria-label", "Sequence control");
    if (this.props.floating) {   // the handle at the left of the toolbar moves the whole widget
      const grab = document.createElement("span");
      grab.className = "grab"; grab.textContent = "⠿"; grab.title = "Drag to move the toolbar";
      tb.appendChild(grab);
      this._floatHandle(grab);
    }
    const sep = () => { const e = document.createElement("span"); e.className = "sep"; e.setAttribute("role", "separator"); return e; };
    this.toggle = this._button("toggle", "main", () => this._set("state", this.state === PAUSED || this.state === STOPPED ? RUNNING : PAUSED));
    this.stopBtn = this._button("stop", "", () => this._stop());
    this.resetBtn = this._button("reset", "", () => this._set("reset", 1));
    tb.appendChild(this.toggle);
    if (this.bindings.debug && this.bindings.step) { tb.appendChild(sep()); this._buildDebug(tb); }
    tb.appendChild(sep());
    if (this.bindings.reset) tb.appendChild(this.resetBtn);
    tb.appendChild(this.stopBtn);
    this.pill = document.createElement("span");
    this.pill.className = "state";
    this.pill.innerHTML = "<i></i><span></span>";
    const keys = document.createElement("button");
    keys.type = "button"; keys.className = "keys"; keys.textContent = "?";
    keys.title = "Keyboard shortcuts"; keys.setAttribute("aria-label", "Keyboard shortcuts");
    keys.addEventListener("click", () => this._help());
    tb.append(sep(), keys);   // help is a button of the toolbar like the others
    row.append(tb, this.pill);
    root.appendChild(row);
    this.body.appendChild(root);
    if (!keyOwner) {
      keyOwner = this;
      this._onKey = ev => this._key(ev);
      // the button the mouse last pressed: it keeps the focus, but Space should not click it again
      this._onPointer = ev => { this._clicked = ev.target.closest ? ev.target.closest("button,[role=button]") : null; };
      document.addEventListener("keydown", this._onKey);
      document.addEventListener("pointerdown", this._onPointer, true);
    }
  }

  /**
   * A floating widget: over the graph (top centre of the first `graph` widget of the page, else of the page), dragged by its
   * handle, kept inside the page, and its place remembered by this browser. It scrolls with the page.
   */
  _floatHandle(grab) {
    this.classList.add("sp-floating");
    const key = "spulse-float-" + (this.widgetId || "run");
    let placed = false;   // the user put it somewhere: it stops following the graph
    const area = () => this.offsetParent || this.parentElement;
    const clamp = (x, y) => {
      const a = area(), r = this.getBoundingClientRect();
      return [Math.max(0, Math.min(x, a.clientWidth - r.width)), Math.max(0, Math.min(y, a.scrollHeight - r.height))];
    };
    const put = (x, y) => {
      [x, y] = clamp(x, y);
      Object.assign(this.style, { left: x + "px", top: y + "px", transform: "none", visibility: "visible" });
      return [x, y];
    };
    const overGraph = () => {
      const a = area(), g = a && a.querySelector("spulse-graph");
      if (!a) return;
      const ar = a.getBoundingClientRect(), r = this.getBoundingClientRect();
      const box = g ? g.getBoundingClientRect() : ar;
      // centred by CSS, so the width of the state label does not matter
      const half = r.width / 2, cx = Math.max(half, Math.min(box.left - ar.left + box.width / 2, a.clientWidth - half));
      Object.assign(this.style, { left: cx + "px", top: Math.max(0, box.top - ar.top + 10) + "px", transform: "translateX(-50%)", visibility: "visible" });
    };
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(key) || "null"); } catch { /* storage not available */ }
    if (saved && Number.isFinite(saved.x) && Number.isFinite(saved.y)) placed = true;
    // the graph is built after this widget and may change size: place again until the user moves the bar
    const follow = () => { if (!placed) overGraph(); else if (saved) put(saved.x, saved.y); };
    requestAnimationFrame(follow);
    setTimeout(follow, 400);
    this._onRendered = () => requestAnimationFrame(follow);   // another tab: another graph
    window.addEventListener("spulse-rendered", this._onRendered);
    this._floatObs = new ResizeObserver(() => follow());
    this._floatObs.observe(document.documentElement);
    this._floatObs.observe(this);   // the state label changes its width: centred again
    grab.addEventListener("pointerdown", ev => {
      if (ev.button !== 0) return;
      ev.preventDefault();
      const ar = area().getBoundingClientRect(), r = this.getBoundingClientRect(), dx = ev.clientX - r.left, dy = ev.clientY - r.top;
      try { grab.setPointerCapture(ev.pointerId); } catch { /* synthetic event */ }
      const at = e => put(e.clientX - ar.left - dx, e.clientY - ar.top - dy);
      const move = e => at(e);
      const up = e => {
        grab.removeEventListener("pointermove", move);
        grab.removeEventListener("pointerup", up);
        const [x, y] = at(e);
        placed = true; saved = { x, y };
        try { localStorage.setItem(key, JSON.stringify(saved)); } catch { /* not remembered */ }
      };
      grab.addEventListener("pointermove", move);
      grab.addEventListener("pointerup", up);
    });
  }

  /** Keyboard: Space pauses or resumes, → steps a task, Shift+→ the rest of the frame, N runs N frames, ? helps. */
  _key(ev) {
    const action = shortcutFor(ev, !!this._clicked && ev.target === this._clicked);
    if (ev.key === "Tab") this._clicked = null;   // moving the focus with the keyboard
    if (!action) return;
    const off = (this.state === STOPPED && !this.meta("state").restartable) || this.state === undefined;
    const ready = this.state === PAUSED && this.dbg && this.dbg.can_step && this.stepTask;
    if (action === "help") this._help();
    else if (action === "close-help") { if (this._keys && !this._keys.hidden) this._keys.hidden = true; else return; }
    else if (action === "toggle" && !off) this._set("state", this.state === PAUSED || this.state === STOPPED ? RUNNING : PAUSED);
    else if (action === "step-task" && ready) this._set("step", 1);
    else if (action === "step-frame" && ready) this._set("step", 2);
    else if (action === "run-n" && ready) this._runN();
    else return;
    ev.preventDefault();
    // a button that kept the focus after a mouse click would also take the key (Space clicks it on key up)
    if (ev.target && ev.target === this._clicked && ev.target.blur) { ev.target.blur(); this._clicked = null; }
  }

  _help() {
    if (!this._keys) {
      const o = document.createElement("div");
      o.className = "sp-keys"; o.setAttribute("role", "dialog"); o.setAttribute("aria-label", "Keyboard shortcuts");
      const box = document.createElement("div");
      const rows = SHORTCUTS.map(([keys, what]) => `<tr><td>${keys.map(k => `<kbd>${k}</kbd>`).join(" + ")}</td><td>${what}</td></tr>`).join("");
      box.innerHTML = `<h3>Keyboard</h3><table>${rows}</table><p>In the graph, a click on a task of the paused sequence shows its sockets in the inspector.</p>`;
      o.appendChild(box);
      o.addEventListener("click", ev => { if (ev.target === o) o.hidden = true; });
      document.body.appendChild(o);
      this._keys = o;
      this._keys.hidden = true;
    }
    this._keys.hidden = !this._keys.hidden;
  }

  disconnectedCallback() {
    if (this._floatObs) { this._floatObs.disconnect(); this._floatObs = null; }
    if (this._onRendered) { window.removeEventListener("spulse-rendered", this._onRendered); this._onRendered = null; }
    if (keyOwner === this) {
      document.removeEventListener("keydown", this._onKey);
      document.removeEventListener("pointerdown", this._onPointer, true);
      keyOwner = null;
    }
    if (this._keys) { this._keys.remove(); this._keys = null; }
    super.disconnectedCallback();
  }

  /** Step by step: next task, rest of the frame, N frames; the position of the sequence. Only while paused. */
  _buildDebug(tb) {
    this.stepTask = this._button("step-task", "", () => this._set("step", 1));
    this.stepFrame = this._button("step-frame", "", () => this._set("step", 2));
    this.runN = this._button("run-n", "txt", () => this._runN());
    this.runN.textContent = "×N";
    this.runN.title = "Run N frames, then pause (N)";
    this.runN.setAttribute("aria-label", "Run N frames");
    this.stepTask.innerHTML = STEP_ICONS.task; this.stepTask.title = "Next task (→)"; this.stepTask.setAttribute("aria-label", "Next task");
    this.stepFrame.innerHTML = STEP_ICONS.frame; this.stepFrame.title = "Rest of the frame (Shift+→)"; this.stepFrame.setAttribute("aria-label", "Rest of the frame");
    this.countInput = document.createElement("input");
    this.countInput.type = "number"; this.countInput.min = 1; this.countInput.max = 10000; this.countInput.value = 10;
    this.countInput.setAttribute("aria-label", "Number of frames");
    this.countInput.title = "Frames for ×N";
    tb.append(this.stepTask, this.stepFrame, this.runN, this.countInput);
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

  _face(button, icon, label, key = "") {
    if (button.dataset.icon !== icon) { button.innerHTML = ICONS[icon]; button.dataset.icon = icon; }
    button.title = key ? `${label} (${key})` : label;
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

  /** The square: stops the sequence; pressed again once it is stopped, it quits the program (the process ends, its port is freed). */
  _stop() {
    if (this.props.confirmStop && !this._confirming) {
      this._confirming = true;
      this._confirmTimer = setTimeout(() => this._endConfirm(), 3000);
      this.requestRender();
      return;
    }
    this._endConfirm();
    if (this.state === STOPPED) this._quit();
    else this._set("state", STOPPED);
  }

  async _quit() {
    try {
      const r = await fetch(this.conn.server + "/api/quit", { method: "POST" });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
      this.ended = true;
      this.clearErrors();
      this.requestRender();
      setTimeout(() => { try { window.close(); } catch { /* a tab the user opened stays: the pill says "Ended" */ } }, 300);
    } catch (e) { this.showError(e.message); }
  }

  _endConfirm() {
    clearTimeout(this._confirmTimer);
    this._confirming = false;
    this.requestRender();
  }

  /**
   * The position is not written in the widget (the graph marks the task that ran and the next one): it is the tooltip of the
   * state, and `data-pos` / `data-note` for tests. A real error of the stepper is shown in the frame of the widget.
   */
  _renderDebug(s) {
    const d = this.dbg;
    const ready = s === PAUSED && !!d && d.can_step;       // stepping is for a paused sequence whose loop calls run.exec
    for (const b of [this.stepTask, this.stepFrame, this.runN]) b.disabled = !ready;
    this.countInput.disabled = !ready;
    let pos = "", note = "";
    if (d) {
      pos = `frame ${d.frame} · ${d.mid_frame ? "next" : "next frame starts with"} ${this._task(d.next)}`;
      if (d.last !== null && d.last !== undefined) pos += ` · ran ${this._task(d.last)}`;
      note = d.error || (!d.can_step ? "stepping starts when the loop calls run.exec()" : (s !== PAUSED ? "pause to step" : ""));
    }
    this.pill.dataset.pos = pos;
    this.pill.dataset.note = note;
    this.pill.title = [pos, note].filter(Boolean).join("\n");
    if (d && d.error) this.showError(d.error); else if (this._stepError) { this.clearErrors(); }
    this._stepError = !!(d && d.error);
  }

  render() {
    const s = this.state;
    const ended = !!this.ended;
    const held = !ended && s === RUNNING && !!(this.dbg && this.dbg.debugger);   // a breakpoint of a Python debugger holds the loop
    this.pill.className = "state " + (ended ? "stopped" : held ? "paused" : (LABELS[s] || "").toLowerCase());
    this.pill.lastChild.textContent = ended ? "Ended" : held ? "In the debugger" : LABELS[s] || "–";
    this.pill.title = held ? "The sequence is stopped at a breakpoint of the Python debugger (in the code of a task)." : "";
    const again = s === STOPPED && !!this.meta("state").restartable;   // a stopped sequence that can be started again
    const off = (s === STOPPED && !again) || s === undefined;
    this._face(this.toggle, s === PAUSED || again ? "play" : "pause", again ? "Start again" : s === PAUSED ? "Resume" : "Pause", "Space");
    const quitting = s === STOPPED;   // the square of a stopped sequence is the power button
    this._face(this.stopBtn, this._confirming ? "confirm" : quitting ? "quit" : "stop",
      this._confirming ? (quitting ? "Confirm quit" : this.meta("state").restartable ? "Confirm stop" : "Confirm stop (final)") : quitting ? QUIT_TITLE : "Stop");
    this.stopBtn.classList.toggle("confirm", !!this._confirming);
    this._face(this.resetBtn, "reset", "Reset statistics");
    this.toggle.disabled = off || ended;
    this.stopBtn.disabled = ended || s === undefined;
    this.resetBtn.disabled = ended || s === STOPPED || s === undefined;
    if (this.stepTask) this._renderDebug(s);
    if (s === undefined || ended) this._confirming = false;
  }
}
registerWidget(SequenceControl);
