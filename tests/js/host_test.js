// Node side of the VS Code debug adapter (vscode/lib/host.js): HTTP client, session file, launch and stop of a process.
// The "Python" of a launch is Node itself running a small fake of `spulse run`, so neither Python nor StreamPU is needed.
// Run: node tests/js/host_test.js   (see tests/test_js.py)
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");
const http = require("http");
const { makeApi, readSession, makeStart, killAll, PROTOCOL } = require("../../vscode/lib/host.js");

let failures = 0;
function check(name, cond, extra) {
  if (!cond) { failures++; console.log("FAIL " + name + (extra ? " " + JSON.stringify(extra) : "")); }
}
async function rejects(promise) {
  try { await promise; return null; } catch (e) { return e.message; }
}
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch (e) { return false; } };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "spulse-host-test-"));

// A fake `spulse run`: serves /api/info, writes the session file, removes it on SIGINT (like the real one).
// FAKE=exit ends at once; FAKE=ignore ignores SIGINT (so the stop has to escalate); FAKE=silent never writes the session file.
const fake = path.join(tmp, "fake_python.js");
fs.writeFileSync(fake, `
const fs = require("fs"), http = require("http");
const mode = process.env.FAKE || "";
if (mode === "exit") { console.error("boom: no sequence"); process.exit(3); }
if (mode === "silent") { setInterval(() => {}, 1000); return; }
const server = http.createServer((q, r) => { r.setHeader("Content-Type", "application/json"); r.end(JSON.stringify({ protocol: 1, args: process.argv.slice(2), paused: process.env.SPULSE_PAUSED, probes: process.env.SPULSE_PROBES || null, cwd: process.cwd() })); });
server.listen(0, "127.0.0.1", () => {
  const url = "http://127.0.0.1:" + server.address().port;
  fs.writeFileSync(process.env.SPULSE_SESSION_FILE, JSON.stringify({ protocol: 1, url, pid: process.pid }));
  console.log("fake: " + url);
});
if (mode === "ignore") process.on("SIGINT", () => {});
else process.on("SIGINT", () => { try { fs.unlinkSync(process.env.SPULSE_SESSION_FILE); } catch (e) {} process.exit(0); });
`);

