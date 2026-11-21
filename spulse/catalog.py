"""The catalogue of the built-in widgets (``spulse/schemas/widgets.json``, generated from their manifests by
``scripts/gen_settings_schema.py``) and the checks a layout can get from it: properties and sources of each widget.

These are the rules of the page (spulse/static/sdk/logic.js) applied without a browser, so that an agent that writes a layout
sees the errors the page would show in the widgets' frames.
"""
import json
from pathlib import Path

CATALOGUE_PATH = Path(__file__).parent / "schemas" / "widgets.json"

# The type a source identifier has, from its prefix (docs/guide/sources.md); a tap is a vector or a complex vector.
_FIXED = {"graph": ["graph"], "task_stats": ["task_stats"], "debug:socket": ["vector"], "debug:socket_iq": ["complex_vector"]}
_PREFIX = {"control": ["control"], "scalar": ["scalar"], "state": ["state"], "tap": ["vector", "complex_vector"]}


class Declared(dict):
    """The sources a running session declares, ``{id: type}``; ``auto`` holds the ids of the taps SPUlse put on every socket."""

    def __init__(self, sources=()):
        super().__init__((s["id"], s["type"]) for s in sources)
        self.auto = {s["id"] for s in sources if s.get("auto")}


def candidates(spec, declared):
    """The sources a widget takes by itself when the layout names none (same rule as ``candidateSources`` in logic.js): the internal
    ``debug:*`` ones never, the automatic taps only when the script declares no tap of its own."""
    fit = sorted(i for i, t in declared.items() if t in spec["accepts"] and not i.startswith("debug:"))
    own = [i for i in fit if i not in getattr(declared, "auto", ())]
    return own or fit


def load():
    """``{type: manifest}`` of the built-in widgets."""
    data = json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))
    return {w["type"]: w for w in data["widgets"]}


def roles(widget):
    """``{role: {accepts, required, default}}`` of a catalogue entry (a single-source widget has the role ``source``)."""
    if "sources" in widget:
        return {r: {"accepts": s["accepts"], "required": s.get("required", True) is not False, "default": s.get("default")}
                for r, s in widget["sources"].items()}
    if "accepts" in widget:
        return {"source": {"accepts": widget["accepts"], "required": True, "default": None}}
    return {}


def source_types(identifier, declared=None):
    """Possible types of a source, or ``None`` when unknown. ``declared``: ``{id: type}`` of a running session."""
    if declared is not None:
        return [declared[identifier]] if identifier in declared else None
    if identifier in _FIXED:
        return _FIXED[identifier]
    return _PREFIX.get(identifier.split(":", 1)[0]) if ":" in identifier else None


_TYPES = {"string": lambda v: isinstance(v, str), "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
          "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
          "boolean": lambda v: isinstance(v, bool), "object": lambda v: isinstance(v, dict), "array": lambda v: isinstance(v, list)}


def _check_item(schema, item, where, declared):
    """Problems of one object of an array property (``items`` in the manifest): unknown or missing keys, types, enums, and the
    sources named by a key marked ``x-source`` (a list of the types it may have)."""
    if not isinstance(item, dict):
        return [f"{where} must be an object"]
    errors, defs = [], schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in item:
            errors.append(f'{where} has no "{key}"')
    for key, v in item.items():
        d = defs.get(key)
        if d is None:
            errors.append(f'{where}: unknown key "{key}" (known: {", ".join(sorted(defs))})')
            continue
        errors += [f"{where}: {e}" for e in check_props({"props": {key: d}}, {key: v})]
        wanted = d.get("x-source")
        if wanted and isinstance(v, str):
            types = source_types(v, declared)
            if types is None:
                if declared is not None:
                    errors.append(f'{where}: unknown source "{v}" (declared: {", ".join(sorted(declared)) or "none"})')
                else:
                    errors.append(f'{where}: "{v}" does not look like a source id (control:..., scalar:..., tap:...)')
            elif not set(types) & set(wanted):
                errors.append(f'{where}: source "{v}" is {" or ".join(types)}, expected {" or ".join(wanted)}')
    return errors


def check_props(widget, props, declared=None):
    """Problems of ``props`` against the properties of the widget (type, enum, minimum, maximum; unknown names; the objects of an
    array that has ``items``, see ``_check_item``)."""
    errors, defs = [], widget.get("props", {})
    for key, v in (props or {}).items():
        d = defs.get(key)
        if d is None:
            errors.append(f'unknown property "{key}" (known: {", ".join(sorted(defs)) or "none"})')
            continue
        t = d.get("type")
        types = t if isinstance(t, list) else [t]
        if t and not any(_TYPES.get(x, lambda _: True)(v) for x in types):
            errors.append(f'property "{key}" must be {" or ".join(types)}')
        elif "enum" in d and v not in d["enum"]:
            errors.append(f'property "{key}" must be one of {", ".join(map(str, d["enum"]))}')
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            if "minimum" in d and v < d["minimum"]:
                errors.append(f'property "{key}" must be >= {d["minimum"]}')
            if "maximum" in d and v > d["maximum"]:
                errors.append(f'property "{key}" must be <= {d["maximum"]}')
        elif isinstance(v, list) and isinstance(d.get("items"), dict) and d["items"].get("type") == "object":
            for i, item in enumerate(v):
                errors += _check_item(d["items"], item, f'property "{key}"[{i}]', declared)
    return errors


