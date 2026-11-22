// Debug adapter of the VS Code extension (vscode/lib/adapter.js) against a fake monitor.
// Run: jsc vscode/lib/adapter.js tests/js/adapter_test.js   (see tests/test_js.py)

let failures = 0;
function check(name, cond, extra) {
  if (!cond) { failures++; print("FAIL " + name + (extra ? " " + JSON.stringify(extra) : "")); }
}

function makeServer() {
  const s = {
    run: 2, calls: [], breakpoints: null,
    state: {
      paused: true, frame: 0, last: null, next: 0, mid_frame: false, hit: null,
      selected: { task: -1, socket: 0, inspected: 1 },
      sockets: [{ name: "in", dir: "in", dtype: "float32", elmts: 2 }, { name: "out", dir: "out", dtype: "float32", elmts: 4 }, { name: "status", dir: "out", dtype: "int32", elmts: 1 }],
      workspace: [
        { task: 1, index: 1, name: "out", dir: "out", dtype: "float32", elmts: 4, min: -1, max: 2.5, head: [1, 2, 0.25, 0.123456], status: false },
      ],
    },
  };
  s.api = {
    async get(path) {
      if (path === "/api/sources") return [{ id: "state:debug", tasks: [{ id: 0, name: "generate", module: "Source" }, { id: 1, name: "filter", module: "Filter" }, { id: 2, name: "filter", module: "Other" }] }];
      if (path === "/api/source?id=state:debug") return { data: s.state };
      if (path === "/api/source?id=control:sequence") return { data: s.run };
      throw new Error("unexpected " + path);
    },
    async post(path, body) {
      s.calls.push([path, body]);
      if (path === "/api/controls") {
        if (body.name === "sequence") { s.run = body.value; s.state.paused = body.value === 2; }
        return [];
      }
      if (path === "/api/breakpoints") {
        if (body.some((b) => b.condition === "bad(")) return { error: "invalid breakpoints: syntax error" };
        s.breakpoints = body;
        return body;
      }
      if (path === "/api/eval") {
        if (body.expr === "boom") return { error: "NameError: name 'boom' is not defined" };
        if (body.expr.startsWith("sock(1, 1)[")) return { result: "[1.0, 2.0, NaN, 4.0]".replace("NaN", "nan"), type: "list" };
        return { result: "10.0", type: "float" };
      }
      throw new Error("unexpected " + path);
    },
  };
  return s;
}

