"use strict";
/* SPUlse for VS Code: debug a StreamPU sequence from the editor (plain JavaScript, no build; see docs/guide/vscode.md). */
const vscode = require("vscode");
const fs = require("fs");
const path = require("path");
const { SpulseAdapter } = require("./lib/adapter");
const { makeApi, makeStart, readSession, killAll } = require("./lib/host");

let statusItem, panel, panelUrl = null, pollTimer = null, discovered = null;
const live = { url: null };   // the session this editor follows: a debug session of ours, else a session file of the workspace

// --- finding a session ---------------------------------------------------------------------------------

function sessionFiles() {
  return (vscode.workspace.workspaceFolders || []).map((f) => path.join(f.uri.fsPath, ".spulse", "session.json"));
}

function discover() {
  for (const f of sessionFiles()) {
    const info = readSession(f);
    if (info) return { url: info.url, file: f, script: info.script };
  }
  return null;
}

function currentUrl() {
  return live.url || (discovered && discovered.url) || null;
}

// --- debug adapter -------------------------------------------------------------------------------------

class InlineAdapter {
  constructor() {
    this._emitter = new vscode.EventEmitter();
    this.onDidSendMessage = this._emitter.event;
    const log = (text, category) => this._emitter.fire({ type: "event", seq: 0, event: "output", body: { category, output: text } });
    const start = makeStart(log, (code) => {
      log(`the script ended${code === null ? "" : ` (code ${code})`}\n`, "console");
      this.adapter.finish();
    });
    this.adapter = new SpulseAdapter({
      send: (m) => this._emitter.fire(m),
      log,
      start: async (args) => {
        const s = await start(args);
        live.url = s.api.url;
        refresh();
        if (vscode.workspace.getConfiguration("spulse").get("openPanelOnLaunch")) openPanel("").catch(() => {});
        return { api: s.api, stop: async () => {
          live.url = null;
          await s.stop();
          if (panel && vscode.workspace.getConfiguration("spulse").get("closePanelOnStop")) panel.dispose();
          refresh();
        } };
      },
    });
    this.timer = setInterval(() => this.adapter.poll().catch(() => {}), 250);
  }

  handleMessage(message) { this.adapter.handleMessage(message); }

  dispose() {
    clearInterval(this.timer);
    this.adapter.end().catch(() => {});
    this._emitter.dispose();
  }
}

function interpreter(folder) {
  const own = vscode.workspace.getConfiguration("spulse").get("python");
  if (own) return own;
  const py = vscode.workspace.getConfiguration("python", folder).get("defaultInterpreterPath");
  if (py && py !== "python") return py;
  if (folder) {
    for (const rel of [".venv/bin/python", ".venv/Scripts/python.exe"]) {
      const p = path.join(folder.uri.fsPath, rel);
      if (fs.existsSync(p)) return p;
    }
  }
  return "python3";
}

const configProvider = {
  resolveDebugConfiguration(folder, config) {
    if (!config.type && !config.request) {   // F5 with no launch.json: debug the file of the active editor
      config = { type: "spulse", request: "launch", name: "SPUlse: current file" };
    }
    if (config.request === "launch" && !config.script) {
      const doc = vscode.window.activeTextEditor && vscode.window.activeTextEditor.document;
      if (!doc || doc.languageId !== "python") {
        vscode.window.showErrorMessage('SPUlse: open the Python script to debug, or set "script" in launch.json.');
        return undefined;
      }
      config.script = doc.fileName;
    }
    config.python = config.python || interpreter(folder);
    config.cwd = config.cwd || (folder ? folder.uri.fsPath : path.dirname(config.script || "."));
    if (config.request === "attach" && !config.url) config.sessionFile = sessionFiles()[0];
    return config;
  },
};

// --- panel and status bar ---------------------------------------------------------------------------------

function themeName() {
  const k = vscode.window.activeColorTheme.kind;
  return k === vscode.ColorThemeKind.Light || k === vscode.ColorThemeKind.HighContrastLight ? "light" : "dark";
}

