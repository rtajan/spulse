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


def _check_side(side, name):
    """The settings of a side column (title, width, collapsed); its widgets are the ones with ``"region": "side"`` (left) or ``"right"``."""
    if side is None:
        return []
    if not isinstance(side, dict):
        return [f"{name}: must be an object"]
    errors = [f"{name}: unknown key {k!r}" for k in side if k not in ("title", "width", "collapsed")]
    if "title" in side and not isinstance(side["title"], str):
        errors.append(f"{name}.title must be a string")
    w = side.get("width")
    if "width" in side and (not isinstance(w, int) or isinstance(w, bool) or not 160 <= w <= 900):
        errors.append(f"{name}.width must be an integer between 160 and 900 (pixels)")
    if "collapsed" in side and not isinstance(side["collapsed"], bool):
        errors.append(f"{name}.collapsed must be true or false")
    return errors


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
    if "tabs" in layout:
        if "widgets" in layout:
            errors.append("use either widgets or tabs")
        tabs = layout["tabs"]
        if not isinstance(tabs, list) or not tabs:
            return errors + ["tabs must be a non-empty list"]
        pages, tab_ids = [], set()
        for i, t in enumerate(tabs):
            if not isinstance(t, dict) or not isinstance(t.get("widgets"), list):
                errors.append(f"tabs[{i}]: must be an object with a list of widgets")
                continue
            if not isinstance(t.get("title"), str) or not t["title"]:
                errors.append(f"tabs[{i}]: missing title")
            tid = t.get("id", t.get("title"))
            if tid in tab_ids:
                errors.append(f"tabs[{i}]: duplicate id {tid!r}")
            tab_ids.add(tid)
            pages.append((f"tabs[{i}].", t["widgets"]))
            errors += _check_side(t.get("side"), f"tabs[{i}].side") + _check_side(t.get("right"), f"tabs[{i}].right")
    else:
        widgets = layout.get("widgets")
        if not isinstance(widgets, list):
            return errors + ["widgets must be a list"]
        pages = [("", widgets)]
        errors += _check_side(layout.get("side"), "side") + _check_side(layout.get("right"), "right")

    ids = set()                      # ids are unique across the tabs: a widget is found by its id
    for prefix, widgets in pages:
        boxes = {"main": [], "side": [], "right": []}   # the grid of each tab is its own, and so are the columns'
        for i, w in enumerate(widgets):
            name = f"{prefix}widgets[{i}]"
            if not isinstance(w, dict):
                errors.append(f"{name}: must be an object")
                continue
            if not isinstance(w.get("type"), str) or not w["type"]:
                errors.append(f"{name}: missing type")
            wid = w.get("id")
            if wid is not None:
                name = f"{prefix}widgets[{i}] ({wid})"
                if wid in ids:
                    errors.append(f"{name}: duplicate id")
                ids.add(wid)
            region = w.get("region", "main")
            if region not in ("main", "side", "right"):
                errors.append(f"{name}: region must be \"main\", \"side\" or \"right\"")
                region = "main"
            geo = [w.get(k) for k in "xywh"]
            if not all(isinstance(v, int) and not isinstance(v, bool) for v in geo):
                errors.append(f"{name}: x, y, w, h must be integers")
                continue
            x, y, ww, hh = geo
            if x < 0 or y < 0 or ww < 1 or hh < 1:
                errors.append(f"{name}: x, y must be >= 0 and w, h >= 1")
            elif region != "main" and (x != 0 or ww != 1):
                errors.append(f"{name}: a widget of a side column has x = 0 and w = 1")
            elif x + ww > cols:
                errors.append(f"{name}: goes past the {cols} columns of the grid")
            if (w.get("props") or {}).get("floating") is True:
                continue   # floats over the page: its cells are only where it goes back to when it is pinned again
            for other_name, (ox, oy, ow, oh) in boxes[region]:
                if x < ox + ow and ox < x + ww and y < oy + oh and oy < y + hh:
                    errors.append(f"{name}: overlaps {other_name}")
            boxes[region].append((name, (x, y, ww, hh)))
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


def dump_layout(layout):
    """The layout as JSON text, one widget per line: easy to read, to edit by hand and to diff."""
    def widgets_text(widgets, indent):
        pad = " " * indent
        body = ",\n".join(pad + "  " + json.dumps(w, ensure_ascii=False) for w in widgets)
        return f"[\n{body}\n{pad}]" if widgets else "[]"

    items = [f"  {json.dumps(k)}: {json.dumps(layout[k], ensure_ascii=False)}" for k in layout if k not in ("widgets", "tabs")]
    if "tabs" in layout:
        tabs = []
        for t in layout["tabs"]:
            head = ", ".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in t.items() if k != "widgets")
            tabs.append(f"    {{{head}, \"widgets\": {widgets_text(t.get('widgets', []), 4)}}}")
        items.append('  "tabs": [\n' + ",\n".join(tabs) + "\n  ]")
    else:
        items.append(f'  "widgets": {widgets_text(layout.get("widgets", []), 2)}')
    return "{\n" + ",\n".join(items) + "\n}\n"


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
