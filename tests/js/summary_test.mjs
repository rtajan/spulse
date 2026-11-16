// Run with JavaScriptCore (jsc -m) by tests/test_js.py.
import { summaryTiles, SUMMARY_ITEMS } from "../../spulse/static/sdk/summary.js";
import { fieldsFor, toggleChoice } from "../../spulse/static/sdk/inspector-logic.js";

let failed = 0;
function check(name, cond) { print((cond ? "ok   " : "FAIL ") + name); if (!cond) failed++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const prev = { time: 10, uptime: 9, total_duration: 1.0, tasks: [{ n_calls: 1000, calls_per_sec: 500 }], rates: [] };
const last = { time: 11, uptime: 21.4, total_duration: 1.2, tasks: [{ n_calls: 13560, calls_per_sec: 698 }],
  rates: [{ name: "crc_ok", label: "CRC OK", per_sec: 12.34, total: 500 }, { name: "det", label: "Detected", per_sec: 150, total: 9000 }],
  parts: [{ fifo: null }] };
const graph = { socket_bytes: 16384 };

const all = summaryTiles(last, prev, graph);
const byKey = Object.fromEntries(all.map(t => [t.key, t]));
check("default tiles, rates in place, no FIFO without a radio",
  eq(all.map(t => t.key), ["uptime", "frames", "fps", "rate:crc_ok", "rate:det", "perframe", "load", "mem"]));
check("the figures of the top", byKey.uptime.text === "0:21" && byKey.frames.text === "13,560" && byKey.fps.text === "698"
  && byKey.mem.text === "16.0 KiB");
check("time per frame and load between the two samples", byKey.perframe.text === "15.9 µs" && byKey.load.text === "20 %"
  && Math.abs(byKey.load.gauge - 0.2) < 1e-9);
check("rates: label of the server, value and total", byKey["rate:crc_ok"].label === "CRC OK / s" && byKey["rate:crc_ok"].text === "12.3"
  && byKey["rate:crc_ok"].title === "500 since the start");

const some = summaryTiles(last, prev, graph, ["load", "rate:det", "fps", "rate:nope", "bogus"], { fps: "Trames / s", "rate:det": "Détectées" });
check("chosen tiles in the given order, unknown ones left out", eq(some.map(t => t.key), ["load", "rate:det", "fps"]));
check("labels changed", some[1].label === "Détectées" && some[2].label === "Trames / s" && some[0].label === "Processing load");

const radio = summaryTiles({ ...last, parts: [{ fifo: null }, { fifo: { level: 8, capacity: 64 } }] }, prev, graph, ["fifo"]);
check("FIFO of a radio", radio.length === 1 && radio[0].text === "8 / 64" && radio[0].gauge === 0.125);
check("first sample: no time per frame yet", summaryTiles(last, null, graph, ["perframe", "load"]).every(t => t.text === "–"));
check("no sample at all", summaryTiles(undefined, undefined, undefined, ["uptime", "mem"]).every(t => t.text === "–"));

// the settings panel: a list of check boxes for the tiles
const field = fieldsFor({ properties: { items: { type: "array", items: { type: "string", "x-choices": SUMMARY_ITEMS }, default: SUMMARY_ITEMS } } })[0];
check("an array of choices is a list of check boxes", field.kind === "checks" && eq(field.options, SUMMARY_ITEMS));
check("untick a tile", eq(toggleChoice(field, undefined, "mem", false).value, SUMMARY_ITEMS.filter(k => k !== "mem")));
check("tick it again: back to the default", toggleChoice(field, SUMMARY_ITEMS.filter(k => k !== "mem"), "mem", true).unset === true);
check("a ticked tile goes to its place, off-list values stay",
  eq(toggleChoice(field, ["load", "rate:det"], "fps", true).value, ["fps", "load", "rate:det"]) &&
  eq(toggleChoice(field, ["uptime", "load"], "fps", true).value, ["uptime", "fps", "load"]));

print(failed ? `${failed} FAILED` : "all passed");
