"""Layout loading and checks that a JSON Schema cannot express.

The format is described by ``schemas/layout.schema.json`` and in ``docs/guide/layout.md``.
"""

import json
from pathlib import Path

SCHEMA_DIR = Path(__file__).parent / "schemas"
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
