import { registerWidget } from "../sdk/widget.js";
import { SequenceView, SEQUENCE_SOURCES } from "./legacy.js";
import { ProbePanel, createSplit } from "./probe-panel.js";
import { openTaskMenu } from "./task-menu.js";

/** Graph of the sequence: tasks, links, colored by share of compute time. */
export class GraphWidget extends SequenceView {
  static mountName = "mountGraph";
  static manifest = {
    type: "graph", label: "Sequence graph", apiVersion: 1,
    description: "Tasks and data flows, colored by share of compute time.",
    sources: { ...SEQUENCE_SOURCES, debug: { accepts: ["state"], default: "state:debug", required: false, label: "Position (debug)" } },
    props: { type: "object", properties: {
      mode: { type: "string", enum: ["compact", "detail"], default: "compact", description: "Compact: identical tasks of parallel branches are grouped. Detailed: every task." },
      aggregate: { type: "string", enum: ["sum", "mean"], default: "sum", description: "Duration of a group of tasks: the sum or the mean of its members (compact mode)." },
      direction: { type: "string", enum: ["LR", "TB"], default: "LR", description: "Graph direction: left to right or top to bottom." },
      sockets: { type: "boolean", default: true, "x-section": "display", description: "Write the socket names on each link and, when the sequence is paused in the debugger, the first 4 values of the socket." },
      structures: { type: "boolean", default: true, "x-section": "display", description: "Draw loops (for, while) and conditions (if, switch) as blocks, without their Switcher and Iterator tasks. The step by step then skips those tasks too." },
      adaptors: { type: "boolean", default: false, "x-section": "display", description: "Pipeline: draw the push and pull tasks of the adaptors between two stages. Off, a link goes straight from the producer to the consumer across the stages, dashed: the frames go through a buffer." },
      operators: { type: "boolean", default: true, "x-section": "display", description: "Draw the operators (Binaryop<add>, Unaryop<neg>...) as a circle holding their symbol (+, \u2212, \u00d7...) instead of a task card." },
      constants: { type: "boolean", default: true, "x-section": "display", description: "Draw a constant (an array built with streampu.array) as a pill holding its value." },
      slicers: { type: "boolean", default: true, "x-section": "display", description: "Draw a Slicer as a box holding its slice: x[a:b:c] (an omitted bound stays empty), x[i] for one index." },
      incrementers: { type: "boolean", default: true, "x-section": "display", description: "Draw an Incrementer as a pill holding += 1 instead of a task card." },
      tapProbes: { type: "boolean", default: true, "x-section": "display", "x-label": "Taps as probes", description: "Draw each tap as a probe on the socket it observes, without its task. Off, the tasks that taps add to the sequence (the copy of a socket) are boxes of the graph." },
      linkColors: { type: "boolean", default: true, "x-section": "display", "x-label": "Link colors by type", "x-bulk": false, description: "Color the links by the type of the data they carry (float32, int16, complex64...); a link that bundles several types stays grey." },
      panels: { type: "string", enum: ["tabs", "stack"], default: "tabs", description: "Observed probes: one tab per probe (only one shown at a time, the others do not copy), or all panels stacked in the column." },
      probes: { type: "string", enum: ["all", "declared", "none"], default: "all",
        description: "Probes drawn: all (those of probes=\"all\" and the declared taps), only the declared taps, or none. Hides the probes, does not remove them from the sequence (probes=False at startup)." } } },
    size: { w: 7, h: 14, minW: 4, minH: 6 },
  };
  /** The graph is drawn in the left part; the right part (the dock) holds the panels of the observed probes. */
  mountTarget() {
    const { main, dock } = createSplit(this.body, { tabs: this.props.panels !== "stack" });
    this.dock = dock;
    return main;
  }

  extraOptions() {
    this.panels = new Map();  // probe id -> its open panel
    return {
      controls: false, toolbar: false, sockets: this.props.sockets, rankdir: this.props.direction, structures: this.props.structures, adaptors: this.props.adaptors, tapProbes: this.props.tapProbes,
      operators: this.props.operators, constants: this.props.constants, incrementers: this.props.incrementers, slicers: this.props.slicers, linkColors: this.props.linkColors,
      // taps are drawn as probes: a click opens (or closes) a panel observing the tap
      onProbe: probe => this.toggleProbe(probe),
      probeFilter: probe => this.props.probes === "all" || (this.props.probes === "declared" && !probe.auto),
      isObserving: id => this.panels.has(id),
      debug: () => this._debug,   // where the step-by-step mode is: the graph marks the next and the last task
      // paused: a click on a task shows its sockets in the inspector (the debug-inspector widget follows control:debug_task)
      onTaskMenu: (members, evt, node) => this.taskMenu(members, evt, node),
      onSelect: members => { this._selectedTask = members; },   // the task a click selected: F12 opens its code
      ...this.listenForCodeKey(),
      onTask: (members, evt) => evt && evt.altKey ? this.toggleBreakpoint(members, evt.shiftKey ? "before" : "after") : this.inspectTask(members),
    };
  }

