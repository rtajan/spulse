"""Layouts without writing JSON: resolution by name, automatic layout, save from the page, reload from disk."""
import json
import os
import random
import time
import urllib.error
import urllib.request

import pytest

import spulse
from spulse.layout import auto_layout, check_layout, dump_layout, load_layout, resolve_layout, save_layout
from fake_sequence import FakeSequence

LAYOUT = {"version": 1, "title": "T", "grid": {"cols": 12},
          "widgets": [{"id": "graph", "type": "graph", "x": 0, "y": 0, "w": 6, "h": 4}]}

SOURCES = [
    {"id": "graph", "type": "graph"}, {"id": "task_stats", "type": "task_stats"},
    {"id": "control:sequence", "type": "control", "min": 0, "max": 2, "step": 1},
    {"id": "control:sequence_reset", "type": "control", "momentary": True},
    {"id": "control:debug_step", "type": "control"}, {"id": "state:debug", "type": "state"},
    {"id": "scalar:crc_ok", "type": "scalar"}, {"id": "scalar:fifo", "type": "scalar", "min": 0, "max": 64},
    {"id": "control:gain", "type": "control", "min": 0, "max": 60, "step": 1},
    {"id": "control:go", "type": "control", "momentary": True, "min": 0, "max": 1, "step": 1},
    {"id": "control:on", "type": "control", "min": 0, "max": 1, "step": 1},
    {"id": "tap:iq", "type": "complex_vector", "name": "iq"}, {"id": "tap:x", "type": "vector", "name": "x"},
    {"id": "tap:auto.probe", "type": "vector", "name": "auto.probe", "auto": True},
]


# --- resolution by name --------------------------------------------------------------------------

def test_resolve_by_bare_name_in_the_layouts_folder_of_the_script(tmp_path):
    (tmp_path / "layouts").mkdir()
    f = tmp_path / "layouts" / "signal.json"
    f.write_text(json.dumps(LAYOUT))
    assert resolve_layout("signal", base=tmp_path) == (f.resolve(), True)
    assert resolve_layout("signal.json", base=tmp_path) == (f.resolve(), True)


def test_resolve_prefers_the_script_folder_and_finds_the_package_layouts(tmp_path):
    (tmp_path / "default.json").write_text(json.dumps(LAYOUT))
    assert resolve_layout("default", base=tmp_path) == ((tmp_path / "default.json").resolve(), True)
    path, exists = resolve_layout("default", base=tmp_path / "elsewhere")
    assert exists and path.parent.name == "layouts" and path.parent.parent.name == "spulse"


def test_resolve_unknown_name_gives_where_it_would_be_created(tmp_path):
    assert resolve_layout("nouveau", base=tmp_path) == ((tmp_path / "nouveau.json").resolve(), False)


# --- automatic layout ----------------------------------------------------------------------------

def test_auto_layout_shows_every_declared_source_and_is_valid():
    layout = auto_layout(SOURCES)
    assert check_layout(layout) == []
    by_source = {w.get("source"): w["type"] for w in layout["widgets"]}
    assert by_source["scalar:crc_ok"] == "kpi"
    assert by_source["scalar:fifo"] == "gauge"          # bounds: a gauge
    assert by_source["control:gain"] == "slider"
    assert by_source["control:go"] == "button"          # momentary: an action
    assert by_source["control:on"] == "toggle"          # 0 or 1
    assert by_source["tap:iq"] == "periodogram" and by_source["tap:x"] == "iq-time"
    assert "tap:auto.probe" not in by_source               # probes="all" ones are observed from the graph
    types = [w["type"] for w in layout["widgets"]]
    assert {"sequence-control", "sequence-summary", "graph", "top", "socket-explorer", "breakpoints"} <= set(types)
    # the controls of SPUlse itself have their own widgets
    assert "control:sequence" not in by_source and "control:debug_step" not in by_source


def test_auto_layout_of_a_bare_sequence_is_graph_and_top():
    layout = auto_layout(SOURCES[:2])
    assert [w["type"] for w in layout["widgets"]] == ["sequence-summary", "graph", "top"]


def test_auto_layout_ids_are_unique_and_follow_the_schema():
    jsonschema = pytest.importorskip("jsonschema")
    from spulse.layout import SCHEMA_DIR
    schema = json.loads((SCHEMA_DIR / "layout.schema.json").read_text())
    many = SOURCES + [{"id": "scalar:crc.ok", "type": "scalar"}, {"id": "scalar:crc_ok2", "type": "scalar", "label": "x"}, {"id": "scalar:1st", "type": "scalar"}]
    layout = auto_layout(many)
    jsonschema.validate(layout, schema)
    ids = [w["id"] for w in layout["widgets"]]
    assert len(ids) == len(set(ids))


# --- saving --------------------------------------------------------------------------------------

def test_save_writes_one_widget_per_line_and_keeps_a_backup(tmp_path):
    f = tmp_path / "page.json"
    save_layout(f, LAYOUT)
    assert load_layout(f) == LAYOUT
    assert not (tmp_path / "page.json.bak").exists()
    second = {**LAYOUT, "title": "T2"}
    save_layout(f, second)
    assert json.loads((tmp_path / "page.json.bak").read_text()) == LAYOUT
    assert load_layout(f)["title"] == "T2"
    lines = f.read_text().splitlines()
    assert any(line.strip().startswith('{"id": "graph"') for line in lines)