async function main() {
  const server = makeServer();
  const sent = [];
  let stops = 0;
  const host = {
    send: (m) => sent.push(m),
    log: () => {},
    start: async () => ({ api: server.api, stop: async () => { stops++; } }),
  };
  const a = new SpulseAdapter(host);
  let n = 0;
  const request = async (command, args) => {
    const seq = ++n;
    const before = sent.length;
    a.handleMessage({ type: "request", seq, command, arguments: args });
    for (let i = 0; i < 20 && !sent.slice(before).some((m) => m.type === "response" && m.request_seq === seq); i++) await Promise.resolve();
    return sent.slice(before).find((m) => m.type === "response" && m.request_seq === seq);
  };
  const events = (name) => sent.filter((m) => m.type === "event" && m.event === name);

  let r = await request("initialize", {});
  check("capabilities", r.success && r.body.supportsFunctionBreakpoints && r.body.supportsConfigurationDoneRequest);

  r = await request("launch", { script: "seq.py", stopOnEntry: false });
  check("launch ok", r.success, r);
  check("initialized event", events("initialized").length === 1);

  // breakpoints: by name, before/after, a name that is ambiguous, one that does not exist
  r = await request("setFunctionBreakpoints", { breakpoints: [{ name: "Source.generate" }, { name: "before Filter.filter", condition: "max(abs(x)) > 0.8" }, { name: "filter" }, { name: "nope" }] });
  check("breakpoint verified", r.body.breakpoints[0].verified && r.body.breakpoints[1].verified, r.body);
  check("ambiguous refused", !r.body.breakpoints[2].verified && /several/.test(r.body.breakpoints[2].message), r.body);
  check("unknown refused", !r.body.breakpoints[3].verified && /no task/.test(r.body.breakpoints[3].message));
  check("breakpoints sent", JSON.stringify(server.breakpoints) === JSON.stringify([
    { task: 0, when: "after", condition: "" }, { task: 1, when: "before", condition: "max(abs(x)) > 0.8" }]), server.breakpoints);
  r = await request("setFunctionBreakpoints", { breakpoints: [{ name: "#2" }, { name: "before #1", condition: "frame > 3" }, { name: "after #9" }] });
  check("a task by its number", r.body.breakpoints[0].verified && r.body.breakpoints[1].verified, r.body);
  check("an unknown number is refused", !r.body.breakpoints[2].verified && /no task/.test(r.body.breakpoints[2].message), r.body);
  check("numbers sent", JSON.stringify(server.breakpoints) === JSON.stringify([
    { task: 2, when: "after", condition: "" }, { task: 1, when: "before", condition: "frame > 3" }]), server.breakpoints);
  r = await request("setFunctionBreakpoints", { breakpoints: [{ name: "Source.generate", condition: "bad(" }] });
  check("bad condition unverified with the reason", !r.body.breakpoints[0].verified && /syntax/.test(r.body.breakpoints[0].message), r.body);

  // configurationDone: launched paused, so the adapter lets it run
  r = await request("configurationDone", {});
  check("configurationDone resumes", server.run === 1, server.run);

  // a breakpoint stops the sequence
  server.run = 2; server.state.paused = true; server.state.last = 1;
  server.state.hit = { id: 2, task: 1, when: "after", error: null };
  await a.poll();
  let stopped = events("stopped");
  check("stopped on breakpoint", stopped.length === 1 && stopped[0].body.reason === "breakpoint", stopped);
  await a.poll();
  check("no second stop event while nothing changes", events("stopped").length === 1);

  r = await request("threads", {});
  check("one thread", r.body.threads.length === 1);
  r = await request("stackTrace", { threadId: 1 });
  check("frame names the task", /Filter\.filter.*breakpoint/.test(r.body.stackFrames[0].name), r.body);
  r = await request("scopes", { frameId: 1 });
  check("scope names the inspected task", /Filter\.filter/.test(r.body.scopes[0].name), r.body);
  r = await request("variables", { variablesReference: r.body.scopes[0].variablesReference });
  check("two sockets", r.body.variables.length === 2 && r.body.variables[1].name === "out", r.body);
  check("socket summary", /\[1, 2, 0\.25, 0\.1235\]/.test(r.body.variables[1].value) && /min -1 max 2\.5/.test(r.body.variables[1].value), r.body.variables[1]);
  check("input has no values", r.body.variables[0].value === "(input)");
  r = await request("variables", { variablesReference: 101 });
  check("socket values", r.body.variables.length === 4 && r.body.variables[2].value === "nan" && r.body.variables[0].name === "[0]", r.body);

  // Debug Console
  r = await request("evaluate", { expression: "max(abs(x))", context: "repl" });
  check("evaluate", r.success && r.body.result === "10.0" && r.body.type === "float", r);
  r = await request("evaluate", { expression: "boom", context: "repl" });
  check("evaluate error is a failed response", !r.success && /NameError/.test(r.message), r);

  // stepping: the next change of position is a "step"
  r = await request("next", { threadId: 1 });
  check("next = one task", server.calls.some((c) => c[0] === "/api/controls" && c[1].name === "debug_step" && c[1].value === 1));
  server.state.hit = null; server.state.last = 2; server.state.next = 0;
  await a.poll();
  stopped = events("stopped");
  check("stopped after a step", stopped.length === 2 && stopped[1].body.reason === "step", stopped);
  await request("stepIn", { threadId: 1 });
  await request("stepOut", { threadId: 1 });
  check("stepIn = frame, stepOut = N frames", server.calls.filter((c) => c[1].name === "debug_step").map((c) => c[1].value).join() === "1,2,3");

  // continue and pause
  await request("continue", { threadId: 1 });
  check("continue", server.run === 1);
  await a.poll();
  check("no continued event for a resume the editor asked", events("continued").length === 0);
  server.run = 2; server.state.paused = true; await a.poll();        // stopped again, then resumed from the page
  server.run = 1; server.state.paused = false; await a.poll();
  check("continued event when the page resumes", events("continued").length === 1);
  await request("pause", { threadId: 1 });
  await a.poll();
  stopped = events("stopped");
  check("pause", server.run === 2 && stopped[stopped.length - 1].body.reason === "pause", stopped);

  // the sequence ends
  server.run = 0;
  await a.poll();
  check("terminated", events("terminated").length === 1);
  await request("disconnect", {});
  check("session stopped once", stops === 1);

  r = await request("restart", {});
  check("unknown request is refused, not ignored", r && !r.success);

  print(failures ? failures + " FAILED" : "all passed");
  if (failures) throw new Error("failed");
}

main().catch((e) => { print("FAIL " + (e && e.stack || e)); quit(1); });
