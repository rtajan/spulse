"use strict";
/*
 * Debug adapter (DAP) of SPUlse: the editor's debug toolbar and panels drive a StreamPU sequence through the HTTP API
 * of the monitor (docs/guide/vscode.md). Pure logic: no VS Code, no Node module. The host gives it
 *
 *   host.start(args)   -> Promise<{api, stop()}>   launch or attach; api = {get(path), post(path, body)} -> Promise<json>
 *   host.send(message) -> deliver a DAP message to the editor
 *   host.log(text, category)   output of the debuggee (category "stdout", "stderr" or "console")
 *
 * so that the same code runs in the extension and in the tests (JavaScriptCore, no network).
 *
 * Mapping: continue / pause = control "sequence" (1 / 2); next = one task (debug_step 1); stepIn = the rest of
 * the frame (2); stepOut = N frames (3); function breakpoints "Module.task" or "before Module.task" = /api/breakpoints with the
 * condition of the breakpoint; Variables = the sockets of the inspected task; Debug Console and Watch = /api/eval (Python, run
 * on the loop thread of the sequence).
 */

const THREAD = 1;
const FRAME = 1;
const SCOPE_SOCKETS = 1;
const SOCKET_BASE = 100;     // variablesReference of socket k is SOCKET_BASE + k
const MAX_CHILDREN = 200;    // values of a socket listed at once (the editor pages beyond that)

class SpulseAdapter {
  constructor(host) {
    this.host = host;
    this.api = null;
    this.session = null;
    this.state = null;          // last state:debug
    this.run = null;            // 0 stopped, 1 running, 2 paused
    this.tasks = [];            // [{id, name, module}] from /api/sources
    this.stepping = false;      // a step was asked: the next change of position is "step"
    this.lastKey = null;
    this.stopOnEntry = false;
    this.terminated = false;
    this.seq = 1;
  }

  // --- DAP plumbing ---------------------------------------------------------------------------------

  handleMessage(msg) {
    if (msg.type !== "request") return;
    const fn = this["on_" + msg.command];
    const reply = (body, error) => this.host.send(error
      ? { type: "response", seq: this.seq++, request_seq: msg.seq, success: false, command: msg.command, message: error }
      : { type: "response", seq: this.seq++, request_seq: msg.seq, success: true, command: msg.command, body: body || {} });
    if (!fn) return reply(null, `not supported: ${msg.command}`);
    Promise.resolve().then(() => fn.call(this, msg.arguments || {}, msg)).then(
      (body) => reply(body),
      (e) => reply(null, e && e.message ? e.message : String(e)));
  }

  event(name, body) {
    this.host.send({ type: "event", seq: this.seq++, event: name, body: body || {} });
  }

  // --- requests -------------------------------------------------------------------------------------

  on_initialize() {
    return {
      supportsConfigurationDoneRequest: true,
      supportsFunctionBreakpoints: true,
      supportsConditionalBreakpoints: true,
      supportsEvaluateForHovers: true,
      supportsTerminateRequest: true,
      supportsSingleThreadExecutionRequests: false,
      exceptionBreakpointFilters: [],
    };
  }

  async on_launch(args) {
    this.attached = false;
    this.stopOnEntry = args.stopOnEntry !== false;   // a launch stops before the first task unless told otherwise
    await this.connect(args);
  }

  async on_attach(args) {
    this.attached = true;
    this.stopOnEntry = !!args.stopOnEntry;
    await this.connect(args);
  }

  async connect(args) {
    this.session = await this.host.start(args);
    this.api = this.session.api;
    const sources = await this.api.get("/api/sources");
    const dbg = (Array.isArray(sources) ? sources : sources.sources || []).find((s) => s.id === "state:debug");
    if (!dbg) {
      const graph = await this.api.get("/api/graph").catch(() => null);
      if (graph && graph.pipeline) {   // stages that run at the same time: no step by step (docs/guide/pipelines.md)
        throw new Error("a pipeline has no step by step and no breakpoints: its stages run at the same time. " +
          "Its graph, profile, play, pause and stop are on the page (SPUlse: Open page) and in the SPUlse view");
      }
      throw new Error("the sequence is not in debug mode (one thread, SPUlse.start(debug=True))");
    }
    this.tasks = (dbg.tasks || []).map((t) => ({ id: t.id, name: t.name, module: t.module }));
    await this.poll();
    this.event("initialized");
  }

