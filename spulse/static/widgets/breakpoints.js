import { Widget, registerWidget } from "../sdk/widget.js";

const CSS = `
.sp-bp{display:flex;flex-direction:column;height:100%;min-height:0;font:12px system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--sp-text)}
.sp-bp .hit{padding:6px 10px;border-bottom:1px solid var(--sp-line);background:color-mix(in srgb,#d33 14%,transparent)}
.sp-bp .hit.error b{color:#d33}
.sp-bp .list{flex:1;min-height:0;overflow:auto}
.sp-bp table{width:100%;border-collapse:collapse}
.sp-bp th{position:sticky;top:0;background:var(--sp-panel-2);color:var(--sp-muted);text-align:left;padding:3px 6px;font-weight:600;white-space:nowrap}
.sp-bp td{padding:3px 6px;border-top:1px solid var(--sp-line);vertical-align:middle}
.sp-bp td.n{text-align:right;font:11px ui-monospace,Menlo,monospace;color:var(--sp-muted);white-space:nowrap}
.sp-bp tr.hitrow td{background:color-mix(in srgb,#d33 12%,transparent)}
.sp-bp tr.off td:not(:first-child):not(:last-child){opacity:.55}
.sp-bp select,.sp-bp input[type=text]{font:inherit;padding:2px 5px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text);min-width:0;max-width:100%}
.sp-bp input.cond{width:100%;font:11px ui-monospace,Menlo,monospace;box-sizing:border-box}
.sp-bp input.bad{border-color:#d33}
.sp-bp .dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:#d33;margin-right:4px;vertical-align:middle}
.sp-bp .off .dot{background:transparent;box-shadow:inset 0 0 0 1.5px #d33}
.sp-bp button{font:inherit;cursor:pointer;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text);border-radius:6px;padding:2px 8px}
.sp-bp button.del{border:0;background:transparent;font-size:16px;line-height:1;padding:0 4px;color:var(--sp-muted)}
.sp-bp button.del:hover{color:#d33}
.sp-bp .foot{display:flex;gap:8px;align-items:center;padding:6px 10px;border-top:1px solid var(--sp-line);color:var(--sp-muted);font-size:11px}
.sp-bp .msg{padding:4px 10px;color:#d33;font-size:11px;white-space:pre-wrap}
.sp-bp .empty{padding:12px 10px;color:var(--sp-muted)}
`;

/** The persistent part of a breakpoint (what the layout keeps; the counters belong to the run). */
export function keep(b) {
  const out = { task: b.task };
  if (b.when === "before") out.when = "before";
  if (b.socket !== null && b.socket !== undefined) out.socket = b.socket;
  if (b.condition) out.condition = b.condition;
  if (b.enabled === false) out.enabled = false;
  return out;
}

/**
 * Breakpoints of the debug mode: stop the running sequence when a task has run, or when a condition on its data is true.
 * The list is kept by the server (`POST /api/breakpoints`) and by the layout (`breakpoints`), so that it survives a restart.
 */
export class Breakpoints extends Widget {
  static manifest = {
    type: "breakpoints", label: "Points d'arrêt (debug)", apiVersion: 1,
    description: "Arrête la séquence quand une tâche vient de s'exécuter, ou quand une condition sur ses données est vraie (ex. max(abs(x)) > 0.8).",
    sources: { debug: { accepts: ["state"], default: "state:debug", label: "Position" } },
    props: { type: "object", properties: {
      breakpoints: { type: "array", default: [], description: "Les points d'arrêt : [{ task, socket, condition, enabled }]. Se règle dans le widget." } } },
    size: { w: 5, h: 8, minW: 3, minH: 4 },
  };

  onMount() {
    if (!document.getElementById("spulse-bp-css")) {
      const s = document.createElement("style");
      s.id = "spulse-bp-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.root = document.createElement("div");
    this.root.className = "sp-bp";
    this.hit = document.createElement("div"); this.hit.className = "hit"; this.hit.hidden = true;
    this.list = document.createElement("div"); this.list.className = "list";
    this.msg = document.createElement("div"); this.msg.className = "msg"; this.msg.hidden = true;
    const foot = document.createElement("div"); foot.className = "foot";
    const add = document.createElement("button"); add.type = "button"; add.textContent = "+ Add";
    add.title = "A breakpoint on a task; type a condition to stop only when the data satisfy it";
    add.addEventListener("click", () => this._add());
    const hint = document.createElement("span");
    hint.textContent = "Right-click a task of the graph for a menu (Alt-click: after it, Alt+Shift-click: before it).";
    foot.append(add, hint);
    this.root.append(this.hit, this.list, this.msg, foot);
    this.body.appendChild(this.root);
    this._seeded = false;
  }

  onData(value, role) {
    if (role !== "debug") return;
    this.dbg = value;
    this._follow(value);
    this.requestRender();
  }

  /** The first state: a server with no breakpoint receives those of the layout. Then the layout follows the server. */
  _follow(d) {
    const server = d.breakpoints || [];
    if (!this._seeded) {
      this._seeded = true;
      const wanted = this.props.breakpoints || [];
      if (!server.length && wanted.length) { this._save(wanted); return; }
    }
    const mine = JSON.stringify(server.map(keep));
    if (mine !== this._kept) {
      const first = this._kept === undefined;
      this._kept = mine;
      if (!first) this.dispatchEvent(new CustomEvent("spulse-props", { bubbles: true, detail: { id: this.widgetId, props: { ...this.props, breakpoints: server.map(keep) } } }));
    }
  }

  _items() { return ((this.dbg && this.dbg.breakpoints) || []).map(b => ({ id: b.id, ...keep(b) })); }

  async _save(items) {
    try {
      const r = await fetch(this.conn.server + "/api/breakpoints", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(items) });
      const body = await r.json();
      if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
      this.msg.hidden = true;
      return true;
    } catch (e) {
      this.msg.hidden = false; this.msg.textContent = e.message;
      this._key = null; this.requestRender();
      return false;
    }
  }

