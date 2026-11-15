"""The signal widgets on synthetic signals (examples/signals.py), in Chrome: the data go from the sequence to the pixels."""
import importlib.util
import json
import random
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from test_browser import CHROME, ROOT, check_page

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
]


@pytest.fixture
def signals_url():
    port = random.randint(20000, 40000)
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "signals.py"), "--port", str(port),
                             "--layout", str(ROOT / "examples" / "layouts" / "signal.json")],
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
  await wait(6000);
  const painted = el => {   // pixels of the canvas that are not transparent
    const c = el.querySelector('canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
    return n;
  };
  const q = t => document.querySelector('spulse-' + t);
  const out = {};
  out.status = __spulse.conn.status;
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  out.painted = Object.fromEntries(['iq-time', 'periodogram', 'waterfall', 'constellation'].map(t => [t, painted(q(t)) > 2000]));
  // the strongest bin of the periodogram is the tone at 0.125 cycle per sample = 125 kHz (fs = 1 MHz); one bin is 977 Hz
  const psd = q('periodogram');
  let peak = 0; for (let k = 1; k < psd.power.length; k++) if (psd.power[k] > psd.power[peak]) peak = k;
  out.peakHz = psd.frequency(peak);
  out.peakDb = 10 * Math.log10(psd.power[peak]);
  // the second tone, at -0.3 with amplitude 0.3: about -10.5 dB
  const k2 = psd.power.length / 2 + Math.round(-0.3 * 1024);
  out.tone2Db = 10 * Math.log10(Math.max(...psd.power.slice(k2 - 2, k2 + 3)));
  out.waterfallRows = q('waterfall').rows.length;
  // QPSK: every point is at about distance 1 from the origin, in four clusters
  const f = q('constellation').frame, quads = new Set();
  let radius = 0;
  for (let i = 0; i < f.n; i++) {
    const I = f.data[2 * i], Q = f.data[2 * i + 1];
    radius += Math.hypot(I, Q) / f.n;
    quads.add((I > 0 ? 1 : 0) + 2 * (Q > 0 ? 1 : 0));
  }
  out.qpskRadius = radius;
  out.quadrants = quads.size;
  out.tableRows = q('socket-table').querySelectorAll('tbody tr').length;
  out.fps = await new Promise(resolve => {   // frames per second reaching the page
    let n = 0; const unsub = __spulse.conn.subscribe('tap:tone', () => n++);
    setTimeout(() => { unsub(); resolve(n / 3); }, 3000);
  });
  return out;
})()
"""


def test_signal_widgets_show_the_signal(signals_url):
    r, out = check_page(signals_url, CHECK)
    assert r.returncode == 0, r.stderr
    assert out["errors"] == [] and out["status"] == "ws"
    assert all(out["painted"].values()), out["painted"]
    assert abs(out["peakHz"] - 125_000) <= 977 and abs(out["peakDb"]) < 1.0       # the tone, at 0 dB
    assert -12.5 < out["tone2Db"] < -8.5                                          # the weaker tone, about -10.5 dB
    assert out["waterfallRows"] == 120                                            # history filled
    assert 0.9 < out["qpskRadius"] < 1.15 and out["quadrants"] == 4
    assert out["tableRows"] == 20
    assert out["fps"] > 8                                                         # the pages follow at about 20 frames per second


SETTINGS = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const panel = () => document.querySelector('.sp-inspector');
  const field = id => panel().querySelector('#' + id);
  const type = (el, value, ev = 'change') => { el.value = value; el.dispatchEvent(new Event(ev, {bubbles: true})); };
  const open = tag => { document.querySelector('spulse-' + tag + ' .sp-gear').click(); return wait(300); };
  const widget = tag => document.querySelector('spulse-' + tag);
  const out = {};
  await wait(3000);

  await open('periodogram');
  out.opened = !panel().hidden;
  out.labels = [...panel().querySelectorAll('label')].map(l => l.textContent);
  out.selected = !!document.querySelector('.sp-selected spulse-periodogram, spulse-periodogram.sp-selected');
  type(field('sp-f-nfft'), '256', 'input');                    // a select: applied at once
  await wait(1500);
  out.nfft = [widget('periodogram').props.nfft, widget('periodogram').power.length];
  type(field('sp-f-ymin'), '-60');
  await wait(300);
  out.ymin = widget('periodogram').props.ymin;
  type(field('sp-f-title'), 'Mon spectre');
  await wait(600);
  out.title = widget('periodogram').querySelector('.sp-head').textContent;
  type(field('sp-f-ymin'), '');                               // emptied: back to the default
  await wait(300);
  out.ymin_after_unset = widget('periodogram').props.ymin;

  const src = field('sp-s-source');                            // another source of a compatible type
  out.choices = [...src.options].map(o => o.value);
  type(src, 'tap:qpsk');
  await wait(1500);
  out.source = [widget('periodogram').bindings.source, widget('periodogram').frame && widget('periodogram').frame.id];

  panel().querySelector('button:not(.close)').click();          // reset this widget
  await wait(1500);
  out.reset = [widget('periodogram').props.nfft, widget('periodogram').bindings.source, widget('periodogram').title];

  panel().querySelector('.close').click();
  out.closed = panel().hidden && !document.querySelector('.sp-selected');

  await open('socket-table');                                  // a refused value leaves the widget as it was
  type(field('sp-f-rows'), '0');
  await wait(300);
  out.rowsError = field('sp-f-rows').parentElement.querySelector('.err').textContent;
  out.rowsKept = widget('socket-table').props.rows;
  type(field('sp-f-rows'), '5');
  await wait(1200);
  out.rows5 = widget('socket-table').querySelectorAll('tbody tr').length;

  await open('constellation');                                 // an array property, as JSON
  type(field('sp-f-ideal'), '[[1,0]');
  await wait(300);
  out.jsonError = field('sp-f-ideal').parentElement.querySelector('.err').textContent;
  type(field('sp-f-ideal'), '[[1,0],[0,1]]');
  await wait(1000);
  out.ideal = widget('constellation').props.ideal.length;
  panel().dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
  out.escape = panel().hidden;
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  return out;
})()
"""


def test_widget_settings_from_the_interface(signals_url):
    r, out = check_page(signals_url, SETTINGS)
    assert r.returncode == 0, r.stderr
    assert out["opened"] and out["selected"]
    assert out["labels"][:3] == ["title", "source", "nfft"] and "ymin" in out["labels"]   # generated from the manifest
    assert out["nfft"] == [256, 256]                                  # the property and the spectrum computed with it
    assert out["ymin"] == -60 and out["ymin_after_unset"] == -100       # emptied: back to the default of the manifest
    assert out["title"] == "Mon spectre"
    assert out["choices"] == ["", "tap:tone", "tap:qpsk"]               # only the compatible sources
    assert out["source"] == ["tap:qpsk", "tap:qpsk"]                    # rebinding is live: frames of the new source
    assert out["reset"] == [1024, "tap:tone", "tone : spectre"]         # back to what the layout says
    assert out["closed"]
    assert out["rowsError"] == "must be >= 1" and out["rowsKept"] == 20  # refused, the widget is untouched
    assert out["rows5"] == 5
    assert out["jsonError"] == "not valid JSON" and out["ideal"] == 2
    assert out["escape"]
    assert out["errors"] == []
