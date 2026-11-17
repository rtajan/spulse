import { Widget, registerWidget } from "../sdk/widget.js";
import { describeKey, fmtNumber, summary } from "../sdk/explorer-logic.js";

export const LIST_CSS = `
.sp-sl{font:12px system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--sp-text)}
.sp-sl table{table-layout:fixed;width:100%;border-collapse:collapse;font:11px ui-monospace,Menlo,monospace}
.sp-sl th{position:sticky;top:0;background:var(--sp-panel-2);color:var(--sp-muted);text-align:left;padding:3px 8px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sp-sl th .rz{position:absolute;top:0;right:0;width:6px;height:100%;cursor:col-resize;touch-action:none}
.sp-sl th .rz:hover,.sp-sl th .rz.on{background:color-mix(in srgb,var(--sp-accent) 45%,transparent)}
.sp-sl td{padding:2px 8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;border-top:1px solid var(--sp-line)}
.sp-sl td.n,.sp-sl th.n{text-align:right}
.sp-sl tbody tr{cursor:pointer}
.sp-sl tbody tr:hover{background:var(--sp-panel-2)}
.sp-sl tbody tr.sel{background:color-mix(in srgb,var(--sp-accent) 18%,transparent)}
.sp-sl tbody tr.ran td:first-child{font-weight:700}
.sp-sl .empty{padding:14px 10px;color:var(--sp-muted)}
.sp-sl.alone{height:100%;overflow:auto}
`;

export function injectListCss() {
  if (document.getElementById("spulse-sl-css")) return;
  const s = document.createElement("style");
  s.id = "spulse-sl-css";
  s.textContent = LIST_CSS;
  document.head.appendChild(s);
}

/** The socket the stepper copies (task and socket of the debug state), as a line of `d.workspace`, or null. */
export function currentSocket(d) {
  if (!d || !d.selected || d.selected.inspected === null || d.selected.inspected === undefined) return null;
  return (d.workspace || []).find(w => w.task === d.selected.inspected && w.index === d.selected.socket) || null;
}

/**
 * Fill `box` with the list of the sockets of the sequence (the "workspace"). `describe` says how each socket is read (the
 * explorer's description; none for the standalone list), `onPick(item)` is called by a click. The table is built again
 * only when what it shows changed.
 */
/** The columns of the list: key, title, usual share of the width (%), numbers aligned to the right. */
export const LIST_COLUMNS = [["task", "task", 29], ["socket", "socket", 13], ["dir", "dir", 6], ["type", "type", 10], ["size", "size", 8, true],
  ["read", "read as", 12], ["min", "min", 11, true], ["max", "max", 11, true]];