def test_save_refuses_an_invalid_layout_and_writes_nothing(tmp_path):
    f = tmp_path / "page.json"
    bad = {**LAYOUT, "widgets": LAYOUT["widgets"] * 2}  # same id twice, overlapping
    with pytest.raises(ValueError, match="duplicate id"):
        save_layout(f, bad)
    assert not f.exists()


def test_dump_layout_round_trips_the_example_layouts():
    from pathlib import Path
    for path in (Path(__file__).parent.parent / "examples" / "layouts").glob("*.json"):
        layout = json.loads(path.read_text())
        assert json.loads(dump_layout(layout)) == layout, path


# --- the monitor ---------------------------------------------------------------------------------

def _get(url):
    with urllib.request.urlopen(url, timeout=3) as r:
        return r.read(), r.headers.get("Content-Type", "")


def _post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def make_monitor():
    started = []

    def make(**kw):
        m = spulse.SequenceMonitor(kw.pop("seq", None) or FakeSequence(), period=0.05,
                                   port=random.randint(20000, 40000), ws_port=False, **kw)
        started.append(m.start())
        return m

    yield make
    for m in started:
        m.stop()


def test_monitor_turns_on_the_statistics_of_the_tasks():
    seq = FakeSequence()
    seq.tasks[1].stats = True
    spulse.SequenceMonitor(seq, ws_port=False)
    assert all(t.stats for t in seq.tasks)
    assert [t.resets for t in seq.tasks] == [1, 0]   # a task already measured keeps its counters
    seq2 = FakeSequence()
    spulse.SequenceMonitor(seq2, ws_port=False, stats=False)
    assert not any(t.stats for t in seq2.tasks)


def test_root_serves_the_dashboard_and_embed_the_old_page(make_monitor):
    m = make_monitor(layout=LAYOUT)
    body, _ = _get(m.url + "/")
    assert b"sdk/engine.js" in body
    body, _ = _get(m.url + "/embed")
    assert b"SPUlse.mountGraph" in body


def test_without_layout_the_page_shows_the_declared_sources():
    mon = spulse.SequenceMonitor(FakeSequence(), ws_port=False)
    mon.add_control("gain", 10, 0, 60)
    mon.add_rate("crc_ok", lambda: 0)
    types = {w.get("source"): w["type"] for w in mon.layout["widgets"]}
    assert types["control:gain"] == "slider" and types["scalar:crc_ok"] == "kpi"


def test_save_from_the_page_then_reload_after_an_edit_on_disk(make_monitor, tmp_path):
    f = tmp_path / "page.json"
    f.write_text(json.dumps(LAYOUT))
    m = make_monitor(layout=str(f))
    info = json.loads(_get(m.url + "/api/layout/info")[0])
    assert info == {**info, "path": str(f.resolve()), "auto": False, "writable": True, "version": 0, "error": None}

    edited = {**LAYOUT, "title": "Edited in the page"}
    code, info = _post(m.url + "/api/layout", edited)
    assert code == 200 and info["version"] == 1
    assert load_layout(f)["title"] == "Edited in the page"
    assert json.loads(_get(m.url + "/api/layout")[0])["title"] == "Edited in the page"
    time.sleep(0.2)
    assert json.loads(_get(m.url + "/api/layout/info")[0])["version"] == 1   # its own save is not a reload

    code, err = _post(m.url + "/api/layout", {"version": 2, "widgets": []})
    assert code == 400 and "version must be 1" in err["error"]

    # edited by hand: the server reloads it within a period
    time.sleep(0.05)
    f.write_text(json.dumps({**LAYOUT, "title": "Edited by hand"}))
    os.utime(f, ns=(time.time_ns(), time.time_ns() + 10_000_000))
    for _ in range(40):
        info = json.loads(_get(m.url + "/api/layout/info")[0])
        if info["version"] == 2:
            break
        time.sleep(0.05)
    assert info["version"] == 2 and info["error"] is None
    assert json.loads(_get(m.url + "/api/layout")[0])["title"] == "Edited by hand"

    # a broken file keeps the previous layout and says why
    f.write_text("{ not json")
    os.utime(f, ns=(time.time_ns(), time.time_ns() + 20_000_000))
    for _ in range(40):
        info = json.loads(_get(m.url + "/api/layout/info")[0])
        if info["version"] == 3:
            break
        time.sleep(0.05)
    assert info["error"] and json.loads(_get(m.url + "/api/layout")[0])["title"] == "Edited by hand"


def test_a_missing_layout_is_created_by_the_first_save(make_monitor, tmp_path):
    f = tmp_path / "nouveau.json"
    m = make_monitor(layout=str(f))
    info = json.loads(_get(m.url + "/api/layout/info")[0])
    assert info["auto"] and not info["exists"] and info["writable"]
    layout = json.loads(_get(m.url + "/api/layout")[0])
    assert _post(m.url + "/api/layout", layout)[0] == 200
    assert load_layout(f) == layout


def test_a_dict_layout_cannot_be_saved(make_monitor):
    m = make_monitor(layout=LAYOUT)
    assert json.loads(_get(m.url + "/api/layout/info")[0])["writable"] is False
    code, err = _post(m.url + "/api/layout", LAYOUT)
    assert code == 409
