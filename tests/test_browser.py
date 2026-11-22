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

    def settled(selector):  # wait for the element to be drawn (up to 6 s) instead of trusting a fixed delay
        return ("(async () => { for (let i = 0; i < 30; i++) { const n = document.querySelectorAll(%r).length;"
                " if (n) return n; await new Promise(r => setTimeout(r, 200)); } return 0; })()" % selector)

    graph_nodes = settled(".spulse.graph svg g.node")
    top_rows = settled(".spulse.top tbody tr")
    legacy_nodes, legacy_rows = count("/graph", graph_nodes), count("/top", top_rows)
    assert legacy_nodes >= 5 and legacy_rows >= 5
    # the taps of the example are boxes on /graph and probes in the widget: its boxes plus its probes are the legacy boxes
    probes = count("/dashboard", settled(".spulse.graph .probe"))
    assert probes == 2
    assert count("/dashboard", graph_nodes) + probes == legacy_nodes
    # the top is on the Profiler tab and lists the tasks the graph draws: the tasks of the taps are not rows (the legacy page has them)
    assert count("/dashboard#profiler", top_rows) == legacy_rows - probes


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


@pytest.mark.parametrize("monitor_url", [["--layout", str(ROOT / "tests" / "layouts" / "controls.json")]], indirect=True)
def test_control_widgets_drive_the_sequence(monitor_url):
    r, out = check_page(monitor_url, INTERACT)
    assert r.returncode == 0, r.stderr
    assert out["errors"] == []
    # the field was edited last: it wins over the slider on the same control
    assert {k: out["controls"][k] for k in ("idle", "enabled", "batch", "burst")} == {"idle": 20, "enabled": 0, "batch": 3000, "burst": 0}
    assert out["burst"] >= 20000  # the button triggered a burst
    assert out["toggle"] == "true"


SEQUENCE = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const stats = async () => (await (await fetch('/api/stats')).json());
  const state = () => document.querySelector('spulse-sequence-control .state').textContent.trim();
  const btn = a => document.querySelector(`spulse-sequence-control button[data-action="${a}"]`);
  const label = a => btn(a).getAttribute('aria-label');
  const out = {};
  out.initial = state();
  await wait(1500);
  const n0 = (await stats()).tasks[0].n_calls;
  btn('toggle').click();
  await wait(1500);
  out.paused = state();
  out.pausedLabel = label('toggle');   // the button now offers to resume
  const n1 = (await stats()).tasks[0].n_calls;
  await wait(1500);
  out.frozen = (await stats()).tasks[0].n_calls === n1;      // nothing runs while paused
  btn('toggle').click();
  await wait(1500);
  out.resumed = state();
  out.moving = (await stats()).tasks[0].n_calls > n1;
  btn('reset').click();
  await wait(2500);
  out.reset = (await stats()).tasks[0].n_calls < n0;          // the counters started again from zero
  btn('stop').click();
  await wait(100);
  out.confirm = label('stop');                                // asks first
  btn('stop').click();
  await wait(2500);
  out.stopped = state();
  const n2 = (await stats()).tasks[0].n_calls;
  await wait(1200);
  out.final = (await stats()).tasks[0].n_calls === n2;
  const others = ['toggle', 'reset'].every(a => btn(a).disabled);   // nothing to start again (the script owns its loop), nothing to reset
  out.disabled = others && !btn('stop').disabled;                    // but the square stays: it is now the power button
  out.quitOffered = label('stop');
  btn('stop').click();
  await wait(100);
  out.quitConfirm = label('stop');                                  // quitting ends the program: it asks first too
  btn('stop').click();
  await wait(1500);
  out.ended = state();
  out.allDisabled = [...document.querySelectorAll('spulse-sequence-control button[data-action]')].every(b => b.disabled);  // the controls, not the settings gear
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  return out;
})()
"""


@pytest.mark.parametrize("monitor_url", [["--layout", str(ROOT / "tests" / "layouts" / "controls.json")]], indirect=True)
def test_sequence_control_pauses_resets_and_stops(monitor_url):
    r, out = check_page(monitor_url, SEQUENCE)
    assert r.returncode == 0, r.stderr
    assert out == {"initial": "Running", "paused": "Paused", "pausedLabel": "Resume", "frozen": True, "resumed": "Running", "moving": True,
                   "reset": True, "confirm": "Confirm stop (final)", "stopped": "Stopped", "final": True,
                   "disabled": True, "quitOffered": "Quit SPUlse: ends the program and frees its port", "quitConfirm": "Confirm quit",
                   "ended": "Ended", "allDisabled": True, "errors": []}


TAPS = ROOT / "tests" / "layouts" / "taps.json"
TAP_CHECK = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  await wait(1200);
  const text = [...document.querySelectorAll('spulse-source-view')].map(e => e.textContent);
  return {
    vector: text.some(t => t.includes('512 elements')),
    complex: text.some(t => t.includes('256 complex samples')),
    watching: (await (await fetch('/api/taps')).json()).map(t => [t.name, t.enabled]),
    status: __spulse.conn.status,
    errors: [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent),
  };
})()
"""


