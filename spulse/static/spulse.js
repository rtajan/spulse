/*
 * ADS-B sequence monitor widgets.
 *
 *   <script src="http://<host>:8050/spulse.js"></script>
 *   <div id="graph" style="height:600px"></div>   (with the sliders of the controls; { controls: false } hides them)
 *   <div id="top"></div>
 *   <script>
 *     SPUlse.mountGraph(document.getElementById("graph"));
 *     SPUlse.mountTop(document.getElementById("top"));
 *   </script>
 *
 * The server defaults to the origin the script was loaded from; pass
 * { server: "http://host:port" } to override. Both mount functions return
 * an object with a destroy() method.
 */
(function (global) {
  "use strict";

  const SCRIPT_ORIGIN = (function () {
    try { return new URL(document.currentScript.src).origin; } catch (e) { return global.location.origin; }
  })();

  const CSS = `
.spulse{--bg:#f6f7f9;--panel:#ffffff;--panel-2:#f0f2f5;--line:#e2e5ea;--text:#1b1f24;--muted:#69717d;
  --accent:#2f6fde;--edge:#a9b1bc;--edge-hi:#2f6fde;--cluster:#eef1f6;--cluster-line:#d6dbe3;
  --shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08);
  font:13px/1.4 "Inter",system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--text);background:var(--bg);
  box-sizing:border-box;position:relative;}
.spulse *,.spulse *::before,.spulse *::after{box-sizing:inherit}
.spulse.dark{--bg:#0f1217;--panel:#171b22;--panel-2:#1d222b;--line:#2a313c;--text:#e6e9ee;--muted:#8a94a3;
  --accent:#6aa0ff;--edge:#4a5361;--edge-hi:#6aa0ff;--cluster:#141820;--cluster-line:#2a313c;
  --shadow:0 1px 2px rgba(0,0,0,.4)}
.spulse .mono{font-family:"JetBrains Mono","SF Mono",ui-monospace,Menlo,Consolas,monospace;font-variant-numeric:tabular-nums}
.spulse .bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:10px 14px;border-bottom:1px solid var(--line);background:var(--panel)}
.spulse .bar h2{font-size:14px;font-weight:600;margin:0 8px 0 0}
.spulse .pill{display:inline-flex;align-items:center;gap:6px;padding:2px 8px;border-radius:999px;background:var(--panel-2);color:var(--muted);font-size:12px}
.spulse .rates{display:inline-flex;gap:8px;flex-wrap:wrap}
.spulse .rates .pill b{color:var(--text);font-weight:600}
.spulse .dot{width:8px;height:8px;border-radius:50%;background:#9aa3ad}
.spulse .dot.on{background:#22a06b;box-shadow:0 0 0 3px rgba(34,160,107,.2)}
.spulse .dot.off{background:#d64545}
.spulse input[type=search]{font:inherit;padding:5px 9px;border-radius:8px;border:1px solid var(--line);background:var(--panel-2);color:var(--text);min-width:160px}
.spulse button{font:inherit;padding:5px 10px;border-radius:8px;border:1px solid var(--line);background:var(--panel-2);color:var(--text);cursor:pointer}
.spulse button:hover{border-color:var(--accent)}
.spulse .spacer{flex:1}
.spulse .legend{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:12px}
.spulse .scale{width:120px;height:8px;border-radius:4px;background:linear-gradient(90deg,hsl(150,55%,45%),hsl(45,90%,52%),hsl(5,80%,55%))}
.spulse .err{padding:8px 14px;color:#d64545;font-size:12px;display:none}
.spulse .ctrls{display:flex;align-items:center;gap:8px 28px;flex-wrap:wrap;padding:8px 14px;border-bottom:1px solid var(--line);background:var(--panel)}
.spulse .knob{display:flex;align-items:center;gap:10px;font-size:12px}
.spulse .knob .k{color:var(--muted);font-weight:600;white-space:nowrap}
.spulse .knob .hint{color:var(--muted);font-size:11px;white-space:nowrap}
.spulse .knob input[type=range]{width:170px;margin:0;accent-color:var(--accent);cursor:pointer}
.spulse .knob .val{min-width:62px;text-align:right;white-space:nowrap}
.spulse .knob.busy .val{color:var(--accent)}
.spulse .knob.failed .val,.spulse .knob.failed .hint{color:#d64545}

/* graph */
.spulse.graph{display:flex;flex-direction:column;height:100%;min-height:320px;overflow:hidden}
.spulse.nobar{position:relative}
.spulse.nobar .help{display:none}
.spulse.nobar > .bar{position:absolute;left:10px;bottom:10px;z-index:3;padding:4px 10px;gap:8px;border:1px solid var(--line);border-radius:10px;
  font-size:11px;pointer-events:none;max-width:calc(100% - 20px);opacity:.92}
.spulse .tools{position:absolute;right:26px;bottom:10px;z-index:3;display:flex;gap:6px;align-items:center}
.spulse .tools input{width:130px}
.spulse .canvas{flex:1;position:relative;overflow:hidden;cursor:grab;touch-action:none}
.spulse .canvas.dragging{cursor:grabbing}
.spulse svg{display:block;width:100%;height:100%}
.spulse .edge path.line{fill:none;stroke:var(--ec,var(--edge));stroke-width:var(--w,1.4);stroke-linecap:round}
.spulse .edge text.casetag{fill:#7a52c7;font-size:11px;font-weight:600;font-family:ui-monospace,Menlo,monospace;pointer-events:none}
.spulse .edge.ctrl path.line{stroke-dasharray:5 4}
.spulse .edge text{fill:var(--muted);font-size:10px;display:none}
.spulse .edge path.hit{fill:none;stroke:transparent;stroke-width:12;pointer-events:stroke;cursor:help}
.spulse .edge:hover path.line{stroke:var(--edge-hi)}
.spulse .edge:hover text{display:block;fill:var(--text)}
.spulse .tip td.r{text-align:right;padding-left:10px}
.spulse.sockets .edge text{display:block}
.spulse .node .card{fill:var(--panel);stroke:var(--line);stroke-width:1}
.spulse .node rect.stack{fill:var(--panel-2);stroke:var(--line);stroke-width:1}
.spulse .node .count{fill:var(--accent);font-weight:700}
.spulse .seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.spulse .seg button{border:0;border-radius:0;background:var(--panel-2);color:var(--muted)}
.spulse .seg button+button{border-left:1px solid var(--line)}
.spulse .seg button.on{background:var(--accent);color:#fff}
.spulse .node .title{font-weight:600;font-size:12.5px;fill:var(--text)}
.spulse .node .sub{font-size:11px;fill:var(--muted)}
.spulse .node .dur{font-size:11px;fill:var(--text);text-anchor:end}
.spulse .node .track{fill:var(--panel-2)}
.spulse .node .port{fill:var(--edge);stroke:var(--panel);stroke-width:1.5}
.spulse .node.hi .port{fill:var(--edge-hi)}
.spulse .node{cursor:pointer}
.spulse .node:hover .card{stroke:var(--accent)}
.spulse .cluster rect{fill:var(--cluster);stroke:var(--cluster-line);stroke-dasharray:4 4}
.spulse .cluster text{fill:var(--muted);font-size:11px;font-weight:600;letter-spacing:.02em;text-transform:uppercase}
/* control flow blocks (opts.structures): loops, conditions and their branches */
.spulse .cluster.block rect{fill:color-mix(in srgb,var(--blk) 7%,var(--cluster));stroke:var(--blk);stroke-dasharray:none;stroke-width:1.4}
.spulse .cluster.block text{fill:var(--blk);text-transform:none;font-size:12px;letter-spacing:0}
.spulse .cluster.block.for,.spulse .cluster.block.while{--blk:#b07a1f}
.spulse .cluster.block.if,.spulse .cluster.block.switch{--blk:#7a52c7}
.spulse .cluster.block.path{--blk:var(--muted)}
/* pipeline stages (g.pipeline, see spulse/pipeline.py): a block per stage; the links through a buffer are dashed */
.spulse .cluster.block.stage{--blk:#2f8f6f}
.spulse .cluster.block.stage rect{fill:color-mix(in srgb,var(--blk) 5%,var(--cluster));stroke-width:1.6}
.spulse .edge.buffer path.line{stroke-dasharray:7 4}
.spulse .edge.buffer text.buftag{display:block;fill:#2f8f6f;font-size:10.5px;font-weight:600}
.spulse .edge.buffer rect.buftrack{fill:var(--panel-2);stroke:none}
.spulse .edge.buffer rect.buffill{stroke:none;transition:width .4s}
.spulse .node text.stopped{fill:#c0392b;font-size:10.5px;font-weight:600;display:none}
.spulse .node.stopping text.stopped{display:block}
.spulse .cluster.block.path rect{fill:transparent;stroke-dasharray:3 3;stroke-width:1}
.spulse .cluster.block.path text{font-size:10.5px;font-weight:500}
.spulse .node.glyph .dec{font-size:14px;font-weight:700;fill:#b07a1f}
.spulse .node.glyph.decision .card{fill:color-mix(in srgb,#b07a1f 16%,var(--panel));stroke:#b07a1f}
.spulse .node.glyph.tag .card{fill:var(--panel);stroke:var(--muted);stroke-width:1.4}
.spulse .node.glyph.tag.const .card{fill:color-mix(in srgb,#d9822b 12%,var(--panel));stroke:#d9822b}
.spulse .node.glyph.tag.incr .card{fill:var(--panel);stroke:var(--muted)}
.spulse .node.glyph.tag.slice .card{fill:color-mix(in srgb,#2f9e8f 12%,var(--panel));stroke:#2f9e8f}
.spulse .node.glyph.tag .tagtxt{fill:var(--text);font-size:11.5px;font-family:ui-monospace,Menlo,monospace}
.spulse .node.glyph.op .card{fill:var(--panel);stroke:var(--muted);stroke-width:1.6}
.spulse .node.glyph.op .opsym{fill:var(--text);font-size:17px;font-weight:600;font-family:ui-monospace,Menlo,monospace}
.spulse .node.glyph.op .opsym.small{font-size:10.5px;font-weight:500}
.spulse .node.glyph .card{fill:color-mix(in srgb,#7a52c7 16%,var(--panel));stroke:#7a52c7;stroke-width:1.4}
.spulse .cluster.block .loopback{stroke:var(--blk);stroke-width:1.4;stroke-dasharray:4 3}
.spulse.focus .node{opacity:.25}
.spulse.focus .edge{opacity:.12}
.spulse.focus .node.hi,.spulse.focus .edge.hi{opacity:1}
.spulse .node.sel .card{stroke:var(--accent);stroke-width:2}
.spulse .edge.hi path.line{stroke:var(--edge-hi);stroke-width:calc(var(--w,1.4) + .6);stroke-dasharray:6 6;animation:spulse-flow .8s linear infinite}
.spulse .edge.hi text{display:block;fill:var(--text)}
.spulse .node.match .card{stroke:var(--accent);stroke-width:2}
.spulse.lod .edge text,.spulse.lod .node text,.spulse.lod .node .track,.spulse.lod .node .heat{display:none}
.spulse svg .node.glyph.heated .card{fill:color-mix(in srgb,var(--heat) 60%,var(--panel))}
.spulse.lod .node .card,.spulse.lod .node rect.stack{fill:var(--heat,var(--panel));stroke:var(--line)}
.spulse.lod .node.match .card,.spulse.lod .node.sel .card{stroke:var(--text);stroke-width:6}
@keyframes spulse-flow{to{stroke-dashoffset:-12}}
.spulse .tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:10px;
  box-shadow:0 8px 24px rgba(0,0,0,.18);padding:10px 12px;min-width:220px;max-width:380px;font-size:12px;display:none;z-index:5}
.spulse .tip h3{margin:0 0 2px;font-size:13px}
.spulse .tip .k{color:var(--muted)}
/* probes: begin */.spulse .probe{cursor:pointer;outline:none}
.spulse .probe circle.pb{fill:var(--panel);stroke:var(--muted);stroke-width:1.5}
.spulse .probe circle.pd{fill:var(--muted)}
.spulse .probe line.pw{stroke:var(--muted);stroke-width:1.5}
.spulse .probe:hover line.pw,.spulse .probe.on line.pw{stroke:var(--accent)}
.spulse .probe circle.pr{fill:none;stroke:var(--accent);stroke-width:1.5;opacity:0;transform-box:fill-box;transform-origin:center}
.spulse .probe:hover circle.pb,.spulse .probe:focus-visible circle.pb{stroke:var(--accent)}
.spulse .probe.on circle.pb{fill:var(--accent);stroke:var(--accent)}
.spulse .probe.on circle.pd{fill:#fff}
.spulse .probe.on circle.pr{animation:spulse-pulse 1.6s ease-out infinite}
.spulse .probe.auto:not(.on):not(:hover):not(:focus-visible){opacity:.4}
.spulse .probe.auto circle.pb,.spulse .probe.auto circle.pr{r:5}
@keyframes spulse-pulse{0%{opacity:.8;transform:scale(1)}100%{opacity:0;transform:scale(2.2)}}/* probes: end */
/* debug: begin */.spulse .node.dbg-next .card{stroke:var(--accent);stroke-width:2.5;stroke-dasharray:6 4}
.spulse .node.dbg-last .card{stroke:var(--accent);stroke-width:2.5}
.spulse .dbg-tag{font:600 10px system-ui,sans-serif;fill:var(--accent)}
.spulse .dbg-bp{fill:#d33;stroke:var(--card,#fff);stroke-width:1.5}.spulse .dbg-bp.off{fill:var(--card,#fff);stroke:#d33}.spulse .dbg-bp.cond{r:5}.spulse .dbg-bp.hit{filter:drop-shadow(0 0 4px #d33)}
.spulse .node.dbg-hit .card{stroke:#d33;stroke-width:2.5}/* debug: end */
.spulse .tip table{border-collapse:collapse;width:100%;margin-top:6px}
.spulse .tip td{padding:1px 0}
.spulse .tip td:last-child{text-align:right}
.spulse .tip table.socks{margin:8px 0 4px;border-top:1px solid var(--line)}
.spulse .tip .socks td.sh{font-family:"Inter",system-ui,sans-serif;font-weight:600;text-align:left;padding-top:6px}
.spulse .help{position:absolute;left:12px;bottom:10px;color:var(--muted);font-size:11px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:6px 9px;max-width:calc(100% - 24px)}

/* top */
.spulse.top{border-radius:inherit}
.spulse .meters{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;padding:12px 14px}
.spulse .meter{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px;box-shadow:var(--shadow)}
.spulse .meter .k{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.04em}
.spulse .meter .v{font-size:20px;font-weight:600;margin-top:2px}
.spulse .meter .gauge{height:6px;border-radius:3px;background:var(--panel-2);margin-top:8px;overflow:hidden}
.spulse .meter .gauge i{display:block;height:100%;width:0;border-radius:3px;transition:width .4s,background .4s}
.spulse .tablewrap{overflow-x:auto;padding:0 14px 14px}
.spulse table.procs{table-layout:fixed;width:100%;border-collapse:separate;border-spacing:0;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:12.5px}
.spulse table.procs th{position:sticky;top:0;text-align:left;font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.04em;
  color:var(--muted);background:var(--panel-2);padding:8px 10px;border-bottom:1px solid var(--line);cursor:pointer;user-select:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spulse table.procs th .rz{position:absolute;top:0;right:0;width:7px;height:100%;cursor:col-resize;touch-action:none}
.spulse table.procs th .rz:hover,.spulse table.procs th .rz.on{background:color-mix(in srgb,var(--accent) 45%,transparent)}
.spulse table.procs th{position:sticky}
.spulse .colmenu{position:fixed;z-index:60;min-width:170px;padding:4px;border-radius:8px;background:var(--panel);color:var(--text);border:1px solid var(--line);box-shadow:0 8px 24px rgba(0,0,0,.25);font-size:12.5px}
.spulse .colmenu label{display:flex;gap:8px;align-items:center;padding:4px 8px;border-radius:6px;cursor:pointer}
.spulse .colmenu label:hover{background:var(--panel-2)}
.spulse table.procs th.num,.spulse table.procs td.num{text-align:right}
.spulse table.procs th.sorted{color:var(--accent)}
.spulse table.procs th.sorted::after{content:" ▾"}
.spulse table.procs th.sorted.asc::after{content:" ▴"}
.spulse table.procs td{padding:6px 10px;border-bottom:1px solid var(--line);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spulse table.procs tr:last-child td{border-bottom:none}
.spulse table.procs tbody tr:hover td{background:var(--panel-2)}
.spulse table.procs tr.idle td{color:var(--muted)}
.spulse td .cls{color:var(--muted);font-size:11px;margin-left:6px}
.spulse table.procs tr.group{cursor:pointer}
.spulse table.procs tr.group td{font-weight:600}
.spulse table.procs tr.child td{background:var(--panel-2)}
.spulse table.procs tr.child td.module{padding-left:26px}
.spulse td .caret{display:inline-block;width:14px;color:var(--muted)}
.spulse td .count{color:var(--accent);font-weight:700}
.spulse td .indent{display:inline-block;width:10px}
.spulse table.procs tr.part td{background:var(--panel-2);color:var(--muted);font-size:11px;padding:7px 10px}
.spulse table.procs tr.part td b{color:var(--text);font-size:12px;text-transform:uppercase;letter-spacing:.04em;margin-right:6px}
.spulse table.procs tr.part:hover td{background:var(--panel-2)}
.spulse td.share{width:24%;min-width:150px}
.spulse .sharebar{display:flex;align-items:center;gap:8px}
.spulse .sharebar .t{flex:1;height:8px;border-radius:4px;background:var(--panel-2);overflow:hidden}
.spulse .sharebar .t i{display:block;height:100%;border-radius:4px;transition:width .4s}
.spulse .sharebar span{width:48px;text-align:right}
`;

  function injectCss() {
    if (document.getElementById("spulse-css")) return;
    const s = document.createElement("style");
    s.id = "spulse-css";
    s.textContent = CSS;
    document.head.appendChild(s);
  }

  function applyTheme(root, theme) {
    const mq = global.matchMedia ? global.matchMedia("(prefers-color-scheme: dark)") : null;
    const set = () => root.classList.toggle("dark", theme === "dark" || (theme !== "light" && mq && mq.matches));
    set();
    if (mq && mq.addEventListener) mq.addEventListener("change", set);
    return () => mq && mq.removeEventListener && mq.removeEventListener("change", set);
  }

  function formatDuration(s) {
    if (s == null || !isFinite(s)) return "–";
    if (s < 1e-6) return (s * 1e9).toFixed(0) + " ns";
    if (s < 1e-3) return (s * 1e6).toFixed(s < 1e-5 ? 2 : 1) + " µs";
    if (s < 1) return (s * 1e3).toFixed(2) + " ms";
    return s.toFixed(2) + " s";
  }
  function formatCount(n) { return Math.round(n).toLocaleString("en-US"); }
  function formatBytes(b) {
    if (b == null || !isFinite(b)) return "–";
    if (b < 1024) return b + " B";
    if (b < 1024 * 1024) return (b / 1024).toFixed(1) + " KiB";
    if (b < 1024 * 1024 * 1024) return (b / 1024 / 1024).toFixed(2) + " MiB";
    return (b / 1024 / 1024 / 1024).toFixed(2) + " GiB";
  }
  function formatRate(r) { return r >= 100 ? formatCount(r) : r.toFixed(1); }
  function formatUptime(s) {
    s = Math.floor(s || 0);
    const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = s % 60;
    return (h ? h + ":" : "") + String(m).padStart(h ? 2 : 1, "0") + ":" + String(sec).padStart(2, "0");
  }
  // 0 → cool green, 1 → hot red (same scale as the legend)
  function heat(t) {
    t = Math.max(0, Math.min(1, t || 0));
    const hue = t < 0.5 ? 150 - (150 - 45) * t * 2 : 45 - 40 * (t - 0.5) * 2;
    return `hsl(${hue.toFixed(0)},${(55 + 30 * t).toFixed(0)}%,${(45 + 8 * Math.sin(t * Math.PI)).toFixed(0)}%)`;
  }
  const CATEGORY = ["#3b82f6", "#a855f7", "#14b8a6", "#f59e0b", "#ec4899", "#22c55e", "#ef4444", "#6366f1", "#0ea5e9", "#84cc16"];
  function categoryColor(cls) {
    const base = cls.replace(/<.*$/, "");
    let h = 0;
    for (const c of base) h = (h * 31 + c.charCodeAt(0)) >>> 0;
    return CATEGORY[h % CATEGORY.length];
  }
  // Operators drawn as symbols (opts.operators): "Binaryop<add>" is a circle holding a +.
  const OP_SYMBOLS = {
    add: "+", sub: "−", mul: "×", div: "÷", mod: "%", and: "&", or: "|", xor: "⊕", lshift: "≪", rshift: "≫",
    eq: "==", ne: "≠", lt: "<", le: "≤", gt: ">", ge: "≥",
    neg: "−x", not: "¬", abs: "|x|", sqrt: "√", conj: "z*", inv: "1/x", exp: "eˣ", log: "ln",
  };
  const OP_RE = /^(?:Binary|Unary)[_ ]?op(?:erator)?\s*<\s*([A-Za-z0-9_]+)/i;
  /** The symbol of the operator a module class stands for ("Binaryop<add>" -> "+"), or null when it is not one. */
  function operatorSymbol(cls) {
    const m = OP_RE.exec(cls || "");
    if (!m) return null;
    const name = m[1].toLowerCase();
    return OP_SYMBOLS[name] || name.slice(0, 4);
  }
  // Color of a link by the type of the data it carries.
  const DTYPE_COLORS = {
    float32: "#1a9aa6", float64: "#0e6f7a", float16: "#5bbfc7",
    int8: "#e8a24a", int16: "#e0903a", int32: "#d9822b", int64: "#b3631a",
    uint8: "#7cc38a", uint16: "#5fb072", uint32: "#3f9d5a", uint64: "#2b7a43",
    complex64: "#9b6be0", complex128: "#7345b8", bool: "#c9568c",
  };
  function dtypeColor(dtype) {
    if (!dtype) return null;
    if (DTYPE_COLORS[dtype]) return DTYPE_COLORS[dtype];
    let h = 0;
    for (const c of dtype) h = (h * 31 + c.charCodeAt(0)) >>> 0;
    return `hsl(${h % 360} 55% 48%)`;
  }
  // ["data0", ..., "data9", "out"] → ["data[0–9]", "out"]
  function compactNames(names) {
    const groups = new Map();
    for (const n of names) {
      const m = /^(.*?)(\d+)$/.exec(n);
      const key = m ? m[1] : n;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(m ? +m[2] : null);
    }
    const out = [];
    for (const [key, idx] of groups) {
      if (idx.length > 2 && idx.every(i => i !== null)) out.push(`${key}[${Math.min(...idx)}–${Math.max(...idx)}]`);
      else for (const i of idx) out.push(i === null ? key : key + i);
    }
    return out;
  }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function el(tag, attrs, html) {
    const e = document.createElement(tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (html != null) e.innerHTML = html;
    return e;
  }
  const SVGNS = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, parent) {
    const e = document.createElementNS(SVGNS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  async function fetchJSON(url) {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(r.status + " " + r.statusText);
    return r.json();
  }

  function poller(url, period, onData, onError) {
    let timer = null, stopped = false;
    async function tick() {
      try { onData(await fetchJSON(url)); } catch (e) { onError(e); }
      if (!stopped) timer = setTimeout(tick, period * 1000);
    }
    tick();
    return () => { stopped = true; clearTimeout(timer); };
  }

  /*
   * Stats of the tasks, pushed over the WebSocket when the server has one (source
   * "task_stats"), polled over HTTP otherwise and while the socket is down.
   * Returns a function stopping everything.
   */
  function watchStats(server, period, onData, onError) {
    let stopped = false, stopPoll = null, ws = null, retry = null;
    const startPoll = () => { if (!stopPoll) stopPoll = poller(server + "/api/stats", period, onData, onError); };
    async function connect() {
      let port = null, same = false;
      try { const info = await fetchJSON(server + "/api/info"); port = info.ws_port; same = !!info.ws_same_port; } catch (e) { /* older server */ }
      if (stopped) return;
      if (!port || !global.WebSocket) { startPoll(); return; }
      const u = new URL(server);
      try { ws = new WebSocket((u.protocol === "https:" ? "wss://" : "ws://") + (same ? u.host + "/ws" : u.hostname + ":" + port)); }
      catch (e) { startPoll(); return; }
      ws.onopen = () => {
        if (stopPoll) { stopPoll(); stopPoll = null; }
        ws.send(JSON.stringify({ op: "subscribe", sources: ["task_stats"] }));
      };
      ws.onmessage = ev => {
        let m; try { m = JSON.parse(ev.data); } catch (e) { return; }
        if (m.op === "data" && m.source === "task_stats") onData(m.data);
      };
      ws.onclose = () => {
        if (stopped) return;
        startPoll();  // keep the page alive while reconnecting
        retry = setTimeout(connect, 3000);
      };
    }
    connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      if (stopPoll) stopPoll();
      if (ws) ws.close();
    };
  }

  /* Where a view gets its data: the server by default; a widget passes its own `opts.feed`. */
  function feedOf(opts) {
    return opts.feed || {
      graph: () => fetchJSON(opts.server + "/api/graph"),
      stats: (period, onData, onError) => watchStats(opts.server, period, onData, onError),
    };
  }

  async function postJSON(url, payload) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    const data = await r.json().catch(() => null);
    if (!r.ok) {
      // the monitor answers { error }, a proxy in front of it may answer something else
      const why = data && (data.error || (typeof data.detail === "string" && data.detail));
      throw new Error(why || r.status + " " + r.statusText);
    }
    return data;
  }

  /*
   * Sliders for the controls declared by the server (SequenceMonitor.add_control).
   * sync(list) takes the controls of a stats sample: sliders follow the changes made
   * from other pages. A "live" control is sent while its slider moves, the others once
   * it is released.
   *
   * What the user sets always wins over what the server reports: a slider is never
   * moved by sync() while it is held, while a request is pending, nor during the
   * HOLD_MS that follow (a stats sample may be older than the last request). Nothing
   * relies on the order or on the presence of the input / change events, which differ
   * between browsers: the value is also sent when the pointer is released.
   */
  const HOLD_MS = 2500;
  function controlsPanel(server) {
    const node = el("div", { class: "ctrls" });
    node.style.display = "none";
    let items = {}, shape = "", unbind = () => {};
    const shapeOf = list => list.map(c => [c.name, c.label, c.unit, c.min, c.max, c.step, c.live, c.hint].join("|")).join(";");

    function build(list) {
      unbind();
      node.innerHTML = "";
      items = {};
      const releases = [];
      for (const c of list) {
        const decimals = (String(c.step).split(".")[1] || "").length;
        const row = el("div", { class: "knob" }, `<span class="k">${esc(c.label)}</span>`);
        const input = el("input", { type: "range", min: c.min, max: c.max, step: c.step || "any", "aria-label": c.label });
        const out = el("span", { class: "val mono" });
        const note = el("span", { class: "hint" }, esc(c.hint || ""));
        row.append(input, out, note);
        node.appendChild(row);
        // sent: last value handed to the server; touched: time of the last user action
        const it = { held: false, sending: false, queued: null, sent: +c.value, touched: 0 };
        const show = v => { out.textContent = (+v).toFixed(decimals) + (c.unit ? " " + c.unit : ""); };
        it.set = v => { input.value = v; show(v); it.sent = +v; };
        it.free = () => !it.held && !it.sending && it.queued == null && Date.now() - it.touched > HOLD_MS;
        const settle = () => row.classList.toggle("busy", it.held || it.sending);
        const fail = msg => {
          row.classList.toggle("failed", !!msg);
          note.textContent = msg ? "not applied: " + msg : (c.hint || "");
        };
        // one request at a time; while it is pending only the latest value is kept
        const send = async v => {
          if (it.sending) { it.queued = v; return; }
          it.sending = true; it.sent = v; settle();
          try {
            const res = await postJSON(server + "/api/controls", { name: c.name, value: v });
            fail("");
            // the server may have aligned the value on its step: show it once the slider is at rest
            const now = (res || []).find(x => x.name === c.name);
            if (now && !it.held && it.queued == null && +input.value === v) it.set(now.value);
          } catch (e) {
            fail(e.message);
            it.touched = 0;  // let the next sample put the slider back on the value really applied
          }
          it.sending = false;
          const next = it.queued;
          it.queued = null;
          if (next != null && next !== it.sent) send(next); else settle();
        };
        const commit = () => { if (+input.value !== it.sent) send(+input.value); };
        const touch = () => { it.touched = Date.now(); show(input.value); };
        input.addEventListener("pointerdown", () => { it.held = true; it.touched = Date.now(); settle(); });
        input.addEventListener("input", () => { touch(); if (c.live) commit(); });
        input.addEventListener("change", () => { touch(); commit(); });
        releases.push(() => {
          if (!it.held) return;
          it.held = false; touch(); commit(); settle();
        });
        it.set(c.value);
        items[c.name] = it;
      }
      // released anywhere, even outside the slider or the window
      // (blur: of the window only, the capture phase also sees the ones of the elements)
      const release = e => { if (e.type !== "blur" || e.target === global) releases.forEach(f => f()); };
      const events = ["pointerup", "pointercancel", "mouseup", "touchend", "blur"];
      events.forEach(ev => global.addEventListener(ev, release, true));
      unbind = () => events.forEach(ev => global.removeEventListener(ev, release, true));
      node.style.display = list.length ? "" : "none";
    }

    return {
      node,
      sync(list) {
        if (!list) return;
        list = list.filter(c => c.name !== "structures");   // set from the gear of the graph widget, not from here
        const sh = shapeOf(list);
        if (sh !== shape) { shape = sh; build(list); return; }
        for (const c of list) {
          const it = items[c.name];
          if (it && it.free() && +c.value !== it.sent) it.set(c.value);
        }
      },
      destroy() { unbind(); },
    };
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src; s.onload = resolve; s.onerror = () => reject(new Error("cannot load " + src));
      document.head.appendChild(s);
    });
  }

