"use strict";
/* The SPUlse view of the editor: tasks with their share of time, breakpoints, probes.
   Pure: it turns what the monitor answers into plain nodes, so another editor can draw them its own way.
   extension.js only adapts the nodes to the editor's tree. */

// "1.2 s", "3.4 ms", "56 µs", "78 ns" (the monitor gives seconds).
function formatDuration(seconds) {
  if (seconds == null || !isFinite(seconds)) return "";
  const s = Math.abs(seconds);
  if (s >= 1) return `${seconds.toFixed(2)} s`;
  if (s >= 1e-3) return `${(seconds * 1e3).toFixed(2)} ms`;
  if (s >= 1e-6) return `${(seconds * 1e6).toFixed(1)} µs`;
  return `${Math.round(seconds * 1e9)} ns`;
}

function formatShare(share) {
  return share == null || !isFinite(share) ? "" : `${(share * 100).toFixed(1)} %`;
}

// The name a breakpoint or a person uses for a task: "Module.task".
function taskLabel(t) {
  return t.module ? `${t.module}.${t.name}` : String(t.name);
}

// The tasks the page hides: the ones a tap inserts to observe a socket.
function hiddenTasks(graph) {
  return new Set(((graph && graph.probes) || []).map((p) => p.tap_task).filter((id) => id != null));
}

// The share of each task. `share` covers the last window of time: when the sequence is paused nothing ran in it, so every
// share is 0 and the whole run (the cumulative durations) is used instead, as the profiler does.
function shares(stats, hidden) {
  const tasks = ((stats && stats.tasks) || []).filter((s) => !hidden.has(s.id));
  const windowed = tasks.reduce((sum, s) => sum + (s.share || 0), 0);
  if (windowed > 0) return { of: new Map(tasks.map((s) => [s.id, s.share])), scope: "last window" };
  const total = tasks.reduce((sum, s) => sum + (s.total_duration || 0), 0);
  return { of: new Map(tasks.map((s) => [s.id, total > 0 ? (s.total_duration || 0) / total : null])), scope: "whole run" };
}

function taskNodes(graph, stats, breakpoints) {
  const hidden = hiddenTasks(graph);
  const byId = new Map(((stats && stats.tasks) || []).map((s) => [s.id, s]));
  const { of: shareOf, scope } = shares(stats, hidden);
  const nodes = ((graph && graph.tasks) || []).filter((t) => !hidden.has(t.id)).map((t) => {
    const s = byId.get(t.id);
    const lines = [`#${t.id} ${taskLabel(t)}`];
    if (s) {
      lines.push(`${formatShare(shareOf.get(t.id))} of the time (${scope})`, `${formatDuration(s.avg_duration)} per call`, `${Math.round(s.calls_per_sec)} calls/s`);
    }
    const marks = (breakpoints || []).filter((b) => b.task === t.id)
      .map((b) => `${b.enabled === false ? "○" : "●"} ${b.when === "before" ? "before" : "after"}`);
    const base = s ? `#${t.id} · ${formatShare(shareOf.get(t.id))} · ${formatDuration(s.avg_duration)}` : `#${t.id}`;
    if (marks.length) lines.push(`breakpoints: ${marks.join(", ")}`);
    return {
      id: `task:${t.id}`,
      kind: "task",
      taskId: t.id,
      contextValue: "task",
      label: taskLabel(t),
      description: marks.length ? `${base} · ${marks.join(" ")}` : base,
      tooltip: lines.join("\n"),
      icon: "symbol-method",
      share: s && shareOf.get(t.id) != null ? shareOf.get(t.id) : -1,
      order: t.id,
    };
  });
  nodes.sort((a, b) => b.share - a.share || a.order - b.order);   // heaviest first; the graph order breaks ties and orders an unmeasured sequence
  return nodes.map(({ share, order, ...node }) => node);
}

