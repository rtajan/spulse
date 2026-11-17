import json
from pathlib import Path

import pytest

from spulse.layout import PACKAGE_LAYOUTS, SCHEMA_DIR, check_layout, load_layout

jsonschema = pytest.importorskip("jsonschema")
ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = sorted((ROOT / "tests" / "layouts").glob("*.json")) + [PACKAGE_LAYOUTS / "default.json"]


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
    layout = load_layout(path)
    assert layout.get("widgets") or all(t["widgets"] for t in layout["tabs"])


def tabbed(*tabs):
    return {"version": 1, "tabs": [{"title": t, "widgets": ws} for t, ws in tabs]}


def kpi(id, x=0):
    return {"id": id, "type": "kpi", "x": x, "y": 0, "w": 2, "h": 2}


def test_tabs_each_have_their_own_grid_and_share_the_ids():
    assert check_layout(tabbed(("A", [kpi("a")]), ("B", [kpi("b")]))) == []
    assert check_layout(tabbed(("A", [kpi("a")]), ("B", [kpi("c")]), ("C", [kpi("d")]))) == []   # the same place in each tab is fine
    assert "duplicate id" in " ".join(check_layout(tabbed(("A", [kpi("a")]), ("B", [kpi("a")]))))
    assert "overlaps" in " ".join(check_layout(tabbed(("A", [kpi("a"), kpi("b")]))))
    assert "use either" in " ".join(check_layout({**tabbed(("A", [kpi("a")])), "widgets": []}))
    assert check_layout({"version": 1, "tabs": []}) == ["tabs must be a non-empty list"]


def test_the_schema_accepts_tabs_and_refuses_both_forms_at_once():
    v = jsonschema.Draft202012Validator(schema("layout.schema.json"))
    assert list(v.iter_errors(tabbed(("A", [kpi("a")])))) == []
    assert list(v.iter_errors({**tabbed(("A", [kpi("a")])), "widgets": []}))


def test_the_package_layout_is_one_debugger_and_profiler_page_that_names_no_chain():
    layout = load_layout(PACKAGE_LAYOUTS / "default.json")
    assert [t["title"] for t in layout["tabs"]] == ["Debugger", "Profiler"]
    for tab in layout["tabs"]:
        for w in tab["widgets"]:   # bound by themselves to what the script declares: no source named
            assert "source" not in w and "sources" not in w, w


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


def test_a_floating_widget_is_not_a_cell_of_the_grid():
    box = {"version": 1, "widgets": [
        {"id": "run", "type": "sequence-control", "x": 0, "y": 0, "w": 7, "h": 2, "props": {"floating": True}},
        {"id": "controls", "type": "controls", "x": 0, "y": 0, "w": 12, "h": 2}]}
    assert check_layout(box) == []
    box["widgets"][0]["props"]["floating"] = False   # pinned: it takes its cells, so the two overlap
    assert any("overlaps" in e for e in check_layout(box))


def test_the_side_column_has_its_own_grid():
    side = lambda **k: {"type": "top", "region": "side", "x": 0, "y": 0, "w": 1, "h": 4, **k}   # noqa: E731
    page = {"version": 1, "widgets": [{"type": "graph", "x": 0, "y": 0, "w": 12, "h": 4}, side()]}
    assert check_layout(page) == []                                 # same cells as the graph: another grid
    page["widgets"].append(side(y=2))
    assert any("overlaps" in e for e in check_layout(page))         # but not between two widgets of the column
    assert any("x = 0 and w = 1" in e for e in check_layout({"version": 1, "widgets": [side(w=3)]}))
    assert any("region" in e for e in check_layout({"version": 1, "widgets": [side(region="left")]}))
    ok = {"version": 1, "widgets": [side()], "side": {"title": "Debugger", "width": 400, "collapsed": True}}
    assert check_layout(ok) == []
    assert any("width" in e for e in check_layout({**ok, "side": {"width": 50}}))
    assert any("unknown key" in e for e in check_layout({**ok, "side": {"colour": "red"}}))
