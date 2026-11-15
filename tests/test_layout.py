import json
from pathlib import Path

import pytest

from spulse.layout import SCHEMA_DIR, check_layout, load_layout

jsonschema = pytest.importorskip("jsonschema")
ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = sorted((ROOT / "examples" / "layouts").glob("*.json"))


def schema(name):
    return json.loads((SCHEMA_DIR / name).read_text())


def minimal(**kw):
    return {"version": 1, "widgets": [{"type": "graph", "x": 0, "y": 0, "w": 4, "h": 4, **kw}]}


def test_schemas_are_valid_json_schemas():
    for name in ("layout.schema.json", "manifest.schema.json"):
        jsonschema.Draft202012Validator.check_schema(schema(name))


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_layouts_are_valid(path):
    jsonschema.validate(json.loads(path.read_text()), schema("layout.schema.json"))
    assert load_layout(path)["widgets"]


def test_schema_rejects_bad_layouts():
    v = jsonschema.Draft202012Validator(schema("layout.schema.json"))
    assert list(v.iter_errors(minimal()))== []
    assert list(v.iter_errors({"version": 2, "widgets": []}))
    assert list(v.iter_errors(minimal(w=0)))
    assert list(v.iter_errors(minimal(source="not a source")))
    assert list(v.iter_errors(minimal(unknown=1)))


def test_manifest_schema():
    v = jsonschema.Draft202012Validator(schema("manifest.schema.json"))
    ok = {"type": "kpi", "label": "KPI", "accepts": ["scalar"],
          "props": {"type": "object", "properties": {"unit": {"type": "string"}}}}
    assert list(v.iter_errors(ok)) == []
    multi = {"type": "graph", "label": "Graphe",
             "sources": {"graph": {"accepts": ["graph"]}, "stats": {"accepts": ["task_stats"], "required": False}}}
    assert list(v.iter_errors(multi)) == []
    assert list(v.iter_errors({**ok, "sources": multi["sources"]}))  # accepts and sources together
    assert list(v.iter_errors({"type": "Bad Name", "label": "x"}))


def errors_of(layout):
    return check_layout(layout)


def test_check_accepts_valid():
    assert errors_of(minimal()) == []


def test_check_geometry():
    assert any("past the 12 columns" in e for e in errors_of(minimal(x=10)))
    two = minimal()
    two["widgets"].append({"type": "top", "x": 2, "y": 2, "w": 4, "h": 4})
    assert any("overlaps" in e for e in errors_of(two))
    two["widgets"][1]["y"] = 4  # touching, not overlapping
    assert errors_of(two) == []
    assert any("integers" in e for e in errors_of(minimal(w="4")))


def test_check_ids_and_sources():
    two = minimal(id="a")
    two["widgets"].append({"id": "a", "type": "top", "x": 4, "y": 0, "w": 4, "h": 4})
    assert any("duplicate id" in e for e in errors_of(two))
    assert any("either source or sources" in e for e in errors_of(minimal(source="scalar:x", sources={"a": "scalar:y"})))


def test_load_layout_reports_every_problem(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"version": 2, "widgets": [{"x": 0}]}))
    with pytest.raises(ValueError) as e:
        load_layout(p)
    assert "version must be 1" in str(e.value) and "missing type" in str(e.value)
