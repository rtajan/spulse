"use strict";
/* SPUlse for VS Code: debug a StreamPU sequence from the editor (plain JavaScript, no build; see docs/guide/vscode.md). */
const vscode = require("vscode");
const fs = require("fs");
const path = require("path");
const { SpulseAdapter } = require("./lib/adapter");
const { makeApi, makeStart, readSession, killAll } = require("./lib/host");
const { pickInterpreter, pagePath, panelHtml, statusFor } = require("./lib/decide");
const { buildTree, breakpointName, matchingBreakpoints, nextBreakpoints, planBreakpointSync, sessionBreakpoints, taskSourceTarget } = require("./lib/tree");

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
    // the page asks for the code of a task (see panelHtml): the same command as the view
    panel.webview.onDidReceiveMessage((m) => {
      if (m && m.type === "openTaskCode" && Number.isInteger(m.task)) openTaskCode({ kind: "task", taskId: m.task });
    });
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
        this.graph = graph;
        if (live.url) syncEditorBreakpoints(graph, breakpoints);
      } catch (e) { nodes = []; }
    }
    const signature = JSON.stringify(nodes);
    if (signature === this.signature) return;
    this.signature = signature;
    this.nodes = nodes;
    this._emitter.fire();
  }

  // The same reading without drawing, for a debug session while the view is hidden: the editor must still follow the monitor.
  async follow(url) {
    if (!url || !live.url) return;
    try {
      const api = makeApi(url);
      const [graph, breakpoints] = await Promise.all([api.get("/api/graph"), api.get("/api/breakpoints")]);
      this.graph = graph;
      syncEditorBreakpoints(graph, breakpoints);
    } catch (e) { /* the next reading tries again */ }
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
    if (node.contextValue) item.contextValue = node.contextValue;
    return item;
  }
}

let spulseTree, spulseView;

// --- breakpoints set from the view ---------------------------------------------------------------------------------
// During a debug session of this editor the breakpoints are the editor's own function breakpoints: the debug adapter sends the whole
// list to the monitor each time it changes, so a breakpoint written behind its back would be lost at the next edit. Without a session
// (a script run in a terminal) there is no adapter, and the list goes straight to the monitor.

async function breakpointAction(action) {
  const url = currentUrl();
  if (!url || !spulseTree || !spulseTree.graph) {
    vscode.window.showInformationMessage("SPUlse: no session.");
    return;
  }
  const graph = spulseTree.graph;
  try {
    if (live.url) await editorBreakpoints(graph, action);
    else await directBreakpoints(url, action);
  } catch (e) {
    vscode.window.showErrorMessage(`SPUlse: ${e.message}`);
  }
  setTimeout(() => spulseTree.update(currentUrl()).catch(() => {}), 400);   // the adapter hands the list to the monitor a moment later
}

// A breakpoint changed behind the editor's back (the bar of the page, `spulse ctl`) is copied to the editor's function breakpoints, else the
// next edit in its Breakpoints view would send the old list and undo it. An edit of the editor reaches the monitor a moment later, so a
// difference must be seen on two readings in a row before it is applied.
let syncSeen = "";

function syncEditorBreakpoints(graph, server) {
  const all = vscode.debug.breakpoints.filter((b) => b instanceof vscode.FunctionBreakpoint);
  const plan = planBreakpointSync(graph, server, all);
  if (!plan.remove.length && !plan.add.length) { syncSeen = ""; return; }
  const seen = JSON.stringify([plan.remove.map((i) => all[i].functionName), plan.add]);
  if (seen !== syncSeen) { syncSeen = seen; return; }
  syncSeen = "";
  vscode.debug.removeBreakpoints(plan.remove.map((i) => all[i]));
  vscode.debug.addBreakpoints(plan.add.map((a) => new vscode.FunctionBreakpoint(a.name, true, a.condition || undefined)));
}

// A function breakpoint names a task of one script and the editor keeps it for the next session: when the session ends, the ones that name a
// task of its sequence are removed (the setting spulse.clearBreakpointsOnStop; another debugger's breakpoints are left alone).
function clearSessionBreakpoints() {
  const graph = spulseTree && spulseTree.graph;
  if (!graph || !vscode.workspace.getConfiguration("spulse").get("clearBreakpointsOnStop")) return;
  const all = vscode.debug.breakpoints.filter((b) => b instanceof vscode.FunctionBreakpoint);
  const mine = sessionBreakpoints(graph, all.map((b) => b.functionName)).map((i) => all[i]);
  if (mine.length) vscode.debug.removeBreakpoints(mine);
  spulseTree.graph = null;
}

