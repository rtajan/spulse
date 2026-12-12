import { Widget, registerWidget } from "../sdk/widget.js";

const CSS = `
.sp-log{font:11.5px/1.45 ui-monospace,Menlo,monospace;padding:4px 8px;box-sizing:border-box;white-space:pre-wrap;overflow-wrap:anywhere}
.sp-log .t{color:var(--sp-muted);margin-right:8px}
.sp-log .warn{color:#b07a00}.sp-log .error{color:var(--sp-bad)}
.sp-log .none{color:var(--sp-muted)}
`;

const LEVELS = ["info", "warn", "error"];
const clock = t => { const d = new Date(t * 1000); return d.toLocaleTimeString("en-GB") + "." + String(d.getMilliseconds()).padStart(3, "0"); };

/** The messages of the script (`pulse.log(...)`) and the events of SPUlse (layout reloaded, sequence paused…), most recent last. */
export class LogWidget extends Widget {
  static manifest = {
    type: "log", label: "Log", apiVersion: 1,
    description: "The messages the script logs (pulse.log) and the events of SPUlse: layout reloaded or refused, sequence started, paused or stopped.",
    // a table (spulse.Table) is a records source too: the log is the one by default
    sources: { source: { accepts: ["records"], default: "records:log", label: "Log" } },
    props: { type: "object", properties: {
      lines: { type: "integer", minimum: 1, maximum: 500, default: 200, description: "Lines kept on screen." },
      minLevel: { type: "string", enum: LEVELS, default: "info", description: "Hide the messages below this level." },
      filter: { type: "string", default: "", description: "Only the lines that contain this text (case ignored)." },
      follow: { type: "boolean", default: true, description: "Stay at the last line while new ones arrive (unless you scroll up)." } } },
    size: { w: 6, h: 6, minW: 3, minH: 2 },
  };

  onMount() {
    if (!document.getElementById("spulse-log-css")) {
      const s = document.createElement("style");
      s.id = "spulse-log-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.root = document.createElement("div");
    this.root.className = "sp-log";
    this.body.appendChild(this.root);
  }

  onData(value) { this.value = value; this.requestRender(); }

  render() {
    const { lines, minLevel, filter, follow } = this.props;
    const rank = LEVELS.indexOf(minLevel), needle = (filter || "").toLowerCase();
    const all = (this.value && this.value.lines) || [];
    const shown = all.filter(l => LEVELS.indexOf(l.level) >= rank && (!needle || l.text.toLowerCase().includes(needle))).slice(-lines);
    const atEnd = this.body.scrollTop + this.body.clientHeight >= this.body.scrollHeight - 8;
    const nodes = shown.map(l => {
      const row = document.createElement("div");
      row.className = LEVELS.includes(l.level) ? l.level : "";
      const t = document.createElement("span");
      t.className = "t";
      t.textContent = clock(l.t);
      row.append(t, document.createTextNode(l.text));
      return row;
    });
    if (!nodes.length) nodes.push(Object.assign(document.createElement("div"), { className: "none", textContent: all.length ? "no line matches" : "nothing logged yet" }));
    this.root.replaceChildren(...nodes);
    if (follow && atEnd) this.body.scrollTop = this.body.scrollHeight;
  }
}
registerWidget(LogWidget);
