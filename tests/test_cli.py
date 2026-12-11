"""The spulse command: check layouts, run the demo."""
import importlib.util
import json
import random
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from spulse import catalog
from spulse.cli import builtin_widgets, check_file, main

ROOT = Path(__file__).resolve().parent.parent


def test_builtin_widgets_are_read_from_the_manifests():
    types = builtin_widgets()
    assert {"graph", "top", "kpi", "sequence-summary", "periodogram", "debug-inspector"} <= types


def test_check_example_layouts_and_exit_code(capsys):
    layouts = sorted(str(p) for p in (ROOT / "tests" / "layouts").glob("*.json")) + [str(ROOT / "spulse" / "layouts" / "default.json")]
    assert main(["check", *layouts]) == 0
    out = capsys.readouterr().out
    assert out.count(": ok") == len(layouts)


def test_check_reports_problems_and_unknown_widgets(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"version": 1, "widgets": [
        {"type": "kpi", "x": 0, "y": 0, "w": 3, "h": 2},
        {"id": "b", "type": "mon-widget", "x": 2, "y": 0, "w": 3, "h": 2}]}))
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json")
    assert main(["check", str(bad), str(broken), str(tmp_path / "absent.json")]) == 1
    out = capsys.readouterr().out
    assert "overlaps" in out and "'mon-widget' is not a built-in one" in out
    assert "not valid JSON" in out and "cannot read" in out
    errors, warnings = check_file(bad)
    assert len(errors) == 1 and len(warnings) == 1


