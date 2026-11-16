import { Widget, registerWidget } from "../sdk/widget.js";
import { buildWidget } from "../sdk/build.js";
import { REFRESH_PROP } from "./canvas-base.js";
import { arrange, cellText, describeKey, fmtNumber, matrixStats, summary, selectionRect, formatSelection, COPY_FORMATS } from "../sdk/explorer-logic.js";

const CSS = `
.sp-exp{display:flex;flex-direction:column;height:100%;min-height:0;font:12px system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--sp-text)}
.sp-exp .ws{flex:0 1 34%;min-height:60px;overflow:auto;border-top:1px solid var(--sp-line)}
.sp-exp table{width:100%;border-collapse:collapse;font:11px ui-monospace,Menlo,monospace}
.sp-exp th{position:sticky;top:0;background:var(--sp-panel-2);color:var(--sp-muted);text-align:left;padding:3px 8px;font-weight:600;white-space:nowrap}
.sp-exp td{padding:2px 8px;white-space:nowrap;border-top:1px solid var(--sp-line)}
.sp-exp td.n,.sp-exp th.n{text-align:right}
.sp-exp tbody tr{cursor:pointer}
.sp-exp tbody tr:hover{background:var(--sp-panel-2)}
.sp-exp tbody tr.sel{background:color-mix(in srgb,var(--sp-accent) 18%,transparent)}
.sp-exp tbody tr.ran td:first-child{font-weight:700}
.sp-exp .bar{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;padding:6px 10px;border-bottom:1px solid var(--sp-line)}
.sp-exp .bar label{display:flex;gap:5px;align-items:center;color:var(--sp-muted)}
.sp-exp .bar input[type=text]{width:9ch;font:inherit;padding:2px 5px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text)}
.sp-exp .bar input.bad{border-color:#d33}
.sp-exp .bar select{font:inherit;padding:2px 5px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text)}
.sp-exp .info{padding:4px 10px;color:var(--sp-muted);font-size:11px}
.sp-exp .info b{color:var(--sp-text);font-weight:600}
.sp-exp .info .err{color:#d33}
.sp-exp .grid{flex:1 1 40%;min-height:80px;position:relative;overflow:auto;background:var(--sp-panel)}
.sp-exp .grid canvas{position:sticky;top:0;left:0;display:block;cursor:cell;touch-action:none}
.sp-exp .grid:focus-visible{outline:2px solid var(--sp-accent);outline-offset:-2px}
.sp-exp .bar button{font:inherit;cursor:pointer;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text);border-radius:6px;padding:2px 10px}
.sp-exp .bar button:disabled{opacity:.5;cursor:default}
.sp-exp .grid .spacer{position:absolute;top:0;left:0;pointer-events:none}
.sp-exp .plot{flex:0 0 32%;min-height:0;position:relative;display:flex;border-top:1px solid var(--sp-line)}
.sp-exp .plot > .spulse-widget{flex:1;border:0;border-radius:0}
.sp-exp .plot .sp-gear{display:none}
.sp-exp .empty{padding:14px 10px;color:var(--sp-muted)}
`;

const SHOW = [["ri", "re + im·j"], ["abs", "magnitude"], ["phase", "phase (rad)"], ["re", "real part"], ["im", "imaginary part"]];
const PLOTS = [["", "none"], ["iq-time", "time"], ["periodogram", "spectrum"], ["waterfall", "waterfall"], ["constellation", "constellation"], ["histogram", "histogram"]];
const ROW_H = 20, HEAD_H = 22, HEAD_W = 54;

/**
 * Look at the data of the sockets of a paused sequence the way MATLAB or Spyder shows a variable: a list of every socket
 * (the workspace) and, for the selected one, a table of its values. A socket has no description, so the user says how to read
 * it: complex (interleaved I and Q) and a shape (rows x columns). The description is kept in the layout (`describe`).
 */
