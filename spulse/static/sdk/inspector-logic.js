/*
 * Logic of the settings panel (no DOM): the form of a widget is generated from the JSON Schema
 * of its manifest, and an edit becomes a change of the layout entry of the widget.
 */
import { manifestRoles } from "./logic.js";

/**
 * The fields of the form for the `props` schema of a manifest.
 * Each field: `{key, kind, label, description, default, min, max, step, options}` where kind is
 * "select" (an enum), "integer", "number", "boolean", "text", "checks" (an array of strings picked from a list:
 * `items.enum` or `items["x-choices"]`, which also accepts values off the list) or "json" (other arrays and objects).
 * `section` is the `x-section` of the property ("display": a boolean shown as a toggle switch in the first section; `x-label` gives it a title other than its key, `x-bulk: false` keeps it out of "All on" / "All off").
 */
export function fieldsFor(schema) {
  const out = [];
  for (const [key, def] of Object.entries((schema && schema.properties) || {})) {
    let kind;
    const choices = def.type === "array" && def.items && (def.items.enum || def.items["x-choices"]);
    if (def.enum) kind = "select";
    else if (choices) kind = "checks";
    else if (def.type === "integer") kind = "integer";
    else if (def.type === "number") kind = "number";
    else if (def.type === "boolean") kind = "boolean";
    else if (def.type === "string") kind = "text";
    else kind = "json";
    out.push({ key, kind, label: def["x-label"] || key, bulk: def["x-bulk"] !== false, description: def.description || "", default: def.default,
      min: def.minimum, max: def.maximum, step: def.type === "integer" ? 1 : "any", options: def.enum || choices || null,
      section: def["x-section"] || "", scale: def["x-scale"] || "linear", logMin: def["x-logMin"], auto: def["x-auto"] || "auto" });
  }
  return out;
}

/**
 * Read the text typed in a field. Returns `{value}` (a value to store), `{unset: true}` (the field
 * was emptied: the property goes back to its default) or `{error}`.
 */
export function readField(field, raw) {
  switch (field.kind) {
    case "boolean": return { value: raw === true || raw === "true" };
    case "select": {
      if (raw === "" || raw === undefined) return { unset: true };
      const match = field.options.find(o => String(o) === String(raw));
      return match === undefined ? { error: `not one of ${field.options.join(", ")}` } : { value: match };
    }
    case "text": return raw === "" ? { unset: true } : { value: String(raw) };
    case "integer":
    case "number": {
      if (raw === "" || raw === null || raw === undefined) return { unset: true };
      const v = Number(raw);
      if (!Number.isFinite(v)) return { error: "not a number" };
      if (field.kind === "integer" && !Number.isInteger(v)) return { error: "must be an integer" };
      if (field.min !== undefined && v < field.min) return { error: `must be >= ${field.min}` };
      if (field.max !== undefined && v > field.max) return { error: `must be <= ${field.max}` };
      return { value: v };
    }
    default: {  // json
      if (String(raw).trim() === "") return { unset: true };
      try { return { value: JSON.parse(raw) }; } catch (e) { return { error: "not valid JSON" }; }
    }
  }
}

/**
 * The list of a "checks" field once `option` is ticked (`on`) or unticked: the order of the list is kept, a ticked
 * option goes where it stands among the options, values off the list (`"rate:crc_ok"`) stay. Returns `{value}`, or
 * `{unset: true}` when the list is back to the default.
 */
export function toggleChoice(field, current, option, on) {
  const list = [...(current ?? field.default ?? [])];
  let next = list.filter(v => v !== option);
  if (on) {
    const rank = field.options.indexOf(option);
    const at = next.findIndex(v => field.options.includes(v) && field.options.indexOf(v) > rank);
    if (at < 0) next.push(option); else next.splice(at, 0, option);
  }
  if (field.default && JSON.stringify(next) === JSON.stringify(field.default)) return { unset: true };
  return { value: next };
}

/** Text to show in a field for the current value (`undefined` means unset). */
export function showValue(field, value) {
  if (value === undefined) return field.kind === "boolean" ? field.default === true : "";
  if (field.kind === "json") return JSON.stringify(value);
  return value;
}

/** A copy of `entry` with property `key` set to `value` (or removed when `value` is undefined). */
export function withProp(entry, key, value) {
  const props = { ...(entry.props || {}) };
  if (value === undefined) delete props[key]; else props[key] = value;
  const out = { ...entry, props };
  if (!Object.keys(props).length) delete out.props;
  return out;
}

/** A copy of `entry` with the title changed (empty: removed). */
export function withTitle(entry, title) {
  const out = { ...entry };
  if (title) out.title = title; else delete out.title;
  return out;
}

/**
 * A copy of `entry` with the source of `role` set to `id` (empty: removed, so that the default or
 * unique source applies). The shorthand `source` is used for the role "source" when the entry has no `sources`.
 */
export function withSource(entry, role, id) {
  const out = { ...entry };
  const map = { ...(out.sources || (out.source ? { source: out.source } : {})) };
  if (id) map[role] = id; else delete map[role];
  delete out.source; delete out.sources;
  const keys = Object.keys(map);
  if (keys.length === 1 && keys[0] === "source") out.source = map.source;
  else if (keys.length) out.sources = map;
  return out;
}

/** The sources of a role as the form shows them: `[{id, label}]`, compatible ones only. */
export function sourceChoices(manifest, role, sources) {
  const spec = manifestRoles(manifest)[role];
  if (!spec) return [];
  return sources.filter(s => spec.accepts.includes(s.type)).map(s => ({ id: s.id, label: s.label ? `${s.id} (${s.label})` : s.id }));
}

/** The id of the source declared for `role` in `entry`, or "" when none. */
export function declaredSource(entry, role) {
  if (entry.sources && entry.sources[role]) return entry.sources[role];
  return role === "source" && entry.source ? entry.source : "";
}


export const SLIDER_STEPS = 1000;

/** A number with both bounds gets a slider next to its field. */
export function hasSlider(field) {
  return (field.kind === "integer" || field.kind === "number") && field.min !== undefined && field.max !== undefined && field.max > field.min;
}

/**
 * Slider position (0 to SLIDER_STEPS) of a value. The scale is linear, or logarithmic (`x-scale: "log"`) from `x-logMin` to the
 * maximum, with the far left reserved for the minimum itself (0 for a refresh period: "every frame").
 */
export function sliderPosition(field, value) {
  const { min, max } = field;
  const v = Math.min(max, Math.max(min, Number.isFinite(value) ? value : (field.default ?? min)));
  if (field.scale === "log") {
    const lo = field.logMin || Math.max(min, 1);
    if (v <= min && min < lo) return 0;
    const x = Math.min(max, Math.max(lo, v));
    return Math.round(1 + (Math.log(x / lo) / Math.log(max / lo)) * (SLIDER_STEPS - 1));
  }
  return Math.round((v - min) / (max - min) * SLIDER_STEPS);
}

/** The value for a slider position; the inverse of `sliderPosition`, rounded for an integer field. */
export function sliderValue(field, position) {
  const { min, max } = field;
  const p = Math.min(SLIDER_STEPS, Math.max(0, position));
  let v;
  if (field.scale === "log") {
    const lo = field.logMin || Math.max(min, 1);
    v = p === 0 && min < lo ? min : Math.max(min, lo * Math.pow(max / lo, (p - 1) / (SLIDER_STEPS - 1)));
  } else v = min + (p / SLIDER_STEPS) * (max - min);
  return field.kind === "integer" ? Math.round(v) : +v.toPrecision(4);
}