async function directBreakpoints(url, action) {
  const api = makeApi(url);
  const r = await api.post("/api/breakpoints", nextBreakpoints(await api.get("/api/breakpoints"), action));
  if (r && r.error) throw new Error(r.error);
}

async function editorBreakpoints(graph, action) {
  const all = vscode.debug.breakpoints.filter((b) => b instanceof vscode.FunctionBreakpoint);
  let task = action.task, when = action.when;
  if (action.type !== "toggle") {   // by the number of the monitor's breakpoint: its task and moment are what the node holds
    task = action.node.taskId;
    when = action.node.when;
  }
  const mine = matchingBreakpoints(graph, all.map((b) => b.functionName), task, when).map((i) => all[i]);
  if (action.type === "toggle" && !mine.length) {
    const name = breakpointName(graph, task, when);
    if (!name) throw new Error("this task cannot take a breakpoint");
    vscode.debug.addBreakpoints([new vscode.FunctionBreakpoint(name)]);
  } else if (action.type === "toggle" || action.type === "remove") {
    vscode.debug.removeBreakpoints(mine);
  } else if (action.type === "enable") {   // a breakpoint of the editor cannot be edited in place: replace it, the condition kept
    vscode.debug.removeBreakpoints(mine);
    vscode.debug.addBreakpoints(mine.map((b) => new vscode.FunctionBreakpoint(b.functionName, !b.enabled, b.condition, b.hitCondition, b.logMessage)));
  }
}

// --- the code of a task ----------------------------------------------------------------------------------------
// The monitor knows the Python function of a task (spulse/codelets.py); a native task (C++) has none and the message says so.

async function openTaskCode(node) {
  if (!node && spulseView) node = spulseView.selection[0];   // the keyboard shortcut gives no node: the selected row
  const url = currentUrl();
  if (!node || node.kind !== "task" || !url) {
    vscode.window.showInformationMessage("SPUlse: select a task of a running session.");
    return;
  }
  try {
    const answer = await makeApi(url).get(`/api/task_source?id=${node.taskId}`);
    const folders = (vscode.workspace.workspaceFolders || []).map((f) => f.uri.fsPath);
    const target = taskSourceTarget(answer, folders, (p) => fs.existsSync(p) && fs.statSync(p).isFile(), path.join);
    if (target.error) {
      vscode.window.showInformationMessage(`SPUlse: ${target.error}`);
      return;
    }
    const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(target.file));
    const at = new vscode.Position(target.line - 1, 0);
    await vscode.window.showTextDocument(doc, { selection: new vscode.Range(at, at), preview: false });
  } catch (e) {
    vscode.window.showErrorMessage(`SPUlse: ${e.message}`);
  }
}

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
  if (spulseTree) {
    if (!spulseView || spulseView.visible) spulseTree.update(url).catch(() => {});
    else spulseTree.follow(url);   // nobody looks at a hidden view: no drawing, but a debug session keeps its breakpoints in agreement
  }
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
    vscode.debug.onDidTerminateDebugSession((session) => { if (session.type === "spulse") clearSessionBreakpoints(); }),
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
    vscode.commands.registerCommand("spulse.openTaskCode", openTaskCode),
    vscode.commands.registerCommand("spulse.breakBefore", (node) => node && breakpointAction({ type: "toggle", task: node.taskId, when: "before" })),
    vscode.commands.registerCommand("spulse.breakAfter", (node) => node && breakpointAction({ type: "toggle", task: node.taskId, when: "after" })),
    vscode.commands.registerCommand("spulse.removeBreakpoint", (node) => node && breakpointAction({ type: "remove", id: node.breakpointId, node })),
    vscode.commands.registerCommand("spulse.toggleBreakpoint", (node) => node && breakpointAction({ type: "enable", id: node.breakpointId, node })),
    vscode.window.onDidChangeActiveColorTheme(() => { if (panel && panelUrl) openPanel(""); }),
  );
}

function deactivate() {
  clearInterval(pollTimer);
  killAll();   // no script left running, so no port held
}

module.exports = { activate, deactivate };
