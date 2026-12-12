"""The analysis widgets of examples/analysis.py, in Chrome: the data go from the sequence to the pixels."""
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


@pytest.fixture
def analysis_url():
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "analysis.py"), "--port", str(port), "--layout", "analysis"],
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
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


CHECK = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  await wait(5000);
  const q = t => document.querySelector('spulse-' + t);
  const painted = el => {
    const c = el.querySelector('canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
    return n;
  };
  const out = {};
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.closest('.spulse-widget').localName + ': ' + e.textContent);
  out.painted = Object.fromEntries(['eye-diagram', 'periodogram', 'socket-diff', 'trend', 'ber-curve'].map(t => [t, painted(q(t)) > 1500]));
  out.heading = q('text').querySelector('h2')?.textContent;
  out.bold = q('text').querySelector('strong')?.textContent;
  out.led = q('status-led').querySelector('.sp-led').className;
  out.alertRows = q('alerts').querySelectorAll('.rule').length;
  out.logLines = [...q('log').querySelectorAll('.sp-log > div')].map(d => d.textContent);
  out.eyeTraces = q('eye-diagram').history[0].length;
  out.diff = q('socket-diff').res.count > 0 && q('socket-diff').res.n === 1024;
  // sweep the parameter: the error rate against it gets one point per value
  for (const v of [2, 4, 6]) { await __spulse.conn.set('control:snr_db', v); await wait(4200); }
  out.points = q('ber-curve').points.size;
  const series = [...q('ber-curve').points.values()].sort((a, b) => a.x - b.x).map(p => p.sum / p.n);
  out.berFalls = series.every((y, i) => i === 0 || y <= series[i - 1]);
  out.alerts = [...q('alerts').querySelectorAll('.rule')].map(r => r.className);
  out.logAfter = [...q('log').querySelectorAll('.sp-log > div')].map(d => d.textContent).filter(t => t.includes('snr set')).length;
  return out;
})()
"""


def test_the_analysis_widgets_show_the_link(analysis_url):
    r, out = check_page(analysis_url, CHECK)
    assert r.returncode == 0, r.stderr
    assert out["errors"] == [], out["errors"]
    assert all(out["painted"].values()), out["painted"]
    assert out["heading"] == "Link analysis" and out["bold"] == "SNR"
    assert "ok" in out["led"] and out["alertRows"] == 2
    assert any("link started" in l for l in out["logLines"])
    assert out["eyeTraces"] > 100 and out["diff"]
    assert out["points"] >= 3 and out["berFalls"]  # one point per value of the sweep, the error rate falling as the SNR rises
    assert "on" in " ".join(out["alerts"])        # at 2 dB the SNR is under 6: an alert holds
    assert out["logAfter"] == 3                    # the three changes of the control are in the log
