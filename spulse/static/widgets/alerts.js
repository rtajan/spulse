import { Widget, registerWidget } from "../sdk/widget.js";
import { formatNumber } from "../sdk/format.js";
import { OPERATORS, ruleHolds } from "../sdk/analysis-logic.js";

const CSS = `
.sp-alerts{padding:6px 10px;box-sizing:border-box;display:flex;flex-direction:column;gap:8px;min-height:100%}
.sp-alerts .head{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.03em;color:var(--sp-muted)}
.sp-alerts .head.on{color:var(--sp-bad)}
.sp-alerts .rule{display:flex;align-items:center;gap:8px;padding:2px 0}
.sp-alerts .dot{flex:none;width:12px;height:12px;border-radius:50%;background:var(--sp-line)}
.sp-alerts .rule.ok .dot{background:#2e9d5b}.sp-alerts .rule.on .dot{background:var(--sp-bad)}
.sp-alerts .rule .name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sp-alerts .rule .val{font:12px ui-monospace,Menlo,monospace;color:var(--sp-muted);white-space:nowrap}
.sp-alerts .rule.on .name{font-weight:600}
.sp-alerts .events{border-top:1px solid var(--sp-line);padding-top:6px;font:11px ui-monospace,Menlo,monospace;color:var(--sp-muted)}
.sp-alerts .events div.raised{color:var(--sp-bad)}
`;

const clock = t => new Date(t).toLocaleTimeString("en-GB");

/** Conditions on quantities (`snr < 6`): which ones hold now and when each one started or stopped holding. */
export class Alerts extends Widget {
  static manifest = {
    type: "alerts", label: "Alerts", apiVersion: 1,
    description: "A list of conditions on quantities or controls (snr < 6): the ones that hold now, and when each one started or stopped holding.",
    sources: {},
    props: { type: "object", properties: {
      rules: { type: "array", default: [], description: "The conditions: [{source, op, value, label?}]; op is one of " + OPERATORS.join(" ") + ". Each source is a scalar or control id.",
        items: { type: "object", required: ["source", "op", "value"], properties: {
          source: { type: "string", "x-source": ["scalar", "control"], description: "A scalar or control source, e.g. scalar:snr." },
          op: { type: "string", enum: OPERATORS },
          value: { type: "number" },
          label: { type: "string" } } } },
      history: { type: "integer", minimum: 0, maximum: 200, default: 20, description: "Changes remembered under the list (0: none)." } } },
    size: { w: 4, h: 4, minW: 3, minH: 2 },
  };

  onMount() {
    if (!document.getElementById("spulse-alerts-css")) {
      const s = document.createElement("style");
      s.id = "spulse-alerts-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.root = document.createElement("div");
    this.root.className = "sp-alerts";
    this.body.appendChild(this.root);
    this.events = [];
    this.rules = (Array.isArray(this.props.rules) ? this.props.rules : []).map((r, i) => ({ ...r, i, value_now: undefined, holds: undefined }));
    for (const r of this.rules) {
      const known = this.conn.sources.find(s => s.id === r.source);
      if (!known) { this.showError(`rule ${r.label || r.source}: unknown source "${r.source}"`); continue; }
      if (!["scalar", "control"].includes(known.type)) { this.showError(`rule ${r.source}: a ${known.type} has no value to compare`); continue; }
      try { ruleHolds(r.op, r.value, 0); } catch (e) { this.showError(`rule ${r.source}: ${e.message}`); continue; }
      this._unsubs.push(this.conn.subscribe(r.source, v => this.update(r, v)));
    }
  }

  update(rule, value) {
    rule.value_now = value;
    const holds = ruleHolds(rule.op, rule.value, value);
    if (rule.holds !== undefined && holds !== rule.holds && this.props.history > 0) {
      this.events.unshift({ t: Date.now(), text: rule.label || `${rule.source} ${rule.op} ${rule.value}`, raised: holds });
      this.events.length = Math.min(this.events.length, this.props.history);
    }
    rule.holds = holds;
    this.requestRender();
  }

  render() {
    const on = this.rules.filter(r => r.holds).length;
    const head = Object.assign(document.createElement("div"), { className: "head" + (on ? " on" : ""),
      textContent: !this.rules.length ? "no rule" : on ? `${on} active alert${on > 1 ? "s" : ""}` : "no active alert" });
    const rows = this.rules.map(r => {
      const row = document.createElement("div");
      row.className = "rule " + (r.holds === undefined ? "" : r.holds ? "on" : "ok");
      const m = this.conn.sources.find(s => s.id === r.source) || {};
      row.innerHTML = '<span class="dot"></span><span class="name"></span><span class="val"></span>';
      row.querySelector(".name").textContent = r.label || `${m.label || r.source} ${r.op} ${r.value}`;
      row.querySelector(".val").textContent = r.value_now === undefined ? "–" : formatNumber(r.value_now, 2) + (m.unit ? " " + m.unit : "");
      row.setAttribute("aria-label", `${r.label || r.source}: ${r.holds === undefined ? "no value" : r.holds ? "alert" : "ok"}`);
      return row;
    });
    const nodes = [head, ...rows];
    if (this.events.length) {
      const ev = document.createElement("div");
      ev.className = "events";
      for (const e of this.events) ev.append(Object.assign(document.createElement("div"), { className: e.raised ? "raised" : "", textContent: `${clock(e.t)}  ${e.raised ? "raised " : "cleared"} ${e.text}` }));
      nodes.push(ev);
    }
    this.root.replaceChildren(...nodes);
  }
}
registerWidget(Alerts);
