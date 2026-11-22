"use strict";
/* SPUlse for VS Code: debug a StreamPU sequence from the editor (plain JavaScript, no build; see docs/guide/vscode.md). */
const vscode = require("vscode");
const fs = require("fs");
const path = require("path");
const { SpulseAdapter } = require("./lib/adapter");
const { makeApi, makeStart, readSession, killAll } = require("./lib/host");
const { pickInterpreter, pagePath, panelHtml, statusFor } = require("./lib/decide");
const { buildTree } = require("./lib/tree");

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
    const start = makeStart(log, () => this.adapter.finish());   // the end of the script is the end of the session: nothing to print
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
  return pickInterpreter({
    own: vscode.workspace.getConfiguration("spulse").get("python"),
    pythonExt: vscode.workspace.getConfiguration("python", folder).get("defaultInterpreterPath"),
    folder: folder && folder.uri.fsPath,
    exists: fs.existsSync,
  });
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
  const target = pagePath(external, themeName(), hash);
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
  panel.webview.html = panelHtml(target);
  panel.reveal(undefined, true);
}

// --- the SPUlse view: tasks by share of time, breakpoints, probes (read-only; the nodes come from lib/tree.js) -------------

class SpulseTree {
  constructor() {
    this._emitter = new vscode.EventEmitter();
    this.onDidChangeTreeData = this._emitter.event;
    this.nodes = [];
    this.signature = "";
  }

  // Read the monitor and redraw only when something changed, so the tree does not flicker or lose the user's folds.
  async update(url) {
    let nodes = [];
    if (url) {
      try {
        const api = makeApi(url);
        const [graph, stats, breakpoints, taps] = await Promise.all([
          api.get("/api/graph"), api.get("/api/stats"), api.get("/api/breakpoints"), api.get("/api/taps")]);
        nodes = buildTree({ graph, stats, breakpoints, taps });
      } catch (e) { nodes = []; }
    }
    const signature = JSON.stringify(nodes);
    if (signature === this.signature) return;
    this.signature = signature;
    this.nodes = nodes;
    this._emitter.fire();
  }

  getChildren(node) { return node ? node.children || [] : this.nodes; }

  getTreeItem(node) {
    const state = !node.children ? vscode.TreeItemCollapsibleState.None
      : node.children.length === 0 ? vscode.TreeItemCollapsibleState.None
      : node.expanded ? vscode.TreeItemCollapsibleState.Expanded : vscode.TreeItemCollapsibleState.Collapsed;
    const item = new vscode.TreeItem(node.label, state);
    item.id = node.id;
    item.description = node.description;
    if (node.tooltip) item.tooltip = node.tooltip;
    if (node.icon) item.iconPath = new vscode.ThemeIcon(node.icon);
    return item;
  }
}

let spulseTree, spulseView;

async function refresh() {
  discovered = discover();
  const url = currentUrl();
  let dbg = null, seq = null;
  if (url) {
    try {
      const api = makeApi(url);
      [dbg, seq] = await Promise.all([api.get("/api/source?id=state:debug"), api.get("/api/source?id=control:sequence")]);
    } catch (e) { dbg = null; }
  }
  if (spulseTree && (!spulseView || spulseView.visible)) spulseTree.update(url).catch(() => {});   // nobody looks at a hidden view
  const s = statusFor(url, dbg, seq);
  statusItem.text = s.text;
  statusItem.tooltip = s.tooltip;
  statusItem.command = s.command;
}

function activate(context) {
  statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  statusItem.show();
  spulseTree = new SpulseTree();
  spulseView = vscode.window.createTreeView("spulse.tasks", { treeDataProvider: spulseTree });
  context.subscriptions.push(spulseView, spulseView.onDidChangeVisibility(() => refresh()));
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
