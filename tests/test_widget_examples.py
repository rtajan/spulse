"""The small scripts of examples/widgets: each starts, its page builds, and no widget shows an error."""
import importlib.util
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from test_browser import CHROME, ROOT, check_page
from conftest import free_port

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
]

SCRIPTS = sorted(p.name for p in (ROOT / "examples" / "widgets").glob("*.py") if not p.name.startswith("_"))
EXPECTED = {   # the widgets each example is about (the page has controls around them)
           "text_led.py": ["text", "slider", "status-led"], "trend.py": ["trend", "kpi"], "eye.py": ["eye-diagram", "iq-time"],
            "diff.py": ["socket-diff", "toggle"], "ber_curve.py": ["ber-curve"], "alerts_log.py": ["alerts", "log"], "peaks.py": ["periodogram"],
            "tracks.py": ["map", "object-table"], "bits.py": ["bit-viewer", "recorder", "iq-time"], "flow.py": ["flow-trend", "graph"]}


def test_every_script_is_expected():
    assert SCRIPTS == sorted(EXPECTED), "a new script of examples/widgets needs an entry in EXPECTED"


@pytest.mark.parametrize("script", SCRIPTS)
def test_the_script_builds_its_page_without_error(script):
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "widgets" / script), "--port", str(port)],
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
        time.sleep(1)
        r, out = check_page(url, "JSON.stringify({errors: [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent),"
                                 " types: [...document.querySelectorAll('.spulse-widget')].map(w => w.localName.slice(7))})")
        assert r.returncode == 0, r.stderr
        import json
        out = json.loads(out)
        assert out["errors"] == [], out["errors"]
        assert set(EXPECTED[script]) <= set(out["types"]), out["types"]   # the widget the example is about is on the page
    finally:
        proc.terminate()
        proc.wait(timeout=10)
