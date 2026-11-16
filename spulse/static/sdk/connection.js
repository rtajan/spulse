/*
 * Connection to the SPUlse server: one WebSocket shared by every widget, with a fallback
 * on HTTP polling while the socket is unavailable. Values are cached: a widget
 * subscribing late gets the latest value at once.
 */

import { decodeFrame } from "./frames.js";

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(r.status + " " + r.statusText);
  return r.json();
}

export class Connection {
  constructor(server) {
    this.server = server || location.origin;
    this.sources = [];
    this.graphId = null;
    this.status = "connecting";  // "ws", "http" or "connecting"
    this.onStatus = () => {};
    this.onRestart = () => {};   // the server restarted: the page should reload
    this._subs = new Map();      // source id -> Set of callbacks
    this._periods = new Map();   // source id -> Map(callback -> minimum seconds between two values it wants)
    this._asked = new Map();     // source id -> the period last asked of the server
    this._latest = new Map();    // source id -> {seq, data}
    this._ws = null;
    this._pollTimer = null;
    this._retry = null;
    this._closed = false;
    this._pending = new Map();   // request id -> {resolve, reject}
    this._nextId = 1;
  }

  async open() {
    this.sources = await getJSON(this.server + "/api/sources");
    try {
      const info = await getJSON(this.server + "/api/info");
      this._port = info.ws_port;
      this._samePort = !!info.ws_same_port;   // the WebSocket shares the HTTP port: use the address of the server as given
    } catch (e) { this._port = null; }
    this._connect();
    return this;
  }

  _setStatus(s) {
    if (s !== this.status) { this.status = s; this.onStatus(s); }
  }

  _connect() {
    if (this._closed) return;
    if (!this._port || !window.WebSocket) { this._startPoll(); return; }
    const u = new URL(this.server);
    let ws;
    const where = this._samePort ? u.host + "/ws" : u.hostname + ":" + this._port;   // u.host: through a tunnel or a proxy too
    try { ws = new WebSocket((u.protocol === "https:" ? "wss://" : "ws://") + where); }
    catch (e) { this._startPoll(); return; }
    this._ws = ws;
    ws.binaryType = "arraybuffer";
    ws.onmessage = ev => this._message(ev);
    ws.onclose = () => {
      this._ws = null;
      for (const p of this._pending.values()) p.reject(new Error("connection lost"));
      this._pending.clear();
      if (this._closed) return;
      this._startPoll();
      this._retry = setTimeout(() => this._connect(), 3000);
    };
  }

  _message(ev) {
    if (typeof ev.data !== "string") {  // a frame of a vector source
      try { const f = decodeFrame(ev.data); this._deliver(f.id, f.seq, f); } catch (e) { console.error(e); }
      return;
    }
    let m;
    try { m = JSON.parse(ev.data); } catch (e) { return; }
    if (m.op === "hello") {
      if (this.graphId && m.graph_id && m.graph_id !== this.graphId) { this.onRestart(); return; }
      this.graphId = m.graph_id || this.graphId;
      this._stopPoll();
      this._setStatus("ws");
      const ids = [...this._subs.keys()];
      this._asked.clear();
      if (ids.length) this._ws.send(JSON.stringify({ op: "subscribe", sources: ids }));
      for (const id of ids) this._syncRate(id);
    } else if (m.op === "data") {
      this._deliver(m.source, m.seq, m.data);
    } else if ((m.op === "ack" || m.op === "error") && this._pending.has(m.id)) {
      const p = this._pending.get(m.id);
      this._pending.delete(m.id);
      if (m.op === "ack" && m.ok) p.resolve(m.value);
      else p.reject(new Error(m.error || "refused"));
    }
  }

  _deliver(id, seq, data) {
    const last = this._latest.get(id);
    if (last && seq <= last.seq) return;
    this._latest.set(id, { seq, data });
    for (const cb of this._subs.get(id) || []) cb(data, id);
  }

  _startPoll() {
    this._setStatus("http");
    if (this._pollTimer) return;
    const tick = async () => {
      for (const id of this._subs.keys()) {
        try {
          const res = await fetch(this.server + "/api/source?id=" + encodeURIComponent(id), { cache: "no-store" });
          if (!res.ok) throw new Error(res.status + " " + res.statusText);
          if ((res.headers.get("content-type") || "").startsWith("application/octet-stream")) {
            const f = decodeFrame(await res.arrayBuffer());
            this._deliver(id, f.seq, f);
          } else {
            const r = await res.json();
            if (r.seq > 0) this._deliver(id, r.seq, r.data);
          }
        } catch (e) { /* the server may be restarting */ }
      }
      if (this._pollTimer) this._pollTimer = setTimeout(tick, 1000);
    };
    this._pollTimer = setTimeout(tick, 0);
  }

  _stopPoll() {
    clearTimeout(this._pollTimer);
    this._pollTimer = null;
  }

  /**
   * Call `cb(value, id)` on every value of the source, now if one is known. Returns the unsubscribe function.
   * `opts.period` (seconds): this subscriber wants at most one value per period; when every subscriber of a source
   * does, the server is asked to send no more often than the smallest period (less traffic for a slow display).
   */
  subscribe(id, cb, opts = {}) {
    let set = this._subs.get(id);
    if (!set) {
      set = new Set();
      this._subs.set(id, set);
      if (this._ws && this._ws.readyState === 1) this._ws.send(JSON.stringify({ op: "subscribe", sources: [id] }));
    }
    set.add(cb);
    if (!this._periods.has(id)) this._periods.set(id, new Map());
    this._periods.get(id).set(cb, opts.period || 0);
    this._syncRate(id);
    const last = this._latest.get(id);
    if (last) queueMicrotask(() => cb(last.data, id));
    return () => {
      set.delete(cb);
      const periods = this._periods.get(id);
      if (periods) periods.delete(cb);
      if (!set.size) {
        this._subs.delete(id);
        this._periods.delete(id);
        this._asked.delete(id);
        if (this._ws && this._ws.readyState === 1) this._ws.send(JSON.stringify({ op: "unsubscribe", sources: [id] }));
      } else {
        this._syncRate(id);
      }
    };
  }

  /** The period the server is asked for: the smallest of the subscribers (0 as soon as one wants every value). */
  _wantedPeriod(id) {
    const periods = this._periods.get(id);
    return periods && periods.size ? Math.min(...periods.values()) : 0;
  }

  _syncRate(id) {
    if (!this._ws || this._ws.readyState !== 1 || !this._subs.has(id)) return;
    const wanted = this._wantedPeriod(id);
    if ((this._asked.get(id) || 0) === wanted) return;
    this._asked.set(id, wanted);
    this._ws.send(JSON.stringify({ op: "rate", source: id, period: wanted }));
  }

  /** Change a control; resolves with the value the server applied. */
  async set(id, value) {
    if (this._ws && this._ws.readyState === 1) {
      return new Promise((resolve, reject) => {
        const rid = this._nextId++;
        this._pending.set(rid, { resolve, reject });
        this._ws.send(JSON.stringify({ op: "set", source: id, value, id: rid }));
      });
    }
    const name = id.replace(/^control:/, "");
    const r = await fetch(this.server + "/api/controls", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, value }),
    });
    const body = await r.json().catch(() => null);
    if (!r.ok) throw new Error((body && body.error) || r.status + " " + r.statusText);
    return body.find(c => c.name === name).value;
  }

  close() {
    this._closed = true;
    clearTimeout(this._retry);
    this._stopPoll();
    if (this._ws) this._ws.close();
  }
}
