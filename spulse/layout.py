"""Layout loading and checks that a JSON Schema cannot express.

The format is described by ``schemas/layout.schema.json`` and in ``docs/guide/layout.md``.
"""

import json
import os
import re
import sys
from pathlib import Path

SCHEMA_DIR = Path(__file__).parent / "schemas"
PACKAGE_LAYOUTS = Path(__file__).parent / "layouts"
SOURCE_TYPES = ("graph", "task_stats", "scalar", "control", "state", "vector", "complex_vector", "records")


def load_layout(path):
    """Read a layout file and return it; raises ``ValueError`` listing every problem."""
    layout = json.loads(Path(path).read_text(encoding="utf-8"))
    errors = check_layout(layout)
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))
    return layout


def check_layout(layout):
    """Return a list of problems (empty if the layout is valid).

    Checks the structure by hand (the package has no JSON Schema dependency), then the
    rules of the grid: widgets stay inside it, do not overlap, and have unique ids.
    """
    errors = []
    if not isinstance(layout, dict):
        return ["the layout must be an object"]
    if layout.get("version") != 1:
        errors.append("version must be 1")
    grid = layout.get("grid", {})
    cols = grid.get("cols", 12) if isinstance(grid, dict) else None
    if not isinstance(cols, int) or isinstance(cols, bool) or not 1 <= cols <= 48:
        errors.append("grid.cols must be an integer between 1 and 48")
        cols = 12
    widgets = layout.get("widgets")
    if not isinstance(widgets, list):
        return errors + ["widgets must be a list"]

    ids, boxes = set(), []
    for i, w in enumerate(widgets):
        name = f"widgets[{i}]"
        if not isinstance(w, dict):
            errors.append(f"{name}: must be an object")
            continue
        if not isinstance(w.get("type"), str) or not w["type"]:
            errors.append(f"{name}: missing type")
        wid = w.get("id")
        if wid is not None:
            name = f"widgets[{i}] ({wid})"
            if wid in ids:
                errors.append(f"{name}: duplicate id")
            ids.add(wid)
        geo = [w.get(k) for k in "xywh"]
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in geo):
            errors.append(f"{name}: x, y, w, h must be integers")
            continue
        x, y, ww, hh = geo
        if x < 0 or y < 0 or ww < 1 or hh < 1:
            errors.append(f"{name}: x, y must be >= 0 and w, h >= 1")
        elif x + ww > cols:
            errors.append(f"{name}: goes past the {cols} columns of the grid")
        for other_name, (ox, oy, ow, oh) in boxes:
            if x < ox + ow and ox < x + ww and y < oy + oh and oy < y + hh:
                errors.append(f"{name}: overlaps {other_name}")
        boxes.append((name, (x, y, ww, hh)))
        if "source" in w and "sources" in w:
            errors.append(f"{name}: use either source or sources")
    return errors


# --- finding, generating and saving layouts --------------------------------------------------------

def script_dir():
    """Directory of the script being run (``python mon_script.py``), or ``None`` (interactive session)."""
    main = sys.modules.get("__main__")
    f = getattr(main, "__file__", None)
    return Path(f).resolve().parent if f else None


def script_layout():
    """The layout that goes with the running script: ``<script>.layout.json`` next to it, or ``None``."""
    main = sys.modules.get("__main__")
    f = getattr(main, "__file__", None)
    if not f:
        return None
    f = Path(f).resolve()
    return f.with_name(f.stem + ".layout.json")


def resolve_layout(name, base=None):
    """Find the layout file called ``name`` and return ``(path, exists)``.

    ``name`` is a path (``"layouts/signal.json"``) or a bare name (``"signal"``, ``.json`` optional). A relative
    name is looked for next to the running script, in its ``layouts/`` folder, in the current directory, in its
    ``layouts/`` folder, then among the layouts of the package. When nothing is found, the returned path is
    where the file would be created (next to the script, else in the current directory) and ``exists`` is False.
    """
    p = Path(name).expanduser()
    names = [p] if p.name.endswith(".json") else [p.with_name(p.name + ".json"), p]
    if p.is_absolute():
        dirs = [None]
    else:
        base = Path(base) if base is not None else script_dir()
        cwd = Path.cwd()
        dirs = []
        for d in (base, base / "layouts" if base else None, cwd, cwd / "layouts", PACKAGE_LAYOUTS):
            if d is not None and d not in dirs:
                dirs.append(d)
    for d in dirs:
        for n in names:
            c = n if d is None else d / n
            if c.is_file():
                return c.resolve(), True
    target = names[0] if p.is_absolute() else (base or Path.cwd()) / names[0]
    return target.resolve(), False


def _slug(text):
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", str(text)).strip("_")
    return s if s and s[0].isalpha() else "w_" + s


# Controls declared by SPUlse itself (sequence control, debug): shown by their own widgets.
_INTERNAL_CONTROLS = re.compile(r"^control:(sequence|sequence_reset|debug_.*)$")


