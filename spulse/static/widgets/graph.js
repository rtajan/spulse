import { registerWidget } from "../sdk/widget.js";
import { SequenceView, SEQUENCE_SOURCES, VIEW_PROPS } from "./legacy.js";
import { ProbePanel, createSplit } from "./probe-panel.js";

/** Graph of the sequence: tasks, links, colored by share of compute time. */
export class GraphWidget extends SequenceView {
  static mountName = "mountGraph";
  static manifest = {
    type: "graph", label: "Graphe de la séquence", apiVersion: 1,
    description: "Tâches et flux de données, colorées par part du temps de calcul.",
    sources: { ...SEQUENCE_SOURCES, debug: { accepts: ["state"], default: "state:debug", required: false, label: "Position (debug)" } },
    props: { type: "object", properties: {
      ...VIEW_PROPS,
      direction: { type: "string", enum: ["LR", "TB"], default: "LR", description: "Sens du graphe : gauche à droite ou haut en bas." } } },
    size: { w: 7, h: 14, minW: 4, minH: 6 },
  };
  /** The graph is drawn in the left part; the right part (the dock) holds the panels of the observed probes. */
  mountTarget() {
    const { main, dock } = createSplit(this.body);
    this.dock = dock;
    return main;
  }

  extraOptions() {
    this.panels = new Map();  // probe id -> its open panel
    return {
      controls: false, rankdir: this.props.direction,
      // taps are drawn as probes: a click opens (or closes) a panel observing the tap
      onProbe: probe => this.toggleProbe(probe),
      isObserving: id => this.panels.has(id),
      debug: () => this._debug,   // where the step-by-step mode is: the graph marks the next and the last task
      // paused: a click on a task shows its sockets in the inspector (the debug-inspector widget follows control:debug_task)
      onTask: members => this.inspectTask(members),
    };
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
    for (const p of this.panels ? [...this.panels.values()] : []) p.close();
    super.disconnectedCallback();
  }
}
registerWidget(GraphWidget);
