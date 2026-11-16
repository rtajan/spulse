import { Widget, registerWidget } from "../sdk/widget.js";
import { SUMMARY_ITEMS, summaryTiles } from "../sdk/summary.js";

const CSS = `
.sp-sum{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:8px;height:100%;box-sizing:border-box;align-content:start;overflow:auto}
.sp-sum .t{background:var(--sp-panel-2);border:1px solid var(--sp-line);border-radius:10px;padding:8px 12px;min-width:0}
.sp-sum .k{color:var(--sp-muted);font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.03em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sp-sum .v{font:600 20px/1.2 ui-monospace,Menlo,monospace;white-space:nowrap;margin-top:2px}
.sp-sum .g{height:6px;border-radius:3px;background:var(--sp-line);margin-top:6px;overflow:hidden}
.sp-sum .g i{display:block;height:100%;width:0}
`;

// 0 → green, 1 → red: the scale of the graph and of the top
function heat(t) {
  t = Math.max(0, Math.min(1, t || 0));
  const hue = t < 0.5 ? 150 - (150 - 45) * t * 2 : 45 - 40 * (t - 0.5) * 2;
  return `hsl(${hue.toFixed(0)},${(55 + 30 * t).toFixed(0)}%,${(45 + 8 * Math.sin(t * Math.PI)).toFixed(0)}%)`;
}

/** Figures of the whole sequence as tiles: uptime, frames, rates, time per frame, load, FIFO, socket memory. */
export class SequenceSummary extends Widget {
  static manifest = {
    type: "sequence-summary", label: "Résumé de la séquence", apiVersion: 1,
    description: "Durée de fonctionnement, trames traitées, débits, temps par trame, charge, FIFO, mémoire des sockets.",
    sources: {
      stats: { accepts: ["task_stats"], label: "Statistiques" },
      graph: { accepts: ["graph"], required: false, label: "Topologie (mémoire des sockets)" },
    },
    props: { type: "object", properties: {
      items: { type: "array", items: { type: "string", "x-choices": SUMMARY_ITEMS }, default: SUMMARY_ITEMS,
        description: "Tuiles affichées (rates : une tuile par débit déclaré). Ordre libre en JSON, \"rate:<nom>\" pour un seul débit." },
      labels: { type: "object", description: "Libellés à changer, par tuile : {\"fps\": \"Trames / s\", \"rate:crc_ok\": \"CRC OK\"}." },
      columns: { type: "integer", minimum: 0, maximum: 12, default: 0, description: "Tuiles par ligne (0 : selon la largeur)." } } },
    size: { w: 12, h: 2, minW: 2, minH: 2 },
  };

  onMount() {
    if (!document.getElementById("spulse-sum-css")) {
      const s = document.createElement("style");
      s.id = "spulse-sum-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.root = document.createElement("div");
    this.root.className = "sp-sum";
    if (this.props.columns > 0) this.root.style.gridTemplateColumns = `repeat(${this.props.columns}, minmax(0, 1fr))`;
    this.body.appendChild(this.root);
    this.tiles = new Map();
  }

  onData(value, role) {
    if (role === "stats") {
      if (this.last && value && value.time === this.last.time) return;
      this.prev = this.last;
      this.last = value;
    } else if (role === "graph") this.graph = value;
    this.requestRender();
  }

  render() {
    const tiles = summaryTiles(this.last, this.prev, this.graph, this.props.items || SUMMARY_ITEMS, this.props.labels || {});
    const keys = tiles.map(t => t.key).join("\n");
    if (keys !== this._keys) {   // build the tiles again only when the set changes
      this._keys = keys;
      this.root.replaceChildren();
      this.tiles.clear();
      for (const t of tiles) {
        const d = document.createElement("div");
        d.className = "t";
        d.innerHTML = '<div class="k"></div><div class="v"></div>' + (t.gauge !== undefined ? '<div class="g"><i></i></div>' : "");
        this.root.appendChild(d);
        this.tiles.set(t.key, d);
      }
    }
    for (const t of tiles) {
      const d = this.tiles.get(t.key);
      d.querySelector(".k").textContent = t.label;
      d.querySelector(".v").textContent = t.text;
      d.title = t.title || "";
      const g = d.querySelector(".g i");
      if (g) { g.style.width = (100 * Math.min(1, t.gauge)).toFixed(1) + "%"; g.style.background = heat(t.gauge); }
    }
  }
}
registerWidget(SequenceSummary);
