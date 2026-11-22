/*
 * Pure logic of the SDK (no DOM, no network): reading manifests, binding sources to
 * widgets and checking properties. Kept apart so it can be tested without a browser.
 */

export const SOURCE_TYPES = ["graph", "task_stats", "scalar", "control", "state", "vector", "complex_vector", "records"];
export const API_VERSION = 1;

/** Source roles of a manifest: `{role: {accepts, required, label}}`. */
export function manifestRoles(manifest) {
  if (manifest.sources) {
    const roles = {};
    for (const [role, r] of Object.entries(manifest.sources)) {
      roles[role] = { accepts: r.accepts, required: r.required !== false, label: r.label || role, default: r.default };
    }
    return roles;
  }
  if (manifest.accepts) return { source: { accepts: manifest.accepts, required: true, label: "source" } };
  return {};
}

/** Problems with a manifest itself (an empty list if usable). */
export function checkManifest(manifest) {
  const errors = [];
  if (!manifest || typeof manifest !== "object") return ["no manifest"];
  if (typeof manifest.type !== "string" || !/^[a-z][a-z0-9-]*$/.test(manifest.type)) errors.push("invalid type");
  if (typeof manifest.label !== "string") errors.push("missing label");
  if ((manifest.apiVersion || 1) > API_VERSION) {
    errors.push(`needs widget API ${manifest.apiVersion}, this page provides ${API_VERSION}`);
  }
  if (manifest.accepts && manifest.sources) errors.push("accepts and sources together");
  for (const role of Object.values(manifestRoles(manifest))) {
    for (const t of role.accepts || []) if (!SOURCE_TYPES.includes(t)) errors.push(`unknown source type ${t}`);
  }
  return errors;
}

/**
 * The sources a widget may take by itself when its layout names none. The internal ones are never candidates (`debug:*`, the socket
 * the debugger shows), and the taps SPUlse puts on every socket (`auto`) only when the script declares no tap of its own: a script
 * that declares one tap and a widget that omits `source` get that tap, instead of an error that lists every socket of the sequence.
 */
export function candidateSources(spec, sources) {
  const fit = sources.filter(s => spec.accepts.includes(s.type) && !s.id.startsWith("debug:"));
  const own = fit.filter(s => !s.auto);
  return own.length ? own : fit;
}

/**
 * Bind the sources of a widget entry of the layout to the roles of its manifest.
 * `sources` is the list of declared sources (`{id, type, ...}`). A role with a `default` source
 * is bound to it when the layout says nothing and the server declares it.
 * Returns `{bindings: {role: id}, errors: [string]}`; a role with an error is not bound.
 */
export function resolveSources(entry, manifest, sources) {
  const roles = manifestRoles(manifest);
  const declared = entry.sources || (entry.source ? { source: entry.source } : {});
  const bindings = {}, errors = [];
  for (const role of Object.keys(declared)) {
    if (!(role in roles)) errors.push(`unknown source role "${role}"`);
  }
  for (const [role, spec] of Object.entries(roles)) {
    const id = declared[role];
    if (id) {
      const src = sources.find(s => s.id === id);
      if (!src) errors.push(`unknown source "${id}"`);
      else if (!spec.accepts.includes(src.type)) {
        errors.push(`source "${id}" is ${src.type}, "${role}" accepts ${spec.accepts.join(", ")}`);
      } else bindings[role] = id;
      continue;
    }
    if (spec.default) {  // a conventional source of the role, when the server declares it
      const dflt = sources.find(s => s.id === spec.default && spec.accepts.includes(s.type));
      if (dflt) { bindings[role] = dflt.id; continue; }
      if (spec.required) errors.push(`source "${spec.default}" is not declared by the server: choose one for "${role}"`);
      continue;
    }
    const candidates = candidateSources(spec, sources);
    if (candidates.length === 1) bindings[role] = candidates[0].id;
    else if (spec.required) {
      errors.push(candidates.length
        ? `several sources fit "${role}" (${candidates.map(s => s.id).join(", ")}): choose one`
        : `no source of type ${spec.accepts.join(" or ")} for "${role}"`);
    }
  }
  return { bindings, errors };
}

const TYPE_CHECKS = {
  string: v => typeof v === "string",
  number: v => typeof v === "number" && Number.isFinite(v),
  integer: v => Number.isInteger(v),
  boolean: v => typeof v === "boolean",
  object: v => v !== null && typeof v === "object" && !Array.isArray(v),
  array: Array.isArray,
};

/**
 * Check `props` against the JSON Schema of a manifest (a subset: type, enum, minimum,
 * maximum, default; unknown properties are errors). Returns `{props, errors}` where
 * `props` has the defaults filled in.
 */
export function applyProps(schema, props) {
  const given = props || {};
  const out = {}, errors = [];
  const defs = (schema && schema.properties) || {};
  for (const key of Object.keys(given)) {
    if (!(key in defs)) errors.push(`unknown property "${key}"`);
  }
  for (const [key, def] of Object.entries(defs)) {
    if (!(key in given)) {
      if ("default" in def) out[key] = def.default;
      continue;
    }
    const v = given[key];
    const check = TYPE_CHECKS[def.type];
    if (check && !check(v)) { errors.push(`property "${key}" must be ${def.type}`); continue; }
    if (def.enum && !def.enum.includes(v)) { errors.push(`property "${key}" must be one of ${def.enum.join(", ")}`); continue; }
    if (typeof v === "number" && def.minimum !== undefined && v < def.minimum) { errors.push(`property "${key}" must be >= ${def.minimum}`); continue; }
    if (typeof v === "number" && def.maximum !== undefined && v > def.maximum) { errors.push(`property "${key}" must be <= ${def.maximum}`); continue; }
    out[key] = v;
  }
  return { props: out, errors };
}

/**
 * The refresh period of a widget, in ms: its own `refresh` when it has one (0 included: every frame), else the page's
 * (`page.refresh` of the settings), else 0. A value that is not a number (null, undefined, a string) counts as not given.
 */
export function effectiveRefresh(own, page) {
  const ok = v => typeof v === "number" && Number.isFinite(v) && v >= 0;
  if (ok(own)) return own;
  return ok(page) ? page : 0;
}

/** Placement of a widget on the grid, as CSS values. */
export function gridPlacement(w) {
  return { gridColumn: `${w.x + 1} / span ${w.w}`, gridRow: `${w.y + 1} / span ${w.h}` };
}
