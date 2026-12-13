import { registerWidget } from "../sdk/widget.js";
import { drawAxes } from "../sdk/plot.js";
import { CanvasWidget } from "./canvas-base.js";
import { positions, toLocalKm, fromLocalKm, updateTracks, tileZoom, tileCorner, tilesCovering, tileUrl } from "../sdk/table-logic.js";

/** The objects of a table that have a position (lat, lon fields), with their tracks, on a local map in km; under them, the tiles of a web map when ``tiles`` gives their address (none by default: nothing leaves the machine). */
export class MapWidget extends CanvasWidget {
  static manifest = {
    type: "map", label: "Map", apiVersion: 1,
    description: "The rows of a table (spulse.Table) that have a latitude and a longitude, as points with their recent track and a label, on a local map in km around a center (the receiver, or the first positions). Range rings around the receiver. Optional background map from a tile server (e.g. OpenStreetMap). Wheel to zoom, drag to pan.",
    accepts: ["records"],
    props: { type: "object", properties: {
      lat: { type: "string", default: "lat", description: "Field of the latitude, in degrees." },
      lon: { type: "string", default: "lon", description: "Field of the longitude, in degrees." },
      label: { type: "string", default: "", description: "Field written beside each point, after the key (e.g. callsign); empty: the key alone." },
      heading: { type: "string", default: "", description: "Field of the heading in degrees (0 = north): the point becomes an arrow." },
      receiver: { type: "array", items: { type: "number" }, minItems: 2, maxItems: 2, description: "[lat, lon] of the receiver: the center of the map and of the range rings." },
      rings: { type: "number", minimum: 0, default: 50, description: "Distance between range rings, in km (0: none)." },
      range: { type: "number", minimum: 0, default: 0, description: "Half-width shown, in km (0: fit the positions)." },
      track: { type: "integer", minimum: 0, maximum: 1000, default: 60, description: "Positions kept per object for its track (0: none)." },
      tiles: { type: "string", default: "", description: "Address of the tiles of a background map, with {z}, {x}, {y} (and {s}: a, b or c), e.g. https://tile.openstreetmap.org/{z}/{x}/{y}.png. Empty: no background, nothing is fetched." },
      attribution: { type: "string", default: "© OpenStreetMap contributors", description: "Credit written at the bottom right of the background map (the tile servers require it)." },
      opacity: { type: "number", minimum: 0, maximum: 1, default: 0.85, description: "Opacity of the background map." } } },
    size: { w: 6, h: 8, minW: 3, minH: 3 },
  };

  start() { this.tracks = new Map(); this.center = null; this.auto = 50; this.images = new Map(); }

  /** The image of a tile, loaded once (draws again when it arrives); null while it loads or when it failed. */
  tile(url) {
    let img = this.images.get(url);
    if (!img) {
      if (this.images.size > 400) this.images.delete(this.images.keys().next().value);   // the oldest first
      img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => this.requestRender();
      img.src = url;
      this.images.set(url, img);
    }
    return img.complete && img.naturalWidth ? img : null;
  }

  /** The tiles under the view: each one placed by its corners, so it lines up with the km axes. */
  drawTiles(ctx, box, xr, yr, px, py, lat0, lon0, colors) {
    const p = this.props;
    const [latS, lonW] = fromLocalKm(xr[0], yr[0], lat0, lon0), [latN, lonE] = fromLocalKm(xr[1], yr[1], lat0, lon0);
    const z = tileZoom((xr[1] - xr[0]) / box.w, lat0);
    ctx.save();
    ctx.globalAlpha = p.opacity ?? 0.85;
    const hex = /^#([0-9a-f]{6})$/i.exec((colors.panel || "").trim());
    if (hex && parseInt(hex[1].slice(0, 2), 16) + parseInt(hex[1].slice(2, 4), 16) + parseInt(hex[1].slice(4), 16) < 384)
      ctx.filter = "invert(1) hue-rotate(180deg) brightness(0.9) contrast(0.9)";   // a dark theme: a dark map, same hues
    for (const t of tilesCovering(latS, lonW, latN, lonE, z)) {
      const img = this.tile(tileUrl(p.tiles, t));
      if (!img) continue;
      const [la0, lo0] = tileCorner(t.xs, t.y, z), [la1, lo1] = tileCorner(t.xs + 1, t.y + 1, z);
      const [x0, y0] = toLocalKm(la0, lo0, lat0, lon0), [x1, y1] = toLocalKm(la1, lo1, lat0, lon0);
      const X0 = Math.floor(px(x0)), Y0 = Math.floor(py(y0));
      ctx.drawImage(img, X0, Y0, Math.ceil(px(x1)) - X0, Math.ceil(py(y1)) - Y0);
    }
    ctx.restore();
    if (p.attribution) {
      ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "right"; ctx.textBaseline = "bottom";
      const w = ctx.measureText(p.attribution).width;
      ctx.fillStyle = colors.panel; ctx.globalAlpha = 0.8; ctx.fillRect(box.x + box.w - w - 8, box.y + box.h - 15, w + 8, 15);
      ctx.globalAlpha = 1; ctx.fillStyle = colors.muted; ctx.fillText(p.attribution, box.x + box.w - 4, box.y + box.h - 2);
    }
  }