def auto_layout(sources, title="SPUlse", cols=12):
    """A layout showing every declared source: what a page shows when no layout file is given.

    ``sources`` is the description of the sources (``SourceRegistry.describe()``). From top to bottom: a row
    of cards (sequence control, one tile per scalar, a gauge when it has bounds, one slider, toggle or button
    per control), the summary of the sequence, the graph and the top side by side, one signal view per tap. With the debug mode the page is
    the graph and the socket explorer side by side, then the top and the breakpoints.
    """
    by_id = {s["id"]: s for s in sources}
    widgets, ids = [], set()

    def add(type, w, h, source=None, title=None, props=None, id=None):
        wid = _slug(id or (source.split(":", 1)[-1] if source else type))
        base, k = wid, 2
        while wid in ids:
            wid, k = f"{base}_{k}", k + 1
        ids.add(wid)
        entry = {"id": wid, "type": type, "x": 0, "y": 0, "w": w, "h": h}
        if title:
            entry["title"] = title
        if source:
            entry["source"] = source
        if props:
            entry["props"] = props
        widgets.append(entry)
        return entry

    # row(s) of cards, packed left to right
    cards = []
    if "control:sequence" in by_id:
        cards.append(add("sequence-control", 6 if "state:debug" in by_id else 4, 2, id="run"))  # room for the step bar
    for s in sources:
        if s["type"] == "scalar":
            gauge = "min" in s and "max" in s
            cards.append(add("gauge" if gauge else "kpi", 3, 2, s["id"]))
    for s in sources:
        if s["type"] != "control" or _INTERNAL_CONTROLS.match(s["id"]):
            continue
        if s.get("momentary"):
            cards.append(add("button", 2, 2, s["id"]))
        elif s.get("min") == 0 and s.get("max") == 1 and s.get("step") == 1:
            cards.append(add("toggle", 2, 2, s["id"]))
        else:
            cards.append(add("slider", 3, 2, s["id"]))
    x = y = 0
    for c in cards:
        if x + c["w"] > cols:
            x, y = 0, y + 2
        c["x"], c["y"] = x, y
        x += c["w"]
    y = y + 2 if cards else 0

    if "task_stats" in by_id:  # uptime, frames, rates, time per frame, load, socket memory
        sm = add("sequence-summary", cols, 2, id="summary")
        sm["y"] = y
        y += 2

    debug = "state:debug" in by_id
    if "graph" in by_id and debug:  # the debug page: the graph and the socket explorer side by side, the top and the breakpoints under
        g = add("graph", 7, 16, id="graph")
        g["y"] = y
        e = add("socket-explorer", 5, 16, id="explorer")
        e["x"], e["y"] = 7, y
        y += 16
        if "task_stats" in by_id:
            t = add("top", 7, 8, id="top")
            t["y"] = y
        b = add("breakpoints", 5, 8, id="breakpoints")
        b["x"], b["y"] = 7, y
        y += 8
    elif "graph" in by_id:
        g = add("graph", 7, 12, id="graph")
        g["y"] = y
        t = add("top", 5, 12, id="top")
        t["x"], t["y"] = 7, y
        y += 12

    # declared taps get a view; the probes put everywhere by probes="all" are observed from the graph
    taps = [s for s in sources if s["type"] in ("vector", "complex_vector") and s["id"].startswith("tap:") and not s.get("auto")]
    for i, s in enumerate(taps):
        view = "periodogram" if s["type"] == "complex_vector" else "iq-time"
        e = add(view, 6, 7, s["id"], title=s.get("name") or s["id"])
        e["x"], e["y"] = 6 * (i % 2), y + 7 * (i // 2)
    y += 7 * ((len(taps) + 1) // 2)

    if debug and "graph" not in by_id:  # no graph (a bare source list): the explorer alone
        d = add("socket-explorer", cols, 12, id="explorer")
        d["y"] = y

    for e in widgets:  # keep inside a narrower grid
        e["w"] = min(e["w"], cols)
        e["x"] = min(e["x"], cols - e["w"])
    return {"version": 1, "title": title, "grid": {"cols": cols, "rowHeight": 40, "gap": 8}, "widgets": widgets}


def dump_layout(layout):
    """The layout as JSON text, one widget per line: easy to read, to edit by hand and to diff."""
    lines = ["{"]
    keys = [k for k in layout if k != "widgets"]
    items = [f"  {json.dumps(k)}: {json.dumps(layout[k], ensure_ascii=False)}" for k in keys]
    widgets = layout.get("widgets", [])
    if widgets:
        body = ",\n".join("    " + json.dumps(w, ensure_ascii=False) for w in widgets)
        items.append(f'  "widgets": [\n{body}\n  ]')
    else:
        items.append('  "widgets": []')
    lines.append(",\n".join(items))
    lines.append("}")
    return "\n".join(lines) + "\n"


def save_layout(path, layout):
    """Check ``layout`` and write it to ``path``; the previous file is kept as ``<path>.bak``.

    Raises ``ValueError`` listing the problems of an invalid layout (nothing is written). The file is written
    to a temporary file first, then moved in place: a reader never sees half a layout.
    """
    errors = check_layout(layout)
    if errors:
        raise ValueError("; ".join(errors))
    path = Path(path)
    text = dump_layout(layout)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.with_name(path.name + ".bak").write_bytes(path.read_bytes())
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return path


def is_writable(path):
    """Whether ``path`` can be written (the file, or the folder that would hold it)."""
    if path is None:
        return False
    path = Path(path)
    if path.exists():
        return os.access(path, os.W_OK)
    parent = next((p for p in path.parents if p.exists()), None)
    return parent is not None and os.access(parent, os.W_OK)
