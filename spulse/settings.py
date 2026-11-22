"""The settings of SPUlse, in the manner of VS Code: one JSON file of dotted keys per layer, a schema that lists every option.

Layers, from the weakest to the strongest:

1. the defaults, written in ``schemas/settings.schema.json`` (every option with its type, default and description);
2. the user file, ``~/.config/spulse/settings.json`` (``$XDG_CONFIG_HOME``, or ``$SPULSE_USER_SETTINGS``);
3. the project file, ``.spulse/settings.json`` next to the script that is run (the current directory in an interactive session,
   or ``$SPULSE_PROJECT_SETTINGS``): it belongs to the project being analysed, not to SPUlse;
4. the arguments given in the code or on the command line, which are not settings: they win over all of them.

A settings file is a flat object: ``{"server.port": 8051, "graph.structures": false}``. ``server.*`` and ``launch.*`` are the
options of the monitor and of ``SPUlse``; ``<widget>.<property>`` is the default of a property of every widget of that type
(``graph.direction``, ``periodogram.nfft``...), under what a layout or the gear of the widget says.
``docs/guide/settings.md`` is the list, generated from the schema.
"""
import json
import os
import tempfile
from pathlib import Path

from .layout import script_dir

SCHEMA_PATH = Path(__file__).parent / "schemas" / "settings.schema.json"

# The options that are not properties of a widget: key, JSON type, default, description. The schema is generated from these and from
# the manifests of the widgets (scripts/gen_settings_schema.py); this list is the one to edit to add an option.
OPTIONS = [
    ("server.host", {"type": "string", "default": "127.0.0.1", "description": "Address the pages and the API are served on. 0.0.0.0 opens them to the network (see docs/guide/remote-access.md)."}),
    ("server.port", {"type": "integer", "minimum": 1, "maximum": 65535, "default": 8050, "description": "Port of the pages, the API and the WebSocket."}),
    ("server.wsPort", {"type": ["integer", "boolean", "null"], "default": None, "description": "Port of the WebSocket when it is not the one of the pages; false turns it off (the pages then poll over HTTP); null: the port of the pages."}),
    ("server.period", {"type": "number", "exclusiveMinimum": 0, "default": 1.0, "description": "Seconds between two samples of the statistics of the tasks."}),
    ("server.window", {"type": ["number", "null"], "exclusiveMinimum": 0, "default": None, "description": "Seconds over which durations, shares of time and rates are measured; null: one period."}),
    ("server.history", {"type": "integer", "minimum": 1, "default": 120, "description": "Samples of statistics kept for the curves."}),
    ("server.isolate", {"type": "array", "items": {"type": "string"}, "default": [], "description": "Names of the modules whose share of time is computed apart from the rest (a module that runs in its own thread is isolated by itself)."}),
    ("server.stats", {"type": "boolean", "default": True, "description": "Turn the statistics of the tasks on when the monitor starts, so that durations are measured without a line in the script."}),
    ("launch.browser", {"type": ["boolean", "null"], "default": None, "description": "Open the page when SPUlse starts; null: only when the script runs in a terminal of this machine."}),
    ("launch.paused", {"type": ["boolean", "null"], "default": None, "description": "Start the sequence paused, so that no frame runs before a page is open; null: paused when the page opens by itself, running otherwise (a test, a service, SSH)."}),
    ("launch.exitWhenStopped", {"type": "number", "minimum": 0, "default": 0, "description": "Seconds after which a script that was stopped from the page and has no page open ends by itself, freeing its port; 0: it stays until Ctrl-C or until the square is pressed again on the page."}),
    ("launch.probes", {"type": "string", "enum": ["off", "all"], "default": "off", "description": "all: an idle probe on every output socket, observable with a click in the graph (about 0.2 us per probe and per frame)."}),
    ("launch.threads", {"type": "integer", "minimum": 1, "default": 1, "description": "Threads of the sequence SPUlse builds. The step by step needs one."}),
    ("page.refresh", {"type": "integer", "minimum": 0, "maximum": 5000, "default": 0, "description": "Refresh period in ms of the signal widgets that do not set their own `refresh`: at most one redraw per period, and the page asks the server not to send more often. 0: on every received frame."}),
    ("page.theme", {"type": "string", "enum": ["auto", "light", "dark"], "default": "auto", "description": "Colors of the pages: follow the system, or force light or dark."}),
]
ALIASES = {"server.wsPort": "ws_port"}   # the keyword of SequenceMonitor when it is not the key without its prefix