  /** F12 with a task selected (a click on it) opens its code. Returns no option: it only registers the key, once. */
  listenForCodeKey() {
    if (!this._onCodeKey) {
      this._onCodeKey = e => {
        const t = e.target, typing = t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable);
        if (e.key !== "F12" || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || typing || !this._selectedTask) return;
        e.preventDefault();
        this.openTaskCode(this._selectedTask);
      };
      document.addEventListener("keydown", this._onCodeKey);
    }
    return {};
  }

  /**
   * Open the Python code of a task. In the editor's panel the page is a frame: the editor is told (postMessage) and opens the file.
   * In a browser on the same machine the monitor gives the place and the page asks the system to open a vscode:// link.
   */
  openTaskCode(members) {
    if (!members || !members.length) return;
    const d = this._debug;
    const id = d && members.includes(d.last) ? d.last : members[0];
    if (window.parent !== window && new URLSearchParams(location.search).get("host") === "vscode") {
      window.parent.postMessage({ spulse: "open-task-code", task: id }, "*");
      return;
    }
    fetch(`${this.conn.server}/api/task_source?id=${id}`).then(r => r.json()).then(a => {
      if (a.error) throw new Error(a.error);
      const file = a.file.replace(/\\/g, "/");
      const link = document.createElement("a");
      link.href = `vscode://file${file.startsWith("/") ? "" : "/"}${encodeURI(file)}:${a.line}`;
      document.body.appendChild(link); link.click(); link.remove();
    }).catch(e => this.showError(e.message));
  }

  /** Right click on a task: a menu to add a breakpoint before or after it (with a condition), or remove its breakpoints. */
  taskMenu(members, evt, node) {
    const d = this._debug;
    if (!d || !members || !members.length || !this.conn.sources.some(s => s.id === "state:debug")) return;
    const names = (this.meta("debug").tasks || []).filter(t => members.includes(t.id));
    const title = names.length ? (names.length > 1 ? `${names[0].module} · ${names[0].name} ×${names.length}` : `#${names[0].id} ${names[0].module} · ${names[0].name}`) : "Task";
    openTaskMenu({
      x: evt.clientX, y: evt.clientY, title,
      have: (d.breakpoints || []).filter(b => members.includes(b.task)),
      onOpenCode: () => this.openTaskCode(members),
      onAdd: async (when, condition) => {
        const next = [...this._bpItems(), ...members.map(task => ({ task, when, ...(condition ? { condition } : {}) }))];
        return this._saveBreakpoints(next, true);
      },
      onRemove: id => this._saveBreakpoints(this._bpItems().filter(b => b.id !== id)),
    });
  }

  _bpItems() {
    return ((this._debug && this._debug.breakpoints) || []).map(b => ({ id: b.id, task: b.task, when: b.when, socket: b.socket ?? undefined, condition: b.condition || undefined, enabled: b.enabled }));
  }

  /** Send the list of breakpoints. Resolves with the reason when the server refuses it and `quiet` (the caller shows it). */
  async _saveBreakpoints(next, quiet = false) {
    try {
      const r = await fetch(this.conn.server + "/api/breakpoints", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(next) });
      if (!r.ok) throw new Error((await r.json()).error || `HTTP ${r.status}`);
      return "";
    } catch (e) {
      if (quiet) return e.message;
      this.showError(e.message);
      return e.message;
    }
  }

  /** Alt-click on a task: a breakpoint after it (Alt+Shift: before it) on every task of a group, or none if it already has one without condition. */
  async toggleBreakpoint(members, when = "after") {
    const d = this._debug;
    if (!d || !members || !members.length) return;
    const items = this._bpItems();
    const plain = items.filter(b => members.includes(b.task) && !b.condition && (b.when || "after") === when);
    const next = plain.length ? items.filter(b => !plain.includes(b)) : [...items, ...members.map(task => ({ task, when }))];
    await this._saveBreakpoints(next);
  }

  inspectTask(members) {
    const d = this._debug;
    if (!d || !d.paused || !members || !members.length) return;
    if (!this.conn.sources.some(s => s.id === "control:debug_task")) return;
    const id = members.includes(d.last) ? d.last : members[0];
    this.conn.set("control:debug_task", id).catch(e => this.showError(e.message));
  }

  toggleProbe(probe) {
    const open = this.panels.get(probe.id);
    if (open) { open.close(); return; }
    const panel = new ProbePanel({
      dock: this.dock, conn: this.conn, probe,
      onClose: p => { this.panels.delete(p.id); if (this._view) this._view.refreshProbes(); },
    });
    this.panels.set(probe.id, panel);
    this._view.refreshProbes();
  }

  disconnectedCallback() {
    if (this._onCodeKey) { document.removeEventListener("keydown", this._onCodeKey); this._onCodeKey = null; }
    for (const p of this.panels ? [...this.panels.values()] : []) p.close();
    super.disconnectedCallback();
  }
}
registerWidget(GraphWidget);