export class SocketExplorer extends Widget {
  static manifest = {
    type: "socket-explorer", label: "Explorateur de sockets (debug)", apiVersion: 1,
    description: "Les sockets de sortie de la séquence (type, taille, min, max) et les valeurs de celle qu'on choisit, en tableau, avec la forme et le complexe donnés par l'utilisateur.",
    sources: {
      debug: { accepts: ["state"], default: "state:debug", label: "Position" },
      data: { accepts: ["vector"], default: "debug:socket", label: "Valeurs de la socket" },
      task: { accepts: ["control"], default: "control:debug_task", required: false, label: "Tâche inspectée" },
      socket: { accepts: ["control"], default: "control:debug_socket", required: false, label: "Socket inspectée" },
    },
    props: { type: "object", properties: {
      describe: { type: "object", default: {}, description: "Comment lire chaque socket : { \"<tâche>:<socket>\": { complex, shape: \"32x32\", order: \"C\" ou \"F\", show } }. Se règle dans le widget." },
      digits: { type: "integer", minimum: 1, maximum: 9, default: 5, description: "Chiffres significatifs." },
      showInputs: { type: "boolean", default: false, description: "Lister aussi les sockets d'entrée (par défaut : seulement les sorties et les « forward »)." },
      showStatus: { type: "boolean", default: false, description: "Lister aussi les sockets « status » (le code de retour de chaque tâche)." },
      showTaps: { type: "boolean", default: false, description: "Lister aussi les sockets des tâches de tap et de sonde ajoutées par SPUlse." },
      copyAs: { type: "string", enum: COPY_FORMATS.map(f => f[0]), default: "python", description: "Format de la copie d'une sélection : liste Python, tableau NumPy, MATLAB ou texte à tabulations (tableur)." },
      plot: { type: "string", enum: PLOTS.map(p => p[0]).filter(Boolean), description: "Graphique sous le tableau (les valeurs, ou les paires I/Q si la socket est complexe)." },
      refresh: REFRESH_PROP } },
    size: { w: 6, h: 14, minW: 4, minH: 8 },
  };