function breakpointNodes(graph, breakpoints) {
  const names = new Map(((graph && graph.tasks) || []).map((t) => [t.id, taskLabel(t)]));
  return (breakpoints || []).map((b) => {
    const where = names.has(b.task) ? names.get(b.task) : `#${b.task}`;
    const parts = [];
    if (b.condition) parts.push(b.condition);
    parts.push(b.hits === 1 ? "1 hit" : `${b.hits || 0} hits`);
    const tooltip = [`${b.when || "after"} ${where}`, b.condition ? `if ${b.condition}` : "no condition", `${b.hits || 0} hits`];
    if (b.error) tooltip.push(`error: ${b.error}`);
    return {
      id: `breakpoint:${b.id}`,
      kind: "breakpoint",
      breakpointId: b.id,
      taskId: b.task,
      when: b.when === "before" ? "before" : "after",
      enabled: b.enabled !== false,
      contextValue: "breakpoint",
      label: `${b.when === "before" ? "before " : ""}${where}`,
      description: b.error ? `error: ${b.error}` : b.enabled === false ? `disabled · ${parts.join(" · ")}` : parts.join(" · "),
      tooltip: tooltip.join("\n"),
      icon: b.error ? "error" : b.enabled === false ? "debug-breakpoint-disabled" : "debug-breakpoint",
    };
  });
}

function probeNodes(graph, taps) {
  const live = new Map((taps || []).map((t) => [t.name, t]));
  return ((graph && graph.probes) || []).map((p) => {
    const t = live.get(p.name);
    const on = !!(t && t.enabled);
    return {
      id: `probe:${p.name}`,
      label: p.name,
      description: `task #${p.task} · ${p.socket}${on ? " · live" : ""}`,
      tooltip: [`${p.name}: ${p.dtype}[${p.elmts}]`, `task #${p.task}, socket ${p.socket}`, `every ${p.every} frames, ${p.fps} fps at most`, on ? "being read by a page" : "not read right now"].join("\n"),
      icon: on ? "eye" : "eye-closed",
    };
  });
}

function group(id, label, children) {
  return { id, label, description: String(children.length), children, expanded: children.length > 0 };
}

// What the view shows. A missing answer (the monitor does not answer yet, or the sequence has no taps) gives an empty group, never an error.
function buildTree({ graph, stats, breakpoints, taps }) {
  if (!graph) return [];
  return [
    group("tasks", "Tasks", taskNodes(graph, stats, breakpoints)),
    group("breakpoints", "Breakpoints", breakpointNodes(graph, breakpoints)),
    group("probes", "Probes", probeNodes(graph, taps)),
  ];
}

// --- breakpoints set from the view --------------------------------------------------------------------------------
// A function breakpoint names a task: "Module.task", "before Module.task", or "#5" when two tasks share a name (the debug adapter
// resolves the same names, see on_setFunctionBreakpoints in adapter.js).

function visibleTasks(graph) {
  const hidden = hiddenTasks(graph);
  return ((graph && graph.tasks) || []).filter((t) => !hidden.has(t.id));
}

// The name to give a function breakpoint on a task.
function breakpointName(graph, taskId, when) {
  const tasks = visibleTasks(graph);
  const task = tasks.find((t) => t.id === taskId);
  if (!task) return null;
  const unique = tasks.filter((t) => taskLabel(t) === taskLabel(task)).length === 1;
  const base = unique ? taskLabel(task) : `#${taskId}`;
  return when === "before" ? `before ${base}` : base;
}

// The task and moment a function-breakpoint name stands for, or null (unknown or ambiguous), as the debug adapter reads it.
function resolveBreakpointName(graph, name) {
  const m = /^\s*(before|after)?[\s:]*(.+?)\s*$/.exec(name || "");
  if (!m) return null;
  const full = m[2], tasks = visibleTasks(graph), byId = /^#(\d+)$/.exec(full);
  const found = byId ? tasks.filter((t) => t.id === Number(byId[1])) : tasks.filter((t) => taskLabel(t) === full || t.name === full);
  return found.length === 1 ? { task: found[0].id, when: m[1] || "after" } : null;
}

// Which of the editor's function breakpoints (their names) belong to the session of this graph: the ones that name a task of the
// sequence, even a name two tasks share. They are the ones to remove when the session ends (another debugger's breakpoints are not).
function sessionBreakpoints(graph, names) {
  const tasks = visibleTasks(graph);
  const out = [];
  (names || []).forEach((n, i) => {
    const m = /^\s*(?:before|after)?[\s:]*(.+?)\s*$/.exec(n || "");
    if (!m) return;
    const byId = /^#(\d+)$/.exec(m[1]);
    const hit = byId ? tasks.some((t) => t.id === Number(byId[1])) : tasks.some((t) => taskLabel(t) === m[1] || t.name === m[1]);
    if (hit) out.push(i);
  });
  return out;
}

