// Pure decisions of the VS Code extension (vscode/lib/decide.js): interpreter, page URL, panel HTML, status bar.
// Run: node tests/js/decide_test.js   (see tests/test_js.py)
"use strict";
const { pickInterpreter, pagePath, panelHtml, statusFor } = require("../../vscode/lib/decide.js");

let failures = 0;
function check(name, cond, extra) {
  if (!cond) { failures++; console.log("FAIL " + name + (extra ? " " + JSON.stringify(extra) : "")); }
}

// interpreter: setting > Python extension > folder .venv > python3
const none = () => false;
check("own wins", pickInterpreter({ own: "/x/py", pythonExt: "/y/py", folder: "/w", exists: () => true }) === "/x/py");
check("python extension", pickInterpreter({ own: "", pythonExt: "/y/py", folder: "/w", exists: () => true }) === "/y/py");
check("bare 'python' is ignored", pickInterpreter({ own: "", pythonExt: "python", folder: null, exists: none }) === "python3");
const venv = pickInterpreter({ own: "", pythonExt: undefined, folder: "/w", exists: (p) => p === "/w/.venv/bin/python" });
check("posix venv", venv === "/w/.venv/bin/python", venv);
check("windows venv", pickInterpreter({ folder: "/w", exists: (p) => p.endsWith("python.exe") }).endsWith("python.exe"));
check("fallback", pickInterpreter({ folder: "/w", exists: none }) === "python3");

// page URL
check("page", pagePath("http://h:1/", "dark", "") === "http://h:1/?theme=dark&host=vscode");
check("page hash", pagePath("http://h:1", "light", "profiler") === "http://h:1/?theme=light&host=vscode#profiler");

// panel HTML: frame-src limited to the origin (plus http/https for forwarded ports), the iframe points at the target
const html = panelHtml("http://localhost:8050/?theme=dark&host=vscode");
check("csp origin", html.includes("frame-src http://localhost:8050 "), html);
check("iframe", html.includes('<iframe src="http://localhost:8050/?theme=dark&host=vscode">'));

const relay = panelHtml("http://localhost:8050/?theme=dark&host=vscode", "abc");
check("csp lets only the relay run", relay.includes("script-src 'nonce-abc'") && relay.includes('<script nonce="abc">'), relay);
check("relay checks the frame and the origin", relay.includes("e.source !== frame.contentWindow") && relay.includes('e.origin !== "http://localhost:8050"'));
check("relay forwards an integer task only", relay.includes("Number.isInteger(m.task)") && relay.includes('"open-task-code"'));
check("nonce differs each time", panelHtml("http://h:1/").match(/nonce-(\w+)/)[1] !== panelHtml("http://h:1/").match(/nonce-(\w+)/)[1]);

// status bar
check("no session", statusFor(null).command === "spulse.debug");
check("no answer", statusFor("http://h", null).text === "$(warning) SPUlse");
const paused = statusFor("http://h", { data: { paused: true, frame: 3 } }, { data: null });
check("paused from debug state", paused.text === "$(debug-pause) SPUlse paused · frame 3", paused.text);
check("run control wins", statusFor("http://h", { data: { paused: true } }, { data: 1 }).text === "$(play) SPUlse running");
check("stopped", statusFor("http://h", { data: {} }, { data: 0 }).text === "$(debug-stop) SPUlse stopped");
const held = statusFor("http://h", { data: { paused: false, frame: 7, debugger: true } }, { data: 1 });
check("stopped in the Python debugger", held.text === "$(debug-alt) SPUlse in the Python debugger · frame 7" && held.command === "spulse.openPanel", held);
check("a paused sequence is not 'in the debugger'", statusFor("http://h", { data: { paused: true, debugger: true } }, { data: 2 }).text.includes("paused"));
check("no frame", !statusFor("http://h", { data: {} }, { data: 1 }).text.includes("frame"));
check("tooltip", statusFor("http://h", { data: {} }, { data: 1 }).tooltip === "http://h\nClick to open the panel");

console.log(failures ? failures + " FAILED" : "all passed");
process.exit(failures ? 1 : 0);
