import { Widget, registerWidget } from "../sdk/widget.js";
import { tableColumns, sortRows, cellText, ageText } from "../sdk/table-logic.js";

const CSS = `
.sp-otab{height:100%;overflow:auto;font:11px ui-monospace,Menlo,monospace}
.sp-otab .info{padding:4px 8px;color:var(--sp-muted);font:10px system-ui,sans-serif}
.sp-otab table{width:100%;border-collapse:collapse}
.sp-otab th{position:sticky;top:0;background:var(--sp-panel-2);color:var(--sp-muted);text-align:right;padding:3px 8px;font-weight:600;cursor:pointer;user-select:none;white-space:nowrap}
.sp-otab th.on{color:var(--sp-text)}
.sp-otab td{padding:2px 8px;text-align:right;border-top:1px solid var(--sp-line);white-space:nowrap;transition:background 1.2s}
.sp-otab td:first-child,.sp-otab th:first-child{text-align:left}
.sp-otab tr.fresh td{background:color-mix(in srgb,#2a6fdb 16%,transparent);transition:none}
.sp-otab tr.stale td{color:var(--sp-muted)}
`;

/** Objects updated by key (a spulse.Table): one row each, sortable, the rows just updated highlighted. */
export class ObjectTable extends Widget {
  static manifest = {
    type: "object-table", label: "Object table", apiVersion: 1,
    description: "Objects updated by key (spulse.Table, e.g. the aircraft of an ADS-B receiver): one row each with its fields, the time since its last update and how many updates; rows just updated are highlighted, old ones dimmed. Click a column to sort.",
    accepts: ["records"],
    props: { type: "object", properties: {
      sort: { type: "string", default: "age", description: "Column sorted on at first: age (newest first), n, the key or a field name." },
      descending: { type: "boolean", default: false, description: "Sort from the largest value." },
      digits: { type: "integer", minimum: 1, maximum: 9, default: 6, description: "Significant digits of the numbers." },
      stale: { type: "number", minimum: 0, default: 30, description: "Seconds without update after which a row is dimmed (0: never)." },
      count: { type: "boolean", default: true, description: "Show the number of updates of each row." },
      highlight: { type: "boolean", default: true, description: "Highlight the rows just updated." },
      maxRows: { type: "integer", minimum: 1, maximum: 1000, default: 200, description: "Rows displayed at most." } } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  onMount() {
    if (!document.getElementById("spulse-otab-css")) {
      const s = document.createElement("style");
      s.id = "spulse-otab-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.info = document.createElement("div");
    this.info.className = "info";
    this.table = document.createElement("table");
    const box = document.createElement("div");
    box.className = "sp-otab";
    box.append(this.info, this.table);
    this.body.appendChild(box);
    this.sortKey = this.props.sort || "age";
    this.desc = !!this.props.descending;
    this.seen = new Map();   // key -> time of the update last drawn, to highlight what changed
    this.table.addEventListener("click", e => {
      const th = e.target.closest("th");
      if (!th) return;
      if (this.sortKey === th.dataset.col) this.desc = !this.desc;
      else { this.sortKey = th.dataset.col; this.desc = th.dataset.col === "n"; }
      this.requestRender();
    });
    this._tick = setInterval(() => this.requestRender(), 1000);   // ages move on without new data
  }

  onData(value) { this.value = value; this.requestRender(); }

  render() {
    const v = this.value;
    if (!v || !v.rows) { this.info.textContent = this.bindings.source ? "waiting for the table…" : "no source"; this.table.innerHTML = ""; return; }
    const p = this.props, now = Date.now() / 1000, cols = tableColumns(v);
    const shown = sortRows(v.rows, this.sortKey, this.desc, now).slice(0, p.maxRows ?? 200);
    this.info.textContent = `${v.rows.length} ${v.rows.length > 1 ? "rows" : "row"} · ${v.total} seen since the start`;
    const head = [[ "key", v.key || "key"], ...cols.map(c => [c.name, c.unit ? `${c.label} (${c.unit})` : c.label]), ["age", "age"],
                  ...(p.count !== false ? [["n", "updates"]] : [])];
    let html = "<thead><tr>" + head.map(([k, l]) => `<th data-col="${esc(k)}" class="${k === this.sortKey ? "on" : ""}">${esc(l)}${k === this.sortKey ? (this.desc ? " ▾" : " ▴") : ""}</th>`).join("") + "</tr></thead><tbody>";
    for (const r of shown) {
      const fresh = p.highlight !== false && this.seen.has(r.key) && this.seen.get(r.key) !== r.t, stale = p.stale && now - r.t > p.stale;
      this.seen.set(r.key, r.t);
      html += `<tr class="${fresh ? "fresh" : ""}${stale ? " stale" : ""}"><td>${esc(r.key)}</td>` +
        cols.map(c => `<td>${esc(cellText(r.fields[c.name], p.digits ?? 6))}</td>`).join("") +
        `<td>${ageText(now - r.t)}</td>` + (p.count !== false ? `<td>${r.n}</td>` : "") + "</tr>";
    }
    this.table.innerHTML = html + "</tbody>";
    if (this.seen.size > 4 * v.rows.length + 100) this.seen = new Map(v.rows.map(r => [r.key, r.t]));
  }

  disconnectedCallback() { clearInterval(this._tick); super.disconnectedCallback(); }
}

function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

registerWidget(ObjectTable);
