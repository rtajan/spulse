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

function taskNodes(graph, stats) {
  const hidden = hiddenTasks(graph);
  const byId = new Map(((stats && stats.tasks) || []).map((s) => [s.id, s]));
  const { of: shareOf, scope } = shares(stats, hidden);
  const nodes = ((graph && graph.tasks) || []).filter((t) => !hidden.has(t.id)).map((t) => {
    const s = byId.get(t.id);
    const lines = [`#${t.id} ${taskLabel(t)}`];
    if (s) {
      lines.push(`${formatShare(shareOf.get(t.id))} of the time (${scope})`, `${formatDuration(s.avg_duration)} per call`, `${Math.round(s.calls_per_sec)} calls/s`);
    }
    return {
      id: `task:${t.id}`,
      label: taskLabel(t),
      description: s ? `#${t.id} · ${formatShare(shareOf.get(t.id))} · ${formatDuration(s.avg_duration)}` : `#${t.id}`,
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
    group("tasks", "Tasks", taskNodes(graph, stats)),
    group("breakpoints", "Breakpoints", breakpointNodes(graph, breakpoints)),
    group("probes", "Probes", probeNodes(graph, taps)),
  ];
}

module.exports = { buildTree, formatDuration, formatShare, taskLabel };