async function main() {
  // --- makeApi against a small server ---------------------------------------------------------------
  const seen = [];
  const server = http.createServer((q, r) => {
    const chunks = [];
    q.on("data", (c) => chunks.push(c));
    q.on("end", () => {
      const body = Buffer.concat(chunks).toString();
      seen.push([q.method, q.url, body, q.headers["content-type"] || null]);
      if (q.url === "/bad") return r.end("<html>not json</html>");
      if (q.url === "/hang") return;   // never answers
      r.setHeader("Content-Type", "application/json");
      r.end(JSON.stringify({ ok: true, echo: body ? JSON.parse(body) : null }));
    });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = "http://127.0.0.1:" + server.address().port;
  const api = makeApi(base);

  const g = await api.get("/api/info?x=1");
  check("get: parsed JSON", g.ok === true && g.echo === null);
  check("get: method, path with query, no body", seen[0][0] === "GET" && seen[0][1] === "/api/info?x=1" && seen[0][2] === "");
  const p = await api.post("/api/controls", { name: "debug_step", value: 1 });
  check("post: the body is echoed back", p.echo && p.echo.name === "debug_step" && p.echo.value === 1);
  check("post: JSON content type", seen[1][0] === "POST" && seen[1][3] === "application/json");
  const bad = await rejects(api.get("/bad"));
  check("a non-JSON answer is an error naming the path", bad && bad.includes("/bad"), bad);
  server.close();
  const refused = await rejects(api.get("/api/info"));
  check("a server that is gone is an error", !!refused);

  // --- readSession ----------------------------------------------------------------------------------
  const sf = path.join(tmp, "session.json");
  check("session: missing file", readSession(sf) === null);
  fs.writeFileSync(sf, "{ not json");
  check("session: malformed file", readSession(sf) === null);
  fs.writeFileSync(sf, JSON.stringify({ protocol: PROTOCOL, url: "http://x", pid: process.pid }));
  const ok = readSession(sf);
  check("session: valid file of a live process", ok && ok.url === "http://x");
  fs.writeFileSync(sf, JSON.stringify({ protocol: PROTOCOL + 1, url: "http://x", pid: process.pid }));
  check("session: another protocol is ignored", readSession(sf) === null);
  fs.writeFileSync(sf, JSON.stringify({ protocol: PROTOCOL, url: "http://x", pid: 2 ** 22 + 12345 }));
  check("session: stale file (process gone) is ignored", readSession(sf) === null);

  // --- launch ---------------------------------------------------------------------------------------
  const logs = [];
  const exits = [];
  const start = makeStart((t, cat) => logs.push([cat, t]), (c) => exits.push(c));
  const launchArgs = (extra) => ({ script: "seq.py", args: ["--n", "3"], python: process.execPath, pythonArgs: [fake], cwd: tmp, timeout: 15, ...extra });

  const s = await start(launchArgs({ port: 8123, probes: true }));
  const info = await s.api.get("/api/info");
  const argv = info.args;
  check("launch: runs `-m spulse run`", argv.slice(0, 3).join(" ") === "-m spulse run", argv);
  check("launch: --port, --auto, the script then its arguments in this order",
    argv.slice(3).join(" ") === "--port 8123 --auto seq.py --n 3", argv);
  check("launch: starts paused, probes on every socket", info.paused === "1" && info.probes === "all");
  check("launch: working folder", fs.realpathSync(info.cwd) === fs.realpathSync(tmp), info.cwd);
  const sessionFiles = fs.readdirSync(os.tmpdir()).filter((n) => n.startsWith("spulse-" + process.pid + "-"));
  check("launch: a private session file in the temp folder", sessionFiles.length === 1, sessionFiles);
  check("launch: the output of the script is forwarded", logs.some(([c, t]) => c === "stdout" && t.includes("fake:")), logs);
  const pid = JSON.parse(fs.readFileSync(path.join(os.tmpdir(), sessionFiles[0]), "utf8")).pid;
  await s.stop();
  check("stop: the process is gone", !alive(pid));
  check("stop: the session file is removed", !fs.existsSync(path.join(os.tmpdir(), sessionFiles[0])));
  await sleep(100);
  check("stop: the exit is reported", exits.length === 1, exits);

  const s2 = await start(launchArgs({ auto: false, probes: false }));
  const info2 = await s2.api.get("/api/info");
  check("launch: no --port without a port, --no-auto when auto is false, no probes", info2.args.slice(3).join(" ") === "--no-auto seq.py --n 3" && info2.probes === null, info2);
  await s2.stop();

  // a script that ends before SPUlse starts: the error says so, and the output was forwarded
  logs.length = 0;
  const early = await rejects(start(launchArgs({ env: { FAKE: "exit" } })));
  check("launch: a script that ends early is reported with its code", early && early.includes("code 3"), early);
  check("launch: its stderr reached the log", logs.some(([c, t]) => c === "stderr" && t.includes("boom")), logs);

  // a script that never starts SPUlse: a timeout, not a hang
  const t0 = Date.now();
  const never = await rejects(start(launchArgs({ env: { FAKE: "silent" }, timeout: 1 })));
  check("launch: times out when SPUlse never starts", never && never.includes("did not start"), never);
  check("launch: the timeout is honoured", Date.now() - t0 < 5000);
  killAll();

  // a process that ignores SIGINT is killed anyway, and the port of a restart is free
  const s3 = await start(launchArgs({ env: { FAKE: "ignore" } }));
  const pid3 = (await s3.api.get("/api/info")) && JSON.parse(fs.readFileSync(fs.readdirSync(os.tmpdir()).filter((n) => n.startsWith("spulse-" + process.pid + "-")).map((n) => path.join(os.tmpdir(), n))[0], "utf8")).pid;
  const t1 = Date.now();
  await s3.stop();
  check("stop: SIGKILL follows when SIGINT is ignored", !alive(pid3), pid3);
  check("stop: bounded wait", Date.now() - t1 < 6000);

  // killAll takes down what is still running
  const s4 = await start(launchArgs());
  const f4 = fs.readdirSync(os.tmpdir()).filter((n) => n.startsWith("spulse-" + process.pid + "-")).map((n) => path.join(os.tmpdir(), n))[0];
  const pid4 = JSON.parse(fs.readFileSync(f4, "utf8")).pid;
  killAll();
  await sleep(300);
  check("killAll: the running script is killed", !alive(pid4));
  void s4;

  // missing script
  const noscript = await rejects(start({ python: process.execPath }));
  check("launch: a configuration without script is refused", noscript && noscript.includes("script"), noscript);

  // --- attach ---------------------------------------------------------------------------------------
  const live = http.createServer((q, r) => r.end(JSON.stringify({ protocol: q.url === "/api/info" ? liveProtocol : 0 })));
  let liveProtocol = PROTOCOL;
  await new Promise((r) => live.listen(0, "127.0.0.1", r));
  const liveUrl = "http://127.0.0.1:" + live.address().port;
  const a = await start({ request: "attach", url: liveUrl });
  check("attach: by url, the api answers", (await a.api.get("/api/info")).protocol === PROTOCOL);
  await a.stop();   // does not stop what it did not start
  check("attach: stop leaves the server alone", (await makeApi(liveUrl).get("/api/info")).protocol === PROTOCOL);
  fs.writeFileSync(sf, JSON.stringify({ protocol: PROTOCOL, url: liveUrl, pid: process.pid }));
  const a2 = await start({ request: "attach", sessionFile: sf });
  check("attach: by the session file of the project", a2.api.url === liveUrl);
  fs.unlinkSync(sf);
  const nosess = await rejects(start({ request: "attach", sessionFile: sf }));
  check("attach: no session is an error naming the file", nosess && nosess.includes(sf), nosess);
  liveProtocol = PROTOCOL + 1;
  const other = await rejects(start({ request: "attach", url: liveUrl }));
  check("attach: another protocol is refused", other && other.includes("protocol"), other);
  live.close();

  fs.rmSync(tmp, { recursive: true, force: true });
}

main().then(() => {
  killAll();
  console.log(failures ? failures + " FAILED" : "all passed");
  process.exit(failures ? 1 : 0);
}).catch((e) => { killAll(); console.log("FAIL exception " + (e && e.stack || e)); process.exit(1); });
