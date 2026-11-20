"""The spulse command: check layouts, run the demo."""
import importlib.util
import json
import random
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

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


def test_run_reports_a_missing_script(capsys):
    assert main(["run", "/no/such/script.py"]) == 2
    assert "no such script" in capsys.readouterr().err
