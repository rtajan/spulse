// The flow of a pipeline over time: buffer fill and frames stopped by tasks, read from the statistics snapshots.

/** The values of one snapshot, by series key: ``buffers`` (fill of each buffer, in % of its size), ``stopped`` (frames/s
 *  stopped by each task that stopped some) or ``ratio`` (share, in %, of the frames reaching a task that it stopped). */
export function flowValues(snap, mode) {
  const out = {};
  if (mode === "buffers") {
    for (const b of snap.buffers || []) out[`buffer ${b.stages[0]}→${b.stages[1]}`] = b.size ? 100 * b.level / b.size : b.level;
  } else {
    for (const t of snap.tasks || []) {
      // a task that stops frames now: counters read while the sequence runs differ by a few frames, not a share
      if (t.stopped == null || !(t.stopped_per_sec > 0 && t.stopped_ratio >= 0.001)) continue;
      out[`#${t.id}`] = mode === "ratio" ? 100 * (t.stopped_ratio || 0) : (t.stopped_per_sec || 0);
    }
  }
  return out;
}

/** Append a snapshot to ``series`` (a Map key -> {key, order, points: [{t, v}]}), keeping ``window`` seconds. A new key takes
 *  the next order: its color never changes while it is shown. */
export function pushFlow(series, snap, mode, t, window) {
  const vals = flowValues(snap, mode);
  for (const [k, v] of Object.entries(vals)) {
    if (!series.has(k)) series.set(k, { key: k, order: series.size ? Math.max(...[...series.values()].map(s => s.order)) + 1 : 0, points: [] });
    series.get(k).points.push({ t, v });
  }
  for (const [k, s] of series) {
    let drop = 0;
    while (drop < s.points.length && s.points[drop].t < t - window) drop++;
    if (drop) s.points.splice(0, drop);
    if (!s.points.length) series.delete(k);
  }
  return series;
}