export function renderSocketList(box, { dbg, tasks, props, describe = {}, onPick, widths = {}, onWidths = () => {} }) {
  if (!dbg) { box.innerHTML = '<div class="empty">waiting for the position…</div>'; box._key = null; return; }
  const { showInputs, showStatus, showTaps } = props;
  const ws = (dbg.workspace || []).filter(it => (showInputs || it.dir === "out" || it.dir === "fwd")
    && (showStatus || !it.status) && (showTaps || !it.tap));
  const cur = currentSocket(dbg);
  const key = JSON.stringify([ws, cur && [cur.task, cur.index], describe, dbg.last]);   // not the widths: a drag changes them without building the table again
  if (key === box._key) return;
  box._key = key;
  if (!ws.length) { box.innerHTML = '<div class="empty">no output socket to list (showInputs, showStatus and showTaps in the settings list the others)</div>'; return; }
  const table = document.createElement("table");
  // Widths: the columns share the width of the widget until the user drags the edge of a header; then they are in pixels.
  const custom = () => LIST_COLUMNS.some(c => widths[c[0]] !== undefined);
  const colgroup = document.createElement("colgroup");
  const size = () => {
    const cols = [...colgroup.children];
    if (!custom()) {
      cols.forEach((col, i) => { col.style.width = LIST_COLUMNS[i][2] + "%"; });
      table.style.width = "100%"; table.style.minWidth = "0";
      return;
    }
    let total = 0;
    cols.forEach((col, i) => { const w = Math.max(30, Math.round(+widths[LIST_COLUMNS[i][0]] || 90)); col.style.width = w + "px"; total += w; });
    table.style.width = total + "px"; table.style.minWidth = "100%";
  };
  const head = document.createElement("thead"), hr = document.createElement("tr");
  for (const [k, title, , num] of LIST_COLUMNS) {
    colgroup.appendChild(document.createElement("col"));
    const th = document.createElement("th");
    th.textContent = title; th.dataset.key = k; if (num) th.className = "n";
    const rz = document.createElement("span");
    rz.className = "rz"; rz.title = "Drag to resize the column";
    rz.addEventListener("pointerdown", ev => {
      ev.preventDefault(); ev.stopPropagation();
      if (!custom()) for (const c of LIST_COLUMNS) widths[c[0]] = Math.round(hr.querySelector(`th[data-key="${c[0]}"]`).getBoundingClientRect().width);   // from the widths on show
      const x0 = ev.clientX, w0 = widths[k];
      rz.classList.add("on");
      try { rz.setPointerCapture(ev.pointerId); } catch { /* synthetic event */ }
      const move = e => { widths[k] = Math.max(30, Math.min(900, Math.round(w0 + e.clientX - x0))); size(); };
      const up = () => { rz.removeEventListener("pointermove", move); rz.removeEventListener("pointerup", up); rz.classList.remove("on"); onWidths({ ...widths }); };
      rz.addEventListener("pointermove", move); rz.addEventListener("pointerup", up);
    });
    th.appendChild(rz);
    hr.appendChild(th);
  }
  head.appendChild(hr);
  table.append(colgroup, head);
  size();
  const tb = document.createElement("tbody");
  for (const it of ws) {
    const tr = document.createElement("tr");
    const t = tasks.find(x => x.id === it.task);
    const mine = cur && cur.task === it.task && cur.index === it.index;
    if (mine) tr.className = "sel";
    if (dbg.last === it.task) tr.classList.add("ran");
    tr.tabIndex = 0;
    tr.setAttribute("aria-selected", String(!!mine));
    const desc = describe[describeKey(it.task, it.name)];
    const cells = [t ? `#${t.id} ${t.module} · ${t.name}` : `#${it.task}`, it.name, it.dir, it.dtype, it.elmts, summary(it, desc),
      it.min === null || it.min === undefined ? "–" : fmtNumber(it.min, 4), it.max === null || it.max === undefined ? "–" : fmtNumber(it.max, 4)];
    cells.forEach((c, i) => { const td = document.createElement("td"); if (i === 4 || i >= 6) td.className = "n"; td.textContent = c; td.title = String(c); tr.appendChild(td); });
    tr.addEventListener("click", () => onPick(it));
    tr.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(it); } });
    tb.appendChild(tr);
  }
  table.appendChild(tb);
  box.replaceChildren(table);
}

/**
 * Every socket of the sequence, to choose the one that `socket-explorer` shows. A widget of its own, so that the list and
 * the values can be placed and resized apart on the page. The choice goes through the same controls the explorer reads.
 */
export class SocketList extends Widget {
  static manifest = {
    type: "socket-list", label: "Socket list (debug)", apiVersion: 1,
    description: "The sockets of the sequence (type, size, min, max); a click chooses the one a socket explorer shows.",
    sources: {
      debug: { accepts: ["state"], default: "state:debug", label: "Position" },
      task: { accepts: ["control"], default: "control:debug_task", required: false, label: "Inspected task" },
      socket: { accepts: ["control"], default: "control:debug_socket", required: false, label: "Inspected socket" },
    },
    props: { type: "object", properties: {
      showInputs: { type: "boolean", default: false, description: "Also list the input sockets (default: only outputs and \"forward\" sockets)." },
      showStatus: { type: "boolean", default: false, description: "Also list the \"status\" sockets (each task's return code)." },
      showTaps: { type: "boolean", default: false, description: "Also list the sockets of the tap and probe tasks added by SPUlse." },
      widths: { type: "object", default: {}, description: "Width in pixels of each column (task, socket, dir, type, size, read, min, max); drag the edge of a header to set it." } } },
    size: { w: 6, h: 8, minW: 3, minH: 3 },
  };

  onMount() {
    injectListCss();
    this.widths = { ...(this.props.widths || {}) };
    this.box = document.createElement("div");
    this.box.className = "sp-sl alone";
    this.body.appendChild(this.box);
  }

  onData(value, role) {
    if (role !== "debug") return;
    this.dbg = value;
    this.requestRender();
  }

  async _pick(it) {
    try {
      await this.setControl("task", it.task);
      await this.setControl("socket", it.index);
      this.clearErrors();
    } catch (e) { this.showError(e.message); }
  }

  render() {
    renderSocketList(this.box, { dbg: this.dbg, tasks: this.meta("debug").tasks || [], props: this.props, widths: this.widths, onPick: it => this._pick(it),
      onWidths: w => {   // the page keeps the widths for "Save"
        const props = { ...this.props, widths: w };
        if (!Object.keys(w).length) delete props.widths;
        this.dispatchEvent(new CustomEvent("spulse-props", { bubbles: true, detail: { id: this.widgetId, props } }));
      } });
  }
}
registerWidget(SocketList);