/* run-state: begin */
  // With SequenceMonitor.add_run_control the sample carries `state` ("running", "paused", "stopped").
  function runLabel(snap) { return snap.state || (snap.running ? "running" : "stopped"); }
  function runDot(snap) { return snap.state === "paused" ? null : snap.running; }
/* run-state: end */

  function statusPill(root) {
    const pill = el("span", { class: "pill" }, '<i class="dot"></i><span>connecting…</span>');
    return {
      node: pill,
      set(running, text) {
        pill.querySelector(".dot").className = "dot " + (running === null ? "" : running ? "on" : "off");
        pill.querySelector("span").textContent = text;
      },
    };
  }

  /*
   * Stats of several identical tasks. Calls are averaged per task; durations are
   * either summed (how = "sum": the tasks run one after the other on the same
   * thread, so this is the time the whole group costs per frame) or averaged per
   * task (how = "mean", with the overall min / max). The share of time is summed.
   */
  function aggregateStats(sts, how) {
    sts = sts.filter(Boolean);
    if (!sts.length) return null;
    const active = sts.filter(st => st.n_calls);
    const sum = f => active.reduce((a, st) => a + st[f], 0);
    const mean = f => active.length ? sum(f) / active.length : 0;
    const extreme = (f, pick) => active.length ? pick(...active.map(st => st[f])) : 0;
    const summed = how !== "mean";
    return {
      n_calls: mean("n_calls"),
      calls_per_sec: mean("calls_per_sec"),
      avg_duration: summed ? sum("avg_duration") : mean("avg_duration"),
      avg_duration_total: summed ? sum("avg_duration_total") : mean("avg_duration_total"),
      min_duration: summed ? sum("min_duration") : extreme("min_duration", Math.min),
      max_duration: summed ? sum("max_duration") : extreme("max_duration", Math.max),
      share: sts.reduce((a, st) => a + st.share, 0),
      part: sts[0].part || 0,
      // frames the tasks stopped (processing aborted): summed, and their share of the frames that reached them
      stopped_per_sec: sts.reduce((a, st) => a + (st.stopped_per_sec || 0), 0),
      stopped_ratio: Math.max(0, ...sts.map(st => st.stopped_ratio || 0)),
    };
  }

  // Parts of a snapshot: part 0 is the processing, the others are isolated modules (e.g. a threaded radio).
  function snapshotParts(snap) {
    return snap.parts || [{ name: "Processing", isolated: false, total_duration: snap.total_duration, thread_share: 1, fifo: null }];
  }
  function fifoText(fifo) {
    return `${formatCount(fifo.level)} / ${formatCount(fifo.capacity)}`;
  }

  function getStoredMode(key) {
    try { return localStorage.getItem(key) !== "detail"; } catch (e) { return true; }
  }
  function storeMode(key, compact) {
    try { localStorage.setItem(key, compact ? "compact" : "detail"); } catch (e) { /* private mode */ }
  }

  // How collapsed groups reduce their durations; one choice shared by both views.
  function getStoredAgg() {
    try { return localStorage.getItem("spulse-agg") === "mean" ? "mean" : "sum"; } catch (e) { return "sum"; }
  }
  function storeAgg(how) {
    try { localStorage.setItem("spulse-agg", how); } catch (e) { /* private mode */ }
  }

  // Segmented buttons: options = [{ value, label, title }]; set(value) highlights one.
  function segSwitch(options, onChange) {
    const seg = el("span", { class: "seg", role: "group" });
    const btns = options.map(o => {
      const b = el("button", { title: o.title }, o.label);
      b.addEventListener("click", () => onChange(o.value));
      seg.appendChild(b);
      return b;
    });
    return {
      node: seg,
      set(value) { btns.forEach((b, i) => b.classList.toggle("on", options[i].value === value)); },
    };
  }

  function modeSwitch(onChange) {
    return segSwitch([
      { value: true, label: "Compact", title: "Group identical tasks of parallel branches" },
      { value: false, label: "Detailed", title: "One row / box per task" },
    ], onChange);
  }

  function aggSwitch(onChange) {
    return segSwitch([
      { value: "sum", label: "Σ", title: "Groups: summed durations (cost of the group per frame, the tasks run on the same thread)" },
      { value: "mean", label: "x̄", title: "Groups: mean durations per task, min / max over all of them" },
    ], onChange);
  }

  // ---------------------------------------------------------------- top view

  const COLUMNS = [
    { key: "id", label: "ID", num: true, width: 64 },
    { key: "module", label: "Module", width: 210 },
    { key: "name", label: "Task", width: 150 },
    { key: "n_calls", label: "Calls", num: true, width: 90 },
    { key: "calls_per_sec", label: "Calls/s", num: true, width: 90 },
    { key: "avg_duration", label: "Avg", num: true, width: 84, title: "Average duration over the last sampling window" },
    { key: "min_duration", label: "Min", num: true, width: 84, title: "Minimum duration since the start" },
    { key: "max_duration", label: "Max", num: true, width: 84, title: "Maximum duration since the start" },
    { key: "share", label: "% of time", width: 190 },
  ];

  /** Ids of the tasks the graph widget does not draw: the tasks of the taps (they are probes) and the Switcher / Iterator of the control flow blocks. */
  function tasksNotDrawn(g) {
    const ids = new Set((g.probes || []).map(p => p.tap_task));
    for (const id of (g.structures && g.structures.hidden) || []) ids.add(id);
    return ids;
  }

  function mountTop(container, opts) {
    opts = Object.assign({ server: SCRIPT_ORIGIN, theme: "auto", title: "Sequence tasks", mode: null, aggregate: null }, opts);
    const feed = feedOf(opts);
    let compact = opts.mode ? opts.mode !== "detail" : getStoredMode("spulse-top-mode");
    let agg = opts.aggregate ? (opts.aggregate === "mean" ? "mean" : "sum") : getStoredAgg();
    injectCss();
    const root = el("div", { class: "spulse top" });
    container.appendChild(root);
    const untheme = applyTheme(root, opts.theme);

    const bar = el("div", { class: "bar" });
    bar.appendChild(el("h2", {}, esc(opts.title)));
    const status = statusPill(root);
    bar.appendChild(status.node);
    bar.appendChild(el("span", { class: "spacer" }));
    const aggs = aggSwitch(how => { agg = how; storeAgg(how); aggs.set(how); render(); });
    aggs.set(agg);
    const modes = modeSwitch(c => {
      compact = c; storeMode("spulse-top-mode", c); modes.set(c); render();
    });
    modes.set(compact);
    bar.append(aggs.node, modes.node);
    const search = el("input", { type: "search", placeholder: "Filter (module, task, id)…" });
    bar.appendChild(search);
    root.appendChild(bar);
    const err = el("div", { class: "err" });
    root.appendChild(err);

    const meters = el("div", { class: "meters" });
    const meterDefs = [
      { key: "uptime", label: "Uptime" },
      { key: "frames", label: "Frames processed" },
      { key: "fps", label: "Frames / s" },
      { key: "perframe", label: "Sequence time / frame" },
      { key: "load", label: "Processing load", gauge: true },
      { key: "fifo", label: "Radio FIFO (frames)", gauge: true, hidden: true },
      { key: "mem", label: "Socket memory" },
    ];
    const meterEls = {};
    for (const m of meterDefs) {
      const d = el("div", { class: "meter" }, `<div class="k">${m.label}</div><div class="v mono">–</div>` +
        (m.gauge ? '<div class="gauge"><i></i></div>' : ""));
      if (m.hidden) d.style.display = "none";
      meters.appendChild(d);
      meterEls[m.key] = d;
    }
    root.appendChild(meters);
    if (opts.summary === false) meters.style.display = "none";  // the dashboard shows them in the sequence-summary widget
    // One meter per rate declared by the server (SequenceMonitor.add_rate), after the fixed ones.
    let rateNames = "";
    function setRates(rates) {
      const names = rates.map(r => r.name).join("\n");
      if (names !== rateNames) {
        rateNames = names;
        meters.querySelectorAll(".meter.rate").forEach(d => d.remove());
        for (const r of rates) {
          const d = el("div", { class: "meter rate" }, `<div class="k">${esc(r.label)} / s</div><div class="v mono">–</div>`);
          meters.insertBefore(d, meterEls.perframe);
          meterEls["rate:" + r.name] = d;
        }
      }
      for (const r of rates) {
        setMeter("rate:" + r.name, formatRate(r.per_sec));
        meterEls["rate:" + r.name].title = `${formatCount(r.total)} since the start`;
      }
    }

    const wrap = el("div", { class: "tablewrap" });
    const table = el("table", { class: "procs" });
    // Columns: the ones to show (opts.columns, else all), their widths in pixels (opts.widths), resized by dragging the edge
    // of a header; a right click on a header chooses the columns. Changes go to opts.onProps, so the page can keep them.
    const keysOf = list => COLUMNS.map(c => c.key).filter(k => Array.isArray(list) && list.includes(k));
    let shownKeys = keysOf(opts.columns).length ? keysOf(opts.columns) : COLUMNS.map(c => c.key);
    const widths = Object.assign({}, opts.widths || {});
    const widthOf = c => Math.max(30, Math.round(+widths[c.key] || c.width));
    const visible = () => COLUMNS.filter(c => shownKeys.includes(c.key));
    const colgroup = el("colgroup");
    const thead = el("thead");
    const htr = el("tr");
    const keep = patch => { if (opts.onProps) opts.onProps(patch); };
    const custom = () => visible().some(c => widths[c.key] !== undefined);
    function sizeTable() {
      const cols = visible();
      if (!custom()) {   // nothing set by the user: the columns share the width of the widget, in proportion to their usual width
        const total = cols.reduce((n, c) => n + c.width, 0);
        [...colgroup.children].forEach((col, i) => { col.style.width = (100 * cols[i].width / total).toFixed(2) + "%"; });
        table.style.minWidth = "0"; table.style.width = "100%";
        return;
      }
      [...colgroup.children].forEach((col, i) => { col.style.width = widthOf(cols[i]) + "px"; });
      table.style.minWidth = "100%";
      table.style.width = cols.reduce((n, c) => n + widthOf(c), 0) + "px";
    }
    function drawHeader() {
      colgroup.replaceChildren(); htr.replaceChildren();
      for (const c of visible()) {
        colgroup.appendChild(el("col"));
        const th = el("th", { class: c.num ? "num" : "", "data-key": c.key, title: c.title || c.label }, c.label);
        const rz = el("span", { class: "rz", title: "Drag to resize the column" });
        rz.addEventListener("click", e => e.stopPropagation());
        rz.addEventListener("pointerdown", e => {
          e.preventDefault(); e.stopPropagation();
          if (!custom()) for (const k of visible()) widths[k.key] = Math.round(htr.querySelector(`th[data-key="${k.key}"]`).getBoundingClientRect().width);   // from the widths on show
          const x0 = e.clientX, w0 = widthOf(c);
          rz.classList.add("on");
          try { rz.setPointerCapture(e.pointerId); } catch (err) { /* synthetic event */ }
          const move = ev => { widths[c.key] = Math.max(30, Math.min(900, Math.round(w0 + ev.clientX - x0))); sizeTable(); };
          const up = () => {
            rz.removeEventListener("pointermove", move); rz.removeEventListener("pointerup", up); rz.classList.remove("on");
            keep({ widths: Object.assign({}, widths) });
          };
          rz.addEventListener("pointermove", move); rz.addEventListener("pointerup", up);
        });
        th.appendChild(rz);
        htr.appendChild(th);
      }
      sizeTable();
    }
    drawHeader();
    thead.appendChild(htr);
    table.appendChild(colgroup);
    thead.addEventListener("contextmenu", e => {
      e.preventDefault();
      document.querySelectorAll(".spulse .colmenu").forEach(m => m.remove());
      const menu = el("div", { class: "colmenu" });
      for (const c of COLUMNS) {
        const box = el("input", { type: "checkbox" });
        box.checked = shownKeys.includes(c.key);
        box.addEventListener("change", () => {
          const next = COLUMNS.map(k => k.key).filter(k => (k === c.key ? box.checked : shownKeys.includes(k)));
          if (!next.length) { box.checked = true; return; }   // a table needs one column
          shownKeys = next; drawHeader(); updateHeader(); render();
          keep({ columns: next.length === COLUMNS.length ? undefined : next });
        });
        const lab = el("label"); lab.append(box, c.label); menu.appendChild(lab);
      }
      root.appendChild(menu);
      const r = menu.getBoundingClientRect();
      menu.style.left = Math.max(4, Math.min(e.clientX, window.innerWidth - r.width - 4)) + "px";
      menu.style.top = Math.max(4, Math.min(e.clientY, window.innerHeight - r.height - 4)) + "px";
      const away = ev => { if (!menu.contains(ev.target)) { menu.remove(); document.removeEventListener("pointerdown", away, true); } };
      document.addEventListener("pointerdown", away, true);
    });
    const tbody = el("tbody");
    table.appendChild(thead); table.appendChild(tbody);
    wrap.appendChild(table);
    root.appendChild(wrap);

    let sortKey = "share", sortAsc = false, graph = null, groups = [], last = null, prev = null;
    const open = new Set();  // expanded group rows
    tbody.addEventListener("click", e => {
      const tr = e.target.closest("tr.group");
      if (!tr) return;
      if (open.has(tr.dataset.key)) open.delete(tr.dataset.key); else open.add(tr.dataset.key);
      render();
    });
    function updateHeader() {
      for (const th of htr.children) {
        th.classList.toggle("sorted", th.dataset.key === sortKey);
        th.classList.toggle("asc", th.dataset.key === sortKey && sortAsc);
      }
    }
    htr.addEventListener("click", e => {
      const th = e.target.closest && e.target.closest("th");
      const key = th && th.dataset.key;
      if (!key) return;
      if (key === sortKey) sortAsc = !sortAsc; else { sortKey = key; sortAsc = ["id", "module", "name"].includes(key); }
      updateHeader(); render();
    });
    search.addEventListener("input", render);
    updateHeader();

    function setMeter(key, text, gauge) {
      meterEls[key].querySelector(".v").textContent = text;
      if (gauge != null) {
        const i = meterEls[key].querySelector(".gauge i");
        i.style.width = (100 * Math.min(1, gauge)).toFixed(1) + "%";
        i.style.background = heat(gauge);
      }
    }

    function render() {
      aggs.node.style.display = compact ? "" : "none";
      if (!graph || !last) return;
      const first = last.tasks[0] || { n_calls: 0, calls_per_sec: 0 };
      setMeter("uptime", formatUptime(last.uptime));
      setMeter("frames", formatCount(first.n_calls));
      setMeter("fps", formatRate(first.calls_per_sec));
      if (prev && last.time > prev.time) {
        // both measured between the last two samples, like the durations of the tasks
        const spent = last.total_duration - prev.total_duration;
        const frames = first.n_calls - (prev.tasks[0] || first).n_calls;
        if (frames > 0) setMeter("perframe", formatDuration(spent / frames));
        const load = spent / (last.time - prev.time);
        setMeter("load", (100 * load).toFixed(0) + " %", load);
      }
      setRates(last.rates || []);
      const parts = snapshotParts(last);
      const fifo = parts.map(p => p.fifo).find(Boolean);
      meterEls.fifo.style.display = fifo ? "" : "none";
      if (fifo) setMeter("fifo", fifoText(fifo), fifo.capacity ? fifo.level / fifo.capacity : 0);
      setMeter("mem", formatBytes(graph.socket_bytes));
      meterEls.mem.title = "Output socket buffers, all frames";

      const q = search.value.trim().toLowerCase();
      const matches = id => {
        const t = graph.byId[id];
        return !q || `${t.id} ${t.module} ${t.module_class} ${t.name}`.toLowerCase().includes(q);
      };
      const taskRow = id => Object.assign({}, graph.byId[id], last.tasks[id]);
      const cmp = (a, b) => {
        const x = a[sortKey], y = b[sortKey];
        const c = typeof x === "string" ? x.localeCompare(y) : x - y;
        return (sortAsc ? c : -c) || a.id - b.id;
      };
      // One row per drawn node of the compact graph; groups list their tasks when expanded.
      const vm = buildView(graph, groups, compact, new Set());
      const rows = [];
      for (const n of vm.nodes) {
        const hits = n.members.filter(matches);
        if (!hits.length) continue;
        if (n.members.length === 1) { rows.push(taskRow(n.members[0])); continue; }
        const names = compactNames([...new Set(n.members.map(id => graph.byId[id].module))]);
        rows.push(Object.assign({}, n.task, aggregateStats(n.members.map(id => last.tasks[id]), agg), {
          id: Math.min(...n.members), key: n.key, module: names.length === 1 ? names[0] : n.task.module,
          count: n.members.length, children: hits.map(taskRow).sort(cmp),
          ids: [...n.members].sort((a, b) => a - b),
        }));
      }
      rows.sort(cmp);
      // Each part has its own share of time: isolated parts (radio) first, then the processing.
      const order = parts.map((_, i) => i).sort((a, b) => (parts[b].isolated - parts[a].isolated) || a - b);
      const maxShare = {};
      for (const t of rows) maxShare[t.part || 0] = Math.max(maxShare[t.part || 0] || 1e-12, t.share);
      const header = p => {
        const share = `${(100 * p.thread_share).toFixed(0)} % of the sequence thread time`;
        // a stage of a pipeline: its name says its threads; its tasks wait for each other through the buffers
        if (p.stage != null) return `<tr class="part"><td colspan="${visible().length}"><b>${esc(p.name)}</b>% computed within this stage</td></tr>`;
        const info = p.isolated
          ? `dedicated thread${p.fifo ? " + FIFO" : ""} · read: ${share}${p.fifo ? ` · FIFO ${fifoText(p.fifo)} frames` : ""}`
          : share;
        return `<tr class="part"><td colspan="${visible().length}"><b>${esc(p.name)}</b>${info} · % computed within this part</td></tr>`;
      };
      const line = (t, kind) => {
        const max = maxShare[t.part || 0] || 1e-12;
        let cls = t.module !== t.module_class ? `<span class="cls">${esc(t.module_class)}</span>` : "";
        if (kind === "group") cls += `<span class="cls">#${t.ids.slice(0, 2).join(", #")}${t.ids.length > 2 ? ", …" : ""}</span>`;
        const isOpen = kind === "group" && open.has(t.key);
        const idCell = kind === "group"
          ? `<span class="caret">${isOpen ? "▾" : "▸"}</span><span class="count">×${t.count}</span>`
          : `${kind === "child" ? '<span class="indent"></span>' : ""}${t.id}`;
        const active = t.n_calls > 0;
        const how = agg === "mean" ? "mean durations per task" : `durations summed over the ${t.count} tasks`;
        const cells = {
          id: `<td class="num mono">${idCell}</td>`,
          module: `<td class="module" title="${esc(t.module)}${t.module !== t.module_class ? " (" + esc(t.module_class) + ")" : ""}"><span style="display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:7px;background:${categoryColor(t.module_class)}"></span>${esc(t.module)}${cls}</td>`,
          name: `<td class="mono" title="${esc(t.name)}">${esc(t.name)}</td>`,
          n_calls: `<td class="num mono">${formatCount(t.n_calls)}</td>`,
          calls_per_sec: `<td class="num mono">${formatRate(t.calls_per_sec)}</td>`,
          avg_duration: `<td class="num mono">${active ? formatDuration(t.avg_duration) : "–"}</td>`,
          min_duration: `<td class="num mono">${active ? formatDuration(t.min_duration) : "–"}</td>`,
          max_duration: `<td class="num mono">${active ? formatDuration(t.max_duration) : "–"}</td>`,
          share: `<td class="share"><div class="sharebar"><div class="t"><i style="width:${(100 * t.share / max).toFixed(1)}%;background:${heat(t.share / max)}"></i></div><span class="mono">${(100 * t.share).toFixed(1)}%</span></div></td>`,
        };
        return `<tr class="${kind} ${active ? "" : "idle"}"${kind === "group" ? ` data-key="${t.key}" title="${how} · click to ${isOpen ? "collapse" : "expand"}"` : ""}>${visible().map(c => cells[c.key]).join("")}</tr>`;
      };
      const lines = list => list.map(t => !t.children ? line(t, "task")
        : line(t, "group") + (open.has(t.key) ? t.children.map(c => line(c, "child")).join("") : "")).join("");
      if (parts.length === 1) tbody.innerHTML = lines(rows);
      else tbody.innerHTML = order.map(i => {
        const r = rows.filter(t => (t.part || 0) === i);
        return r.length ? header(parts[i]) + lines(r) : "";
      }).join("");
    }

    let stop = () => {}, reloading = false;
    const setGraph = g => {
      // the table lists what the graph draws (opts.hideHidden, set by the widget), unless opts.hiddenTasks asks for the other tasks too
      const gone = opts.hideHidden && !opts.hiddenTasks ? tasksNotDrawn(g) : new Set();
      graph = gone.size ? Object.assign({}, g, { tasks: g.tasks.filter(t => !gone.has(t.id)),
        edges: g.edges.filter(e => !gone.has(e.source) && !gone.has(e.target)) }) : g;
      graph.byId = Object.fromEntries(graph.tasks.map(t => [t.id, t]));
      groups = findRepeatedGroups(graph);
      last = prev = null;
      open.clear();
    };
    feed.graph().then(g => {
      setGraph(g);
      stop = feed.stats(g.period || 1, snap => {
        err.style.display = "none";
        if (!snap || reloading) return;
        if (snap.graph_id && graph.id && snap.graph_id !== graph.id) {  // the process restarted
          reloading = true;
          feed.graph().then(setGraph).catch(() => {}).then(() => { reloading = false; });
          return;
        }
        prev = last; last = snap;
        status.set(runDot(snap), runLabel(snap));
        render();
      }, e => { status.set(false, "disconnected"); err.style.display = "block"; err.textContent = "Server unreachable: " + e.message; });
    }).catch(e => { status.set(false, "disconnected"); err.style.display = "block"; err.textContent = "Server unreachable: " + e.message; });

    return { destroy() { stop(); untheme(); root.remove(); } };
  }

  // -------------------------------------------------------------- graph view

  const NODE_W = 150, NODE_H = 58, BAR_W = NODE_W - 14 - 64;  // heat bar leaves room for the duration

  function hashString(str) {
    let h = 5381;
    for (let i = 0; i < str.length; i++) h = (h * 33 + str.charCodeAt(i)) >>> 0;
    return h.toString(36);
  }

  /*
   * Find structurally identical branches running in parallel (e.g. the polyphase
   * branches between a Multirate split and the frame synchronizer).
   *
   * "Hubs" are tasks fanning out to (or in from) >= 3 tasks of the same kind.
   * Removing them splits the graph into components; components with the same
   * structure and the same attachment to hubs are parallel copies of each other.
   * Returns [{ gid, components: [[id, ...], ...] }] where components[c][p] is the
   * task at position p of copy c (copy 0 is the representative).
   */
  function findRepeatedGroups(graph) {
    const ids = graph.tasks.map(t => t.id);
    const kind = id => { const t = graph.byId[id]; return `${t.module_class}|${t.name}|${t.subsequence}`; };
    const outs = {}, ins = {}, sockets = {};
    for (const id of ids) { outs[id] = []; ins[id] = []; }
    for (const e of graph.edges) {
      outs[e.source].push(e.target); ins[e.target].push(e.source);
      sockets[e.source + ">" + e.target] = e.sockets.map(([a, b]) => a.replace(/\d+$/, "") + ">" + b.replace(/\d+$/, "")).sort().join(",");
    }
    const fans = nbs => {
      const c = {};
      for (const n of nbs) c[kind(n)] = (c[kind(n)] || 0) + 1;
      return Object.values(c).some(v => v >= 3);
    };
    const hub = {};
    for (const id of ids) hub[id] = fans(outs[id]) || fans(ins[id]);

    // Weisfeiler-Lehman style hashing; hubs keep their identity
    let h = Object.fromEntries(ids.map(id => [id, hashString(kind(id))]));
    for (let it = 0; it < 4; it++) {
      const next = {};
      for (const id of ids) {
        if (hub[id]) continue;
        const lab = (nb, key) => hub[nb] ? `H${nb}:${sockets[key]}` : h[nb] + ":" + sockets[key];
        const i = ins[id].map(nb => lab(nb, nb + ">" + id)).sort().join(";");
        const o = outs[id].map(nb => lab(nb, id + ">" + nb)).sort().join(";");
        next[id] = hashString(`${kind(id)}(${i})[${o}]`);
      }
      h = Object.assign({}, h, next);
    }

    const seen = new Set(), bySig = new Map();
    for (const id of ids) {
      if (hub[id] || seen.has(id)) continue;
      const comp = [], stack = [id];
      seen.add(id);
      while (stack.length) {
        const cur = stack.pop();
        comp.push(cur);
        for (const nb of outs[cur].concat(ins[cur]))
          if (!hub[nb] && !seen.has(nb)) { seen.add(nb); stack.push(nb); }
      }
      comp.sort((a, b) => (h[a] < h[b] ? -1 : h[a] > h[b] ? 1 : a - b));
      const sig = comp.map(n => h[n]).join(",");
      if (!bySig.has(sig)) bySig.set(sig, []);
      bySig.get(sig).push(comp);
    }
    const groups = [];
    for (const comps of bySig.values()) {
      if (comps.length < 2) continue;
      comps.sort((a, b) => Math.min(...a) - Math.min(...b));
      groups.push({ gid: groups.length, components: comps });
    }
    return groups;
  }

  /*
   * Nodes and edges to draw. Collapsed groups become one node per position,
   * standing for the same task in every copy; edges between the same pair of
   * drawn nodes are merged and keep all their socket pairs.
   */
  function buildView(graph, groups, compact, expanded) {
    const keyOf = {}, members = {}, gidOf = {};
    for (const grp of groups) {
      grp.components.forEach(comp => comp.forEach(id => { gidOf[id] = grp.gid; }));
      if (!compact || expanded.has(grp.gid)) continue;
      grp.components[0].forEach((_, p) => {
        const key = `g${grp.gid}:${p}`;
        members[key] = grp.components.map(comp => comp[p]);
        members[key].forEach(id => { keyOf[id] = key; });
      });
    }
    const nodes = [], done = new Set();
    for (const t of graph.tasks) {
      const key = keyOf[t.id] || String(t.id);
      if (done.has(key)) continue;
      done.add(key);
      nodes.push({ key, task: t, members: members[key] || [t.id], gid: gidOf[t.id] });
    }
    const merged = new Map();
    for (const e of graph.edges) {
      const s = keyOf[e.source] || String(e.source), d = keyOf[e.target] || String(e.target);
      if (s === d) continue;
      const k = s + ">" + d;
      if (!merged.has(k)) merged.set(k, { source: s, target: d, sockets: [] });
      if (e.buffer !== undefined || e.adaptor) Object.assign(merged.get(k), { buffer: e.buffer, adaptor: !!e.adaptor, stages: e.stages });
      // keep the tasks of each socket pair: a bundled link carries pairs of several tasks
      merged.get(k).sockets.push(...e.sockets.map(([a, b]) => [a, b, e.source, e.target]));
    }
    return { nodes, edges: [...merged.values()] };
  }

  function mountGraph(container, opts) {
    opts = Object.assign({ server: SCRIPT_ORIGIN, theme: "auto", title: "Sequence graph", rankdir: "LR", mode: null, aggregate: null, controls: true }, opts);
    const feed = feedOf(opts);
    let compact = opts.mode ? opts.mode !== "detail" : getStoredMode("spulse-graph-mode");
    let agg = opts.aggregate ? (opts.aggregate === "mean" ? "mean" : "sum") : getStoredAgg();
    let showStruct = opts.structures == null || !!opts.structures;  // loops and conditions drawn as blocks (the gear of the graph widget)
    let rawGraph = null, blocks = null, glyphs = null, cases = null;
    injectCss();
    const root = el("div", { class: "spulse graph" });
    container.appendChild(root);
    const untheme = applyTheme(root, opts.theme);

    const bar = el("div", { class: "bar" });
    const slim = opts.toolbar === false;   // no toolbar: what it held is in the gear of the widget; the figures stay, small, over the graph
    if (slim) root.classList.add("nobar");
    if (opts.sockets) root.classList.add("sockets");
    if (!slim) bar.appendChild(el("h2", {}, esc(opts.title)));
    const status = statusPill(root);
    bar.appendChild(status.node);
    const counts = el("span", { class: "pill" });
    bar.appendChild(counts);
    /* probes: begin */const probePill = el("span", { class: "pill", title: "Probes of the graph and what they cost the sequence, per frame" });
    probePill.style.display = "none";
    bar.appendChild(probePill);/* probes: end */
    const ratePills = el("span", { class: "rates" });  // rates declared with SequenceMonitor.add_rate
    bar.appendChild(ratePills);
    if (!slim) bar.appendChild(el("span", { class: "spacer" }));
    bar.appendChild(el("span", { class: "legend" }, 'share of time <span class="scale"></span>'));
    const aggs = aggSwitch(how => { agg = how; storeAgg(how); aggs.set(how); updateStats(); });
    aggs.set(agg);
    const modes = modeSwitch(c => setMode(c));
    const search = el("input", { type: "search", placeholder: "Search a task…" });
    const btnSock = el("button", { title: "Show socket names on each link" }, "Sockets");
    const btnDir = el("button", { title: "Change orientation" }, opts.rankdir === "LR" ? "↓ Vertical" : "→ Horizontal");
    const btnFit = el("button", {}, "Fit");
    if (slim) {   // the switches stay out of the page (the code below still drives them); search and Fit are small tools in a corner
      const tools = el("div", { class: "tools" });
      tools.append(search, btnFit);
      root.append(bar, tools);
    } else {
      bar.append(aggs.node, modes.node, search, btnSock, btnDir, btnFit);
      root.appendChild(bar);
    }
    const err = el("div", { class: "err" });
    root.appendChild(err);
    const ctrls = controlsPanel(opts.server);
    if (opts.controls) root.appendChild(ctrls.node);

    const canvas = el("div", { class: "canvas" });
    const s = svg("svg", {});
    const defs = svg("defs", {}, s);
    defs.innerHTML = `
<marker id="spulse-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" markerUnits="userSpaceOnUse" orient="auto-start-reverse">
  <path d="M0,0 L10,5 L0,10 z" fill="var(--edge)"/></marker>
<marker id="spulse-arrow-hi" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" markerUnits="userSpaceOnUse" orient="auto-start-reverse">
  <path d="M0,0 L10,5 L0,10 z" fill="var(--edge-hi)"/></marker>`;
    const arrows = new Map();   // color -> id of an arrow of that color
    const arrowOf = color => {
      if (!color) return "url(#spulse-arrow)";
      if (!arrows.has(color)) {
        const id = "spulse-arrow-" + arrows.size;
        defs.insertAdjacentHTML("beforeend", `<marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${color}"/></marker>`);
        arrows.set(color, id);
      }
      return `url(#${arrows.get(color)})`;
    };
    const viewport = svg("g", {}, s);
    canvas.appendChild(s);
    const tip = el("div", { class: "tip" });
    canvas.appendChild(tip);
    const help = el("div", { class: "help" });
    canvas.appendChild(help);
    root.appendChild(canvas);

    let graph = null, groups = [], expanded = new Set(), vm = null, last = null;
    let nodes = {}, edges = [], buffers = [], selected = null, layoutSize = { width: 1, height: 1 };
    /* probes: begin */let probeEls = {};  // probe id -> its glyph, see opts.onProbe/* probes: end */
    let view = { x: 0, y: 0, k: 1 };
    // Zoomed out, cards become blocks coloured by their share of time (text would be unreadable).
    const applyView = () => {
      viewport.setAttribute("transform", `translate(${view.x},${view.y}) scale(${view.k})`);
      root.classList.toggle("lod", view.k < 0.45);
    };

    function fit() {
      const r = canvas.getBoundingClientRect();
      if (!r.width || !r.height) return;
      const k = Math.min(r.width / layoutSize.width, r.height / layoutSize.height, 1.4) * 0.95;
      view = { k, x: (r.width - layoutSize.width * k) / 2, y: (r.height - layoutSize.height * k) / 2 };
      applyView();
    }

    // pan & zoom
    let drag = null;
    canvas.addEventListener("pointerdown", e => {
      if (e.target.closest(".node")) return;
      drag = { x: e.clientX - view.x, y: e.clientY - view.y, moved: false };
      canvas.classList.add("dragging");
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener("pointermove", e => {
      if (!drag) return;
      drag.moved = true;
      view.x = e.clientX - drag.x; view.y = e.clientY - drag.y; applyView();
    });
    canvas.addEventListener("pointerup", e => {
      if (drag && !drag.moved) select(null);
      drag = null; canvas.classList.remove("dragging");
    });
    canvas.addEventListener("wheel", e => {
      e.preventDefault();
      const r = canvas.getBoundingClientRect();
      const px = e.clientX - r.left, py = e.clientY - r.top;
      const k = Math.max(0.1, Math.min(4, view.k * Math.exp(-e.deltaY * 0.0015)));
      view.x = px - (px - view.x) * k / view.k;
      view.y = py - (py - view.y) * k / view.k;
      view.k = k; applyView();
    }, { passive: false });
    const ro = global.ResizeObserver ? new ResizeObserver(() => fit()) : null;
    if (ro) ro.observe(canvas);

    function setMode(c) {
      compact = c;
      storeMode("spulse-graph-mode", c);
      modes.set(c);
      aggs.node.style.display = c ? "" : "none";
      help.textContent = "Each box is a task (module · task · #id), arrows follow the data; dashed: control signal. " +
        (c ? "Stacked box ×N: N identical parallel branches (double-click to expand/collapse); thick line: bundled links. " : "") +
        "Color: share of compute time. Hover a link for its type and size. Scroll to zoom, drag to pan.";
      if (graph) { selected = null; /* debug: begin */if (opts.onSelect) opts.onSelect(null);/* debug: end */ draw(); fit(); }
    }
    btnFit.addEventListener("click", fit);
    btnSock.addEventListener("click", () => { root.classList.toggle("sockets"); if (graph) { draw(); fit(); } });   // the links need more room
    btnDir.addEventListener("click", () => {
      opts.rankdir = opts.rankdir === "LR" ? "TB" : "LR";
      btnDir.textContent = opts.rankdir === "LR" ? "↓ Vertical" : "→ Horizontal";
      draw(); fit();
    });
    function applySearch() {
      const q = search.value.trim().toLowerCase();
      for (const n of vm ? vm.nodes : []) {
        const hit = !!q && n.members.some(id => {
          const t = graph.byId[id];
          return `${t.id} ${t.module} ${t.module_class} ${t.name}`.toLowerCase().includes(q);
        });
        nodes[n.key].g.classList.toggle("match", hit);
      }
    }
    search.addEventListener("input", applySearch);

    function related(key) {
      const up = new Set([key]), down = new Set([key]);
      const walk = (set, dir) => {
        const stack = [key];
        while (stack.length) {
          const cur = stack.pop();
          for (const e of vm.edges) {
            const [a, b] = dir ? [e.source, e.target] : [e.target, e.source];
            if (a === cur && !set.has(b)) { set.add(b); stack.push(b); }
          }
        }
      };
      walk(down, true); walk(up, false);
      return new Set([...up, ...down]);
    }

    function highlight(key) {
      if (key == null) {
        root.classList.remove("focus");
        for (const n of Object.values(nodes)) n.g.classList.remove("hi");
        for (const e of edges) { e.g.classList.remove("hi"); e.path.setAttribute("marker-end", e.arrow); }
        return;
      }
      const set = related(key);
      root.classList.add("focus");
      for (const k in nodes) nodes[k].g.classList.toggle("hi", set.has(k));
      for (const e of edges) {
        const on = set.has(e.data.source) && set.has(e.data.target);
        e.g.classList.toggle("hi", on);
        e.path.setAttribute("marker-end", on ? "url(#spulse-arrow-hi)" : e.arrow);
      }
    }

    function select(key) {
      if (selected != null && nodes[selected]) nodes[selected].g.classList.remove("sel");
      selected = key;
      if (key != null) nodes[key].g.classList.add("sel");
      highlight(key);
      /* debug: begin */if (opts.onSelect) opts.onSelect(key != null ? nodes[key].data.members : null);/* debug: end */
    }

    // Stats of a drawn node; a collapsed group is reduced as chosen by the Σ / x̄ switch.
    function nodeStats(n) {
      return last ? aggregateStats(n.members.map(id => last.tasks[id]), agg) : null;
    }

    function showTip(n, evt) {
      const t = n.task, many = n.members.length > 1;
      const st = nodeStats(n);
      const part = st && last ? snapshotParts(last)[st.part] : null;
      // sockets that only differ by an index and share type and size take one row
      const sockRows = (title, socks) => {
        const groups = new Map();
        for (const x of socks) {
          const k = `${x.name.replace(/\d+$/, "")}|${x.dtype}|${x.elmts}`;
          if (!groups.has(k)) groups.set(k, { names: [], x });
          groups.get(k).names.push(x.name);
        }
        const rows = [...groups.values()].map(({ names, x }) =>
          `<tr><td>${esc(compactNames(names).join(", "))}</td><td class="r">${x.dtype ? `${esc(x.dtype)}[${formatCount(x.elmts)}]` : "–"}</td><td class="r">${formatBytes(x.bytes)}</td></tr>`).join("");
        return `<tr><td colspan="3" class="sh">${title}</td></tr>` + (rows || `<tr><td colspan="3" class="k">–</td></tr>`);
      };
      const ins = sockRows("Inputs", t.sockets.filter(x => x.dir !== "out"));
      const outs = sockRows("Outputs", t.sockets.filter(x => x.dir === "out" && x.name !== "status"));
      const frames = Math.max(1, ...t.sockets.map(x => x.n_frames || 1));
      const ids = many ? `${n.members.length} identical tasks: #${n.members.join(", #")}` : `task #${t.id}`;
      const per = many ? " (per task)" : "";
      const perDur = many ? (agg === "mean" ? " (per task)" : ` (sum ×${n.members.length})`) : "";
      tip.innerHTML = `<h3>${esc(t.module)} <span class="k">· ${esc(t.name)}</span></h3>
<div class="k">${esc(t.module_class)} · ${ids} · subsequence ${t.subsequence}</div>
<table class="mono">
<tr><td class="k">Calls${per}</td><td>${st ? formatCount(st.n_calls) : "–"}</td></tr>
<tr><td class="k">Calls / s${per}</td><td>${st ? formatRate(st.calls_per_sec) : "–"}</td></tr>
<tr><td class="k">Avg duration${perDur}</td><td>${st ? formatDuration(st.avg_duration) : "–"}</td></tr>
<tr><td class="k">Avg since start${perDur}</td><td>${st ? formatDuration(st.avg_duration_total) : "–"}</td></tr>
<tr><td class="k">Min / Max since start${perDur}</td><td>${st ? formatDuration(st.min_duration) + " / " + formatDuration(st.max_duration) : "–"}</td></tr>
<tr><td class="k">Share of time${many ? " (total)" : ""}${part && part.isolated ? ` (${esc(part.name)})` : ""}</td><td>${st ? (100 * st.share).toFixed(1) + " %" : "–"}</td></tr>
${part && part.fifo ? `<tr><td class="k">FIFO (frames)</td><td>${fifoText(part.fifo)}</td></tr>` : ""}
</table>
<table class="mono socks">${ins}${outs}</table>
<div class="k">Socket sizes per frame${frames > 1 ? ` (${frames} frames per call)` : ""}</div>` +
        (n.gid != null && compact ? `<div class="k" style="margin-top:6px">Double-click to ${many ? "expand" : "collapse"} the branches</div>` : "");
      tip.style.display = "block";
      moveTip(evt);
    }
    // Socket pairs of a link, grouped when they only differ by an index (bundled links).
    function showEdgeTip(e, evt) {
      const sock = (tid, name) => graph.byId[tid].sockets.find(x => x.name === name) || {};
      const label = key => {
        const n = vm.nodes.find(m => m.key === key), t = n.task;
        const names = compactNames([...new Set(n.members.map(id => graph.byId[id].module))]);
        return `${esc(names.length === 1 ? names[0] : t.module)} <span class="k">· ${esc(t.name)}</span>`;
      };
      const rows = new Map();
      let total = 0, frames = 1;
      for (const [a, b, s, d] of e.sockets) {
        const out = sock(s, a);
        const k = `${a.replace(/\d+$/, "")}>${b.replace(/\d+$/, "")}|${out.dtype}|${out.elmts}`;
        if (!rows.has(k)) rows.set(k, { srcs: [], dsts: [], out, count: 0 });
        const r = rows.get(k);
        r.srcs.push(a); r.dsts.push(b); r.count++;
        total += out.bytes || 0;
        frames = Math.max(frames, out.n_frames || 1);
      }
      const lines = [...rows.values()].map(r => {
        const names = `${compactNames([...new Set(r.srcs)]).join(", ")} → ${compactNames([...new Set(r.dsts)]).join(", ")}`;
        const type = r.out.dtype ? `${esc(r.out.dtype)}[${formatCount(r.out.elmts)}]` : "–";
        return `<tr><td>${esc(names)}${r.count > 1 ? ` <span class="k">×${r.count}</span>` : ""}</td><td class="r">${type}</td><td class="r">${formatBytes(r.out.bytes)}</td></tr>`;
      }).join("");
      const n = e.sockets.length;
      tip.innerHTML = `<h3>${label(e.source)} → ${label(e.target)}</h3>
<div class="k">${n} socket link${n > 1 ? "s" : ""} · sizes per frame${frames > 1 ? ` (${frames} frames per call)` : ""}</div>
<table class="mono">${lines}
${n > 1 ? `<tr><td class="k">Total</td><td></td><td class="r">${formatBytes(total)}</td></tr>` : ""}
</table>`;
      tip.style.display = "block";
      moveTip(evt);
    }
    function moveTip(evt) {
      const r = canvas.getBoundingClientRect();
      let x = evt.clientX - r.left + 14, y = evt.clientY - r.top + 14;
      if (x + tip.offsetWidth > r.width) x = evt.clientX - r.left - tip.offsetWidth - 14;
      if (y + tip.offsetHeight > r.height) y = Math.max(4, r.height - tip.offsetHeight - 4);
      tip.style.left = x + "px"; tip.style.top = y + "px";
    }

    function truncate(text, max) { return text.length > max ? text.slice(0, max - 1) + "…" : text; }

    function draw() {
      vm = buildView(graph, groups, compact, expanded);
      counts.textContent = `${vm.nodes.length} boxes · ${graph.tasks.length} tasks` +
        (graph.socket_bytes != null ? ` · ${formatBytes(graph.socket_bytes)} of sockets` : "");
      counts.title = "Socket memory: output buffers, all frames";

      const g = new dagre.graphlib.Graph({ compound: true, multigraph: false });
      // Control flow blocks (see setGraph) replace the sub-sequence clusters: a loop or a branch drawn around its tasks.
      const blockById = new Map((blocks || []).map(b => [b.id, b]));
      const blockOf = {};
      for (const b of blocks || []) for (const id of b.tasks) blockOf[id] = b.id;
      const present = new Set();
      for (const n of vm.nodes) {
        for (let b = blockOf[n.members[0]]; b != null && !present.has(b); b = blockById.get(b).parent) present.add(b);
      }
      const useBlocks = present.size > 0;
      const blockRects = new Map();
      const backs = [];   // loops whose way back is drawn once the ports of the links are known
      const liveParent = b => { let p = blockById.get(b).parent; while (p != null && !present.has(p)) p = blockById.get(p).parent; return p; };
      // Room of a block around what it holds: a margin, a header band for the label and, for a loop, the arc of the way back.
      const HEAD = 24, ARC = 20, lrLayout = opts.rankdir === "LR";
      const padsOf = id => {
        const b = blockById.get(id), loop = b.kind === "for" || b.kind === "while";
        const pad = b.kind === "path" ? 8 : b.kind === "stage" ? 14 : 10, head = b.kind === "path" ? 16 : HEAD;   // a branch is only a dotted frame with a small label
        return [pad, pad + head, pad + (loop && !lrLayout ? ARC : 0), pad + (loop && lrLayout ? ARC : 0)];   // left, top, right, bottom
      };
      // dagre does not keep what is outside a block away from its border, so each task is laid out as a bigger box that
      // already holds the margins of the blocks around it: whatever dagre puts next to it stays clear of their borders.
      // The Switcher of an if / switch is a small shape (demultiplexer: one way in, several out; multiplexer: the reverse).
      const showTypes = opts.linkColors == null || !!opts.linkColors;
      const showOps = opts.operators == null || !!opts.operators;
      const opOf = n => {   // the symbol of an operator task (or of a group of identical ones)
        if (!showOps) return null;
        const syms = new Set(n.members.map(id => operatorSymbol(graph.byId[id].module_class)));
        return syms.size === 1 ? [...syms][0] : null;
      };
      const noteOf = n => {   // the value of a constant, the slice of a Slicer (task.note, see spulse/annotations.py)
        const notes = n.members.map(id => graph.byId[id].note);
        const f = notes[0];
        if (!f || !notes.every(x => x && x.kind === f.kind && x.text === f.text)) return null;
        return (f.kind === "const" ? opts.constants : f.kind === "incr" ? opts.incrementers : opts.slicers) === false ? null : f;
      };
      const glyphOf = n => (glyphs && n.members.length === 1 && glyphs[n.members[0]]) || (opOf(n) ? "op" : noteOf(n) ? "tag" : null);
      const dimsOf = n => glyphOf(n) === "tag" ? { w: Math.max(34, Math.min(200, 18 + 7 * truncate(noteOf(n).text, 26).length)), h: 28 } :
        glyphOf(n) === "op" ? { w: 34, h: 34 } : glyphOf(n) === "decision" ? { w: 46, h: 46 } : glyphOf(n) ? (lrLayout ? { w: 30, h: NODE_H } : { w: NODE_W * 0.6, h: 28 }) : { w: NODE_W, h: NODE_H };
      const dims = new Map(vm.nodes.map(n => [n.key, dimsOf(n)]));
      const room = n => {
        const sum = [0, 0, 0, 0];
        for (let b = blockOf[n.members[0]]; b != null; b = liveParent(b)) padsOf(b).forEach((v, i) => { sum[i] += v; });
        const d0 = dims.get(n.key);
        // half of the margins on each side: two neighbours of the same block then leave room for one margin, not two, and
        // the nodesep makes up the rest between a task and what is outside the block
        return { w: d0.w + Math.max(sum[0], sum[2]), h: d0.h + Math.max(sum[1], sum[3]) };
      };
      // Spacing follows the size of what is drawn: operators, constants, slicers and incrementers are small, so the gaps
      // (which were chosen for full cards) shrink with the mean size of the nodes, along and across the direction of the ranks.
      const sizes = [...dims.values()];
      const meanOf = f => sizes.reduce((acc, d) => acc + f(d), 0) / Math.max(1, sizes.length);
      const along = lrLayout ? meanOf(d => d.w) : meanOf(d => d.h), across = lrLayout ? meanOf(d => d.h) : meanOf(d => d.w);
      const lessAlong = (lrLayout ? NODE_W : NODE_H) - along, lessAcross = (lrLayout ? NODE_H : NODE_W) - across;
      const withSockets = root.classList.contains("sockets");
      const ranksep = Math.max(withSockets ? (lrLayout ? 96 : 60) : 30, (withSockets ? (lrLayout ? 170 : 90) : 56) - 0.8 * lessAlong);
      const nodesep = Math.max(10, (useBlocks ? 30 : 16) - 0.3 * lessAcross);
      g.setGraph({ rankdir: opts.rankdir, nodesep, ranksep, edgesep: 8, marginx: 24, marginy: 52 });
      g.setDefaultEdgeLabel(() => ({}));
      const subseqs = new Set(vm.nodes.map(n => n.task.subsequence));
      const useClusters = !useBlocks && subseqs.size > 1;
      if (useClusters) for (const ss of subseqs) g.setNode("ss" + ss, {});
      if (useBlocks) {
        for (const id of present) g.setNode("blk" + id, {});
        for (const id of present) { const p = liveParent(id); if (p != null) g.setParent("blk" + id, "blk" + p); }
      }
      for (const n of vm.nodes) {
        const rm = useBlocks && blockOf[n.members[0]] != null ? room(n) : dims.get(n.key);
        g.setNode(n.key, { width: rm.w, height: rm.h });
        if (useClusters) g.setParent(n.key, "ss" + n.task.subsequence);
        else if (useBlocks && blockOf[n.members[0]] != null) g.setParent(n.key, "blk" + blockOf[n.members[0]]);
      }
      for (const e of vm.edges) g.setEdge(e.source, e.target, { width: 0, height: 0 });
      dagre.layout(g);
      layoutSize = { width: g.graph().width || 1, height: g.graph().height || 1 };

      viewport.innerHTML = "";
      nodes = {}; edges = []; buffers = []; /* probes: begin */probeEls = {};/* probes: end */
      const clusterLayer = svg("g", {}, viewport), edgeLayer = svg("g", {}, viewport), nodeLayer = svg("g", {}, viewport);

      if (useClusters) {
        const depth = Object.fromEntries(graph.subsequences.map(s => [s.id, s.depth]));
        for (const ss of subseqs) {
          const c = g.node("ss" + ss);
          const cg = svg("g", { class: "cluster" }, clusterLayer);
          // dagre ignores cluster padding: add a header band above the box for the label
          const top = c.y - c.height / 2 - 26;
          svg("rect", { x: c.x - c.width / 2, y: top, width: c.width, height: c.height + 26, rx: 14 }, cg);
          const label = svg("text", { x: c.x - c.width / 2 + 14, y: top + 18 }, cg);
          label.textContent = `Subsequence ${ss}` + (depth[ss] ? " · branch" : "");
          svg("title", {}, cg).textContent = `Subsequence ${ss}, depth ${depth[ss] || 0}`;
        }
      }
      if (useBlocks) {
        // dagre ignores the padding of a cluster: each block is the box of what it holds (boxes of its tasks and of the
        // blocks inside it), plus a margin and a header band for the label, computed from the inside out.
        const rects = blockRects;
        const rectOf = id => {
          if (rects.has(id)) return rects.get(id);
          const boxes = [];
          for (const n of vm.nodes) if (blockOf[n.members[0]] === id) {
            const p = g.node(n.key);
            const dm = dims.get(n.key);
            boxes.push([p.x - dm.w / 2, p.y - dm.h / 2, p.x + dm.w / 2, p.y + dm.h / 2]);
          }
          for (const c of present) if (liveParent(c) === id) boxes.push(rectOf(c));
          const [pl, pt, pr, pb] = padsOf(id);
          const r = boxes.length ? [Math.min(...boxes.map(b => b[0])) - pl, Math.min(...boxes.map(b => b[1])) - pt,
                                     Math.max(...boxes.map(b => b[2])) + pr, Math.max(...boxes.map(b => b[3])) + pb] : null;
          rects.set(id, r);
          return r;
        };
        const depthOf = id => { let d = 0; for (let p = liveParent(id); p != null; p = liveParent(p)) d++; return d; };
        const glyph = { for: "↻ ", while: "↻ ", if: "◇ ", switch: "◇ ", stage: "▤ " };
        for (const id of [...present].sort((a, b) => depthOf(a) - depthOf(b))) {
          const b = blockById.get(id), r = rectOf(id);
          if (!r) continue;
          const cg = svg("g", { class: "cluster block " + b.kind }, clusterLayer);
          svg("rect", { x: r[0], y: r[1], width: r[2] - r[0], height: r[3] - r[1], rx: 12 }, cg);
          svg("text", { x: r[0] + 12, y: r[1] + 17 }, cg).textContent = (glyph[b.kind] || "") + b.label;
          if (b.kind === "for" || b.kind === "while") backs.push({ cg, b, r });   // drawn once the ports of the links are known
          svg("title", {}, cg).textContent = ({ for: "Counted loop: the body runs for each iteration (Switcher and Iterator hidden)",
            while: "Loop with a condition (Switcher hidden)", if: "Condition: one branch runs per frame (Switcher hidden)",
            switch: "Switch: one branch runs per frame (Switcher hidden)", path: "Branch",
            stage: "Pipeline stage: a sequence on its own thread(s); the frames come from the stage before through a buffer" })[b.kind] || b.kind;
        }
      }

      // One exit port per output socket on the downstream side of the box: every link
      // leaving the same socket starts from the same point. Ports are ordered by where
      // their targets lie, to limit crossings.
      const lr = opts.rankdir === "LR";
      const outKey = e => [...new Set(e.sockets.map(([a]) => a))].sort().join(",");
      const targetsOf = {};
      for (const e of vm.edges) {
        const ports = targetsOf[e.source] || (targetsOf[e.source] = new Map());
        const tp = g.node(e.target);
        if (!ports.has(outKey(e))) ports.set(outKey(e), []);
        ports.get(outKey(e)).push(lr ? tp.y : tp.x);
      }
      const anchors = {}, portsOf = {};
      for (const [key, ports] of Object.entries(targetsOf)) {
        const p = g.node(key), dm = dims.get(key), span = lr ? dm.h : dm.w;
        const mean = v => v.reduce((a, b) => a + b, 0) / v.length;
        const order = [...ports.entries()].sort((a, b) => mean(a[1]) - mean(b[1]));
        portsOf[key] = order.map(([k], i) => {
          const off = span * ((i + 1) / (order.length + 1) - 0.5);
          const pt = lr ? { x: p.x + dm.w / 2, y: p.y + off } : { x: p.x + off, y: p.y + dm.h / 2 };
          anchors[key + "|" + k] = pt;
          return pt;
        });
      }

      // An operator (+, -, ...) fed twice by the same output (y = x + x): one link per input socket,
      // fanned out on the circle, instead of a single link that looks like a single operand.
      const isOp = key => { const n = vm.nodes.find(q => q.key === key); return !!n && glyphOf(n) === "op"; };
      const drawn = [];
      for (const e of vm.edges) {
        const dsts = [...new Set(e.sockets.map(([, b]) => b))].sort();
        if (dsts.length > 1 && isOp(e.target))
          dsts.forEach((d, i) => drawn.push({ ...e, sockets: e.sockets.filter(([, b]) => b === d), fan: i - (dsts.length - 1) / 2, fanOf: dsts.length }));
        else drawn.push(e);
      }
      for (const e of drawn) {
        let pts = g.edge(e.source, e.target).points.map(q => ({ ...q }));
        const a = anchors[e.source + "|" + outKey(e)];
        // leave the port perpendicular to the box before following dagre's route
        if (a) pts = [a, lr ? { x: a.x + 14, y: a.y } : { x: a.x, y: a.y + 14 }, ...pts.slice(1)];
        // dagre ends the link on the bigger box of the task (see `room`): bring it back to the card
        const tp = g.node(e.target), last = pts[pts.length - 1];
        const td = dims.get(e.target);
        if (tp.width > td.w || tp.height > td.h) {
          pts = pts.slice(0, -1).concat(lr ? { x: tp.x - td.w / 2, y: Math.max(tp.y - td.h / 2 + 8, Math.min(tp.y + td.h / 2 - 8, last.y)) }
                                           : { x: Math.max(tp.x - td.w / 2 + 8, Math.min(tp.x + td.w / 2 - 8, last.x)), y: tp.y - td.h / 2 });
        }
        if (e.fan !== undefined) {
          // spread the arrival (and the bend before it) across the circle, perpendicular to the flow
          const off = e.fan * 16;
          for (const q of pts.slice(1)) { if (lr) q.y += off; else q.x += off; }
          const l = pts[pts.length - 1];
          if (lr) l.y -= off * 0.45; else l.x -= off * 0.45;   // the end stays on the circle
        }
        let d = `M${pts[0].x},${pts[0].y}`;
        for (let i = 1; i < pts.length - 1; i++) {
          const mx = (pts[i].x + pts[i + 1].x) / 2, my = (pts[i].y + pts[i + 1].y) / 2;
          d += ` Q${pts[i].x},${pts[i].y} ${i === pts.length - 2 ? pts[i + 1].x : mx},${i === pts.length - 2 ? pts[i + 1].y : my}`;
        }
        if (pts.length === 2) d += ` L${pts[1].x},${pts[1].y}`;
        const ctrl = e.sockets.some(([, dst]) => /ctrl/i.test(dst));
        const viaBuffer = e.buffer !== undefined || e.adaptor;   // between two stages of a pipeline
        const eg = svg("g", { class: "edge" + (ctrl ? " ctrl" : "") + (viaBuffer ? " buffer" : "") }, edgeLayer);
        // bundled links get thicker with the number of socket pairs they carry
        eg.style.setProperty("--w", (1.4 + Math.min(4, Math.log2(e.sockets.length))).toFixed(2));
        // color by the type of the data (a bundle of several types keeps the neutral color)
        let color = null;
        if (showTypes && !ctrl) {
          const types = new Set(e.sockets.map(([a, , src]) => ((graph.byId[src] || { sockets: [] }).sockets.find(x => x.name === a) || {}).dtype));
          if (types.size === 1) color = dtypeColor([...types][0]);
        }
        if (color) eg.style.setProperty("--ec", color);
        const arrow = arrowOf(color);
        const path = svg("path", { class: "line", d, "marker-end": arrow }, eg);
        svg("path", { class: "hit", d }, eg);  // wider invisible stroke, easier to hover
        eg.addEventListener("pointerenter", evt => showEdgeTip(e, evt));
        eg.addEventListener("pointermove", moveTip);
        eg.addEventListener("pointerleave", () => { tip.style.display = "none"; });
        const mid = pts[Math.floor(pts.length / 2)];
        const lt = svg("text", { x: mid.x, y: mid.y - 4, "text-anchor": "middle" }, eg);
        // the outputs of an if / switch: the name of the case written beside the start of the link
        const srcNode = vm.nodes.find(n => n.key === e.source);
        const caseOf = cases && srcNode && srcNode.members.length === 1 && cases[srcNode.members[0]];
        const caseName = caseOf && [...new Set(e.sockets.map(([a]) => caseOf[a]).filter(Boolean))].join(", ");
        if (caseName) {
          const c0 = pts[0], c1 = pts[Math.min(1, pts.length - 1)];
          const ct = svg("text", { class: "casetag", x: c0.x + (lr ? 6 : 5), y: c0.y + (lr ? -4 : 13),
            "text-anchor": lr ? "start" : "start" }, eg);
          ct.textContent = caseName;
        }
        if (viaBuffer && !(e.fan > -((e.fanOf || 1) - 1) / 2)) {   // once per link: an operator fed twice splits it in parallel lines
          const size = e.buffer != null ? e.buffer : null;
          // in the middle, under the lowest line of the link (a link split for an operator has one line per input, 16 px apart)
          const bt = svg("text", { class: "buftag", x: mid.x, y: mid.y + 13 + 16 * ((e.fanOf || 1) - 1), "text-anchor": "middle" }, eg);
          bt.textContent = size != null ? `buffer ${size}` : "buffer";
          // how full the buffer is, live (snapshot.buffers): a gauge under the tag, filled by updateStats
          const by = mid.y + 17 + 16 * ((e.fanOf || 1) - 1);
          svg("rect", { class: "buftrack", x: mid.x - 22, y: by, width: 44, height: 4, rx: 2 }, eg);
          const fill = svg("rect", { class: "buffill", x: mid.x - 22, y: by, width: 0, height: 4, rx: 2 }, eg);
          buffers.push({ tag: bt, fill, size, stages: e.stages });
          svg("title", {}, eg).textContent = (e.stages ? `From stage ${e.stages[0]} to stage ${e.stages[1]}` : "Between two stages") +
            (size != null ? `, through a buffer of ${size} frame${size > 1 ? "s" : ""}` : ", through a buffer");
        }
        const srcs = compactNames([...new Set(e.sockets.map(([a]) => a))]);
        const dsts = compactNames([...new Set(e.sockets.map(([, b]) => b))]);
        lt.textContent = `${srcs.join(", ")} → ${dsts.join(", ")}`;
        edges.push({ g: eg, path, data: e, label: lt, base: lt.textContent, mid, arrow });
      }

      for (const n of vm.nodes) {
        const t = n.task, many = n.members.length > 1;
        const p = g.node(n.key);
        const gl = glyphOf(n), dm = dims.get(n.key);
        const ng = svg("g", { class: "node" + (many ? " group" : "") + (gl ? " glyph " + gl + (gl === "tag" ? " " + noteOf(n).kind : "") : ""), transform: `translate(${p.x - dm.w / 2},${p.y - dm.h / 2})` }, nodeLayer);
        let dur, heatBar, barW = BAR_W;
        if (gl) {
          // demultiplexer: narrow on the side of its input, wide on the side of its outputs; the multiplexer is its mirror image
          const w = dm.w, h = dm.h, a = gl === "demux", k = 0.3;
          if (gl === "tag") {
            const note = noteOf(n);
            svg("rect", { class: "card", width: w, height: h, rx: note.kind === "slice" ? 5 : h / 2 }, ng);
            svg("text", { class: "tagtxt", x: w / 2, y: h / 2 + 4, "text-anchor": "middle" }, ng).textContent = truncate(note.text, 26);
            svg("title", {}, ng).textContent = note.text;
          } else if (gl === "op") {
            const sym = opOf(n);
            svg("circle", { class: "card", cx: w / 2, cy: h / 2, r: w / 2 }, ng);
            svg("text", { class: "opsym" + (sym.length > 2 ? " small" : ""), x: w / 2, y: h / 2 + (sym.length > 2 ? 4 : 6), "text-anchor": "middle" }, ng).textContent = sym;
          } else {
          const pts = gl === "decision" ? [[w / 2, 0], [w, h / 2], [w / 2, h], [0, h / 2]]   // the test of a while: a diamond
                    : lr ? (a ? [[0, h * k], [w, 0], [w, h], [0, h * (1 - k)]] : [[0, 0], [w, h * k], [w, h * (1 - k)], [0, h]])
                         : (a ? [[w * k, 0], [w * (1 - k), 0], [w, h], [0, h]] : [[0, 0], [w, 0], [w * (1 - k), h], [w * k, h]]);
          svg("polygon", { class: "card", points: pts.map(q => q.join(",")).join(" "), "stroke-linejoin": "round" }, ng);
          if (gl === "decision") svg("text", { x: dm.w / 2, y: dm.h / 2 + 4, "text-anchor": "middle", class: "dec" }, ng).textContent = "?";
          }
          // the duration is not written (no room), but the heat bar goes under the block, like the card of a task
          dur = svg("text", {}, svg("g", {}));
          barW = Math.max(w * 0.8, 24);
          svg("rect", { class: "track", x: (w - barW) / 2, y: h + 3, width: barW, height: 4, rx: 2 }, ng);
          heatBar = svg("rect", { class: "heat", x: (w - barW) / 2, y: h + 3, width: 0, height: 4, rx: 2 }, ng);
          for (const pt of portsOf[n.key] || [])
            svg("circle", { class: "port", cx: pt.x - p.x + dm.w / 2, cy: pt.y - p.y + dm.h / 2, r: 3 }, ng);
        }
        if (!gl && many) {
          svg("rect", { class: "stack", x: 8, y: 8, width: NODE_W, height: NODE_H, rx: 10 }, ng);
          svg("rect", { class: "stack", x: 4, y: 4, width: NODE_W, height: NODE_H, rx: 10 }, ng);
        }
        if (!gl) {
        svg("rect", { class: "card", width: NODE_W, height: NODE_H, rx: 10 }, ng);
        svg("rect", { x: 0, y: 8, width: 4, height: NODE_H - 16, rx: 2, fill: categoryColor(t.module_class) }, ng);
        const title = svg("text", { class: "title", x: 14, y: 20 }, ng);
        const names = compactNames([...new Set(n.members.map(id => graph.byId[id].module))]);
        title.textContent = truncate(names.length === 1 ? names[0] : t.module, 18);
        const sub = svg("text", { class: "sub mono", x: 14, y: 35 }, ng);
        if (many) {
          sub.textContent = `${t.name} · `;
          svg("tspan", { class: "count" }, sub).textContent = `×${n.members.length}`;
        } else {
          sub.textContent = `${t.name} · #${t.id}`;
        }
        dur = svg("text", { class: "dur mono", x: NODE_W - 10, y: NODE_H - 10 }, ng);
        svg("rect", { class: "track", x: 14, y: NODE_H - 16, width: BAR_W, height: 5, rx: 2.5 }, ng);
        heatBar = svg("rect", { class: "heat", x: 14, y: NODE_H - 16, width: 0, height: 5, rx: 2.5 }, ng);
        for (const pt of portsOf[n.key] || [])
          svg("circle", { class: "port", cx: pt.x - p.x + NODE_W / 2, cy: pt.y - p.y + NODE_H / 2, r: 3 }, ng);
        }
        ng.addEventListener("pointerenter", evt => { if (selected == null) highlight(n.key); showTip(n, evt); });
        ng.addEventListener("pointermove", moveTip);
        ng.addEventListener("pointerleave", () => { tip.style.display = "none"; if (selected == null) highlight(null); });
        ng.addEventListener("click", evt => {
          evt.stopPropagation(); select(selected === n.key ? null : n.key);
          /* debug: begin */if (opts.onTask) opts.onTask(n.members, evt);/* debug: end */
        });
        /* debug: begin */ng.addEventListener("contextmenu", evt => {   // right click: the host offers the breakpoints of the task
          if (!opts.onTaskMenu) return;
          evt.preventDefault(); evt.stopPropagation();
          opts.onTaskMenu(n.members, evt, n);
        });/* debug: end */
        ng.addEventListener("dblclick", evt => {
          evt.stopPropagation();
          if (!compact || n.gid == null) return;
          if (expanded.has(n.gid)) expanded.delete(n.gid); else expanded.add(n.gid);
          tip.style.display = "none"; selected = null;
          /* debug: begin */if (opts.onSelect) opts.onSelect(null);/* debug: end */
          draw();
        });
        // frames stopped by the task (processing aborted), written above its card by updateStats
        const stopTxt = svg("text", { class: "stopped", x: dm.w - 4, y: -5, "text-anchor": "end" }, ng);
        nodes[n.key] = { g: ng, dur, heatBar, barW, data: n, stopTxt };
      }
      // The way back of the loops: from the end of the body to its start.
      for (const { cg, b, r } of backs) {
        const m = 14;   // the fallback arc runs in the margin the loop keeps for it, inside its border
            // From the socket that ends the body to the one that starts it (b.back, see spulse/structures.py); when they are not
            // both drawn, a plain arc under the whole body.
            const keyOfTask = id => (vm.nodes.find(q => q.members.includes(id)) || {}).key;
            const fromKey = b.back && keyOfTask(b.back.from[0]), toKey = b.back && keyOfTask(b.back.to[0]);
            let d;
            if (fromKey != null && toKey != null) {
              const pa = g.node(fromKey), pb = g.node(toKey), da = dims.get(fromKey), db = dims.get(toKey);
              // leaves from the output port of its socket when the graph has one, else from the middle of the output side
              const port = Object.entries(anchors).find(([k]) => k.startsWith(fromKey + "|") && k.slice(fromKey.length + 1).split(",").includes(b.back.from[1]));
              const a = port ? port[1] : (lrLayout ? { x: pa.x + da.w / 2, y: pa.y } : { x: pa.x, y: pa.y + da.h / 2 });
              const z = lrLayout ? { x: pb.x - db.w / 2, y: pb.y } : { x: pb.x, y: pb.y - db.h / 2 };
              d = lrLayout ? `M${a.x},${a.y} C${a.x + 26},${r[3] - 6} ${z.x - 26},${r[3] - 6} ${z.x},${z.y}`
                           : `M${a.x},${a.y} C${r[2] - 6},${a.y + 26} ${r[2] - 6},${z.y - 26} ${z.x},${z.y}`;
            } else d = lrLayout ? `M${r[2] - m},${r[3] - ARC} C${r[2] - m},${r[3] - 4} ${r[0] + m},${r[3] - 4} ${r[0] + m},${r[3] - ARC}`
                               : `M${r[2] - ARC},${r[3] - m} C${r[2] - 4},${r[3] - m} ${r[2] - 4},${r[1] + HEAD + m} ${r[2] - ARC},${r[1] + HEAD + m}`;
            svg("path", { class: "loopback", d, fill: "none", "marker-end": "url(#spulse-arrow)" }, cg);
      }
      /* probes: begin */drawProbes(g, anchors, lr, blockRects, blockById, nodeLayer, dims);/* probes: end */
      /* debug: begin */updateDebug();/* debug: end */
      if (selected != null && nodes[selected]) { const s0 = selected; selected = null; select(s0); }
      applySearch();
      updateStats();
    }
/* probes: begin */
    /*
     * Probes: a round glyph hooked on the output port of the socket a tap observes, at the end of a short wire.
     * Ports are those of the links (see `anchors`); with no visible link out of that socket the probe sits
     * in the middle of the output side. Several probes on one port are spread along the side.
     * It lights up while something observes it (opts.isObserving), and a click calls opts.onProbe(probe, event).
     */
    /* A probe: a round glyph at (x, y) of ``parent``, at the end of a wire that comes from (x + wx, y + wy). */
    function probeGlyph(pr, parent, x, y, wx, wy) {
      const g0 = svg("g", { class: pr.auto ? "probe auto" : "probe", transform: `translate(${x},${y})`, tabindex: "0", role: "button",
        "aria-label": `Probe ${pr.name}` }, parent);
      svg("line", { class: "pw", x1: wx, y1: wy, x2: 0, y2: 0 }, g0);
      svg("circle", { class: "pr", r: 7 }, g0);
      svg("circle", { class: "pb", r: 7 }, g0);
      svg("circle", { class: "pd", r: 2.5 }, g0);
      g0.addEventListener("pointerenter", evt => { evt.stopPropagation(); showProbeTip(pr, evt); });
      g0.addEventListener("pointermove", moveTip);
      g0.addEventListener("pointerleave", () => { tip.style.display = "none"; });
      g0.addEventListener("click", evt => { evt.stopPropagation(); tip.style.display = "none"; opts.onProbe(pr, evt); });
      // Space after a mouse click goes to the page (pause, see the sequence control); from the keyboard it opens the probe
      g0.addEventListener("pointerdown", () => { g0._mouse = true; });
      g0.addEventListener("blur", () => { g0._mouse = false; });
      g0.addEventListener("keydown", evt => {
        if (evt.key === "Enter" || (evt.key === " " && !g0._mouse)) { evt.preventDefault(); evt.stopPropagation(); opts.onProbe(pr, evt); }
      });
      return g0;
    }
    function drawProbes(g, anchors, lr, blockRects, blockById, nodeLayer, dims) {
      if (!opts.onProbe) return;
      const WIRE = 12, SPREAD = 16;
      const perNode = new Map();
      for (const pr of graph.probes || []) {
        if (opts.probeFilter && !opts.probeFilter(pr)) continue;   // the host hides some probes (declared taps only, or none)
        const n = vm.nodes.find(m => m.members.includes(pr.task));
        if (n) perNode.set(n.key, [...(perNode.get(n.key) || []), pr]);
      }
      for (const [key, list] of perNode) {
        const p = g.node(key), dm = dims.get(key) || { w: NODE_W, h: NODE_H }, left = p.x - dm.w / 2, top = p.y - dm.h / 2;
        // port of the observed socket: a link may carry several sockets, so look for the name among them
        const port = pr => {
          for (const [k, pt] of Object.entries(anchors)) {
            if (k.startsWith(key + "|") && k.slice(key.length + 1).split(",").includes(pr.socket)) return pt;
          }
          return lr ? { x: p.x + dm.w / 2, y: p.y } : { x: p.x, y: p.y + dm.h / 2 };
        };
        const used = new Map();  // port position -> probes already hooked there
        list.forEach(pr => {
          const pt = port(pr), id = pt.x + "," + pt.y, i = used.get(id) || 0;
          used.set(id, i + 1);
          const at = lr ? { x: pt.x - left + WIRE, y: pt.y - top + i * SPREAD } : { x: pt.x - left + i * SPREAD, y: pt.y - top + WIRE };
          const g0 = probeGlyph(pr, nodes[key].g, at.x, at.y, lr ? -WIRE : 0, lr ? -i * SPREAD : -WIRE);
          probeEls[pr.id] = g0;
        });
      }
      // Probes on the sockets of tasks that a block stands for (loop counter, Switcher): on the header of the block.
      const owners = (rawGraph && rawGraph.structures && rawGraph.structures.owners) || {};
      const perBlock = new Map();
      for (const pr of graph.probes || []) {
        if (opts.probeFilter && !opts.probeFilter(pr)) continue;
        if (graph.byId[pr.task] || owners[pr.task] == null) continue;
        let b = owners[pr.task];
        while (b != null && !blockRects.has(b)) b = blockById.get(b) ? blockById.get(b).parent : null;
        if (b != null) perBlock.set(b, [...(perBlock.get(b) || []), pr]);
      }
      for (const [b, list] of perBlock) {
        const r = blockRects.get(b);
        list.forEach((pr, i) => {
          probeEls[pr.id] = probeGlyph(pr, nodeLayer, r[2] - 16 - i * 18, r[1] + 13, 0, 0);
          probeEls[pr.id].classList.add("on-block");
        });
      }
      updateProbes();
    }

/* debug: begin */
    /*
     * With "Sockets" on, a link also says what it carries: the first values of its output socket, as the debug state last
     * read them (at the pause or the last step; the page cannot read a socket while the sequence runs).
     */
    const HEAD = 4;
    const fmtValue = v => v == null ? "nan" : Number.isInteger(v) ? String(v) : String(+v.toPrecision(3));
    function showValues(d) {
      const ws = new Map(((d && d.workspace) || []).filter(w => w.head).map(w => [w.task + "|" + w.name, w]));
      for (const ed of edges) {
        if (!ed.label) continue;
        const seen = new Set(), parts = [];
        for (const [a, , s] of ed.data.sockets) {
          const w = ws.get(s + "|" + a);
          if (!w || seen.has(s + "|" + a)) continue;
          seen.add(s + "|" + a);
          parts.push(`${a.replace(/\d+$/, "")} = [${w.head.slice(0, HEAD).map(fmtValue).join(", ")}${w.elmts > HEAD ? ", …" : ""}]`);
        }
        // the names on a first line, the values under them (one line per output socket, two at most)
        ed.label.textContent = "";
        ed.label.setAttribute("y", ed.mid.y - 4 - 11 * Math.min(parts.length, 2));
        svg("tspan", { x: ed.mid.x }, ed.label).textContent = ed.base;
        parts.slice(0, 2).forEach(t => { svg("tspan", { x: ed.mid.x, dy: 11 }, ed.label).textContent = t; });
        if (parts.length > 2) svg("tspan", { x: ed.mid.x, dy: 11 }, ed.label).textContent = `(+${parts.length - 2} more)`;
      }
    }

    /*
     * Step-by-step mode (opts.debug() returns the position {paused, last, next}): the task that ran last is outlined, the one
     * that runs next is dashed. A tap is not a box of the graph, its mark goes to the task it observes.
     */
    function updateDebug() {
      if (!vm || !opts.debug) return;
      const d = opts.debug();
      showValues(d);
      for (const key in nodes) {
        const g0 = nodes[key].g;
        g0.classList.remove("dbg-next", "dbg-last", "dbg-hit");
        for (const old of g0.querySelectorAll(".dbg-bp")) old.remove();
        const tag = g0.querySelector(".dbg-tag");
        if (tag) tag.textContent = "";
      }
      if (d && d.breakpoints) {   // breakpoints: a dot at the top corner of the task, left for "before", right for "after" (hollow: disabled, bigger: with a condition)
        const byNode = new Map();
        for (const b of d.breakpoints) {
          const n = vm.nodes.find(m => m.members.includes(b.task));
          if (!n || !nodes[n.key]) continue;
          const k = n.key + "|" + (b.when === "before" ? "before" : "after");
          (byNode.get(k) || byNode.set(k, { key: n.key, before: b.when === "before", list: [] }).get(k)).list.push(b);
        }
        for (const { key, before, list } of byNode.values()) {
          const isHit = d.hit && list.some(b => b.id === d.hit.id);
          const c = svg("circle", { class: "dbg-bp" + (list.some(b => b.enabled) ? "" : " off") + (list.some(b => b.condition) ? " cond" : "") +
            (isHit ? " hit" : ""), cx: before ? 0 : NODE_W, cy: 0, r: 4 }, nodes[key].g);
          const t = svg("title", {}, c);
          t.textContent = list.map(b => (b.enabled ? "" : "(off) ") + "break " + (before ? "before" : "after") + (b.condition ? " if " + b.condition : "")).join("\n");
          if (isHit) nodes[key].g.classList.add("dbg-hit");
        }
      }
      if (!d || !d.paused) return;
      const nodeOf = id => {
        let n = vm.nodes.find(m => m.members.includes(id));
        if (!n) { const pr = (graph.probes || []).find(p => p.tap_task === id); if (pr) n = vm.nodes.find(m => m.members.includes(pr.task)); }
        return n && nodes[n.key];
      };
      const mark = (id, cls, text) => {
        const nd = id === null || id === undefined ? null : nodeOf(id);
        if (!nd) return;
        nd.g.classList.add(cls);
        let tag = nd.g.querySelector(".dbg-tag");
        if (!tag) tag = svg("text", { class: "dbg-tag", x: 4, y: -6 }, nd.g);
        tag.textContent = tag.textContent ? tag.textContent + " · " + text : text;
      };
      mark(d.last, "dbg-last", "ran");
      mark(d.next, "dbg-next", "next");
    }
/* debug: end */

    /** "N probes · +x per frame": the summed average duration of the tap tasks, i.e. what observing costs the sequence. */
    function updateProbeCost() {
      const list = (opts.onProbe && graph && graph.probes) || [];
      if (!list.length || !last) { probePill.style.display = "none"; return; }
      let total = 0;
      for (const pr of list) { const t = last.tasks[pr.tap_task]; if (t && t.n_calls) total += t.avg_duration; }
      const observed = list.filter(pr => opts.isObserving && opts.isObserving(pr.id)).length;
      probePill.style.display = "";
      probePill.innerHTML = `${list.length} probe${list.length > 1 ? "s" : ""}${observed ? ` · ${observed} observed` : ""} · ` +
        `<b class="mono">+${formatDuration(total)}</b> / frame`;
    }

    function updateProbes() {
      if (typeof updateProbeCost === "function") updateProbeCost();
      for (const id in probeEls) probeEls[id].classList.toggle("on", !!(opts.isObserving && opts.isObserving(id)));
    }

    function showProbeTip(pr, evt) {
      const cost = last && last.tasks[pr.tap_task];
      tip.innerHTML = `<h3>${esc(pr.name)} <span class="k">· probe · ${esc(pr.type.replace("_", " "))}</span></h3>` +
        `<div class="k">on ${esc(graph.byId[pr.task].module)} · ${esc(pr.socket)}</div>` +
        `<div>one frame in ${pr.every} · up to ${pr.elmts} values · at most ${pr.fps} per second</div>` +
        `<div class="k">${cost && cost.n_calls ? "tap cost " + formatDuration(cost.avg_duration) + " per frame" : "idle: nobody observes it"}</div>` +
        `<div class="k">click to observe</div>`;
      tip.style.display = "block";
      moveTip(evt);
    }/* probes: end */

    function updateStats() {
      if (!last || !vm) return;
      const stats = vm.nodes.map(n => [n, nodeStats(n)]);
      const parts = snapshotParts(last), maxShare = {};
      for (const [, st] of stats) if (st) maxShare[st.part] = Math.max(maxShare[st.part] || 1e-12, st.share);
      for (const [n, st] of stats) {
        const d = nodes[n.key];
        if (!d || !st) continue;
        const active = st.n_calls > 0;
        d.dur.textContent = active ? formatDuration(st.avg_duration) : "–";
        // the bar of a radio shows how full its FIFO is, its share of time being computed apart
        const fifo = parts[st.part] && parts[st.part].fifo;
        const r = fifo ? (fifo.capacity ? fifo.level / fifo.capacity : 0) : st.share / maxShare[st.part];
        d.heatBar.setAttribute("width", (d.barW * r).toFixed(1));
        d.heatBar.setAttribute("fill", heat(r));
        d.g.style.setProperty("--heat", active ? heat(r) : "");
        d.g.classList.toggle("heated", active);
        const stopping = st.stopped_per_sec > 0 && st.stopped_ratio >= 0.001;
        d.g.classList.toggle("stopping", stopping);
        if (stopping) d.stopTxt.textContent = `⊘ ${formatRatio(st.stopped_ratio)} stopped · ${formatRate(st.stopped_per_sec)}/s`;
      }
      // pipeline: how many frames wait in each buffer
      const levels = new Map((last.buffers || []).map(b => [b.stages.join(">"), b]));
      for (const b of buffers) {
        const lv = b.stages && levels.get(b.stages.join(">"));
        if (!lv) continue;
        const size = lv.size || b.size, r = size ? Math.min(1, lv.level / size) : 0;
        b.tag.textContent = size ? `buffer ${lv.level} / ${size}` : `buffer ${lv.level}`;
        b.fill.setAttribute("width", (44 * r).toFixed(1));
        b.fill.setAttribute("fill", heat(r));
      }
    }

    function formatRatio(r) {
      return r >= 0.1 ? `${(100 * r).toFixed(0)} %` : r >= 0.01 ? `${(100 * r).toFixed(1)} %` : `${(100 * r).toFixed(2)} %`;
    }

    let stop = () => {}, reloading = false;
    const setGraph = g => {
      rawGraph = g;
      graph = g;
/* probes: begin */      // Taps (g.probes, see SequenceMonitor.add_tap) are drawn as probes on the task they observe, not as boxes.
      // Only when the caller handles clicks on probes (opts.onProbe): the plain /graph page keeps its boxes.
      if (opts.onProbe && g.probes && g.probes.length && opts.tapProbes !== false) {
        const hidden = new Set(g.probes.map(p => p.tap_task));
        graph = Object.assign({}, g, {
          tasks: g.tasks.filter(t => !hidden.has(t.id)),
          edges: g.edges.filter(e => !hidden.has(e.source) && !hidden.has(e.target)),
        });
      }
/* probes: end */
      // Control flow (g.structures, see spulse/structures.py): the Switcher and Iterator tasks give way to blocks.
      const st = g.structures;
      blocks = null; glyphs = null; cases = null;
      if (st) postJSON(opts.server + "/api/controls", { name: "structures", value: showStruct ? 1 : 0 }).catch(() => {});  // the step by step follows what is drawn
      if (st && showStruct) {
        const gone = new Set(st.hidden);
        const hide = new Set(graph.tasks.filter(t => gone.has(t.id)).map(t => t.id));
        const live = new Set(graph.tasks.map(t => t.id));
        graph = Object.assign({}, graph, {
          tasks: graph.tasks.filter(t => !hide.has(t.id)),
          edges: graph.edges.filter(e => !gone.has(e.source) && !gone.has(e.target))
            .concat(st.edges.filter(e => live.has(e.source) && live.has(e.target))),
        });
        blocks = st.blocks;
        glyphs = st.glyphs || {}; cases = st.cases || {};   // Switcher tasks drawn as a demultiplexer / multiplexer
      }
      // Pipeline (g.pipeline, see spulse/pipeline.py): a block per stage around its tasks (and around the loops and conditions
      // it holds); the push / pull tasks of the adaptors are hidden, unless opts.adaptors, and the links go across the stages.
      const pl = g.pipeline;
      if (pl) {
        if (!opts.adaptors) {
          const gone = new Set(pl.adaptors);
          const live = new Set(graph.tasks.filter(t => !gone.has(t.id)).map(t => t.id));
          graph = Object.assign({}, graph, {
            tasks: graph.tasks.filter(t => !gone.has(t.id)),
            edges: graph.edges.filter(e => !gone.has(e.source) && !gone.has(e.target))
              .concat(pl.edges.filter(e => live.has(e.source) && live.has(e.target))),
          });
        }
        const stageOf = {};
        for (const s of pl.stages) for (const id of s.tasks) stageOf[id] = "stage" + s.id;
        const inner = (blocks || []).map(b => b.parent != null ? b : Object.assign({}, b, { parent: stageOf[b.tasks[0]] }));
        blocks = pl.stages.map(s => ({ id: "stage" + s.id, kind: "stage", label: s.label, tasks: s.tasks, parent: null })).concat(inner);
      }
      graph.byId = Object.fromEntries(graph.tasks.map(t => [t.id, t]));
      groups = findRepeatedGroups(graph);
      expanded = new Set(); last = null;
      tip.style.display = "none";
      setMode(compact);
    };
    const ready = global.dagre ? Promise.resolve() : loadScript(opts.server + "/vendor/dagre.min.js");
    Promise.all([ready, feed.graph()]).then(([, g]) => {
      setGraph(g);
      stop = feed.stats(g.period || 1, snap => {
        err.style.display = "none";
        if (!snap || reloading) return;
        // The process restarted (e.g. a control rebuilt the sequence): the graph is another one.
        if (snap.graph_id && graph.id && snap.graph_id !== graph.id) {
          reloading = true;
          feed.graph().then(setGraph).catch(() => {}).then(() => { reloading = false; });
          return;
        }
        ctrls.sync(snap.controls);
        last = snap;
        status.set(runDot(snap), runLabel(snap));
        /* probes: begin */updateProbeCost();/* probes: end */
        ratePills.innerHTML = (snap.rates || []).map(r =>
          `<span class="pill" title="${formatCount(r.total)} since the start">${esc(r.label)} ` +
          `<b class="mono">${formatRate(r.per_sec)}</b> / s</span>`).join("");
        updateStats();
      }, e => { status.set(false, "disconnected"); err.style.display = "block"; err.textContent = "Server unreachable: " + e.message; });
    }).catch(e => { status.set(false, "disconnected"); err.style.display = "block"; err.textContent = "Error: " + e.message; });
    setMode(compact);

    return { /* probes: begin */refreshProbes: updateProbes, /* probes: end *//* debug: begin */refreshDebug: updateDebug, /* debug: end */destroy() { stop(); untheme(); ctrls.destroy(); if (ro) ro.disconnect(); root.remove(); } };
  }

  global.SPUlse = { mountGraph, mountTop, formatDuration };
})(window);
