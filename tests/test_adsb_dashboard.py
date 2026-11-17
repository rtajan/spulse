"""The debugger and profiler page on the real frame-synchronization chain (no radio), in Chrome.

Needs the Python of the ADSB environment (the compiled `adsb` package): ADSB_PYTHON=... to change it.
"""
import json
import os
import random
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from test_browser import CHROME, ROOT, check_page

ADSB_PYTHON = os.environ.get("ADSB_PYTHON", "/Users/rtajan/workspace/adsb/env/bin/python")

pytestmark = pytest.mark.skipif(not Path(ADSB_PYTHON).exists() or not Path(CHROME).exists(),
                                reason="needs the ADSB environment (ADSB_PYTHON) and Chrome (CHROME)")


@pytest.fixture
def adsb_url():
    port = random.randint(20000, 40000)
    proc = subprocess.Popen([ADSB_PYTHON, str(ROOT / "examples" / "adsb_dashboard_demo.py"), "--port", str(port)],
                            env={**os.environ, "PYTHONPATH": str(ROOT)}, cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(url + "/api/info", timeout=1)
                break
            except OSError:
                assert proc.poll() is None, proc.stderr.read().decode()
                time.sleep(0.3)
        time.sleep(2)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


CHECK = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const out = {};
  out.tabs = [...document.querySelectorAll('[role=tab]')].map(b => b.textContent);
  out.widgets = [...document.querySelectorAll('spulse-dashboard > .spulse-widget')].map(e => e.localName.replace('spulse-', ''));
  out.controls = [...document.querySelectorAll('spulse-controls .sp-controls > *')].map(e => e.localName.replace('spulse-', ''));
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  out.nodes = document.querySelectorAll('.spulse.graph svg g.node').length;
  const kpi = document.querySelector('spulse-kpi .v').textContent;
  out.kpiHasValue = /[0-9]/.test(kpi);
  const s = document.querySelector('spulse-slider input[aria-label="Detection threshold"]');
  s.value = 0.55;
  s.dispatchEvent(new Event('input', {bubbles: true}));
  s.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(800);
  out.threshold = (await (await fetch('/api/controls')).json()).find(c => c.name === 'threshold').value;
  document.querySelector('[data-tab=profiler]').click();   // the other tab: the top
  await wait(1500);
  out.profiler = [...document.querySelectorAll('spulse-dashboard > .spulse-widget')].map(e => e.localName.replace('spulse-', ''));
  out.rows = document.querySelectorAll('.spulse.top tbody tr').length;
  return out;
})()
"""


def test_adsb_runs_in_the_debugger_and_profiler_page(adsb_url):
    r, out = check_page(adsb_url, CHECK)
    assert r.returncode == 0, r.stderr
    assert out["errors"] == []
    assert out["tabs"] == ["Debugger", "Profiler"]
    assert out["widgets"] == ["breakpoints", "sequence-control", "controls", "graph", "socket-list", "socket-explorer"]   # the column on the left, the grid, the column on the right
    # what the script declares, whatever the chain: two tiles, a gauge and three sliders
    assert out["controls"] == ["kpi", "kpi", "gauge", "slider", "slider", "slider"]
    assert out["nodes"] == 17                          # the boxes of the graph for this chain
    assert out["kpiHasValue"]
    assert out["threshold"] == 0.55
    assert out["profiler"] == ["sequence-control", "sequence-summary", "graph", "top"] and out["rows"] == 17   # the sequence control of the Debugger tab floats here too


def _post(url, name, value):
    req = urllib.request.Request(url + "/api/controls", json.dumps({"name": name, "value": value}).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=5))


def _state(url):
    return json.load(urllib.request.urlopen(url + "/api/source?id=state:debug", timeout=5))["data"]


def test_adsb_chain_steps_task_by_task_in_order(adsb_url):
    """Debug mode on the real frame-synchronization chain (44 tasks with F = 8, 98 with F = 20): paused, one frame task by task; the task announced
    as next is the one that runs, and the order is the one of the graph ids."""
    url = adsb_url
    _post(url, "sequence", 2)
    end = time.time() + 5
    while not (_state(url)["paused"] and not _state(url)["mid_frame"]):
        assert time.time() < end
        time.sleep(0.05)
    sources = {s["id"]: s for s in json.load(urllib.request.urlopen(url + "/api/sources", timeout=5))}
    n_tasks = len(sources["state:debug"]["tasks"])
    assert n_tasks >= 44          # the chain size depends on the samples per symbol F of the demo
    ran, wrong = [], 0
    for _ in range(n_tasks):
        before = _state(url)
        _post(url, "debug_step", 1)
        end = time.time() + 3
        while (_state(url)["last"], _state(url)["frame"]) == (before["last"], before["frame"]):
            assert time.time() < end, "the step was not taken"
            time.sleep(0.02)
        after = _state(url)
        ran.append(after["last"])
        wrong += before["next"] != after["last"]
    assert ran == list(range(n_tasks)) and wrong == 0
    assert _state(url)["next"] == 0 and not _state(url)["mid_frame"]      # one whole frame: the next one starts with the first task
