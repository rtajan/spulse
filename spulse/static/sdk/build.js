/*
 * Building a widget element from a layout entry. Shared by the engine (the page) and by widgets
 * that open other widgets (the probe panel of the graph).
 */
import { widgetClass, Placeholder } from "./widget.js";
import { applyProps, resolveSources } from "./logic.js";

function placeholder(conn, entry, message) {
  const el = new Placeholder().init({ conn, id: entry.id, title: entry.title || entry.type });
  el.problems = [message];
  el.showError(message);
  return el;
}

/** The properties of a widget type that the settings give a value to: `{prop: value}` from the keys `<type>.<prop>`. */
export function settingsDefaults(conn, type, manifest) {
  const values = (conn.settings && conn.settings.values) || {};
  const known = (manifest.props && manifest.props.properties) || {};
  const out = {};
  for (const [key, v] of Object.entries(values)) {
    if (key.startsWith(type + ".") && key.slice(type.length + 1) in known) out[key.slice(type.length + 1)] = v;
  }
  return out;
}

/**
 * Build a widget element for one layout entry. Problems with its type, sources or
 * properties are shown in its own frame and never stop the other widgets; they are also
 * listed in `el.problems`.
 */
export function buildWidget(conn, entry, sources) {
  const cls = widgetClass(entry.type);
  if (!cls) return placeholder(conn, entry, `unknown widget type "${entry.type}"`);
  const manifest = cls.manifest;
  const { bindings, errors: srcErrors } = resolveSources(entry, manifest, sources);
  // under the layout: what the settings say is the default of this widget's properties (e.g. "graph.direction": "TB")
  const { props, errors: propErrors } = applyProps(manifest.props, { ...settingsDefaults(conn, entry.type, manifest), ...entry.props });
  const el = new cls().init({ conn, id: entry.id, title: entry.title, props, bindings });
  el.problems = [...srcErrors, ...propErrors];
  for (const e of el.problems) el.showError(e);
  return el;
}
