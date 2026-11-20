"use strict";
/* Node side of the debug adapter: HTTP to the monitor, and the process of a launch. No VS Code API here. */
const fs = require("fs");
const os = require("os");
const path = require("path");
const http = require("http");
const { spawn } = require("child_process");

const PROTOCOL = 1;

/** A tiny HTTP client for the API of one monitor: ``get(path)`` and ``post(path, body)`` resolve to the parsed JSON. */
function makeApi(url) {
  const base = new URL(url);
  const call = (method, p, body) => new Promise((resolve, reject) => {
    const data = body === undefined ? null : Buffer.from(JSON.stringify(body));
    const req = http.request({
      hostname: base.hostname, port: base.port, path: p, method, timeout: 8000,
      headers: data ? { "Content-Type": "application/json", "Content-Length": data.length } : {},
    }, (res) => {
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => {
        try { resolve(JSON.parse(Buffer.concat(chunks).toString("utf8"))); } catch (e) { reject(new Error(`bad answer from ${p}`)); }
      });
    });
    req.on("timeout", () => req.destroy(new Error(`${p}: no answer`)));
    req.on("error", reject);
    if (data) req.write(data);
    req.end();
  });
  return { url, get: (p) => call("GET", p), post: (p, b) => call("POST", p, b) };
}

/** The session described by a session file, or null: missing, malformed, another protocol, or its process is gone. */
function readSession(file) {
  try {
    const info = JSON.parse(fs.readFileSync(file, "utf8"));
    if (info.protocol !== PROTOCOL) return null;
    process.kill(info.pid, 0);
    return info;
  } catch (e) {
    return null;
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForSession(file, child, seconds) {
  const end = Date.now() + seconds * 1000;
  while (Date.now() < end) {
    const info = readSession(file);
    if (info) return info;
    if (child && child.exitCode !== null) throw new Error(`the script ended (code ${child.exitCode}) before SPUlse started`);
    await sleep(150);
  }
  throw new Error(`SPUlse did not start in ${seconds} s (does the script create a SPUlse or a SequenceMonitor?)`);
}

/**
 * ``host.start`` of the adapter. launch: runs ``python -m spulse run [--port P] script args`` paused, waits for its session file
 * (a private one, so another session of the same project is never mistaken for this one). attach: ``url``, or the session file
 * ``sessionFile`` of the project.
 */
function makeStart(log, onExit) {
  return async function start(args) {
    if (args.request === "attach" || (!args.script && (args.url || args.sessionFile))) {
      let url = args.url;
      if (!url) {
        const info = readSession(args.sessionFile);
        if (!info) throw new Error(`no running SPUlse session in ${args.sessionFile}`);
        url = info.url;
      }
      const api = makeApi(url);
      const info = await api.get("/api/info");
      if (info.protocol !== PROTOCOL) throw new Error(`unknown SPUlse protocol ${info.protocol} (this extension knows ${PROTOCOL})`);
      return { api, stop: async () => {} };
    }
    if (!args.script) throw new Error('"script" is missing in the launch configuration');
    const file = path.join(os.tmpdir(), `spulse-${process.pid}-${Date.now()}.json`);
    const cmd = [...(args.pythonArgs || []), "-m", "spulse", "run"];
    if (args.port !== undefined) cmd.push("--port", String(args.port));
    cmd.push(args.script, ...(args.args || []));
    const env = {
      ...process.env, ...(args.env || {}), PYTHONUNBUFFERED: "1",
      SPULSE_SESSION_FILE: file, SPULSE_PAUSED: "1", SPULSE_NO_BROWSER: "1",
    };
    if (args.probes) env.SPULSE_PROBES = "all";
    const child = spawn(args.python || "python3", cmd, { cwd: args.cwd, env });
    child.stdout.on("data", (d) => log(d.toString(), "stdout"));
    child.stderr.on("data", (d) => log(d.toString(), "stderr"));
    child.on("error", (e) => log(`cannot start ${args.python || "python3"}: ${e.message}\n`, "stderr"));
    child.on("exit", (code) => onExit(code));
    const info = await waitForSession(file, child, args.timeout || 60);
    return {
      api: makeApi(info.url),
      stop: async () => {
        if (child.exitCode === null) {
          child.kill("SIGINT");   // the script's own cleanup runs, as with Ctrl+C
          await Promise.race([new Promise((r) => child.once("exit", r)), sleep(3000)]);
          if (child.exitCode === null) child.kill("SIGKILL");
        }
        try { fs.unlinkSync(file); } catch (e) { /* already removed by the session */ }
      },
    };
  };
}

module.exports = { makeApi, readSession, makeStart, PROTOCOL };
