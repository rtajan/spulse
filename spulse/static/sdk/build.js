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
  const { props, errors: propErrors } = applyProps(manifest.props, entry.props);
  const el = new cls().init({ conn, id: entry.id, title: entry.title, props, bindings });
  el.problems = [...srcErrors, ...propErrors];
  for (const e of el.problems) el.showError(e);
  return el;
}