async function openPanel(hash) {
  const url = currentUrl();
  if (!url) {
    vscode.window.showInformationMessage("SPUlse: no session. Start one with SPUlse: Debug the current script, or run a script that uses SPUlse.");
    return;
  }
  const external = (await vscode.env.asExternalUri(vscode.Uri.parse(url))).toString().replace(/\/$/, "");
  const target = `${external}/?theme=${themeName()}&host=vscode${hash ? "#" + hash : ""}`;
  const cfg = vscode.workspace.getConfiguration("spulse");
  if (!panel) {
    panel = vscode.window.createWebviewPanel("spulse", "SPUlse", { viewColumn: cfg.get("splitEditor") ? vscode.ViewColumn.Beside : vscode.ViewColumn.Active, preserveFocus: true },
      { enableScripts: true, retainContextWhenHidden: true });
    if (cfg.get("collapseSideBars")) {
      vscode.commands.executeCommand("workbench.action.closeSidebar");
      vscode.commands.executeCommand("workbench.action.closeAuxiliaryBar");
    }
    panel.onDidDispose(() => { panel = null; panelUrl = null; });
  }
  panelUrl = target;
  const origin = new URL(target).origin;
  panel.webview.html = `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src ${origin} http: https:; style-src 'unsafe-inline';">
<style>html,body,iframe{margin:0;padding:0;width:100%;height:100%;border:0;background:transparent}</style></head>
<body><iframe src="${target}"></iframe></body></html>`;
  panel.reveal(undefined, true);
}

async function refresh() {
  discovered = discover();
  const url = currentUrl();
  if (!url) {
    statusItem.text = "$(circle-outline) SPUlse";
    statusItem.tooltip = "No SPUlse session. Click to debug the current script.";
    statusItem.command = "spulse.debug";
    return;
  }
  statusItem.command = "spulse.openPanel";
  try {
    const api = makeApi(url);
    const [dbg, seq] = await Promise.all([api.get("/api/source?id=state:debug"), api.get("/api/source?id=control:sequence")]);
    const st = dbg.data || {};
    const run = seq.data != null ? seq.data : st.paused ? 2 : 1;
    const icon = run === 0 ? "$(debug-stop)" : run === 2 ? "$(debug-pause)" : "$(play)";
    const words = run === 0 ? "stopped" : run === 2 ? "paused" : "running";
    statusItem.text = `${icon} SPUlse ${words}${st.frame != null ? ` · frame ${st.frame}` : ""}`;
    statusItem.tooltip = `${url}\nClick to open the panel`;
  } catch (e) {
    statusItem.text = "$(warning) SPUlse";
    statusItem.tooltip = `${url} does not answer`;
  }
}

function activate(context) {
  statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  statusItem.show();
  refresh();
  pollTimer = setInterval(refresh, 1000);

  for (const f of vscode.workspace.workspaceFolders || []) {
    const w = vscode.workspace.createFileSystemWatcher(new vscode.RelativePattern(f, ".spulse/session.json"));
    w.onDidCreate(refresh); w.onDidChange(refresh); w.onDidDelete(refresh);
    context.subscriptions.push(w);
  }

  context.subscriptions.push(
    statusItem,
    { dispose: () => clearInterval(pollTimer) },
    vscode.debug.registerDebugConfigurationProvider("spulse", configProvider),
    vscode.debug.registerDebugAdapterDescriptorFactory("spulse", {
      createDebugAdapterDescriptor: () => new vscode.DebugAdapterInlineImplementation(new InlineAdapter()),
    }),
    vscode.commands.registerCommand("spulse.debug", () =>
      vscode.debug.startDebugging(vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders[0], { type: "spulse", request: "launch", name: "SPUlse: current file" })),
    vscode.commands.registerCommand("spulse.attach", () =>
      vscode.debug.startDebugging(vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders[0], { type: "spulse", request: "attach", name: "SPUlse: attach" })),
    vscode.commands.registerCommand("spulse.stop", () => vscode.debug.stopDebugging()),
    vscode.commands.registerCommand("spulse.openPanel", () => openPanel("")),
    vscode.commands.registerCommand("spulse.openProfiler", () => openPanel("profiler")),
    vscode.window.onDidChangeActiveColorTheme(() => { if (panel && panelUrl) openPanel(""); }),
  );
}

function deactivate() {
  clearInterval(pollTimer);
  killAll();   // no script left running, so no port held
}

module.exports = { activate, deactivate };
