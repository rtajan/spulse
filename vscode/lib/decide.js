"use strict";
/* Decisions of the extension that need no editor API: which Python, which page URL, what the status bar says.
   Another editor reuses this file as it is; extension.js only feeds it values read from the editor. */
const path = require("path");

// The Python of a launch: the spulse.python setting, else the Python extension's interpreter, else the folder's .venv, else python3.
// `exists` is injected (fs.existsSync in the extension, a fake in tests).
function pickInterpreter({ own, pythonExt, folder, exists }) {
  if (own) return own;
  if (pythonExt && pythonExt !== "python") return pythonExt;
  if (folder) {
    for (const rel of [".venv/bin/python", ".venv/Scripts/python.exe"]) {
      const p = path.join(folder, rel);
      if (exists(p)) return p;
    }
  }
  return "python3";
}

// The URL the panel shows: the (possibly forwarded) base URL of the monitor, the theme and the host, then an optional page.
function pagePath(external, theme, hash) {
  return `${String(external).replace(/\/$/, "")}/?theme=${theme}&host=vscode${hash ? "#" + hash : ""}`;
}

// The HTML of the panel: one iframe on the page, with a Content-Security-Policy that allows only that frame.
// The page is a frame; it asks the editor to open the code of a task with postMessage ({spulse: "open-task-code", task}). The relay only
// forwards that message, from that frame and that origin, with an integer: the extension reads the file from the monitor it knows.
function panelHtml(target, nonce) {
  const origin = new URL(target).origin;
  nonce = nonce || require("crypto").randomBytes(16).toString("hex");
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src ${origin} http: https:; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';">
<style>html,body,iframe{margin:0;padding:0;width:100%;height:100%;border:0;background:transparent}</style></head>
<body><iframe src="${target}"></iframe>
<script nonce="${nonce}">
const host = acquireVsCodeApi(), frame = document.querySelector("iframe");
window.addEventListener("message", (e) => {
  const m = e.data;
  if (e.source !== frame.contentWindow || e.origin !== ${JSON.stringify(origin)} || !m || m.spulse !== "open-task-code" || !Number.isInteger(m.task)) return;
  host.postMessage({ type: "openTaskCode", task: m.task });
});
</script></body></html>`;
}

// The status bar: text and tooltip from the monitor's debug state and run-control value (0 stopped, 1 running, 2 paused).
function statusFor(url, dbg, seq) {
  if (!url) return { text: "$(circle-outline) SPUlse", tooltip: "No SPUlse session. Click to debug the current script.", command: "spulse.debug" };
  if (!dbg) return { text: "$(warning) SPUlse", tooltip: `${url} does not answer`, command: "spulse.openPanel" };
  const st = dbg.data || {};
  const run = seq && seq.data != null ? seq.data : st.paused ? 2 : 1;
  if (run === 1 && st.debugger) {
    return { text: `$(debug-alt) SPUlse in the Python debugger${st.frame != null ? ` · frame ${st.frame}` : ""}`,
             tooltip: `${url}\nStopped at a breakpoint of the Python debugger, in the code of a task\nClick to open the panel`, command: "spulse.openPanel" };
  }
  const icon = run === 0 ? "$(debug-stop)" : run === 2 ? "$(debug-pause)" : "$(play)";
  const words = run === 0 ? "stopped" : run === 2 ? "paused" : "running";
  return {
    text: `${icon} SPUlse ${words}${st.frame != null ? ` · frame ${st.frame}` : ""}`,
    tooltip: `${url}\nClick to open the panel`,
    command: "spulse.openPanel",
  };
}

module.exports = { pickInterpreter, pagePath, panelHtml, statusFor };