  _add() {
    const d = this.dbg || {};
    const pick = (d.selected && d.selected.inspected) ?? d.next ?? 0;
    this._save([...this._items(), { task: pick }]);
  }

  _edit(id, change) {
    const items = this._items().map(b => b.id === id ? { ...b, ...change } : b);
    return this._save(items);
  }

  render() {
    const d = this.dbg;
    if (!d) { this.list.innerHTML = '<div class="empty">waiting for the position…</div>'; return; }
    const h = d.hit, bps = d.breakpoints || [];
    this.hit.hidden = !h;
    if (h) {
      const t = (this.meta("debug").tasks || []).find(x => x.id === h.task);
      const where = t ? `#${t.id} ${t.module} · ${t.name}` : `#${h.task}`;
      this.hit.classList.toggle("error", !!h.error);
      this.hit.innerHTML = "";
      const b = document.createElement("b");
      b.textContent = h.error ? "Condition failed at " : (h.when === "before" ? "Stopped before " : "Stopped after ");
      this.hit.append(b, where, h.error ? ` — ${h.error} (the breakpoint is disabled)` : (h.condition ? ` — ${h.condition}` : ""));
    }
    // do not rebuild the table while the user types in it; the counters are refreshed in place
    const shape = JSON.stringify([bps.map(b => [b.id, b.task, b.when, b.socket, b.condition, b.enabled]), (d.workspace || []).length, h && h.id]);
    if (shape !== this._key) {
      if (this.list.contains(document.activeElement) && document.activeElement.tagName === "INPUT" && this._key) return;
      this._key = shape;
      this._rebuild(bps, h);
    }
    for (const b of bps) {
      const c = this.list.querySelector(`[data-id="${b.id}"] td.stats`);
      if (c) c.textContent = `${b.hits} hit${b.hits === 1 ? "" : "s"}${b.avg_us != null ? ` · ${b.avg_us} µs` : ""}`;
    }
  }

  _rebuild(bps, h) {
    if (!bps.length) { this.list.innerHTML = '<div class="empty">No breakpoint. Add one, or right-click a task in the graph.</div>'; return; }
    const tasks = this.meta("debug").tasks || [], ws = (this.dbg && this.dbg.workspace) || [];
    const table = document.createElement("table");
    table.innerHTML = "<thead><tr><th></th><th>task</th><th>stop</th><th>socket (x)</th><th>condition</th><th></th><th></th></tr></thead>";
    const tb = document.createElement("tbody");
    for (const b of bps) {
      const tr = document.createElement("tr");
      tr.dataset.id = b.id;
      if (!b.enabled) tr.className = "off";
      if (h && h.id === b.id) tr.classList.add("hitrow");
      const cell = (...nodes) => { const td = document.createElement("td"); td.append(...nodes); tr.appendChild(td); return td; };
      const on = document.createElement("input"); on.type = "checkbox"; on.checked = b.enabled;
      on.setAttribute("aria-label", "Enabled"); on.title = "Enabled";
      on.addEventListener("change", () => this._edit(b.id, { enabled: on.checked }));
      const dot = document.createElement("span"); dot.className = "dot";
      cell(dot, on);
      const task = document.createElement("select");
      task.setAttribute("aria-label", "Task");
      for (const t of tasks) task.appendChild(new Option(`#${t.id} ${t.module} · ${t.name}`, t.id));
      task.value = String(b.task);
      task.addEventListener("change", () => this._edit(b.id, { task: +task.value, socket: undefined }));
      cell(task);
      const when = document.createElement("select");
      when.setAttribute("aria-label", "Stop before or after the task");
      when.append(new Option("after", "after"), new Option("before", "before"));
      when.value = b.when === "before" ? "before" : "after";
      when.addEventListener("change", () => this._edit(b.id, { when: when.value, socket: undefined }));
      cell(when);
      const sock = document.createElement("select");
      sock.setAttribute("aria-label", "Socket read as x");
      sock.appendChild(new Option(b.when === "before" ? "first input" : "first output", ""));
      for (const s of ws.filter(w => w.task === b.task)) sock.appendChild(new Option(`${s.name} (${s.dir})`, s.index));
      sock.value = b.socket === null || b.socket === undefined ? "" : String(b.socket);
      sock.addEventListener("change", () => this._edit(b.id, { socket: sock.value === "" ? undefined : +sock.value }));
      cell(sock);
      const cond = document.createElement("input"); cond.type = "text"; cond.className = "cond";
      cond.placeholder = "always (e.g. max(abs(x)) > 0.8)"; cond.spellcheck = false; cond.value = b.condition;
      cond.setAttribute("aria-label", "Condition");
      const commit = async () => {
        if (cond.value.trim() === b.condition) return;
        const ok = await this._edit(b.id, { condition: cond.value.trim() });
        cond.classList.toggle("bad", !ok);
      };
      cond.addEventListener("change", commit);
      cond.addEventListener("keydown", e => { if (e.key === "Enter") commit(); });
      cell(cond);
      const st = cell(); st.className = "n stats";
      const del = document.createElement("button"); del.type = "button"; del.className = "del"; del.textContent = "×";
      del.title = "Remove"; del.setAttribute("aria-label", "Remove breakpoint");
      del.addEventListener("click", () => this._save(this._items().filter(x => x.id !== b.id)));
      cell(del);
      tb.appendChild(tr);
    }
    table.appendChild(tb);
    this.list.replaceChildren(table);
  }
}
registerWidget(Breakpoints);