  async on_configurationDone() {
    await this.poll();
    if (this.stopOnEntry) {
      this.stopped("entry");
    } else if (this.run === 2 && this.attached) {
      this.stopped("pause");               // attached to a sequence that is already paused: show where it is
    } else if (this.run === 2) {
      await this.control("sequence", 1);   // launched paused so that the breakpoints exist before the first frame
    }
  }

  on_threads() {
    return { threads: [{ id: THREAD, name: "sequence" }] };
  }

  on_stackTrace() {
    const st = this.state || {};
    const name = (i) => (i == null || !this.tasks[i] ? null : `${this.tasks[i].module}.${this.tasks[i].name}`);
    const last = name(st.last), next = name(st.next);
    let label = last ? `${last}  (ran)` : "(before the first task)";
    if (next) label += `  next: ${next}`;
    if (st.hit && st.hit.task != null && name(st.hit.task)) label = `${name(st.hit.task)}  (${st.hit.when || "after"} breakpoint)  next: ${next || "?"}`;
    return { stackFrames: [{ id: FRAME, name: label, line: 0, column: 0, presentationHint: "label" }], totalFrames: 1 };
  }

  on_scopes() {
    const st = this.state || {};
    const n = (st.sockets || []).length;
    const i = st.selected ? st.selected.inspected : null;
    const where = i != null && this.tasks[i] ? `${this.tasks[i].module}.${this.tasks[i].name}` : "no task";
    return { scopes: [{ name: `Sockets of ${where}`, variablesReference: SCOPE_SOCKETS, namedVariables: n, expensive: false }] };
  }

  async on_variables(args) {
    const st = this.state || {};
    const ref = args.variablesReference;
    const idx = st.selected ? st.selected.inspected : null;
    if (ref === SCOPE_SOCKETS) {
      const inTask = (st.workspace || []).filter((w) => w.task === idx && !w.status);
      return {
        variables: (st.sockets || []).map((s, k) => ({ s, k })).filter(({ s }) => s.name !== "status").map(({ s, k }) => {
          const w = inTask.find((x) => x.index === k) || {};
          return {
            name: s.name,
            value: this.summary(s, w),
            type: `${s.dir} ${s.dtype}[${s.elmts}]`,
            variablesReference: s.elmts > 0 ? SOCKET_BASE + k : 0,
            indexedVariables: Math.min(s.elmts, MAX_CHILDREN * 50),
            evaluateName: `sock(${idx}, ${k})`,
          };
        }),
      };
    }
    if (ref >= SOCKET_BASE && idx != null) {
      const k = ref - SOCKET_BASE;
      const start = args.start || 0;
      const count = Math.min(args.count || MAX_CHILDREN, MAX_CHILDREN);
      const r = await this.api.post("/api/eval", { expr: `sock(${idx}, ${k})[${start}:${start + count}].tolist()` });
      if (r.error) throw new Error(r.error);
      let values;
      try { values = JSON.parse(r.result.replace(/\bnan\b/g, "null").replace(/\binf\b/g, "null")); } catch (e) { values = []; }
      return { variables: values.map((v, j) => ({ name: `[${start + j}]`, value: v === null ? "nan" : String(v), variablesReference: 0 })) };
    }
    return { variables: [] };
  }

  summary(sock, w) {
    const parts = [];
    if (w.head && w.head.length) parts.push("[" + w.head.map(fmt).join(", ") + (sock.elmts > w.head.length ? ", ..." : "") + "]");
    if (w.min != null && w.max != null) parts.push(`min ${fmt(w.min)} max ${fmt(w.max)}`);
    return parts.length ? parts.join("  ") : sock.dir === "in" ? "(input)" : "(no values yet)";
  }

  // --- execution control ----------------------------------------------------------------------------

  async on_continue() { await this.control("sequence", 1); return { allThreadsContinued: true }; }
  async on_pause() { await this.control("sequence", 2); }
  async on_next() { this.stepping = true; await this.control("debug_step", 1); }
  async on_stepIn() { this.stepping = true; await this.control("debug_step", 2); }
  async on_stepOut() { this.stepping = true; await this.control("debug_step", 3); }

  async control(name, value) {
    const r = await this.api.post("/api/controls", { name, value });
    if (r && r.error) throw new Error(r.error);
    // after a resume, the next reading is compared with "running": a stop between two readings is not lost.
    // A pause is not set here: the sequence pauses at its next gate, and the reading that sees it reports the stop.
    if (name === "sequence" && value === 1) this.run = 1;
  }