def user_path():
    env = os.environ.get("SPULSE_USER_SETTINGS")
    if env:
        return Path(env)
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "spulse" / "settings.json"


def project_path(base=None):
    """The project file: ``.spulse/settings.json`` in ``base``, else next to the running script, else in the current directory."""
    env = os.environ.get("SPULSE_PROJECT_SETTINGS")
    if env:
        return Path(env)
    return Path(base or script_dir() or Path.cwd()) / ".spulse" / "settings.json"


_schema = None


def schema():
    """The schema of the settings: every option with its type, default and description."""
    global _schema
    if _schema is None:
        _schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return _schema


def defaults():
    """``{key: default}`` of every option that has one."""
    return {k: v["default"] for k, v in schema()["properties"].items() if "default" in v}


def read(path):
    """A settings file as a flat dict (``$schema`` left out); ``{}`` if it does not exist. ``ValueError`` if it is not valid JSON."""
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError as e:
        raise ValueError(f"{path}: not valid JSON: {e.msg} (line {e.lineno})") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path}: must be an object of dotted keys")
    return {k: v for k, v in data.items() if k != "$schema"}


_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict, "null": type(None)}


def _of_type(value, t):
    if isinstance(value, bool) and t in ("integer", "number"):
        return False
    return isinstance(value, _TYPES[t])


def check(values):
    """Problems of a flat dict of settings, as text lines (empty: valid): unknown keys, types, enums and bounds."""
    props = schema()["properties"]
    errors = []
    for key, value in values.items():
        d = props.get(key)
        if d is None:
            errors.append(f"{key}: unknown setting")
            continue
        types = d.get("type")
        types = [types] if isinstance(types, str) else types
        if types and not any(_of_type(value, t) for t in types):
            errors.append(f"{key}: must be {' or '.join(types)}")
            continue
        if "enum" in d and value not in d["enum"]:
            errors.append(f"{key}: must be one of {', '.join(map(str, d['enum']))}")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if "minimum" in d and value < d["minimum"]:
                errors.append(f"{key}: must be >= {d['minimum']}")
            if "maximum" in d and value > d["maximum"]:
                errors.append(f"{key}: must be <= {d['maximum']}")
            if "exclusiveMinimum" in d and value <= d["exclusiveMinimum"]:
                errors.append(f"{key}: must be > {d['exclusiveMinimum']}")
    return errors


def layers(base=None):
    """``[("default", {...}), ("user", {...}), ("project", {...})]``, the weakest first. A file with problems is left out
    and reported in the third element: ``(name, values, problems)``."""
    out = [("default", defaults(), [])]
    for name, path in (("user", user_path()), ("project", project_path(base))):
        try:
            values = read(path)
            problems = check(values)
        except ValueError as e:
            values, problems = {}, [str(e)]
        bad = {p.split(":")[0] for p in problems}
        out.append((name, {k: v for k, v in values.items() if k not in bad}, problems))
    return out


def effective(base=None):
    """The settings in force: ``{"values": {key: value}, "where": {key: layer}, "problems": {layer: [...]}}``."""
    values, where, problems = {}, {}, {}
    for name, layer, probs in layers(base):
        values.update(layer)
        where.update({k: name for k in layer})
        if probs:
            problems[name] = probs
    return {"values": values, "where": where, "problems": problems}


def save_project(updates, unset=(), base=None):
    """Write ``updates`` (and drop the keys of ``unset``) in the project file, keeping its other keys. ``ValueError`` if
    something is invalid (nothing is written). Returns the path."""
    errors = check(updates)
    if errors:
        raise ValueError("; ".join(errors))
    path = project_path(base)
    current = read(path)
    current.update(updates)
    for k in unset:
        current.pop(k, None)
    text = json.dumps({"$schema": os.path.relpath(SCHEMA_PATH, path.parent), **dict(sorted(current.items()))}, indent=2,
                      ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".settings.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    return path


def option(key, given=None, base=None):
    """The value of ``key`` for an argument of the code: ``given`` if it is not ``None``, else the setting in force."""
    return given if given is not None else effective(base)["values"].get(key)
