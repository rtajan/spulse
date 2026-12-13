// Tables of objects updated by key (spulse.Table): the logic of the object table and the map, without the page.

/** The columns to show: those declared, then the other fields met in the rows, in the order they appear. */
export function tableColumns(value) {
  const cols = [...(value.columns || [])], known = new Set(cols.map(c => c.name));
  for (const r of value.rows || []) for (const k of Object.keys(r.fields || {})) if (!known.has(k)) { known.add(k); cols.push({ name: k, label: k }); }
  return cols;
}

/** The rows sorted on ``col``: ``age`` (newest first), ``n``, ``key`` or a field. Missing values go last. */
export function sortRows(rows, col, desc = false, now = 0) {
  const get = r => col === "age" ? now - r.t : col === "n" ? r.n : col === "key" ? r.key : (r.fields || {})[col];
  const out = [...rows];
  out.sort((a, b) => {
    const x = get(a), y = get(b);
    if (x == null || y == null) return (x == null) - (y == null);
    const c = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
    return desc ? -c : c;
  });
  return out;
}

/** A cell: numbers with ``digits`` significant digits, booleans as ✓ / ·, the rest as text, missing as empty. */
export function cellText(v, digits = 6) {
  if (v == null) return "";
  if (typeof v === "boolean") return v ? "✓" : "·";
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : String(+v.toPrecision(digits));
  return String(v);
}

/** A duration in seconds, short: 4 s, 2 min 05, 1 h 03. */
export function ageText(s) {
  s = Math.max(0, Math.floor(s));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")}`;
  return `${Math.floor(s / 3600)} h ${String(Math.floor(s / 60) % 60).padStart(2, "0")}`;
}

/** The rows that have a position: ``{key, lat, lon, row}``, with the field names given. */
export function positions(rows, lat = "lat", lon = "lon") {
  const out = [];
  for (const r of rows || []) {
    const a = (r.fields || {})[lat], b = (r.fields || {})[lon];
    if (Number.isFinite(a) && Number.isFinite(b) && Math.abs(a) <= 90 && Math.abs(b) <= 180) out.push({ key: r.key, lat: a, lon: b, row: r });
  }
  return out;
}

const EARTH_KM = 6371.0088;

/** East and north distances, in km, of (lat, lon) from (lat0, lon0): a local flat projection, right within a few hundred km. */
export function toLocalKm(lat, lon, lat0, lon0) {
  const k = Math.PI / 180 * EARTH_KM;
  let dlon = lon - lon0;
  if (dlon > 180) dlon -= 360; else if (dlon < -180) dlon += 360;
  return [dlon * k * Math.cos(lat0 * Math.PI / 180), (lat - lat0) * k];
}

/** Keep the last ``max`` positions of each key in ``tracks`` (a Map), a new point only when it moved; drop keys not in ``keys``. */
export function updateTracks(tracks, pts, max = 50) {
  const keys = new Set(pts.map(p => p.key));
  for (const k of [...tracks.keys()]) if (!keys.has(k)) tracks.delete(k);
  for (const p of pts) {
    const tr = tracks.get(p.key) || [];
    const last = tr[tr.length - 1];
    if (!last || last[0] !== p.lat || last[1] !== p.lon) tr.push([p.lat, p.lon]);
    if (tr.length > max) tr.splice(0, tr.length - max);
    tracks.set(p.key, tr);
  }
  return tracks;
}

/** The inverse of ``toLocalKm``: the latitude and longitude of a point ``x`` km east and ``y`` km north of the center. */
export function fromLocalKm(x, y, lat0, lon0) {
  const k = Math.PI / 180 * EARTH_KM;
  let lon = lon0 + x / (k * Math.cos(lat0 * Math.PI / 180));
  if (lon > 180) lon -= 360; else if (lon < -180) lon += 360;
  return [lat0 + y / k, lon];
}

/** The zoom level of web map tiles (256 px, Web Mercator) whose pixels are closest to ``kmPerPx`` at latitude ``lat``. */
export function tileZoom(kmPerPx, lat, max = 19) {
  const z = Math.round(Math.log2(2 * Math.PI * EARTH_KM * Math.cos(lat * Math.PI / 180) / (256 * kmPerPx)));
  return Math.min(max, Math.max(0, Number.isFinite(z) ? z : 0));
}

/** The latitude and longitude of the north-west corner of the tile ``(x, y)`` at zoom ``z`` (``x + 1``, ``y + 1``: south-east). */
export function tileCorner(x, y, z) {
  const n = 2 ** z;
  return [Math.atan(Math.sinh(Math.PI * (1 - 2 * y / n))) * 180 / Math.PI, x / n * 360 - 180];
}

/** The tiles ``{x, y, z}`` at zoom ``z`` that cover the box from ``[latS, lonW]`` to ``[latN, lonE]``, at most ``max`` (none past it). */
export function tilesCovering(latS, lonW, latN, lonE, z, max = 64) {
  const n = 2 ** z, clampLat = v => Math.max(-85.0511, Math.min(85.0511, v));
  const tx = lon => Math.floor((lon + 180) / 360 * n);
  const ty = lat => { const r = clampLat(lat) * Math.PI / 180; return Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n); };
  const x0 = tx(lonW), x1 = tx(lonE) < x0 ? tx(lonE) + n : tx(lonE), y0 = Math.max(0, ty(latN)), y1 = Math.min(n - 1, ty(latS));
  if ((x1 - x0 + 1) * (y1 - y0 + 1) > max) return [];
  const out = [];
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) out.push({ x: ((x % n) + n) % n, y, z, xs: x });
  return out;
}

/** The address of a tile from a template such as ``https://tile.openstreetmap.org/{z}/{x}/{y}.png`` (``{s}``: a, b or c). */
export function tileUrl(template, t) {
  return template.replace("{z}", t.z).replace("{x}", t.x).replace("{y}", t.y).replace("{s}", "abc"[(t.x + t.y) % 3]);
}
