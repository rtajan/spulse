"""spulse.debug(): the debug page for a script of a dozen lines (examples/basics/01_add.py plus two lines)."""
import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from test_browser import CHROME, ROOT, run_actions
from conftest import free_port

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
]


@pytest.fixture
def quickstart(tmp_path):
    script = tmp_path / "quickstart.py"
    script.write_text((ROOT / "examples" / "basics" / "01_add.py").read_text() + "\nimport spulse\nspulse.debug()\n")
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(script)], cwd=ROOT,
                            env={**os.environ, "SPULSE_PORT": str(port), "SPULSE_NO_BROWSER": "1"},
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/api/info", timeout=1)
                break
            except OSError:
                assert proc.poll() is None, proc.stderr.read().decode()
                time.sleep(0.3)
        time.sleep(1)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


SNAP = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const out = {};
  out.widgets = all('.spulse-widget').map(w => w.localName.replace('spulse-', ''));
  out.state = q('spulse-sequence-control .state').textContent.trim();
  out.probes = all('spulse-graph .probe').length;
  out.rows = all('.sp-sl tbody tr').map(r => r.cells[0].textContent + '/' + r.cells[1].textContent);
  const click = p => { const r = p.getBoundingClientRect(); p.dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2})); };
  click(all('spulse-graph .probe')[0]);                                    // a probe opens a panel with the signal of that socket
  await wait(1500);
  out.panel = all('.sp-probe-panel').length;
  all('.sp-probe-panel button.close').forEach(b => b.click());
  // the graph setting that hides the probes: "none"; the explorer lists no tap socket either way
  q('spulse-graph .sp-gear').click();
  await wait(400);
  const sel = q('.sp-inspector #sp-f-probes');
  out.hasOption = !!sel;
  sel.value = 'none'; sel.dispatchEvent(new Event('input', {bubbles: true}));
  await wait(2500);
  out.hidden = all('spulse-graph .probe').length;
  out.cost = (q('spulse-graph .pill b.mono') || {}).textContent || '';
  return out;
})()"""


def test_debug_in_two_lines(quickstart):
    out = run_actions(quickstart, [{"wait": 2}, {"eval": SNAP}], wait=3)[-1]
    assert {"sequence-control", "graph", "socket-list", "socket-explorer", "breakpoints"} <= set(out["widgets"])   # the debug page, generated
    assert out["state"] == "Paused"                                                                  # nothing ran before play
    assert out["probes"] >= 2                                                                        # a probe on the sockets, with no line to write
    assert len(out["rows"]) >= 2
    assert out["panel"] == 1
    assert out["hasOption"] and out["hidden"] == 0                                                   # an option of the page hides the probes
    assert out["cost"].startswith("+")                                                               # their cost is still told
    info = json.load(urllib.request.urlopen(quickstart + "/api/info", timeout=3))
    assert info["protocol"] == 1