  // a table, not a frame: the base class draws once it has something in this.frame
  onData(value) {
    if (!value || !value.rows) return;
    const p = this.props;
    const pts = positions(value.rows, p.lat || "lat", p.lon || "lon");
    updateTracks(this.tracks, pts, Math.max(1, p.track ?? 60));
    if (p.receiver && p.receiver.length === 2) this.center = p.receiver;
    else if (!this.center && pts.length) this.center = [pts.reduce((s, q) => s + q.lat, 0) / pts.length, pts.reduce((s, q) => s + q.lon, 0) / pts.length];
    this.pts = pts;
    this.frame = value;
    this.requestRender();
  }

  draw(ctx, w, h, colors) {
    const p = this.props, box = { x: 44, y: 8, w: w - 54, h: h - 30 };
    if (box.w < 40 || box.h < 40) return;
    const pts = this.pts || [];
    if (!this.center) {
      ctx.fillStyle = colors.muted; ctx.font = "12px system-ui, sans-serif";
      ctx.fillText(`${this.frame.rows.length} rows, none with a position yet`, 12, 20);
      return;
    }
    const [lat0, lon0] = this.center, km = (a, b) => toLocalKm(a, b, lat0, lon0);
    let far = 1;
    for (const q of pts) { const [x, y] = km(q.lat, q.lon); far = Math.max(far, Math.abs(x), Math.abs(y)); }
    this.auto = Math.max(far * 1.15, this.auto * 0.98);   // grows at once, shrinks slowly
    const half = p.range > 0 ? p.range : this.auto, ratio = box.w / box.h;
    const full = ratio >= 1 ? [[-half * ratio, half * ratio], [-half, half]] : [[-half, half], [-half / ratio, half / ratio]];
    const xr = this.axisRange("x", full[0]), yr = this.axisRange("y", full[1]);
    this.plot = { box, xr, yr, xlim: null, ylim: null, equal: true };
    const { px, py } = drawAxes(ctx, box, xr, yr, colors, { xTicks: 6, yTicks: 5, xLabel: v => `${+v.toPrecision(3)} km`, yLabel: v => `${+v.toPrecision(3)}` });
    ctx.save();
    ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
    if (p.tiles) this.drawTiles(ctx, box, xr, yr, px, py, lat0, lon0, colors);
    if (p.receiver && p.receiver.length === 2) {
      const step = p.rings ?? 50, scale = box.w / (xr[1] - xr[0]);
      ctx.strokeStyle = colors.muted; ctx.globalAlpha = 0.5; ctx.setLineDash([3, 4]);
      ctx.font = "10px system-ui, sans-serif"; ctx.fillStyle = colors.muted; ctx.textAlign = "left";
      if (step > 0) for (let r = step, n = 0; n < 20 && r < 4 * Math.max(Math.abs(xr[0]), Math.abs(xr[1]), Math.abs(yr[0]), Math.abs(yr[1])); r += step, n++) {
        ctx.beginPath(); ctx.arc(px(0), py(0), r * scale, 0, 2 * Math.PI); ctx.stroke();
        ctx.fillText(`${r} km`, px(0) + 3, py(0) - r * scale - 6);
      }
      ctx.setLineDash([]); ctx.globalAlpha = 1;
      ctx.fillStyle = colors.text;
      ctx.fillRect(px(0) - 3, py(0) - 3, 6, 6);
    }
    ctx.lineWidth = 2; ctx.strokeStyle = colors.accent; ctx.globalAlpha = 0.45;
    for (const tr of this.tracks.values()) {
      if (tr.length < 2) continue;
      ctx.beginPath();
      tr.forEach(([a, b], i) => { const [x, y] = km(a, b); i ? ctx.lineTo(px(x), py(y)) : ctx.moveTo(px(x), py(y)); });
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    ctx.font = "11px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    for (const q of pts) {
      const [x, y] = km(q.lat, q.lon), X = px(x), Y = py(y), hd = p.heading ? q.row.fields[p.heading] : null;
      ctx.fillStyle = colors.accent; ctx.strokeStyle = colors.panel; ctx.lineWidth = 2;
      ctx.beginPath();
      if (Number.isFinite(hd)) {   // an arrow pointing to the heading
        const a = hd * Math.PI / 180, s = Math.sin(a), c = -Math.cos(a);
        ctx.moveTo(X + 9 * s, Y + 9 * c); ctx.lineTo(X - 6 * s + 5 * c, Y - 6 * c - 5 * s); ctx.lineTo(X - 6 * s - 5 * c, Y - 6 * c + 5 * s); ctx.closePath();
      } else ctx.arc(X, Y, 5, 0, 2 * Math.PI);
      ctx.stroke(); ctx.fill();
      const extra = p.label ? q.row.fields[p.label] : null;
      ctx.fillStyle = colors.text;
      if (p.tiles) { ctx.strokeStyle = colors.panel; ctx.lineWidth = 3; ctx.strokeText(extra != null && extra !== "" ? `${q.key} ${extra}` : q.key, X + 10, Y); }
      ctx.fillText(extra != null && extra !== "" ? `${q.key} ${extra}` : q.key, X + 10, Y);
    }
    ctx.restore();
    ctx.fillStyle = colors.muted; ctx.font = "10px system-ui, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillText(`${pts.length} / ${this.frame.rows.length} placed · center ${lat0.toFixed(4)}°, ${lon0.toFixed(4)}°`, box.x + 4, box.y + 3);
  }
}
registerWidget(MapWidget);
