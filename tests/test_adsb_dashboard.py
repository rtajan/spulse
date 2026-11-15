"""The ADSB dashboard layout on the real frame-synchronization chain (no radio), in Chrome.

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
  out.widgets = [...document.querySelectorAll('spulse-dashboard > *')].map(e => e.localName.replace('spulse-', ''));
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  out.nodes = document.querySelectorAll('.spulse.graph svg g.node').length;
  out.rows = document.querySelectorAll('.spulse.top tbody tr').length;
  const kpi = document.querySelector('spulse-kpi .v').textContent;
  out.kpiHasValue = /[0-9]/.test(kpi);
  const s = document.querySelector('spulse-slider input[aria-label="Detection threshold"]');
  s.value = 0.55;
  s.dispatchEvent(new Event('input', {bubbles: true}));
  s.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(800);
  out.threshold = (await (await fetch('/api/controls')).json()).find(c => c.name === 'threshold').value;
  return out;
})()
"""


def test_adsb_dashboard_runs_on_the_adsb_chain(adsb_url):
    r, out = check_page(adsb_url, CHECK)
    assert r.returncode == 0, r.stderr
    assert out["errors"] == []
    assert out["widgets"] == ["kpi", "kpi", "gauge", "slider", "slider", "slider", "graph", "top"]
    assert out["nodes"] == 17 and out["rows"] == 17   # the boxes and rows of /graph and /top for this chain
    assert out["kpiHasValue"]
    assert out["threshold"] == 0.55
