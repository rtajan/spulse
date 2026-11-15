"""End to end: a real sequence, the Monitor, and the /dashboard page rendered by Chrome."""
import importlib.util
import json
import os
import random
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
    pytest.mark.skipif(importlib.util.find_spec("websockets") is None, reason="websockets not installed"),
]


@pytest.fixture
def monitor_url(tmp_path, request):
    port = random.randint(20000, 40000)
    extra = getattr(request, "param", [])
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "monitor_streampu.py"), "--port", str(port), *extra],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/api/info", timeout=1)
                break
            except OSError:
                assert proc.poll() is None, proc.stderr.read().decode()
                time.sleep(0.3)
        time.sleep(1.5)  # a first sample
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def check_page(url, expression):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "browser_check.py"), url + "/dashboard", "--wait", "3",
                        "--eval", expression], capture_output=True, text=True, timeout=60)
    line = next((l for l in r.stdout.splitlines() if l.startswith("eval:")), None)
    assert line, r.stdout[-500:] + r.stderr[-500:]
    value = json.loads(line[len("eval:"):])
    return r, value


def test_dashboard_over_websocket(monitor_url):
    r, value = check_page(monitor_url, "[__spulse.conn.status, document.querySelectorAll('.sp-err:not([hidden])').length,"
                          " document.querySelectorAll('.spulse.graph svg g.node').length > 0]")
    assert r.returncode == 0, r.stderr  # no console error
    assert value == ["ws", 0, True]


@pytest.mark.parametrize("monitor_url", [["--no-ws"]], indirect=True)
def test_dashboard_falls_back_on_http(monitor_url):
    r, value = check_page(monitor_url, "[__spulse.conn.status, document.querySelectorAll('.sp-err:not([hidden])').length,"
                          " document.querySelectorAll('.spulse.graph svg g.node').length > 0]")
    assert r.returncode == 0, r.stderr
    assert value == ["http", 0, True]


def test_graph_and_top_widgets_match_the_legacy_pages(monitor_url):
    """The widgets draw what /graph and /top draw."""
    def count(path, expression):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "browser_check.py"), monitor_url + path, "--wait", "3",
                            "--eval", expression], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(next(l for l in r.stdout.splitlines() if l.startswith("eval:"))[len("eval:"):])

    graph_nodes = "document.querySelectorAll('.spulse.graph svg g.node').length"
    top_rows = "document.querySelectorAll('.spulse.top tbody tr').length"
    legacy_nodes, legacy_rows = count("/graph", graph_nodes), count("/top", top_rows)
    assert legacy_nodes >= 5 and legacy_rows >= 5
    assert count("/dashboard", graph_nodes) == legacy_nodes
    assert count("/dashboard", top_rows) == legacy_rows


INTERACT = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const controls = async () => Object.fromEntries((await (await fetch('/api/controls')).json()).map(c => [c.name, c.value]));
  const calls = async () => (await (await fetch('/api/stats')).json()).tasks[0].n_calls;
  const out = {};
  const slider = document.querySelector('spulse-slider input');
  slider.value = 50;
  slider.dispatchEvent(new Event('input', {bubbles: true}));
  slider.dispatchEvent(new Event('change', {bubbles: true}));
  document.querySelector('spulse-toggle button').click();
  const select = document.querySelector('spulse-select select');
  select.value = '3000';
  select.dispatchEvent(new Event('change', {bubbles: true}));
  const field = document.querySelector('spulse-field input');
  field.value = 20;
  field.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(800);
  out.controls = await controls();
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  document.querySelector('spulse-toggle button').click();   // running again
  await wait(800);
  const before = await calls();
  document.querySelector('spulse-button button').click();
  await wait(2500);
  out.burst = (await calls()) - before;
  out.toggle = document.querySelector('spulse-toggle button').getAttribute('aria-checked');
  return out;
})()
"""


@pytest.mark.parametrize("monitor_url", [["--layout", str(ROOT / "examples" / "layouts" / "controls.json")]], indirect=True)
def test_control_widgets_drive_the_sequence(monitor_url):
    r, out = check_page(monitor_url, INTERACT)
    assert r.returncode == 0, r.stderr
    assert out["errors"] == []
    # the field was edited last: it wins over the slider on the same control
    assert out["controls"] == {"idle": 20, "enabled": 0, "batch": 3000, "burst": 0}
    assert out["burst"] >= 20000  # the button triggered a burst
    assert out["toggle"] == "true"