def test_version_and_help():
    r = subprocess.run([sys.executable, "-m", "spulse", "--version"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and r.stdout.startswith("spulse ")
    r = subprocess.run([sys.executable, "-m", "spulse"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and "demo" in r.stdout and "check" in r.stdout


@pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed")
def test_demo_serves_two_signals(tmp_path):
    port = random.randint(20000, 40000)
    proc = subprocess.Popen([sys.executable, "-m", "spulse", "demo", "--port", str(port), "--no-browser"],
                            cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(60):
            try:
                taps = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/taps", timeout=1).read())
                break
            except OSError:
                assert proc.poll() is None, proc.stdout.read()
                time.sleep(0.3)
        assert {t["name"] for t in taps} == {"tone", "qpsk"}
        info = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/layout/info", timeout=1).read())
        assert info["path"] == str(tmp_path / "spulse-demo.layout.json") and info["writable"]
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_check_reads_the_widgets_of_every_tab(tmp_path, capsys):
    f = tmp_path / "tabs.json"
    f.write_text(json.dumps({"version": 1, "tabs": [{"title": "A", "widgets": [{"id": "a", "type": "kpi", "x": 0, "y": 0, "w": 2, "h": 2}]},
                                                    {"title": "B", "widgets": [{"id": "b", "type": "mystery", "x": 0, "y": 0, "w": 2, "h": 2}]}]}))
    assert main(["check", str(f)]) == 0
    assert "mystery" in capsys.readouterr().out


def test_run_executes_the_script_as_main_with_its_arguments_and_the_port(tmp_path):
    script = tmp_path / "s.py"
    script.write_text("import os, sys, json\n"
                      "print(json.dumps([__name__, sys.argv[1:], os.environ['SPULSE_PORT'], os.environ['SPULSE_NO_BROWSER']]))\n"
                      "sys.exit(3)\n")
    r = subprocess.run([sys.executable, "-m", "spulse", "run", "--port", "8123", str(script), "a", "--b"],
                       capture_output=True, text=True, cwd=ROOT)
    assert json.loads(r.stdout) == ["__main__", ["a", "--b"], "8123", "1"]
    assert r.returncode == 3


needs_streampu = pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed")


def test_run_with_no_auto_only_runs_the_script(tmp_path):
    script = tmp_path / "s.py"
    script.write_text("print('ran')\n")
    r = subprocess.run([sys.executable, "-m", "spulse", "run", "--no-auto", str(script)], capture_output=True, text=True,
                       cwd=ROOT, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == "ran"


@needs_streampu
def test_run_debugs_a_script_without_spulse_line_by_default(tmp_path):
    """The README and the tutorial give `spulse run script.py` for a script with no SPUlse line: it must serve the page."""
    port = random.randint(20000, 40000)
    proc = subprocess.Popen([sys.executable, "-m", "spulse", "run", "--port", str(port), str(ROOT / "examples" / "basics" / "01_add.py")],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, cwd=tmp_path)
    try:
        for _ in range(100):
            try:
                info = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=1))
                break
            except OSError:
                assert proc.poll() is None, proc.stderr.read().decode()
                time.sleep(0.2)
        assert info["protocol"] == 1
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@needs_streampu
def test_run_says_when_the_port_is_taken(tmp_path):
    import socket
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        r = subprocess.run([sys.executable, "-m", "spulse", "run", "--port", str(port), str(ROOT / "examples" / "basics" / "01_add.py")],
                           capture_output=True, text=True, cwd=tmp_path, timeout=60)
    assert r.returncode == 1
    assert f"the port {port} is already in use" in r.stderr and "--port 0" in r.stderr and "Traceback" not in r.stderr


def test_run_reports_a_missing_script(capsys):
    assert main(["run", "/no/such/script.py"]) == 2
    assert "no such script" in capsys.readouterr().err


def _layout(tmp_path, *widgets):
    path = tmp_path / "page.json"
    path.write_text(json.dumps({"version": 1, "widgets": [{"id": f"w{i}", "x": i * 3, "y": 0, "w": 3, "h": 2, **w} for i, w in enumerate(widgets)]}))
    return path


def test_check_reports_what_the_page_would_show_in_the_frame_of_a_widget(tmp_path, capsys):
    path = _layout(tmp_path,
                   {"type": "kpi", "source": "scalar:fps", "props": {"digits": 9, "colour": "red", "unit": 3}},
                   {"type": "kpi", "source": "control:gain"},
                   {"type": "kpi", "sources": {"value": "scalar:fps"}},
                   {"type": "sequence-control", "source": "control:sequence"},
                   {"type": "slider", "source": "tap:tone"})
    assert main(["check", str(path)]) == 1
    out = capsys.readouterr().out
    assert 'w0: unknown property "colour"' in out and 'w0: property "digits" must be <= 6' in out and 'w0: property "unit" must be string' in out
    assert 'w1: source "control:gain" is control, "source" accepts scalar' in out
    assert 'w2: unknown source role "value"' in out
    assert 'w3: unknown source role "source"' in out and "use \"sources\"" in out
    assert 'w4: source "tap:tone" is vector or complex_vector, "source" accepts control' in out


def test_check_accepts_a_correct_page_without_a_session(tmp_path, capsys):
    path = _layout(tmp_path, {"type": "periodogram", "source": "tap:tone", "props": {"nfft": 1024}}, {"type": "slider", "source": "control:gain"})
    assert main(["check", str(path)]) == 0
    assert ": ok" in capsys.readouterr().out


def test_check_against_the_sources_of_a_session():
    declared = {"scalar:fps": "scalar", "scalar:snr": "scalar", "control:gain": "control", "tap:tone": "complex_vector"}
    path_ok = {"version": 1, "widgets": [{"id": "a", "type": "kpi", "source": "scalar:fps", "x": 0, "y": 0, "w": 3, "h": 2}]}
    assert catalog.check_widgets(path_ok, declared=declared) == ([], [])
    ambiguous = {"version": 1, "widgets": [{"id": "a", "type": "kpi", "x": 0, "y": 0, "w": 3, "h": 2},
                                            {"id": "b", "type": "kpi", "source": "scalar:nope", "x": 3, "y": 0, "w": 3, "h": 2},
                                            {"id": "c", "type": "periodogram", "x": 6, "y": 0, "w": 3, "h": 2}]}
    errors, _ = catalog.check_widgets(ambiguous, declared=declared)
    assert any("a: several sources fit" in e and "scalar:fps, scalar:snr" in e for e in errors)
    assert any('b: unknown source "scalar:nope"' in e for e in errors)
    assert not any(e.startswith("c:") for e in errors)       # a single complex tap: the only candidate
    errors, _ = catalog.check_widgets({"version": 1, "widgets": [{"id": "g", "type": "sequence-control", "x": 0, "y": 0, "w": 5, "h": 2}]},
                                      declared=declared)
    assert 'source "control:sequence" is not declared by the script' in errors[0]


def test_widgets_lists_and_describes(capsys):
    assert main(["widgets"]) == 0
    assert "periodogram" in capsys.readouterr().out
    assert main(["widgets", "kpi"]) == 0
    out = capsys.readouterr().out
    assert "source: scalar" in out and "digits: integer [0..6] = 1" in out
    assert main(["widgets", "kpi", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["type"] == "kpi"
    assert main(["widgets", "nope"]) == 2
    assert "no widget 'nope'" in capsys.readouterr().err


def test_the_catalogue_covers_every_widget_file():
    from spulse.cli import WIDGETS_DIR
    declared = set()
    for f in WIDGETS_DIR.glob("*.js"):
        declared.update(re.findall(r'type: "([a-z][a-z0-9-]*)", label', f.read_text(encoding="utf-8")))
    assert declared == builtin_widgets()


def test_a_widget_without_source_takes_the_tap_the_script_declares_not_the_automatic_or_debug_ones():
    declared = catalog.Declared([{"id": "tap:wave", "type": "vector"}, {"id": "tap:Tone.out", "type": "vector", "auto": True},
                                 {"id": "debug:socket", "type": "vector"}, {"id": "scalar:snr", "type": "scalar"}])
    page = {"version": 1, "widgets": [{"id": "p", "type": "periodogram", "x": 0, "y": 0, "w": 6, "h": 4}]}
    assert catalog.check_widgets(page, declared=declared) == ([], [])
    declared = catalog.Declared([{"id": "tap:a", "type": "vector", "auto": True}, {"id": "tap:b", "type": "vector", "auto": True},
                                 {"id": "debug:socket", "type": "vector"}])
    errors, _ = catalog.check_widgets(page, declared=declared)
    assert errors == ['p: several sources fit "source" (tap:a, tap:b): choose one']


def test_every_example_layout_passes_check(capsys):
    layouts = sorted(str(p) for p in (ROOT / "examples" / "layouts").glob("*.json"))
    assert "analysis.json" in " ".join(layouts)
    assert main(["check", *layouts]) == 0, capsys.readouterr().out


def test_the_rules_of_an_alerts_widget_are_checked_like_sources(tmp_path, capsys):
    page = {"version": 1, "widgets": [{"id": "a", "type": "alerts", "x": 0, "y": 0, "w": 4, "h": 3, "props": {"rules": [
        {"source": "scalar:snr", "op": "<", "value": 6},
        {"source": "tap:wave", "op": "<", "value": 1},
        {"source": "scalar:nope", "op": "=>", "value": 1, "colour": "red"},
        {"op": "<"}]}}]}
    errors, _ = catalog.check_widgets(page)
    text = "\n".join(errors)
    assert 'rules"[1]: source "tap:wave" is vector or complex_vector, expected scalar or control' in text
    assert 'rules"[2]: property "op" must be one of' in text and 'rules"[2]: unknown key "colour"' in text
    assert 'rules"[3] has no "source"' in text and 'rules"[3] has no "value"' in text
    assert 'rules"[0]' not in text
    errors, _ = catalog.check_widgets(page, declared=catalog.Declared([{"id": "scalar:snr", "type": "scalar"}]))
    assert any('rules"[2]: unknown source "scalar:nope" (declared: scalar:snr)' in e for e in errors)


def test_the_catalogue_has_the_analysis_widgets_with_what_an_agent_needs():
    known = catalog.load()
    for t in ("text", "trend", "socket-diff", "eye-diagram", "ber-curve", "alerts", "log", "status-led"):
        assert t in known and known[t]["description"]
    assert set(catalog.roles(known["socket-diff"])) == {"a", "b"} and set(catalog.roles(known["ber-curve"])) == {"x", "y"}
    assert catalog.roles(known["text"]) == {} and catalog.roles(known["alerts"]) == {}
    assert catalog.roles(known["log"])["source"]["accepts"] == ["records"]
    assert {"peaks", "readout"} <= set(known["periodogram"]["props"])