def taps_state(url):
    return {t["name"]: t for t in json.loads(urllib.request.urlopen(url + "/api/taps", timeout=5).read())}


@pytest.mark.parametrize("monitor_url", [["--layout", str(TAPS)]], indirect=True)
def test_taps_copy_only_while_a_page_watches(monitor_url):
    before = taps_state(monitor_url)
    assert before["z"]["captured"] == 0 and not before["z"]["enabled"]      # nobody watches: nothing is copied
    r, out = check_page(monitor_url, TAP_CHECK)
    assert r.returncode == 0, r.stderr
    assert out["vector"] and out["complex"] and out["errors"] == [] and out["status"] == "ws"
    assert out["watching"] == [["z", True], ["z_iq", True]]                # the page subscribed: they copy
    time.sleep(1.5)
    after = taps_state(monitor_url)
    assert after["z"]["captured"] > 0 and after["z"]["published"] > 0
    assert not after["z"]["enabled"] and not after["z_iq"]["enabled"]       # the page is gone: they stop
    captured = after["z"]["captured"]
    time.sleep(1)
    assert taps_state(monitor_url)["z"]["captured"] == captured


@pytest.mark.parametrize("monitor_url", [["--layout", str(TAPS), "--no-ws"]], indirect=True)
def test_taps_over_http_polling(monitor_url):
    r, out = check_page(monitor_url, TAP_CHECK)
    assert r.returncode == 0, r.stderr
    assert out["vector"] and out["complex"] and out["errors"] == [] and out["status"] == "http"
    time.sleep(7)  # a poll that stopped no longer counts as watching after 5 s
    assert not taps_state(monitor_url)["z"]["enabled"]


def run_actions(url, actions, wait=3):
    """Play actions with REAL mouse events (DevTools protocol) and return the `action-eval` results in order."""
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "browser_check.py"), url + "/dashboard", "--wait", str(wait),
                        "--actions", json.dumps(actions)], capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stderr
    assert "no element" not in r.stderr, r.stderr
    return [json.loads(l[len("action-eval:"):]) for l in r.stdout.splitlines() if l.startswith("action-eval:")]


PILLS = ("[document.querySelector('spulse-sequence-control .state').textContent.trim(),"
         " [...document.querySelectorAll('.spulse .pill')].map(p => p.textContent.trim()).filter(t => /running|paused|stopped/.test(t))]")
STOP_STYLE = ("(() => { const b = document.querySelector('button[data-action=stop]'), c = getComputedStyle(b);"
              " return [b.textContent.trim(), c.backgroundColor, b.matches(':hover')]; })()")


@pytest.mark.parametrize("monitor_url", [["--layout", str(ROOT / "tests" / "layouts" / "controls.json")]], indirect=True)
def test_stop_shows_its_confirmation_and_the_stopped_state_with_real_clicks(monitor_url):
    """With a real mouse the pointer stays on the button after the first click: the confirmation must still be
    visible (the hover style once hid it), and once stopped every pill must say so."""
    paused, confirm, stopped = run_actions(monitor_url, [
        {"click": "button[data-action=toggle]"}, {"wait": 1.8}, {"eval": PILLS},       # pause
        {"click": "button[data-action=toggle]"}, {"wait": 0.8},                        # resume
        {"click": "button[data-action=stop]"}, {"wait": 0.4}, {"eval": STOP_STYLE},     # first click: ask to confirm
        {"click": "button[data-action=stop]"}, {"wait": 2.5}, {"eval": PILLS},          # second click: stop
    ])
    assert paused == ["Paused", ["paused", "paused"]]                # the graph and the top say it too
    assert confirm == ["Confirm", "rgb(196, 58, 58)", True]          # a red "Confirm" while the mouse is over it
    assert stopped == ["Stopped", ["stopped", "stopped"]]
