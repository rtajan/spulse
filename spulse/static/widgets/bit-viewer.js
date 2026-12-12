import { Widget, registerWidget } from "../sdk/widget.js";
import { REFRESH_PROP } from "./canvas-base.js";
import { toBits, fieldValue, fieldText } from "../sdk/bits-logic.js";

const CSS = `
.sp-bits{padding:6px 8px;font:12px ui-monospace,Menlo,monospace;height:100%;box-sizing:border-box;overflow:auto}
.sp-bits .info{color:var(--sp-muted);font:10px system-ui,sans-serif;margin-bottom:4px}
.sp-bits .grid{display:flex;flex-wrap:wrap;gap:1px 0;margin-bottom:6px}
.sp-bits .grid b{display:inline-block;width:1.15em;text-align:center;font-weight:500;border-radius:2px}
.sp-bits .grid b.gap{margin-left:.45em}
.sp-bits .grid b.f{background:color-mix(in srgb,var(--fc) 22%,transparent);color:var(--sp-text)}
.sp-bits .grid b.first{box-shadow:inset 2px 0 0 var(--fc)}
.sp-bits .grid .br{flex-basis:100%;height:0}
.sp-bits table{border-collapse:collapse;width:100%}
.sp-bits td{padding:2px 6px;border-top:1px solid var(--sp-line);white-space:nowrap}
.sp-bits td.n{color:var(--sp-muted);font-family:system-ui,sans-serif}
.sp-bits td.n i{display:inline-block;width:8px;height:8px;border-radius:2px;background:var(--fc);margin-right:6px}
.sp-bits td.v{text-align:right}
.sp-bits .hex{color:var(--sp-muted);word-break:break-all;margin-bottom:6px}
`;

// fixed order, never cycled: a field past the 8th takes the neutral color
const COLORS = ["#2a6fdb", "#e0832b", "#2f8f6f", "#c23b7a", "#7a5cd6", "#b08a1f", "#1f9bb0", "#c0392b"];

/** One frame of bits, grouped in rows, with named fields colored and decoded. */
export class BitViewer extends Widget {
  static manifest = {
    type: "bit-viewer", label: "Bit viewer", apiVersion: 1,
    description: "A frame of bits (0 / 1, or soft values compared with a threshold), in rows, with named fields colored and decoded in hex, decimal, binary or text: to debug a protocol.",
    accepts: ["vector"],
    props: { type: "object", properties: {
      threshold: { type: "number", default: 0.5, description: "A value above it is a 1 (0.5 for hard bits 0 / 1, 0 for soft bits whose sign is the bit)." },
      invert: { type: "boolean", default: false, description: "Swap 0 and 1 (soft bits whose positive values mean 0)." },
      bitsPerRow: { type: "integer", minimum: 8, maximum: 256, default: 64, description: "Bits per row." },
      group: { type: "integer", minimum: 0, maximum: 64, default: 8, description: "A small gap every this many bits (0: none)." },
      offset: { type: "integer", minimum: 0, default: 0, description: "First element of the frame shown." },
      length: { type: "integer", minimum: 0, default: 0, description: "Bits shown (0: up to the end of the frame)." },
      hex: { type: "boolean", default: true, description: "Write the whole frame in hexadecimal under the bits." },
      fields: { type: "array", default: [], description: "Named fields: {name, start, len, format: hex | dec | bin | char6 | ascii}. Positions count from offset.",
        items: { type: "object", properties: {
          name: { type: "string" }, start: { type: "integer", minimum: 0 }, len: { type: "integer", minimum: 1, maximum: 256 },
          format: { type: "string", enum: ["hex", "dec", "bin", "char6", "ascii"] } }, required: ["name", "start", "len"] } },
      refresh: REFRESH_PROP } },
    size: { w: 6, h: 6, minW: 3, minH: 3 },
  };

  onMount() {
    if (!document.getElementById("spulse-bits-css")) {
      const s = document.createElement("style");
      s.id = "spulse-bits-css";
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.box = document.createElement("div");
    this.box.className = "sp-bits";
    this.body.appendChild(this.box);
  }

  onData(frame) { this.throttled(frame, f => { this.frame = f; this.requestRender(); }); }

  render() {
    const f = this.frame;
    if (!f) { this.box.innerHTML = `<div class="info">${this.bindings.source ? "waiting for a frame…" : "no source"}</div>`; return; }
    const p = this.props, thr = p.threshold ?? 0.5, off = p.offset || 0;
    const end = p.length ? Math.min(f.n, off + p.length) : f.n;
    const bits = toBits(f.data, off, end, thr, !!p.invert);
    const fields = (p.fields || []).map((x, k) => ({ ...x, color: COLORS[k] || "#888" }));
    const owner = new Array(bits.length).fill(null);
    for (const x of fields) for (let i = x.start; i < x.start + x.len && i < bits.length; i++) owner[i] = x;
    const row = p.bitsPerRow || 64, grp = p.group ?? 8;
    let grid = "";
    for (let i = 0; i < bits.length; i++) {
      if (i && i % row === 0) grid += `<span class="br"></span>`;
      const o = owner[i], cls = [o ? "f" : "", o && o.start === i ? "first" : "", grp && i % row && i % grp === 0 ? "gap" : ""].filter(Boolean).join(" ");
      grid += `<b class="${cls}"${o ? ` style="--fc:${o.color}" title="${esc(o.name)} · bit ${i - o.start} of ${o.len}"` : ""}>${bits[i]}</b>`;
    }
    let hex = "";
    if (p.hex !== false) for (let i = 0; i < bits.length; i += 4) hex += Number(fieldValue(bits, i, Math.min(4, bits.length - i))).toString(16).toUpperCase();
    const rows = fields.map(x => `<tr><td class="n" style="--fc:${x.color}"><i></i>${esc(x.name)}</td><td class="n">${x.start}–${x.start + x.len - 1}</td>` +
      `<td class="v">${esc(fieldText(bits, x))}</td></tr>`).join("");
    this.box.innerHTML = `<div class="info">${bits.length} bits · frame #${f.frame}</div><div class="grid">${grid}</div>` +
      (hex ? `<div class="hex">${hex}</div>` : "") + (rows ? `<table>${rows}</table>` : "");
  }
}

function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

registerWidget(BitViewer);
