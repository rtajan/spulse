import { Widget, registerWidget } from "../sdk/widget.js";

const CSS = `
.sp-rec{display:flex;flex-direction:column;gap:6px;padding:6px 8px;font-size:12px;height:100%;box-sizing:border-box}
.sp-rec .row{display:flex;align-items:center;gap:8px}
.sp-rec button.go{display:flex;align-items:center;gap:6px;padding:4px 12px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-panel-2);color:var(--sp-text);cursor:pointer;font-weight:600}
.sp-rec button.go i{width:10px;height:10px;border-radius:50%;background:#c0392b;display:inline-block}
.sp-rec button.go.on i{animation:sp-rec-blink 1s infinite}
@keyframes sp-rec-blink{50%{opacity:.25}}
.sp-rec button.go:disabled{cursor:default;opacity:.7}
.sp-rec input{width:56px;font:inherit;padding:2px 4px;border:1px solid var(--sp-line);border-radius:4px;background:var(--sp-panel);color:var(--sp-text)}
.sp-rec .bar{flex:1;height:6px;border-radius:3px;background:var(--sp-panel-2);overflow:hidden}
.sp-rec .bar i{display:block;height:100%;width:0;background:#c0392b;transition:width .3s}
.sp-rec .muted{color:var(--sp-muted)}
.sp-rec .err{color:#c0392b}
.sp-rec ul{margin:0;padding:0;list-style:none;overflow:auto;flex:1;font:11px ui-monospace,Menlo,monospace}
.sp-rec li{padding:2px 0;border-top:1px solid var(--sp-line);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
`;

/** Writes N seconds of a tap, every frame whole, to a file on the machine of the script (SigMF or raw). */
export class RecorderWidget extends Widget {
  static manifest = {
    type: "recorder", label: "Recorder", apiVersion: 1,
    description: "Records N seconds of a tap, every frame whole, to a file beside the script (SigMF or raw cf32 / rf32), to replay offline what was seen live.",
    accepts: ["vector", "complex_vector"],
    props: { type: "object", properties: {
      seconds: { type: "number", minimum: 0.1, maximum: 3600, default: 5, description: "Duration of a recording, in seconds (it can be changed in the widget)." },
      format: { type: "string", enum: ["sigmf", "raw"], default: "sigmf", description: "SigMF: the data and a .sigmf-meta (type, sample rate, date). Raw: the bytes alone (.cf32, .rf32...)." },
      fs: { type: "number", minimum: 0, default: 0, description: "Sample rate of the socket, in Hz, written in the SigMF metadata (0: not written)." },
      history: { type: "integer", minimum: 0, maximum: 50, default: 5, description: "Recordings listed under the button, newest first." } } },
    size: { w: 4, h: 4, minW: 3, minH: 2 },
  };

  onMount() {
    if (!document.getElementById("spulse-rec-css")) {
      const s = document.createElement("style");
      s.id = "spulse-rec-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    const box = document.createElement("div");
    box.className = "sp-rec";
    box.innerHTML = `<div class="row"><button class="go"><i></i><span>Record</span></button>
      <input type="number" min="0.1" step="0.5"><span class="muted">s</span><div class="bar"><i></i></div></div>
      <div class="state muted"></div><ul></ul>`;
    this.body.appendChild(box);
    this.btn = box.querySelector("button.go");
    this.secs = box.querySelector("input");
    this.secs.value = this.props.seconds ?? 5;
    this.fill = box.querySelector(".bar i");
    this.state = box.querySelector(".state");
    this.list = box.querySelector("ul");
    this.btn.addEventListener("click", () => this.start());
    this.refresh();
  }

  get tapName() { return (this.bindings.source || "").replace(/^tap:/, ""); }

  async start() {
    const seconds = parseFloat(this.secs.value);
    if (!(seconds > 0)) { this.state.textContent = "duration must be > 0"; return; }
    this.btn.disabled = true;
    try {
      const r = await fetch(this.conn.server + "/api/record", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tap: this.tapName, seconds, format: this.props.format || "sigmf", fs: this.props.fs || null }) });
      const body = await r.json();
      if (!r.ok) throw new Error(body.error || r.statusText);
    } catch (e) {
      this.state.innerHTML = `<span class="err">${e.message}</span>`;
      this.btn.disabled = false;
      return;
    }
    this.poll();
  }

  poll() {
    clearTimeout(this._poll);
    this._poll = setTimeout(() => this.refresh(), 300);
  }

  async refresh() {
    let all = [];
    try {
      const r = await fetch(this.conn.server + "/api/record");
      all = (await r.json()).filter(x => x.tap === this.tapName);
    } catch { return; }
    if (!this.isConnected) return;
    const cur = all.length ? all[all.length - 1] : null, on = cur && !cur.done;
    this.btn.disabled = !!on;
    this.btn.classList.toggle("on", !!on);
    this.btn.querySelector("span").textContent = on ? "Recording…" : "Record";
    const elapsed = cur ? (on ? Date.now() / 1000 - cur.started : cur.seconds) : 0;
    this.fill.style.width = cur ? `${Math.min(100, 100 * elapsed / cur.seconds).toFixed(0)}%` : "0";
    if (!cur) this.state.textContent = this.tapName ? `tap ${this.tapName}: nothing recorded yet` : "no source";
    else this.state.innerHTML = (cur.error ? `<span class="err">${cur.error}</span> · ` : "") +
      `${on ? "recording" : "last"}: ${cur.frames} frames · ${size(cur.bytes)}`;
    const n = this.props.history ?? 5;
    this.list.innerHTML = all.slice(-n).reverse().map(x =>
      `<li title="${x.path}">${x.done ? "" : "● "}${x.path.split("/").pop()} · ${size(x.bytes)}</li>`).join("");
    if (on) this.poll();
  }

  onData() {}

  disconnectedCallback() { clearTimeout(this._poll); super.disconnectedCallback(); }
}

function size(b) {
  return b >= 1 << 30 ? `${(b / (1 << 30)).toFixed(2)} GiB` : b >= 1 << 20 ? `${(b / (1 << 20)).toFixed(1)} MiB` : `${(b / 1024).toFixed(0)} KiB`;
}

registerWidget(RecorderWidget);