// Which of the editor's function breakpoints (their names) stand for this task and moment: the indices.
function matchingBreakpoints(graph, names, taskId, when) {
  const out = [];
  names.forEach((n, i) => {
    const r = resolveBreakpointName(graph, n);
    if (r && r.task === taskId && r.when === when) out.push(i);
  });
  return out;
}

// Without a debug session of the editor (a script run in a terminal), the list to send to the monitor after an action: `toggle`
// a breakpoint on a task, `remove` one by its id, `enable` (flip enabled). The others are sent back as they are, with their ids,
// so that their counters are kept (the monitor replaces the whole list).
function nextBreakpoints(current, action) {
  const keep = (b) => ({ id: b.id, task: b.task, when: b.when === "before" ? "before" : "after", socket: b.socket == null ? null : b.socket,
    condition: b.condition || "", enabled: b.enabled !== false });
  let list = (current || []).map(keep);
  if (action.type === "toggle") {
    const at = list.findIndex((b) => b.task === action.task && b.when === action.when);
    if (at >= 0) list.splice(at, 1);
    else list.push({ task: action.task, when: action.when, socket: null, condition: "", enabled: true });
  } else if (action.type === "remove") {
    list = list.filter((b) => b.id !== action.id);
  } else if (action.type === "enable") {
    list = list.map((b) => (b.id === action.id ? { ...b, enabled: !b.enabled } : b));
  }
  return list;
}

// During a debug session of the editor, a breakpoint can also be changed behind the editor's back (the bar of the page, `spulse ctl`, a
// script): the monitor then differs from the editor's Breakpoints view, and the next edit there would send its old list and undo the
// change. What to do to the editor's function breakpoints so that they say what the monitor says.
// `server`: the monitor's breakpoints (`task`, `when`, `condition`, `enabled`); `editor`: the editor's function breakpoints
// (`functionName`, `condition`, `enabled`). Only enabled ones count on both sides (the editor does not send a disabled breakpoint to the
// debug adapter), and a name that stands for no single task is left alone. Returns the indices of `editor` to remove and the
// breakpoints (`name`, `condition`) to add; both empty when they agree.
function planBreakpointSync(graph, server, editor) {
  const key = (task, when, condition) => `${task}|${when}|${condition || ""}`;
  const want = new Map();
  for (const b of server || []) {
    if (b.enabled === false) continue;
    const k = key(b.task, b.when === "before" ? "before" : "after", b.condition);
    want.set(k, (want.get(k) || 0) + 1);
  }
  const remove = [];
  (editor || []).forEach((fb, i) => {
    if (fb.enabled === false) return;
    const r = resolveBreakpointName(graph, fb.functionName);
    if (!r) return;
    const k = key(r.task, r.when, fb.condition);
    if (want.get(k) > 0) want.set(k, want.get(k) - 1);   // the monitor has it too
    else remove.push(i);                                  // it no longer exists there, or says something else
  });
  const add = [];
  for (const b of server || []) {
    if (b.enabled === false) continue;
    const when = b.when === "before" ? "before" : "after";
    const k = key(b.task, when, b.condition);
    if (want.get(k) > 0) {
      want.set(k, want.get(k) - 1);
      const name = breakpointName(graph, b.task, when);
      if (name) add.push({ name, condition: b.condition || "" });
    }
  }
  return { remove, add };
}

// --- the code of a task ---------------------------------------------------------------------------------------
// /api/task_source answers {kind: "python", file, line, name}, or {error} (404) for a native task. The file may be relative to the folder the
// script was started from (the first folder of the workspace is the best guess); `exists` tells whether a path is a file.

function taskSourceTarget(answer, folders, exists, join) {
  if (!answer || answer.error || answer.kind !== "python") return { error: (answer && answer.error) || "no answer from SPUlse" };
  const file = String(answer.file || "");
  const absolute = /^([A-Za-z]:[\\/]|\/)/.test(file);
  const candidates = absolute ? [file] : (folders || []).map((f) => join(f, file));
  const found = candidates.find((c) => exists(c));
  if (!found) return { error: `${answer.name || "the task"}: the file ${file || "?"} cannot be opened (not a file of the workspace)` };
  return { file: found, line: Math.max(1, Number(answer.line) || 1), name: answer.name };
}

module.exports = { taskSourceTarget, sessionBreakpoints, planBreakpointSync, buildTree, formatDuration, formatShare, taskLabel, breakpointName, resolveBreakpointName, matchingBreakpoints, nextBreakpoints };