  onMount() {
    if (!document.getElementById("spulse-exp-css")) {
      const s = document.createElement("style");
      s.id = "spulse-exp-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.describe = JSON.parse(JSON.stringify(this.props.describe || {}));
    this.plotType = this.props.plot || "";
    this.copyAs = this.props.copyAs || "python";
    this.sel = null;   // {a: {r, c}, f: {r, c}}: the cells selected in the table (anchor and focus)
    const root = document.createElement("div");
    root.className = "sp-exp";
    this.wsBox = document.createElement("div"); this.wsBox.className = "ws";
    this.bar = this._buildBar();
    this.info = document.createElement("div"); this.info.className = "info";
    this.gridBox = document.createElement("div"); this.gridBox.className = "grid";
    this.canvas = document.createElement("canvas");
    this.spacer = document.createElement("div"); this.spacer.className = "spacer";
    this.gridBox.append(this.canvas, this.spacer);
    this.plotBox = document.createElement("div"); this.plotBox.className = "plot";
    root.append(this.bar, this.info, this.gridBox, this.plotBox, this.wsBox);
    this.body.appendChild(root);
    this.gridBox.tabIndex = 0;
    this.gridBox.setAttribute("aria-label", "Socket values: drag to select cells, Ctrl or Cmd + C to copy");
    this.gridBox.addEventListener("scroll", () => this._draw());
    this.canvas.addEventListener("mousemove", e => this._hover(e));
    this._selectEvents();
    this._showPlot();
  }

  _buildBar() {
    const bar = document.createElement("div");
    bar.className = "bar";
    const label = (text, el) => { const l = document.createElement("label"); l.append(text, el); bar.appendChild(l); return el; };
    this.cx = document.createElement("input"); this.cx.type = "checkbox";
    label("Complex (I, Q interleaved)", this.cx).title = "The values are pairs I, Q one after the other: 2N values make N complex numbers";
    this.shapeIn = document.createElement("input"); this.shapeIn.type = "text"; this.shapeIn.placeholder = "32x32";
    label("Shape", this.shapeIn).title = "rows x columns, e.g. 32x32 or 4x256; ? deduces one size (?x8). Empty: one row.";
    this.orderSel = document.createElement("select");
    this.orderSel.append(new Option("rows (C)", "C"), new Option("columns (MATLAB)", "F"));
    label("Fill by", this.orderSel).title = "How the values fill the matrix: row by row, or column by column like MATLAB's reshape";
    this.showSel = document.createElement("select");
    for (const [v, t] of SHOW) this.showSel.appendChild(new Option(t, v));
    this.showLabel = label("Show", this.showSel);
    this.plotSel = document.createElement("select");
    for (const [v, t] of PLOTS) this.plotSel.appendChild(new Option(t, v));
    label("Plot", this.plotSel);
    this.plotSel.value = this.plotType;
    this.copySel = document.createElement("select");
    for (const [v, t] of COPY_FORMATS) this.copySel.appendChild(new Option(t, v));
    this.copySel.value = this.copyAs;
    label("Copy as", this.copySel).title = "The format of a copied selection";
    this.copyBtn = document.createElement("button"); this.copyBtn.type = "button"; this.copyBtn.textContent = "Copy";
    this.copyBtn.title = "Copy the selected cells (all the values when nothing is selected): Ctrl or Cmd + C in the table";
    bar.appendChild(this.copyBtn);
    this.copySel.addEventListener("change", () => { this.copyAs = this.copySel.value; this._emitProps(); });
    this.copyBtn.addEventListener("click", () => this._copy());
    this.cx.addEventListener("change", () => this._edit({ complex: this.cx.checked }));
    this.shapeIn.addEventListener("change", () => this._edit({ shape: this.shapeIn.value.trim() }));
    this.shapeIn.addEventListener("keydown", e => { if (e.key === "Enter") this.shapeIn.dispatchEvent(new Event("change")); });
    this.orderSel.addEventListener("change", () => this._edit({ order: this.orderSel.value }));
    this.showSel.addEventListener("change", () => this._edit({ show: this.showSel.value }));
    this.plotSel.addEventListener("change", () => {
      this.plotType = this.plotSel.value;
      this._showPlot();
      this._emitProps();
    });
    return bar;
  }

  /** The socket on display: the one the stepper copies (task and socket of the debug state). */
  _current() {
    const d = this.dbg;
    if (!d || !d.selected || d.selected.inspected === null || d.selected.inspected === undefined) return null;
    const item = (d.workspace || []).find(w => w.task === d.selected.inspected && w.index === d.selected.socket);
    return item || null;
  }

  _desc() {
    const it = this._current();
    return (it && this.describe[describeKey(it.task, it.name)]) || {};
  }

  /** Change the description of the socket on display, keep it for the layout, and show it again. */
  _edit(change) {
    const it = this._current();
    if (!it) return;
    const key = describeKey(it.task, it.name), next = { ...(this.describe[key] || {}), ...change };
    for (const k of Object.keys(next)) if (next[k] === "" || next[k] === false || (k === "order" && next[k] === "C") || (k === "show" && next[k] === "ri")) delete next[k];
    if (Object.keys(next).length) this.describe[key] = next; else delete this.describe[key];
    this._emitProps();
    this._arrange();
    this._showPlot();
    this.requestRender();
  }

  /** Tell the page that the properties of this widget changed, so that "Save layout" keeps them. */
  _emitProps() {
    this.dispatchEvent(new CustomEvent("spulse-props", { bubbles: true, detail: {
      id: this.widgetId, props: { ...this.props, describe: this.describe, plot: this.plotType || undefined, copyAs: this.copyAs === "python" ? undefined : this.copyAs } } }));
  }

  _showPlot() {
    this.plotBox.replaceChildren();
    this.plotBox.hidden = !this.plotType;
    if (!this.plotType) return;
    const iq = !!this._desc().complex || this.plotType === "constellation";
    const w = buildWidget(this.conn, { id: "exp-plot", type: this.plotType, source: iq ? "debug:socket_iq" : "debug:socket" }, this.conn.sources);
    this.plotBox.appendChild(w);
  }

  onData(value, role) {
    if (role === "debug") {
      const before = this._key;
      this.dbg = value;
      this._key = this._current() && describeKey(this._current().task, this._current().name);
      if (before !== this._key) { this._showPlot(); this.sel = null; }
      this.requestRender();
    } else if (role === "data") {
      this.throttled(value, f => { this.frame = f; this._arrange(); this.requestRender(); });
    }
  }

  _arrange() {
    const f = this.frame;
    const old = this.matrix;
    this.matrix = f ? arrange(f.data, this._desc()) : null;
    if (this.sel && (!this.matrix || !old || old.rows !== this.matrix.rows || old.cols !== this.matrix.cols)) this.sel = null;   // another shape: the cells are not the same
    this.stats = null;
  }

  async _pick(it) {
    try {
      await this.setControl("task", it.task);
      await this.setControl("socket", it.index);
      this.clearErrors();
    } catch (e) { this.showError(e.message); }
  }

  render() {
    this._renderWorkspace();
    this._renderBar();
    this._renderInfo();
    this._resizeGrid();
    this._draw();
  }

  _renderWorkspace() {
    const d = this.dbg;
    if (!d) { this.wsBox.innerHTML = '<div class="empty">waiting for the position…</div>'; return; }
    const { showInputs, showStatus, showTaps } = this.props;
    const ws = (d.workspace || []).filter(it => (showInputs || it.dir === "out" || it.dir === "fwd")
      && (showStatus || !it.status) && (showTaps || !it.tap));
    const cur = this._current(), tasks = this.meta("debug").tasks || [];
    const key = JSON.stringify([ws, cur && [cur.task, cur.index], this.describe, d.last]);
    if (key === this._wsKey) return;
    this._wsKey = key;
    if (!ws.length) { this.wsBox.innerHTML = '<div class="empty">no output socket to list (showInputs, showStatus and showTaps in the settings list the others)</div>'; return; }
    const table = document.createElement("table");
    table.innerHTML = "<thead><tr><th>task</th><th>socket</th><th>dir</th><th>type</th><th class='n'>size</th><th>read as</th><th class='n'>min</th><th class='n'>max</th></tr></thead>";
    const tb = document.createElement("tbody");
    for (const it of ws) {
      const tr = document.createElement("tr");
      const t = tasks.find(x => x.id === it.task);
      const mine = cur && cur.task === it.task && cur.index === it.index;
      if (mine) tr.className = "sel";
      if (d.last === it.task) tr.classList.add("ran");
      tr.tabIndex = 0;
      tr.setAttribute("aria-selected", String(!!mine));
      const desc = this.describe[describeKey(it.task, it.name)];
      const cells = [t ? `#${t.id} ${t.module} · ${t.name}` : `#${it.task}`, it.name, it.dir, it.dtype, it.elmts, summary(it, desc),
        it.min === null || it.min === undefined ? "–" : fmtNumber(it.min, 4), it.max === null || it.max === undefined ? "–" : fmtNumber(it.max, 4)];
      cells.forEach((c, i) => { const td = document.createElement("td"); if (i === 4 || i >= 6) td.className = "n"; td.textContent = c; tr.appendChild(td); });
      tr.addEventListener("click", () => this._pick(it));
      tr.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this._pick(it); } });
      tb.appendChild(tr);
    }
    table.appendChild(tb);
    this.wsBox.replaceChildren(table);
  }

  _renderBar() {
    const it = this._current(), desc = this._desc();
    for (const el of [this.cx, this.shapeIn, this.orderSel, this.showSel]) el.disabled = !it;
    this.copyBtn.disabled = !this.matrix;
    this.copyBtn.textContent = this._rect() ? "Copy selection" : "Copy all";
    this.cx.checked = !!desc.complex;
    if (document.activeElement !== this.shapeIn) this.shapeIn.value = desc.shape || "";
    this.orderSel.value = desc.order === "F" ? "F" : "C";
    this.showSel.value = desc.show || "ri";
    this.showLabel.hidden = !desc.complex;
    this.shapeIn.classList.toggle("bad", !!(this.matrix && this.matrix.error));
  }

  _renderInfo() {
    const it = this._current(), m = this.matrix;
    this.info.replaceChildren();
    if (!it) { this.info.textContent = "No socket selected: pause the sequence, step, then click a socket of the list."; return; }
    if (!m) { this.info.textContent = "waiting for the values…"; return; }
    const b = document.createElement("b");
    b.textContent = `${it.name} ${m.rows}×${m.cols}${m.complex ? " complex" : ""}`;
    if (!this.stats) this.stats = matrixStats(m, this._desc().show || "ri");
    const s = this.stats, dg = 4;
    const f = this.frame;
    this.info.append(b, ` · ${it.dtype} · frame ${f ? f.frame : "?"} · min ${fmtNumber(s.min, dg)} max ${fmtNumber(s.max, dg)} mean ${fmtNumber(s.mean, dg)} std ${fmtNumber(s.std, dg)}${s.bad ? ` · ${s.bad} NaN/Inf` : ""}`);
    const frameLen = f ? f.data.length : 0;
    if (it.elmts > frameLen) this.info.append(` · first ${frameLen} of ${it.elmts} values`);
    if (m.note) this.info.append(` · ${m.note}`);
    const rect = this._rect();
    if (rect) {
      const nr = rect.r1 - rect.r0 + 1, nc = rect.c1 - rect.c0 + 1;
      const sel = document.createElement("b"); sel.textContent = `selection ${nr}×${nc}`;
      this.info.append(" · ", sel, ` (${nr * nc} value${nr * nc === 1 ? "" : "s"}, rows ${rect.r0}–${rect.r1}, columns ${rect.c0}–${rect.c1})`);
    }
    if (this.flash) { const f = document.createElement("b"); f.textContent = this.flash; this.info.append(" · ", f); }
    if (m.error) { const e = document.createElement("div"); e.className = "err"; e.textContent = m.error; this.info.appendChild(e); }
  }

  // --- the table: drawn on a canvas, only the visible cells, so a socket of 65 536 values stays light --------------

  _cellW() { return this.matrix && this.matrix.complex && (this._desc().show || "ri") === "ri" ? 150 : 84; }

  _resizeGrid() {
    const m = this.matrix;
    this.spacer.style.width = (m ? HEAD_W + m.cols * this._cellW() : 0) + "px";
    this.spacer.style.height = (m ? HEAD_H + m.rows * ROW_H : 0) + "px";
    const w = this.gridBox.clientWidth, h = this.gridBox.clientHeight, dpr = window.devicePixelRatio || 1;
    if (this.canvas._w !== w || this.canvas._h !== h || this.canvas._dpr !== dpr) {
      this.canvas._w = w; this.canvas._h = h; this.canvas._dpr = dpr;
      this.canvas.width = Math.max(1, Math.round(w * dpr)); this.canvas.height = Math.max(1, Math.round(h * dpr));
      this.canvas.style.width = w + "px"; this.canvas.style.height = h + "px";
    }
  }

  onResize() { if (this._built) this.requestRender(); }

  _draw() {
    const cv = this.canvas, ctx = cv.getContext("2d"), dpr = cv._dpr || 1, w = cv._w || 0, h = cv._h || 0;
    if (!w || !h) return;
    const cs = getComputedStyle(this);
    const col = n => cs.getPropertyValue(n).trim() || "#888";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const m = this.matrix;
    if (!m) return;
    const cw = this._cellW(), sx = this.gridBox.scrollLeft, sy = this.gridBox.scrollTop, desc = this._desc();
    const show = desc.show || "ri", digits = this.props.digits;
    const r0 = Math.floor(sy / ROW_H), r1 = Math.min(m.rows, r0 + Math.ceil((h - HEAD_H) / ROW_H) + 1);
    const c0 = Math.floor(sx / cw), c1 = Math.min(m.cols, c0 + Math.ceil((w - HEAD_W) / cw) + 1);
    ctx.font = "11px ui-monospace, Menlo, monospace";
    ctx.textBaseline = "middle";
    ctx.fillStyle = col("--sp-text");
    ctx.textAlign = "right";
    for (let r = r0; r < r1; r++) {
      const y = HEAD_H + r * ROW_H - sy;
      if (r % 2) { ctx.fillStyle = col("--sp-panel-2"); ctx.fillRect(HEAD_W, y, w - HEAD_W, ROW_H); }
      ctx.fillStyle = col("--sp-text");
      for (let c = c0; c < c1; c++) ctx.fillText(cellText(m.at(r, c), m.complex, show, digits), HEAD_W + (c + 1) * cw - sx - 8, y + ROW_H / 2);
    }
    const rect = this._rect();
    if (rect) {   // the selected cells
      const x0 = HEAD_W + rect.c0 * cw - sx, x1 = HEAD_W + (rect.c1 + 1) * cw - sx, y0 = HEAD_H + rect.r0 * ROW_H - sy, y1 = HEAD_H + (rect.r1 + 1) * ROW_H - sy;
      ctx.fillStyle = col("--sp-accent"); ctx.globalAlpha = 0.2;
      ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
      ctx.globalAlpha = 1; ctx.strokeStyle = col("--sp-accent"); ctx.lineWidth = 1.5;
      ctx.strokeRect(x0 + 0.5, y0 + 0.5, x1 - x0 - 1, y1 - y0 - 1);
      ctx.lineWidth = 1;
    }
    // headers on top of the cells: the row and column numbers stay in place while the table scrolls
    ctx.fillStyle = col("--sp-panel-2");
    ctx.fillRect(0, 0, w, HEAD_H); ctx.fillRect(0, 0, HEAD_W, h);
    ctx.fillStyle = col("--sp-muted");
    ctx.textAlign = "right";
    for (let c = c0; c < c1; c++) ctx.fillText(String(c), HEAD_W + (c + 1) * cw - sx - 8, HEAD_H / 2);
    for (let r = r0; r < r1; r++) ctx.fillText(String(r), HEAD_W - 8, HEAD_H + r * ROW_H - sy + ROW_H / 2);
    ctx.strokeStyle = col("--sp-line");
    ctx.beginPath(); ctx.moveTo(0, HEAD_H + .5); ctx.lineTo(w, HEAD_H + .5); ctx.moveTo(HEAD_W + .5, 0); ctx.lineTo(HEAD_W + .5, h); ctx.stroke();
  }

  // --- selecting cells and copying them -------------------------------------------------------------------------

  /** The cell under a pointer event; a row or column number of -1 is the header (the whole column or row), both -1 the corner. */
  _cellAt(e) {
    const m = this.matrix;
    if (!m) return null;
    const rect = this.canvas.getBoundingClientRect(), x = e.clientX - rect.left, y = e.clientY - rect.top;
    const cw = this._cellW();
    const c = x < HEAD_W ? -1 : Math.min(m.cols - 1, Math.floor((x - HEAD_W + this.gridBox.scrollLeft) / cw));
    const r = y < HEAD_H ? -1 : Math.min(m.rows - 1, Math.floor((y - HEAD_H + this.gridBox.scrollTop) / ROW_H));
    return { r, c };
  }

  _selectEvents() {
    const cv = this.canvas;
    let drag = null;
    cv.addEventListener("pointerdown", e => {
      if (e.button !== 0 || !this.matrix) return;
      const at = this._cellAt(e);
      if (!at) return;
      const m = this.matrix;
      const whole = { r: at.r < 0 ? 0 : at.r, c: at.c < 0 ? 0 : at.c };
      if (at.r < 0 && at.c < 0) this.sel = { a: { r: 0, c: 0 }, f: { r: m.rows - 1, c: m.cols - 1 } };        // the corner: everything
      else if (at.c < 0) this.sel = { a: { r: at.r, c: 0 }, f: { r: at.r, c: m.cols - 1 } };                  // a row header: the row
      else if (at.r < 0) this.sel = { a: { r: 0, c: at.c }, f: { r: m.rows - 1, c: at.c } };                  // a column header: the column
      else if (e.shiftKey && this.sel) this.sel = { a: this.sel.a, f: whole };
      else this.sel = { a: whole, f: whole };
      drag = at.r < 0 || at.c < 0 ? null : { mode: "cells" };
      if (drag) cv.setPointerCapture(e.pointerId);
      this.gridBox.focus({ preventScroll: true });
      this._afterSelect();
      e.preventDefault();
    });
    cv.addEventListener("pointermove", e => {
      if (!drag || !this.sel) return;
      const at = this._cellAt(e), m = this.matrix;
      if (!at) return;
      this.sel = { a: this.sel.a, f: { r: Math.max(0, at.r), c: Math.max(0, at.c) } };
      // dragging past an edge scrolls the table
      const box = this.gridBox.getBoundingClientRect();
      if (e.clientY > box.bottom - 12) this.gridBox.scrollTop += ROW_H; else if (e.clientY < box.top + HEAD_H + 12) this.gridBox.scrollTop -= ROW_H;
      if (e.clientX > box.right - 12) this.gridBox.scrollLeft += this._cellW() / 2; else if (e.clientX < box.left + HEAD_W + 12) this.gridBox.scrollLeft -= this._cellW() / 2;
      this._afterSelect();
    });
    const end = () => { drag = null; };
    cv.addEventListener("pointerup", end);
    cv.addEventListener("pointercancel", end);
    this.gridBox.addEventListener("keydown", e => {
      const mod = e.ctrlKey || e.metaKey, m = this.matrix;
      if (!m) return;
      if (mod && e.key.toLowerCase() === "c") { e.preventDefault(); this._copy(); }
      else if (mod && e.key.toLowerCase() === "a") { e.preventDefault(); this.sel = { a: { r: 0, c: 0 }, f: { r: m.rows - 1, c: m.cols - 1 } }; this._afterSelect(); }
      else if (e.key === "Escape" && this.sel) { e.preventDefault(); e.stopPropagation(); this.sel = null; this._afterSelect(); }
      else if (e.shiftKey && e.key.startsWith("Arrow") && this.sel) {   // grow or shrink the selection from its focus
        const d = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key];
        e.preventDefault();
        this.sel = { a: this.sel.a, f: { r: Math.max(0, Math.min(m.rows - 1, this.sel.f.r + d[0])), c: Math.max(0, Math.min(m.cols - 1, this.sel.f.c + d[1])) } };
        this._afterSelect();
      }
    });
  }

  _afterSelect() { this._draw(); this._renderInfo(); this._renderBar(); }

  /** The selected cells as `{r0, r1, c0, c1}`, or null. */
  _rect() { return this.sel && this.matrix ? selectionRect(this.sel.a, this.sel.f, this.matrix) : null; }

  /** Copy the selection (every value when there is none) as text in the chosen format. */
  async _copy() {
    const m = this.matrix;
    if (!m) return;
    const rect = this._rect() || { r0: 0, r1: m.rows - 1, c0: 0, c1: m.cols - 1 };
    const text = formatSelection(m, rect, this.copyAs, this._desc().show || "ri");
    const count = (rect.r1 - rect.r0 + 1) * (rect.c1 - rect.c0 + 1);
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch {
      const ta = document.createElement("textarea");   // no clipboard API (an insecure page): the old way
      ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      try { ok = document.execCommand("copy"); } catch { ok = false; }
      ta.remove();
      this.gridBox.focus({ preventScroll: true });
    }
    this.lastCopy = text;   // kept for the tests and for debugging
    this.flash = ok ? `copied ${count} value${count === 1 ? "" : "s"} as ${COPY_FORMATS.find(f => f[0] === this.copyAs)[1]}` : "the browser refused the copy";
    this._renderInfo();
    clearTimeout(this._flashTimer);
    this._flashTimer = setTimeout(() => { this.flash = ""; this._renderInfo(); }, 2500);
  }

  _hover(e) {
    const m = this.matrix;
    if (!m) return;
    const rect = this.canvas.getBoundingClientRect();
    const c = Math.floor((e.clientX - rect.left - HEAD_W + this.gridBox.scrollLeft) / this._cellW());
    const r = Math.floor((e.clientY - rect.top - HEAD_H + this.gridBox.scrollTop) / ROW_H);
    if (c < 0 || r < 0 || c >= m.cols || r >= m.rows) { this.canvas.title = ""; return; }
    const [re, im] = m.at(r, c);
    this.canvas.title = `[${r}, ${c}] = ${m.complex ? `${re} ${im < 0 ? "-" : "+"} ${Math.abs(im)}j` : re}`;
  }
}
registerWidget(SocketExplorer);
