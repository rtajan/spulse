"""The settings file in the manner of VS Code (spulse/settings.py): layers, checks, saving, and what takes them into account."""
import json
import os
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

import spulse
from fake_sequence import FakeSequence
from spulse import settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def files(tmp_path, monkeypatch):
    """A user file and a project file of their own: nothing of the machine leaks into a test."""
    user, project = tmp_path / "user.json", tmp_path / "proj" / ".spulse" / "settings.json"
    monkeypatch.setenv("SPULSE_USER_SETTINGS", str(user))
    monkeypatch.setenv("SPULSE_PROJECT_SETTINGS", str(project))
    return user, project


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def test_every_option_has_a_type_a_description_and_a_default_that_passes_its_own_check():
    props = settings.schema()["properties"]
    for key, d in props.items():
        if key == "$schema":
            continue
        assert d.get("description") and d.get("type"), key
        if "default" in d:
            assert settings.check({key: d["default"]}) == [], key
    for key, _ in settings.OPTIONS:
        assert key in props


def test_layers_the_project_beats_the_user_beats_the_defaults(files):
    user, project = files
    assert settings.effective()["values"]["server.port"] == 8050
    write(user, {"server.port": 8051, "server.period": 0.5})
    write(project, {"server.port": 8052})
    st = settings.effective()
    assert st["values"]["server.port"] == 8052 and st["where"]["server.port"] == "project"
    assert st["values"]["server.period"] == 0.5 and st["where"]["server.period"] == "user"
    assert st["where"]["server.host"] == "default"


def test_a_bad_file_is_reported_and_left_out(files):
    user, project = files
    write(project, {"server.port": "x", "no.such": 1, "launch.probes": "all"})
    st = settings.effective()
    assert st["values"]["server.port"] == 8050 and st["values"]["launch.probes"] == "all"   # the good key still counts
    assert len(st["problems"]["project"]) == 2
    project.write_text("{ not json")
    assert "not valid JSON" in settings.effective()["problems"]["project"][0]


def test_check_types_enums_and_bounds():
    assert settings.check({"server.port": True}) == ["server.port: must be integer"]
    assert settings.check({"server.port": 0}) == ["server.port: must be >= 1"]
    assert settings.check({"launch.probes": "some"})[0].startswith("launch.probes: must be one of")
    assert settings.check({"server.wsPort": False, "server.window": None}) == []
    assert settings.check({"graph.direction": "TB", "graph.structures": False}) == []


def test_page_refresh_is_a_period_in_ms_from_0_to_5_seconds():
    assert settings.check({"page.refresh": 250}) == []
    assert settings.check({"page.refresh": 0}) == []
    assert settings.check({"page.refresh": -1}) and settings.check({"page.refresh": 5001}) and settings.check({"page.refresh": "fast"})
    assert settings.effective()["values"]["page.refresh"] == 0       # by default every frame, as before


def test_save_project_merges_validates_and_points_at_the_schema(files):
    user, project = files
    settings.save_project({"graph.structures": False})
    settings.save_project({"periodogram.nfft": 2048})
    data = json.loads(project.read_text())
    assert data["graph.structures"] is False and data["periodogram.nfft"] == 2048
    assert (project.parent / data["$schema"]).resolve() == settings.SCHEMA_PATH.resolve()
    settings.save_project({}, unset=["graph.structures"])
    assert "graph.structures" not in json.loads(project.read_text())
    with pytest.raises(ValueError, match="server.port"):
        settings.save_project({"server.port": "x"})
    assert "server.port" not in json.loads(project.read_text())


def test_the_monitor_takes_the_settings_and_an_argument_wins(files):
    user, project = files
    write(project, {"server.period": 0.25, "server.history": 7, "server.port": 8123})
    m = spulse.SequenceMonitor(FakeSequence(), ws_port=False)
    assert (m.period, m.port, m._history.maxlen) == (0.25, 8123, 7)
    m = spulse.SequenceMonitor(FakeSequence(), port=9000, period=2.0, ws_port=False)
    assert (m.period, m.port) == (2.0, 9000)          # the arguments of the code win


def test_spulse_takes_the_launch_settings_and_an_argument_wins(files):
    user, project = files
    write(project, {"launch.threads": 3, "launch.probes": "all", "launch.paused": True})
    p = spulse.SPUlse(ws_port=False)
    assert (p.n_threads, p.probes, p._paused) == (3, "all", True)
    p = spulse.SPUlse(n_threads=1, probes=None, paused=False, ws_port=False)
    assert (p.n_threads, p._paused) == (1, False)
    assert spulse.SPUlse(FakeSequence(), ws_port=False).probes == "all"   # the settings ask for them, a built sequence too


def test_the_api_shows_the_settings_and_writes_the_project_file(files):
    user, project = files
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    m = spulse.SequenceMonitor(FakeSequence(), port=port, ws_port=False)
    m.start()
    try:
        def call(method, body=None):
            req = urllib.request.Request(m.url + "/api/settings", None if body is None else json.dumps(body).encode(),
                                         {"Content-Type": "application/json"}, method=method)
            try:
                return json.load(urllib.request.urlopen(req, timeout=5))
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)
        info = call("GET")
        assert info["values"]["graph.direction"] == "LR" and info["where"]["graph.direction"] == "default"
        assert call("POST", {"set": {"graph.direction": "TB"}})["values"]["graph.direction"] == "TB"
        assert json.loads(project.read_text())["graph.direction"] == "TB"
        assert call("GET")["where"]["graph.direction"] == "project"
        code, err = call("POST", {"set": {"graph.direction": "diagonal"}})
        assert code == 400 and "graph.direction" in err["error"]
    finally:
        m.stop()


CHROME = Path(os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))


@pytest.mark.skipif(not CHROME.exists(), reason="Chrome not found")
def test_the_schema_and_the_list_of_options_are_up_to_date_with_the_widgets():
    """The properties of the widgets are read from their manifests: a new property must be in the schema and in settings.md."""
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_settings_schema.py"), "--check"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr + "\nrun: .venv/bin/python scripts/gen_settings_schema.py"


def test_the_project_file_is_next_to_the_script_that_runs(monkeypatch, tmp_path):
    monkeypatch.delenv("SPULSE_PROJECT_SETTINGS", raising=False)
    monkeypatch.setattr(settings, "script_dir", lambda: tmp_path / "analysed")
    assert settings.project_path() == tmp_path / "analysed" / ".spulse" / "settings.json"
    monkeypatch.setattr(settings, "script_dir", lambda: None)          # an interactive session: the current directory
    assert settings.project_path() == Path.cwd() / ".spulse" / "settings.json"


@pytest.mark.parametrize("name", ["settings.schema.json", "layout.schema.json"])
def test_the_schemas_shipped_in_the_vscode_extension_are_the_packages(name):
    root = Path(__file__).resolve().parent.parent
    assert (root / "vscode" / "schemas" / name).read_text() == (root / "spulse" / "schemas" / name).read_text(), \
        f"copy spulse/schemas/{name} to vscode/schemas/"
