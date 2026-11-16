import { Widget, registerWidget } from "../sdk/widget.js";
import { buildWidget } from "../sdk/build.js";

const CSS = `
.sp-dbgi{display:flex;flex-direction:column;height:100%;min-height:0;font:12px system-ui,-apple-system,"Segoe UI",sans-serif}
.sp-dbgi .head{display:grid;grid-template-columns:auto 1fr;gap:4px 8px;align-items:center;padding:8px 10px;border-bottom:1px solid var(--sp-line)}
.sp-dbgi .head label{color:var(--sp-muted);font-weight:600}
.sp-dbgi select{font:inherit;padding:3px 6px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text);min-width:0;width:100%}
.sp-dbgi .info{padding:6px 10px;color:var(--sp-muted);font-size:11px;border-bottom:1px solid var(--sp-line)}
.sp-dbgi .info b{color:var(--sp-text);font-weight:600}
.sp-dbgi .view{flex:1;min-height:0;position:relative;display:flex}
.sp-dbgi .view > .spulse-widget{flex:1;border:0;border-radius:0}
.sp-dbgi .view .sp-gear{display:none}
.sp-dbgi .empty{padding:14px 10px;color:var(--sp-muted)}
`;

const VIEWERS = ["socket-table", "iq-time", "periodogram", "waterfall", "constellation", "histogram"];
const VIEWER_LABELS = { "socket-table": "Table", "iq-time": "Time", periodogram: "Spectrum", waterfall: "Waterfall", constellation: "Constellation", histogram: "Histogram" };

/**
 * The sockets of a task of the paused sequence. Choose the task (by default the one that just ran) and one of its
 * sockets; the data are shown with a signal widget. Works with `monitor.add_run_control()`: the loop copies the socket
 * when it executes a step, on its own thread.
 */
export class DebugInspector extends Widget {
  static manifest = {
    type: "debug-inspector", label: "Inspecteur de sockets (debug)", apiVersion: 1,
    description: "Les sockets de la tâche exécutée par le pas à pas, affichées par un widget de signal.",
    sources: {
      debug: { accepts: ["state"], default: "state:debug", label: "Position" },
      task: { accepts: ["control"], default: "control:debug_task", required: false, label: "Tâche inspectée" },
      socket: { accepts: ["control"], default: "control:debug_socket", required: false, label: "Socket inspectée" },
    },
    props: { type: "object", properties: {
      viewer: { type: "string", enum: VIEWERS, default: "socket-table", description: "Widget qui affiche les données." },
      as: { type: "string", enum: ["values", "iq"], default: "values", description: "Lire la socket comme des valeurs, ou comme des paires I/Q entrelacées." } } },
    size: { w: 5, h: 10, minW: 3, minH: 5 },
  };

  onMount() {
    if (!document.getElementById("spulse-dbgi-css")) {
      const s = document.createElement("style");
      s.id = "spulse-dbgi-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.viewer = this.props.viewer;
    this.as = this.props.as;
    const root = document.createElement("div");
    root.className = "sp-dbgi";
    const head = document.createElement("div");
    head.className = "head";
    const sel = (label, id) => {
      const l = document.createElement("label"); l.textContent = label; l.htmlFor = id;
      const s = document.createElement("select"); s.id = id;
      head.append(l, s);
      return s;
    };
    this.taskSel = sel("Task", "sp-dbgi-task");
    this.sockSel = sel("Socket", "sp-dbgi-socket");
    this.asSel = sel("Read as", "sp-dbgi-as");
    this.viewSel = sel("Show", "sp-dbgi-view");
    for (const [v, t] of [["values", "values"], ["iq", "I/Q pairs"]]) this.asSel.appendChild(new Option(t, v));
    for (const v of VIEWERS) this.viewSel.appendChild(new Option(VIEWER_LABELS[v], v));
    this.asSel.value = this.as;
    this.viewSel.value = this.viewer;
    this.taskSel.addEventListener("change", () => this._pick("task", +this.taskSel.value));
    this.sockSel.addEventListener("change", () => this._pick("socket", +this.sockSel.value));
    this.asSel.addEventListener("change", () => { this.as = this.asSel.value; this._show(); });
    this.viewSel.addEventListener("change", () => { this.viewer = this.viewSel.value; this._show(); });
    this.info = document.createElement("div");
    this.info.className = "info";
    this.view = document.createElement("div");
    this.view.className = "view";
    root.append(head, this.info, this.view);
    this.body.appendChild(root);
    this._show();
  }

  async _pick(role, value) {
    try { await this.setControl(role, value); this.clearErrors(); } catch (e) { this.showError(e.message); }
  }

  /** The viewer widget on the copy of the socket (a constellation always reads I/Q pairs). */
  _show() {
    const iq = this.as === "iq" || this.viewer === "constellation";
    const source = iq ? "debug:socket_iq" : "debug:socket";
    const w = buildWidget(this.conn, { id: "dbg-view", type: this.viewer, source }, this.conn.sources);
    this.view.replaceChildren(w);
  }

  onData(value, role) {
    if (role !== "debug") return;
    this.dbg = value;
    this.requestRender();
  }

  _options(select, options, current) {
    const key = JSON.stringify(options);
    if (select._key !== key) {
      select._key = key;
      select.replaceChildren(...options.map(([v, t]) => new Option(t, String(v))));
    }
    select.value = String(current);
  }

  render() {
    const d = this.dbg, tasks = this.meta("debug").tasks || [];
    if (!d) { this.info.textContent = "waiting for the position…"; return; }
    const sel = d.selected || {};
    this._options(this.taskSel, [[-1, "the one that ran last"], ...tasks.map(t => [t.id, `#${t.id} ${t.module} · ${t.name}`])], sel.task);
    const socks = d.sockets || [];
    this._options(this.sockSel, socks.length ? socks.map((s, i) => [i, `${s.name} (${s.dir})`]) : [[0, "–"]], Math.min(sel.socket ?? 0, Math.max(0, socks.length - 1)));
    if (sel.inspected === null || sel.inspected === undefined) {
      this.info.textContent = "No task has run yet: pause the sequence and step.";
      return;
    }
    const t = tasks.find(x => x.id === sel.inspected), s = socks[Math.min(sel.socket ?? 0, socks.length - 1)];
    this.info.innerHTML = "";
    const b = document.createElement("b");
    b.textContent = t ? `#${t.id} ${t.module} · ${t.name}` : `#${sel.inspected}`;
    this.info.append("Inspecting ", b, s ? ` — ${s.name}: ${s.elmts} × ${s.dtype}` : "");
    if (d.error) this.showError(d.error); else this.clearErrors();
  }
}
registerWidget(DebugInspector);
