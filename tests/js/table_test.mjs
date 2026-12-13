// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { tableColumns, sortRows, cellText, ageText, positions, toLocalKm, updateTracks, fromLocalKm, tileZoom, tileCorner, tilesCovering, tileUrl } from "../../spulse/static/sdk/table-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const keys = rows => rows.map(r => r.key).join(",");

const rows = [
  { key: "A2", t: 100, n: 3, fields: { alt: 3000, call: "AFR12" } },
  { key: "A10", t: 105, n: 1, fields: { alt: 12000, speed: 410 } },
  { key: "B1", t: 90, n: 7, fields: { call: "EZY9" } },
];
const cols = tableColumns({ columns: [{ name: "call", label: "Callsign" }], rows });
check("columns: declared first, then the fields met", cols.map(c => c.name).join() === "call,alt,speed" && cols[0].label === "Callsign");
check("sort on age: newest first", keys(sortRows(rows, "age", false, 110)) === "A10,A2,B1");
check("sort on a number field, missing last", keys(sortRows(rows, "alt")) === "A2,A10,B1" && keys(sortRows(rows, "alt", true)) === "A10,A2,B1");
check("sort on the key, numbers in names in order", keys(sortRows(rows, "key")) === "A2,A10,B1");
check("sort on the number of updates, descending", keys(sortRows(rows, "n", true)) === "B1,A2,A10");
check("sort does not change the rows given", keys(rows) === "A2,A10,B1");
check("cells", cellText(3.14159265, 3) === "3.14" && cellText(12000) === "12000" && cellText(true) === "✓" && cellText(undefined) === "" && cellText("x") === "x");
check("ages", ageText(4.7) === "4 s" && ageText(125) === "2 min 05" && ageText(3780) === "1 h 03" && ageText(-1) === "0 s");
const pos = positions([{ key: "a", fields: { lat: 44.8, lon: -0.6 } }, { key: "b", fields: { lat: 44.8 } }, { key: "c", fields: { lat: 95, lon: 0 } }]);
check("positions: only rows with a valid latitude and longitude", pos.length === 1 && pos[0].key === "a" && pos[0].lon === -0.6);

let [x, y] = toLocalKm(45.0, 0.5, 44.0, -0.5);
check("local km: one degree of latitude is 111.2 km, of longitude 111.2 cos(lat0) km", Math.abs(y - 111.19) < 0.01 && Math.abs(x - 111.19 * Math.cos(44 * Math.PI / 180)) < 0.01);
[x] = toLocalKm(0, -179.5, 0, 179.5);
check("local km across the antimeridian", Math.abs(x - 111.19) < 0.01);
const tr = new Map();
updateTracks(tr, [{ key: "a", lat: 1, lon: 2 }, { key: "b", lat: 0, lon: 0 }], 2);
updateTracks(tr, [{ key: "a", lat: 1, lon: 2 }, { key: "b", lat: 0, lon: 0 }], 2);
updateTracks(tr, [{ key: "a", lat: 1.1, lon: 2 }, { key: "a2", lat: 5, lon: 5 }], 2);
updateTracks(tr, [{ key: "a", lat: 1.2, lon: 2 }, { key: "a2", lat: 5, lon: 5 }], 2);
check("tracks: a point only when it moves, the last ones kept, keys gone dropped", tr.get("a").length === 2 && tr.get("a")[1][0] === 1.2 && tr.get("a")[0][0] === 1.1 && !tr.has("b") && tr.get("a2").length === 1);

const [la, lo] = fromLocalKm(...toLocalKm(48.9, 2.6, 48.8, 2.3), 48.8, 2.3);
check("from local km: back to the same latitude and longitude", Math.abs(la - 48.9) < 1e-9 && Math.abs(lo - 2.6) < 1e-9);
check("tile zoom: 0 for the whole earth on 256 px, 19 at most, one more per halving", tileZoom(40075 / 256, 0) === 0 && tileZoom(1e-6, 45) === 19 && tileZoom(0.1, 48) === tileZoom(0.2, 48) + 1);
let [cl, co] = tileCorner(0, 0, 0);
check("tile corner: the world tile starts at 85.05° N, 180° W", Math.abs(cl - 85.0511) < 1e-3 && co === -180);
[cl, co] = tileCorner(1, 1, 1);
check("tile corner: the center of the world at zoom 1", Math.abs(cl) < 1e-9 && co === 0);
const ts = tilesCovering(48.8, 2.3, 48.9, 2.4, 10);
check("tiles covering a box around Paris at zoom 10", ts.length === 1 && ts[0].x === 518 && ts[0].y === 352);
check("tiles covering: none past the maximum", tilesCovering(-80, -170, 80, 170, 10, 64).length === 0);
check("tile url", tileUrl("https://{s}.tile.example/{z}/{x}/{y}.png", { x: 1, y: 2, z: 3 }) === "https://a.tile.example/3/1/2.png");

print(failed ? `${failed} failed` : "all passed");
