/*
 * Figures of the sequence-summary widget (no DOM, tested by tests/js/summary_test.mjs): the tiles the top used to
 * show above its table, computed the same way from two successive samples of task_stats.
 */

/** The tiles, in their default order. `rates` stands for one tile per rate declared with add_rate. */
export const SUMMARY_ITEMS = ["uptime", "frames", "fps", "rates", "perframe", "load", "fifo", "mem"];
export const SUMMARY_LABELS = {
  uptime: "Uptime", frames: "Frames processed", fps: "Frames / s", perframe: "Sequence time / frame",
  load: "Processing load", fifo: "Radio FIFO (frames)", mem: "Socket memory",
};

export function formatDuration(s) {
  if (s == null || !isFinite(s)) return "–";
  if (s < 1e-6) return (s * 1e9).toFixed(0) + " ns";
  if (s < 1e-3) return (s * 1e6).toFixed(s < 1e-5 ? 2 : 1) + " µs";
  if (s < 1) return (s * 1e3).toFixed(2) + " ms";
  return s.toFixed(2) + " s";
}
export const formatCount = n => Math.round(n).toLocaleString("en-US");
export const formatRate = r => (r >= 100 ? formatCount(r) : r.toFixed(1));
export function formatBytes(b) {
  if (b == null || !isFinite(b)) return "–";
  if (b < 1024) return b + " B";
  if (b < 1024 * 1024) return (b / 1024).toFixed(1) + " KiB";
  if (b < 1024 * 1024 * 1024) return (b / 1024 / 1024).toFixed(2) + " MiB";
  return (b / 1024 / 1024 / 1024).toFixed(2) + " GiB";
}
export function formatUptime(s) {
  s = Math.floor(s || 0);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = s % 60;
  return (h ? h + ":" : "") + String(m).padStart(h ? 2 : 1, "0") + ":" + String(sec).padStart(2, "0");
}

/**
 * The tiles to show, in order: `[{key, label, text, gauge?, title?}]`.
 * `items`: keys of SUMMARY_ITEMS, `rates` (every rate) or `rate:<name>` (one rate); `labels`: `{key: text}` to rename
 * a tile. `last` and `prev` are the two latest task_stats samples, `graph` the graph source (socket memory).
 * The FIFO tile only shows when the sequence has a radio FIFO; a rate that is not declared is left out.
 */
export function summaryTiles(last, prev, graph, items = SUMMARY_ITEMS, labels = {}) {
  const rates = (last && last.rates) || [];
  const keys = [];
  for (const k of items) {
    if (k === "rates") keys.push(...rates.map(r => "rate:" + r.name));
    else keys.push(k);
  }
  const first = (last && last.tasks && last.tasks[0]) || { n_calls: 0, calls_per_sec: 0 };
  let perframe = null, load = null;
  if (last && prev && last.time > prev.time) {
    // measured between the last two samples, like the durations of the tasks
    const spent = last.total_duration - prev.total_duration;
    const frames = first.n_calls - ((prev.tasks && prev.tasks[0]) || first).n_calls;
    if (frames > 0) perframe = spent / frames;
    load = spent / (last.time - prev.time);
  }
  const fifo = last && (last.parts || []).map(p => p.fifo).find(Boolean);
  const out = [];
  for (const key of keys) {
    const tile = { key, label: labels[key] || SUMMARY_LABELS[key] || key };
    if (key.startsWith("rate:")) {
      const r = rates.find(x => "rate:" + x.name === key);
      if (!r) continue;
      tile.label = labels[key] || `${r.label} / s`;
      tile.text = formatRate(r.per_sec);
      tile.title = `${formatCount(r.total)} since the start`;
    } else if (key === "uptime") tile.text = last ? formatUptime(last.uptime) : "–";
    else if (key === "frames") tile.text = last ? formatCount(first.n_calls) : "–";
    else if (key === "fps") tile.text = last ? formatRate(first.calls_per_sec) : "–";
    else if (key === "perframe") tile.text = formatDuration(perframe);
    else if (key === "load") { tile.text = load == null ? "–" : (100 * load).toFixed(0) + " %"; tile.gauge = load == null ? 0 : load; }
    else if (key === "fifo") {
      if (!fifo) continue;
      tile.text = `${formatCount(fifo.level)} / ${formatCount(fifo.capacity)}`;
      tile.gauge = fifo.capacity ? fifo.level / fifo.capacity : 0;
    } else if (key === "mem") {
      tile.text = formatBytes(graph && graph.socket_bytes);
      tile.title = "Output socket buffers, all frames";
    } else continue;  // unknown key
    out.push(tile);
  }
  return out;
}
