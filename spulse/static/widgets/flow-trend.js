import { registerWidget } from "../sdk/widget.js";
import { drawAxes, formatSI } from "../sdk/plot.js";
import { CanvasWidget } from "./canvas-base.js";
import { pushFlow } from "../sdk/flow-logic.js";

// fixed categorical order (light, dark), never cycled: past the 8th, series are gray
const SERIES = [["#257de0", "#338ced"], ["#f47230", "#e76624"], ["#00b894", "#00a888"], ["#f2a600", "#d28e05"],
                ["#ee7fac", "#e24d8b"], ["#008a17", "#0aac23"], ["#6a4ce2", "#9887ef"], ["#ec4647", "#eb6263"]];

/** The flow of a pipeline over time: the fill of each buffer, or the frames each task stops. */
export class FlowTrend extends CanvasWidget {
  static manifest = {
    type: "flow-trend", label: "Flow over time", apiVersion: 1,
    description: "Over the last seconds, one curve per buffer of a pipeline (its fill, in % of its size) or per task that stops frames (frames/s, or the share of the frames reaching it). Shows a buffer filling up or a detector whose rate changes.",
    sources: { stats: { accepts: ["task_stats"], default: "task_stats", label: "Statistics" },
               graph: { accepts: ["graph"], default: "graph", required: false, label: "Topology (task names)" } },
    props: { type: "object", properties: {
      show: { type: "string", enum: ["buffers", "stopped", "ratio"], default: "buffers", description: "buffers: fill of each buffer (%); stopped: frames stopped per second by each task; ratio: share of the frames reaching a task that it stopped (%)." },
      window: { type: "number", minimum: 5, maximum: 3600, default: 60, description: "Seconds shown." },
      log: { type: "boolean", default: false, description: "Logarithmic axis (stopped only)." } } },
    size: { w: 6, h: 4, minW: 3, minH: 3 },
  };

  start() { this.series = new Map(); this.names = {}; }

  onData(value, role) {
    if (role === "graph") {
      this.names = {};
      for (const t of (value && value.tasks) || []) this.names[`#${t.id}`] = `${t.module}.${t.name}`;
      return;
    }
    if (!value || !value.tasks) return;
    pushFlow(this.series, value, this.props.show || "buffers", performance.now() / 1000, this.props.window ?? 60);
    this.frame = value;
    this.requestRender();
  }

  draw(ctx, w, h, colors) {
    const mode = this.props.show || "buffers", win = this.props.window ?? 60, now = performance.now() / 1000;
    const dark = matchMedia("(prefers-color-scheme: dark)").matches && document.documentElement.dataset.theme !== "light";
    const list = [...this.series.values()].sort((a, b) => a.order - b.order);
    const color = s => s.order < SERIES.length ? SERIES[s.order][dark ? 1 : 0] : colors.muted;
    const legendH = list.length > 1 ? 18 : 0, box = { x: 50, y: 8 + legendH, w: w - 60, h: h - 30 - legendH };
    if (box.w < 30 || box.h < 20) return;
    if (!list.length) {
      ctx.fillStyle = colors.muted; ctx.font = "12px system-ui, sans-serif";
      ctx.fillText(mode === "buffers" ? "no buffer: not a pipeline" : "no task has stopped a frame", 12, 20);
      return;
    }
    const pct = mode !== "stopped", log = mode === "stopped" && this.props.log;
    let ymax = pct ? 100 : 1;
    if (!pct) for (const s of list) for (const p of s.points) ymax = Math.max(ymax, p.v);
    const yr = log ? [0, Math.log10(ymax * 1.2)] : [0, pct ? 100 : ymax * 1.1];
    const tr = d => log ? Math.log10(Math.max(d, 1)) : d;
    const { px, py } = drawAxes(ctx, box, [-win, 0], yr, colors, { xTicks: 6, yTicks: 4,
      xLabel: v => `${v} s`, yLabel: v => pct ? `${v} %` : formatSI(log ? 10 ** v : v) });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    ctx.lineWidth = 2; ctx.lineJoin = "round";
    for (const s of list) {
      ctx.strokeStyle = color(s);
      ctx.beginPath();
      s.points.forEach((p, i) => { const X = px(p.t - now), Y = py(tr(p.v)); i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
      ctx.stroke();
    }
    ctx.restore();
    // legend: one swatch per series, the label and its last value in text color
    ctx.font = "11px system-ui, sans-serif"; ctx.textBaseline = "middle"; ctx.textAlign = "left";
    let x = box.x;
    for (const s of list) {
      const last = s.points[s.points.length - 1].v;
      const text = `${this.names[s.key] || s.key} ${pct ? last.toFixed(0) + " %" : formatSI(last) + "/s"}`;
      if (list.length === 1) { ctx.fillStyle = colors.muted; ctx.fillText(text, box.x + 6, box.y + 10); break; }
      const tw = ctx.measureText(text).width;
      if (x + tw + 20 > w) break;
      ctx.fillStyle = color(s); ctx.fillRect(x, 6, 10, 3);
      ctx.fillStyle = colors.text; ctx.fillText(text, x + 14, 8);
      x += tw + 28;
    }
  }
}
registerWidget(FlowTrend);