  // --- breakpoints ----------------------------------------------------------------------------------

  async on_setFunctionBreakpoints(args) {
    const items = [], out = [];
    for (const b of args.breakpoints || []) {
      const m = /^\s*(before|after)?[\s:]*(.+?)\s*$/.exec(b.name || "");
      const when = m && m[1] ? m[1] : "after";
      const full = m ? m[2] : "";
      const byId = /^#(\d+)$/.exec(full);   // "#5": the task by its number, for two tasks that share a name (the view of SPUlse writes it)
      const found = byId ? this.tasks.filter((t) => t.id === Number(byId[1]))
        : this.tasks.filter((t) => `${t.module}.${t.name}` === full || t.name === full);
      if (found.length !== 1) {
        out.push({ verified: false, message: found.length ? `${full}: several tasks have this name, write Module.task` : `no task named ${full}` });
        continue;
      }
      items.push({ task: found[0].id, when, condition: b.condition || "" });
      out.push({ verified: true });
    }
    const r = await this.api.post("/api/breakpoints", items);
    if (r && r.error) return { breakpoints: out.map((o) => (o.verified ? { verified: false, message: r.error } : o)) };
    return { breakpoints: out };
  }

  on_setBreakpoints() { return { breakpoints: [] }; }              // a task has no line of source
  on_setExceptionBreakpoints() { return {}; }

  // --- Debug Console, Watch, hover ------------------------------------------------------------------

  async on_evaluate(args) {
    const r = await this.api.post("/api/eval", { expr: args.expression });
    if (r.error) throw new Error(r.error);
    return { result: r.result === "" && !r.type ? "" : r.result, type: r.type || undefined, variablesReference: 0 };
  }

  async on_disconnect() { await this.end(); }
  async on_terminate() { await this.end(true); }

  /** Stop the script. After a terminate request the editor keeps the session open until it receives "terminated": send it. */
  async end(notify) {
    const already = this.terminated;
    this.terminated = true;
    if (this.session) { const s = this.session; this.session = null; await s.stop(); }
    if (notify && !already) this.event("terminated");
  }

  // --- following the sequence -----------------------------------------------------------------------

  /** Read the state of the sequence and tell the editor what changed. The host calls it every few hundred ms. */
  async poll() {
    if (!this.api || this.terminated) return;
    let dbg, seq;
    try {
      [dbg, seq] = await Promise.all([this.api.get("/api/source?id=state:debug"), this.api.get("/api/source?id=control:sequence")]);
    } catch (e) {
      return this.finish();   // the process is gone
    }
    const st = dbg && dbg.data;
    if (!st) return;
    const before = this.run;
    this.state = st;
    this.run = seq && seq.data != null ? seq.data : st.paused ? 2 : 1;
    const key = [st.frame, st.steps, st.last, st.next, st.mid_frame].join(":");
    if (this.run === 0) return this.finish();
    if (before === null) {   // the first reading is the starting point, not a change
      this.lastKey = key;
      return;
    }
    if (this.run === 2 && before !== 2) {
      this.stopped(st.hit ? "breakpoint" : this.stepping ? "step" : "pause");
      this.stepping = false;
    } else if (this.run === 2 && key !== this.lastKey && (this.stepping || st.hit)) {
      this.stopped(st.hit ? "breakpoint" : "step");
      this.stepping = false;
    } else if (this.run === 1 && before === 2) {
      this.event("continued", { threadId: THREAD, allThreadsContinued: true });
    }
    this.lastKey = key;
  }

  stopped(reason) {
    const st = this.state || {};
    const hit = st.hit && st.hit.task != null ? st.hit : null;
    this.event("stopped", {
      reason, threadId: THREAD, allThreadsStopped: true, preserveFocusHint: reason === "step",
      description: hit ? `Breakpoint ${hit.id}${hit.error ? ": " + hit.error : ""}` : undefined,
    });
  }

  finish() {
    if (this.terminated) return;
    this.terminated = true;
    this.event("terminated");
  }
}

function fmt(v) {
  if (typeof v !== "number") return String(v);
  if (Number.isInteger(v)) return String(v);
  return Math.abs(v) >= 1e4 || Math.abs(v) < 1e-3 ? v.toExponential(3) : String(Math.round(v * 1e4) / 1e4);
}

if (typeof module !== "undefined" && module.exports) module.exports = { SpulseAdapter };
