import { Widget, registerWidget } from "../sdk/widget.js";
import { COMPLEX_VECTOR } from "../sdk/frames.js";
import { REFRESH_PROP } from "./canvas-base.js";

const CSS = `
.sp-table{width:100%;border-collapse:collapse;font:11px ui-monospace,Menlo,monospace}
.sp-table th{position:sticky;top:0;background:var(--sp-panel-2);color:var(--sp-muted);text-align:right;padding:3px 8px;font-weight:600}
.sp-table td{padding:2px 8px;text-align:right;border-top:1px solid var(--sp-line);white-space:nowrap}
.sp-table td:first-child,.sp-table th:first-child{text-align:left;color:var(--sp-muted)}
.sp-table-info{padding:4px 8px;color:var(--sp-muted);font-size:10px}
`;

/** The values of the latest frame, one row per element (or per complex sample). */
export class SocketTable extends Widget {
  static manifest = {
    type: "socket-table", label: "Tableau de socket", apiVersion: 1,
    description: "Les valeurs de la dernière trame : index et valeur, ou index, I, Q et module.",
    accepts: ["vector", "complex_vector"],
    props: { type: "object", properties: {
      rows: { type: "integer", minimum: 1, maximum: 1000, default: 32, description: "Lignes affichées." },
      offset: { type: "integer", minimum: 0, default: 0, description: "Premier élément affiché." },
      digits: { type: "integer", minimum: 1, maximum: 9, default: 5, description: "Chiffres significatifs." },
      refresh: REFRESH_PROP } },
    size: { w: 4, h: 8, minW: 2, minH: 3 },
  };

  onMount() {
    if (!document.getElementById("spulse-table-css")) {
      const s = document.createElement("style");
      s.id = "spulse-table-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.info = document.createElement("div");
    this.info.className = "sp-table-info";
    this.table = document.createElement("table");
    this.table.className = "sp-table";
    this.body.append(this.info, this.table);
  }

  onData(frame) { this.throttled(frame, f => { this.frame = f; this.requestRender(); }); }

  render() {
    const f = this.frame;
    if (!f) { this.info.textContent = this.bindings.source ? "waiting for a frame…" : "no source"; return; }
    const complex = f.kind === COMPLEX_VECTOR, { rows, offset, digits } = this.props;
    const fmt = v => +v.toPrecision(digits);
    this.info.textContent = `${f.n} ${complex ? "complex samples" : "elements"} · frame #${f.frame} · showing ${offset}–${Math.min(f.n, offset + rows) - 1}`;
    const head = complex ? ["#", "I", "Q", "|z|"] : ["#", "value"];
    let html = "<thead><tr>" + head.map(h => `<th>${h}</th>`).join("") + "</tr></thead><tbody>";
    for (let i = offset; i < Math.min(f.n, offset + rows); i++) {
      if (complex) {
        const I = f.data[2 * i], Q = f.data[2 * i + 1];
        html += `<tr><td>${i}</td><td>${fmt(I)}</td><td>${fmt(Q)}</td><td>${fmt(Math.hypot(I, Q))}</td></tr>`;
      } else html += `<tr><td>${i}</td><td>${fmt(f.data[i])}</td></tr>`;
    }
    this.table.innerHTML = html + "</tbody>";
  }
}
registerWidget(SocketTable);