def check_sources(widget, entry, declared=None):
    """Problems of the ``source``/``sources`` of a layout entry. ``declared``: ``{id: type}`` of a running session; without it only
    what the identifiers say is checked (names of roles, the type their prefix implies), not which sources exist."""
    errors, rs = [], roles(widget)
    given = entry.get("sources") if isinstance(entry.get("sources"), dict) else ({"source": entry["source"]} if "source" in entry else {})
    for role in given:
        if role not in rs:
            known = ", ".join(rs) or "none: this widget takes no source"
            hint = ' (it has several roles: use "sources": {role: id})' if role == "source" and rs else ""
            errors.append(f'unknown source role "{role}" (roles: {known}){hint}')
    for role, spec in rs.items():
        ident = given.get(role)
        if ident is not None:
            types = source_types(ident, declared) if isinstance(ident, str) else None
            if types is None:
                if declared is not None:
                    errors.append(f'unknown source "{ident}" (declared: {", ".join(sorted(declared)) or "none"})')
            elif not set(types) & set(spec["accepts"]):
                errors.append(f'source "{ident}" is {" or ".join(types)}, "{role}" accepts {", ".join(spec["accepts"])}')
        elif declared is not None and spec["required"]:
            if spec["default"]:
                if declared.get(spec["default"]) not in spec["accepts"]:
                    errors.append(f'source "{spec["default"]}" is not declared by the script: choose one for "{role}"')
                continue
            fit = candidates(spec, declared)
            if not fit:
                errors.append(f'no source of type {" or ".join(spec["accepts"])} for "{role}"')
            elif len(fit) > 1:
                errors.append(f'several sources fit "{role}" ({", ".join(fit)}): choose one')
    return errors


def check_widgets(layout, catalogue=None, declared=None):
    """``(errors, warnings)`` for the widgets of a layout, in every tab. An unknown type is a warning (it may be a plugin)."""
    catalogue = load() if catalogue is None else catalogue
    errors, warnings = [], []
    pages = []
    if isinstance(layout, dict):
        if isinstance(layout.get("widgets"), list):
            pages.append(layout["widgets"])
        for t in layout.get("tabs") if isinstance(layout.get("tabs"), list) else []:
            if isinstance(t, dict) and isinstance(t.get("widgets"), list):
                pages.append(t["widgets"])
    for widgets in pages:
        for i, w in enumerate(widgets):
            if not isinstance(w, dict) or not isinstance(w.get("type"), str):
                continue
            name = w.get("id", f"widgets[{i}]")
            widget = catalogue.get(w["type"])
            if widget is None:
                warnings.append(f"{name}: widget type {w['type']!r} is not a built-in one (a plugin?)")
                continue
            props = w.get("props")
            if props is not None and not isinstance(props, dict):
                errors.append(f"{name}: props must be an object")
                props = None
            errors += [f"{name}: {e}" for e in check_props(widget, props, declared) + check_sources(widget, w, declared)]
    return errors, warnings


def describe(widget):
    """A widget as text for an agent: what it is, the sources it takes, its properties, its usual size."""
    lines = [f"{widget['type']}: {widget['label']}", f"  {widget['description']}" if widget.get("description") else ""]
    rs = roles(widget)
    if not rs:
        lines.append("  sources: none")
    elif list(rs) == ["source"]:
        lines.append(f'  source: {", ".join(rs["source"]["accepts"])}  ("source": id; omitted: the only declared one of that type)')
    else:
        lines.append('  sources ("sources": {role: id}):')
        for role, s in rs.items():
            extra = f", default {s['default']}" if s["default"] else ""
            lines.append(f'    {role}: {", ".join(s["accepts"])}{"" if s["required"] else " (optional)"}{extra}')
    size = widget.get("size")
    if size:
        lines.append(f'  size: w {size.get("w")} h {size.get("h")} (minimum {size.get("minW")} x {size.get("minH")})')
    props = widget.get("props", {})
    lines.append("  props:" if props else "  props: none")
    for k, d in props.items():
        t = d.get("type", "")
        t = " or ".join(t) if isinstance(t, list) else t
        if "enum" in d:
            t = " | ".join(map(str, d["enum"]))
        rng = f" [{d.get('minimum', '')}..{d.get('maximum', '')}]" if "minimum" in d or "maximum" in d else ""
        dflt = f" = {json.dumps(d['default'])}" if "default" in d and len(json.dumps(d["default"])) <= 40 else ""
        lines.append(f"    {k}: {t}{rng}{dflt}  {d.get('description', '')}".rstrip())
    return "\n".join(l for l in lines if l)
