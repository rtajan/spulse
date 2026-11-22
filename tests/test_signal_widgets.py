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

from test_browser import CHROME, ROOT, check_page, run_actions

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
]


@pytest.fixture
def signals_url(request):
    port = random.randint(20000, 40000)
    param = getattr(request, "param", str(ROOT / "tests" / "layouts" / "signal.json"))
    layout, extra = (param, []) if isinstance(param, str) else param   # a layout, or (layout, extra arguments)
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "signals.py"), "--port", str(port), "--layout", layout, *extra],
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
  type(field('sp-f-ymin'), '');                               // emptied: back to the default
  await wait(300);
  out.ymin_after_unset = widget('periodogram').props.ymin;

  const src = field('sp-s-source');                            // another source of a compatible type
  out.choices = [...src.options].map(o => o.value);
  type(src, 'tap:qpsk');
  await wait(1500);
  out.source = [widget('periodogram').bindings.source, widget('periodogram').frame && widget('periodogram').frame.id];

  panel().querySelector('button.reset').click();               // reset this widget
  await wait(1500);
  out.reset = [widget('periodogram').props.nfft, widget('periodogram').bindings.source, widget('periodogram').title];

  panel().querySelector('.close').click();
  out.closed = panel().hidden && !document.querySelector('.sp-selected');

  await open('socket-table');                                  // a refused value leaves the widget as it was
  type(field('sp-f-rows'), '0');
  await wait(300);
  out.rowsError = field('sp-f-rows').closest('.field').querySelector('.err').textContent;
  out.rowsKept = widget('socket-table').props.rows;
  type(field('sp-f-rows'), '5');
  await wait(1200);
  out.rows5 = widget('socket-table').querySelectorAll('tbody tr').length;

  await open('constellation');                                 // an array property, as JSON
  type(field('sp-f-ideal'), '[[1,0]');
  await wait(300);
  out.jsonError = field('sp-f-ideal').closest('.field').querySelector('.err').textContent;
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
    assert out["labels"][:2] == ["source", "nfft"] and "ymin" in out["labels"]   # generated from the manifest
    assert out["nfft"] == [256, 256]                                  # the property and the spectrum computed with it
    assert out["ymin"] == -60 and out["ymin_after_unset"] == -100       # emptied: back to the default of the manifest
    assert out["choices"] == ["", "tap:tone", "tap:qpsk", "debug:socket", "debug:socket_iq"]   # only the compatible sources (the debug mode adds two)
    assert out["source"] == ["tap:qpsk", "tap:qpsk"]                    # rebinding is live: frames of the new source
    assert out["reset"] == [1024, "tap:tone", "tone: spectrum"]         # back to what the layout says
    assert out["closed"]
    assert out["rowsError"] == "must be >= 1" and out["rowsKept"] == 20  # refused, the widget is untouched
    assert out["rows5"] == 5
    assert out["jsonError"] == "not valid JSON" and out["ideal"] == 2
    assert out["escape"]
    assert out["errors"] == []


PROBES = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const taps = async () => Object.fromEntries((await (await fetch('/api/taps')).json()).map(t => [t.name, t.enabled]));
  const probes = () => [...document.querySelectorAll('spulse-graph .probe')];
  const click = p => { const r = p.getBoundingClientRect();
    p.dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2})); };
  const out = {};
  await wait(2500);
  out.probes = probes().length;
  out.boxes = document.querySelectorAll('spulse-graph g.node').length;     // the tap tasks are not drawn as boxes
  out.tapsBefore = await taps();
  // each probe is hooked on the output port of its task: to the right of the box, within its height
  out.placed = probes().map(p => { const c = p.closest('g.node').querySelector('rect.card').getBoundingClientRect(),
    r = p.getBoundingClientRect(), y = r.top + r.height / 2;
    return [r.left + r.width / 2 > c.right, y > c.top && y < c.bottom]; });
  out.tip = (() => { probes()[0].dispatchEvent(new PointerEvent('pointerenter', {bubbles: true})); return document.querySelector('spulse-graph .tip').textContent; })();

  click(probes()[0]);                                                          // observe the first probe
  await wait(1800);
  out.panels = document.querySelectorAll('.sp-probe-panel').length;
  out.on = probes().map(p => p.classList.contains('on'));
  out.tapsWhileOpen = await taps();
  const view = document.querySelector('.sp-probe-panel .view > *');
  out.viewer = view.localName;
  out.viewerFrame = view.frame && view.frame.id;
  out.viewerOptions = [...document.querySelectorAll('.sp-probe-panel select option')].map(o => o.value);

  const select = document.querySelector('.sp-probe-panel select');            // another viewer on the same probe
  select.value = 'periodogram';
  select.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(1800);
  const psd = document.querySelector('.sp-probe-panel .view > *');
  out.viewer2 = [psd.localName, !!psd.power];

  click(probes()[0]);                                                          // a second click closes the panel
  await wait(400);
  out.closed = document.querySelectorAll('.sp-probe-panel').length === 0 && !probes()[0].classList.contains('on');

  probes()[1].focus();                                                         // keyboard: Enter on a focused probe
  probes()[1].dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
  await wait(1500);
  out.keyboard = [document.querySelectorAll('.sp-probe-panel').length, (await taps()).qpsk];
  document.querySelector('.sp-probe-panel button.close').click();              // the cross
  await wait(300);
  out.dockHidden = getComputedStyle(document.querySelector('.sp-graph-dock')).display === 'none';

  click(probes()[0]); click(probes()[1]);                                      // both probes: one tab each in the dock
  await wait(1200);
  const dock = document.querySelector('.sp-graph-dock'), panels = [...dock.querySelectorAll('.sp-probe-panel')];
  const main = document.querySelector('.sp-graph-main').getBoundingClientRect(), d = dock.getBoundingClientRect();
  const tabs = () => [...dock.querySelectorAll('[role=tab]')];
  const shown = () => panels.filter(p => getComputedStyle(p).display !== 'none').length;
  out.dock = [panels.length, d.left >= main.right - 1, tabs().length,           // right of the graph, a tab per probe
              [...document.querySelectorAll('spulse-graph .probe')].every(p => p.classList.contains('on'))];
  out.tabsNow = [tabs().map(t => t.textContent), tabs().map(t => t.getAttribute('aria-selected')), shown()];   // the last opened is shown
  out.tapsTabs = await taps();                                                  // only the shown one copies
  tabs()[0].click();                                                            // navigate to the first tab
  await wait(1200);
  out.tapsFirst = await taps();
  tabs()[0].dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}));   // and with the keyboard
  await wait(1200);
  out.arrow = [tabs().map(t => t.getAttribute('aria-selected')), (await taps())];
  out.graphStillDrawn = document.querySelectorAll('spulse-graph g.node').length;
  panels[0].querySelector('button.close').click();
  await wait(300);
  panels[1].querySelector('button.close').click();
  await wait(300);
  out.dockGone = getComputedStyle(dock).display === 'none' && !dock.querySelector('.sp-probe-panel') && !dock.querySelector('[role=tab]');
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  return out;
})()
"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "data" / "probes.json")], indirect=True)
def test_taps_are_probes_on_the_graph(signals_url):
    r, out = check_page(signals_url, PROBES)
    assert r.returncode == 0, r.stderr
    assert out["probes"] == 2 and out["boxes"] == 4                       # two probes; 2 sources and 2 sinks, no tap box
    assert out["tapsBefore"] == {"tone": False, "qpsk": False}              # nobody observes: nothing copied
    assert out["placed"] == [[True, True], [True, True]]                  # at the output port, not on the top edge
    assert "tone" in out["tip"] and "click to observe" in out["tip"]
    assert out["panels"] == 1 and out["on"] == [True, False]
    assert out["tapsWhileOpen"] == {"tone": True, "qpsk": False}            # observing = the tap copies, only that one
    assert out["viewer"] == "spulse-iq-time" and out["viewerFrame"] == "tap:tone"
    assert out["viewerOptions"] == ["iq-time", "constellation", "periodogram", "waterfall", "histogram", "socket-table"]
    assert out["viewer2"] == ["spulse-periodogram", True]
    assert out["closed"]
    assert out["keyboard"] == [1, True]
    assert out["dockHidden"]                                              # no panel: the graph has the whole widget
    assert out["dock"] == [2, True, 2, True] and out["graphStillDrawn"] == 4     # docked on the right, one tab per probe, graph kept
    assert out["tabsNow"] == [["tone", "qpsk"], ["false", "true"], 1]            # the last opened is shown, one panel at a time
    assert out["tapsTabs"] == {"tone": False, "qpsk": True}                      # a tab that is not shown does not make its tap copy
    assert out["tapsFirst"] == {"tone": True, "qpsk": False}                     # click a tab: it takes over
    assert out["arrow"] == [["false", "true"], {"tone": False, "qpsk": True}]    # ArrowRight on a tab goes to the next one
    assert out["dockGone"]
    assert out["errors"] == []
    time.sleep(1.5)
    taps = json.loads(urllib.request.urlopen(signals_url + "/api/taps", timeout=5).read())
    assert [t["enabled"] for t in taps] == [False, False]                   # the page is gone: both stopped


PANEL_SETTINGS = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const insp = () => document.querySelector('.sp-inspector');
  const field = id => insp().querySelector('#' + id);
  const type = (el, value, ev = 'change') => { el.value = value; el.dispatchEvent(new Event(ev, {bubbles: true})); };
  const probe = () => document.querySelector('spulse-graph .probe');
  const out = {};
  await wait(2500);
  const r = probe().getBoundingClientRect();
  probe().dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2}));
  await wait(800);
  const select = document.querySelector('.sp-probe-panel select');
  select.value = 'periodogram'; select.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(1200);
  const view = () => document.querySelector('.sp-probe-panel .view > *');
  out.gear = !!document.querySelector('.sp-probe-panel .sp-gear') && getComputedStyle(document.querySelector('.sp-probe-panel .sp-gear')).display !== 'none';
  document.querySelector('.sp-probe-panel .sp-gear').click();
  await wait(300);
  out.opened = !insp().hidden;
  out.fields = ['sp-f-nfft', 'sp-f-fs', 'sp-f-avg'].map(id => !!field(id));
  type(field('sp-f-nfft'), '256', 'input');
  type(field('sp-f-fs'), '2000000');
  type(field('sp-f-avg'), '1600');
  await wait(1500);
  out.props = [view().props.nfft, view().props.fs, view().props.avg, view().power.length];
  out.sameViewer = document.querySelector('.sp-probe-panel select').value;
  out.pageWidgets = document.querySelectorAll('.spulse-widget').length;

  // the settings follow the panel when it is pinned
  document.querySelector('.sp-probe-panel button.pin').click();
  await wait(800);
  const pinned = [...document.querySelectorAll('spulse-periodogram')].find(w => !w.closest('.sp-probe-panel'));
  out.pinned = pinned ? [pinned.props.nfft, pinned.props.fs, pinned.props.avg] : null;
  insp().querySelector('.close').click();

  // another viewer: the settings it does not know are dropped, not reported as errors
  select.value = 'waterfall'; select.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(1200);
  out.waterfall = [view().localName, view().props.nfft, view().props.avg];
  out.errors = [...document.querySelectorAll('.sp-probe-panel .sp-err:not([hidden])')].map(e => e.textContent);

  // width of the dock: drag the handle to the left, then use the arrows, then double-click
  const dock = document.querySelector('.sp-graph-dock'), handle = document.querySelector('.sp-graph-handle');
  const w0 = dock.getBoundingClientRect().width, hr = handle.getBoundingClientRect();
  handle.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, pointerId: 1, clientX: hr.x + 3, clientY: hr.y + 20}));
  handle.dispatchEvent(new PointerEvent('pointermove', {bubbles: true, pointerId: 1, clientX: hr.x - 100, clientY: hr.y + 20}));
  handle.dispatchEvent(new PointerEvent('pointerup', {bubbles: true, pointerId: 1}));
  await wait(200);
  const w1 = dock.getBoundingClientRect().width;
  handle.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}));
  await wait(100);
  const w2 = dock.getBoundingClientRect().width;
  handle.dispatchEvent(new MouseEvent('dblclick', {bubbles: true}));
  await wait(100);
  out.widths = [Math.round(w1 - w0), Math.round(w2 - w1), Math.round(dock.getBoundingClientRect().width - w0)];
  return out;
})()
"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "data" / "probes.json")], indirect=True)
def test_probe_panel_settings_resize_and_pin(signals_url):
    r, out = check_page(signals_url, PANEL_SETTINGS)
    assert r.returncode == 0, r.stderr
    assert out["gear"] and out["opened"] and out["fields"] == [True, True, True]
    assert out["props"] == [256, 2000000, 1600, 256]                           # nfft, fs, avg: the spectrum follows (complex: nfft bins)
    assert out["sameViewer"] == "periodogram"
    assert out["pinned"] == [256, 2000000, 1600]                               # the pinned widget keeps the settings
    assert out["waterfall"] == ["spulse-waterfall", 256, None]
    assert out["errors"] == []
    assert out["widths"][0] > 50 and out["widths"][1] < 0 and out["widths"][2] == 0   # wider, narrower by the arrow, back to the default


TWO_PROBES = """
(async () => {
  await new Promise(r => setTimeout(r, 2500));
  return [...document.querySelectorAll('spulse-graph .probe')].map(p => {
    const r = p.getBoundingClientRect(); return [p.getAttribute('aria-label'), Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2)]; });
})()
"""


@pytest.mark.parametrize("signals_url", [(str(ROOT / "tests" / "data" / "probes.json"), ["--double-tap"])], indirect=True)
def test_two_probes_on_one_socket_do_not_overlap(signals_url):
    r, out = check_page(signals_url, TWO_PROBES)
    assert r.returncode == 0, r.stderr
    assert [o[0] for o in out] == ["Probe tone", "Probe tone_wide", "Probe qpsk"]
    (_, x0, y0), (_, x1, y1), _ = out
    assert x0 == x1 and abs(y1 - y0) >= 14                                   # same port, spread along the side


REFRESH_COUNT = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  await wait(2000);
  const counts = {delivered: 0};
  const watch = tag => { const w = document.querySelector('spulse-' + tag); if (!w) return;
    counts[tag] = 0; const orig = w.newFrame ? w.newFrame.bind(w) : null;
    w.newFrame = f => { counts[tag]++; if (orig) orig(f); }; };
  watch('periodogram'); watch('iq-time');
  const deliver = __spulse.conn._deliver.bind(__spulse.conn);      // frames that reach the page from the server
  __spulse.conn._deliver = (...a) => { counts.delivered++; deliver(...a); };
  await wait(5000);
  counts.asked = __spulse.conn._asked.get('tap:tone') ?? 0;
  return counts;
})()
"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "refresh_only.json")], indirect=True)
def test_refresh_period_limits_the_widget_and_the_server(signals_url):
    """One periodogram with refresh = 1000 ms: it draws about once a second, and the page asked the server for
    one frame a second: far fewer than the 20 a second the tap publishes."""
    r, out = check_page(signals_url, REFRESH_COUNT)
    assert r.returncode == 0, r.stderr
    assert out["asked"] == 1                                            # the server was asked for one value a second
    assert 3 <= out["periodogram"] <= 7, out                            # about 5 draws in 5 s
    assert out["delivered"] <= 8, out                                   # and about 5 frames received, not 100


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "refresh_mixed.json")], indirect=True)
def test_a_slow_widget_does_not_slow_a_fast_one_on_the_same_source(signals_url):
    r, out = check_page(signals_url, REFRESH_COUNT)
    assert r.returncode == 0, r.stderr
    assert out["asked"] == 0                                            # one subscriber wants every frame: no limit asked
    assert out["iq-time"] > 40 and 3 <= out["periodogram"] <= 7, out   # the fast one follows, the slow one draws once a second


REFRESH_SLIDER = """
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const panel = () => document.querySelector('.sp-inspector');
  await wait(2500);
  document.querySelector('spulse-periodogram .sp-gear').click();
  await wait(300);
  const slider = panel().querySelector('input[aria-label="refresh (slider)"]');
  const number = panel().querySelector('#sp-f-refresh');
  const out = {range: [slider.min, slider.max], start: [+slider.value, +number.value]};
  slider.value = 500;                                              // the middle of a log scale from 20 ms to 5 s
  slider.dispatchEvent(new Event('input', {bubbles: true}));
  await wait(600);
  out.number = +number.value;
  out.prop = document.querySelector('spulse-periodogram').props.refresh;
  out.asked = __spulse.conn._asked.get('tap:tone');
  number.value = 0;                                                // typing in the field moves the slider
  number.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(600);
  out.back = [+slider.value, document.querySelector('spulse-periodogram').props.refresh];
  return out;
})()
"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "refresh_only.json")], indirect=True)
def test_refresh_slider_in_the_settings_panel(signals_url):
    r, out = check_page(signals_url, REFRESH_SLIDER)
    assert r.returncode == 0, r.stderr
    assert out["range"] == ["0", "1000"] and out["start"][1] == 1000      # 1000 ms from the layout, slider placed on it
    assert abs(out["number"] - round(20 * 250 ** (499 / 999))) <= 1       # position 500 of a log scale from 20 ms to 5 s: about 316 ms
    assert out["prop"] == out["number"]                                   # the widget follows the slider
    assert abs(out["asked"] - out["number"] / 1000) < 1e-9                # and so does the period asked of the server
    assert out["back"] == [0, 0]                                          # 0 = every frame; the slider goes back to the far left


def _w(tag, expr):
    return f"(()=>{{const w=document.querySelector('spulse-{tag}'); return {expr};}})()"


STATE = ("(()=>{const o={}; for (const t of ['iq-time','periodogram','waterfall','constellation']) {"
         " const w=document.querySelector('spulse-'+t); o[t]={view:w.view, xr:w.plot&&w.plot.xr, yr:w.plot&&w.plot.yr,"
         " box:w.plot&&w.plot.box, w:w.canvas.clientWidth}} return o;})()")
VALUE_AT = ("(()=>{const w=document.querySelector('spulse-periodogram'), p=w.plot, x=%f*w.canvas.clientWidth;"
            " return p.xr[0]+(x-p.box.x)/p.box.w*(p.xr[1]-p.xr[0]);})()")


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "signal.json")], indirect=True)
def test_plots_zoom_pan_and_reset_with_the_mouse(signals_url):
    """Real wheel, drag and double-click events (DevTools protocol) on the four plots."""
    time.sleep(4)  # frames reach the widgets
    P = "spulse-periodogram canvas"
    at = 0.72                                                          # the pointer is at 72 % of the canvas width
    out = run_actions(signals_url, [
        {"eval": STATE},                                              # 0: automatic views
        {"eval": VALUE_AT % at},                                      # 1: the frequency under the pointer
        {"wheel": P, "dy": -400, "at": [at, 0.4]}, {"wait": 0.4},
        {"eval": STATE}, {"eval": VALUE_AT % at},                      # 2, 3: zoomed in around the pointer
        {"drag": P, "from": [0.5, 0.5], "to": [0.3, 0.5]}, {"wait": 0.4},
        {"eval": STATE},                                              # 4: panned: the range moved to the right
        {"wheel": P, "dy": -200, "at": [0.5, 0.5], "shift": True}, {"wait": 0.4},
        {"eval": _w("periodogram", "[w.view.x !== null, w.view.y !== null]")},   # 5: Shift zooms the vertical axis too
        {"dblclick": P}, {"wait": 0.4},
        {"eval": _w("periodogram", "w.view")},                         # 6: double-click resets
        {"wheel": P, "dy": -400, "at": [0.01, 0.5]}, {"wait": 0.3},     # on the axis labels, outside the plot
        {"eval": _w("periodogram", "w.view")},                         # 7: nothing happens there
        {"wheel": P, "dy": -400, "at": [0.5, 0.5]}, {"wheel": P, "dy": 3000, "at": [0.5, 0.5]}, {"wait": 0.4},
        {"eval": _w("periodogram", "w.view")},                         # 8: zoomed out fully: automatic again
    ], wait=2)
    auto, v_before, zoomed, v_after, panned, shift, reset, outside, out_full = out[:9]
    pg0, pg1, pg2 = auto["periodogram"], zoomed["periodogram"], panned["periodogram"]
    assert pg0["view"] == {"x": None, "y": None}
    assert (pg1["xr"][1] - pg1["xr"][0]) < 0.6 * (pg0["xr"][1] - pg0["xr"][0])   # zoomed in (a wheel of 400 is a factor 0.55)
    assert abs(v_after - v_before) < 0.01 * (pg0["xr"][1] - pg0["xr"][0])         # the frequency under the pointer stayed there
    assert pg1["view"]["y"] is None                                               # the wheel zooms the horizontal axis only
    span = pg1["xr"][1] - pg1["xr"][0]
    assert pg2["xr"][0] > pg1["xr"][0] + 0.05 * span                              # dragged to the left: the range moved right
    assert abs((pg2["xr"][1] - pg2["xr"][0]) - span) < 1e-6 * span                # panning keeps the span
    assert pg2["view"]["y"] is None                                               # a horizontal drag keeps the vertical scale automatic
    assert shift == [True, True]
    assert reset == {"x": None, "y": None} and outside == {"x": None, "y": None} and out_full == {"x": None, "y": None}

    # the other plots, one wheel each
    out2 = run_actions(signals_url, [
        {"wheel": "spulse-iq-time canvas", "dy": -500, "at": [0.3, 0.5]},
        {"wheel": "spulse-constellation canvas", "dy": -500, "at": [0.55, 0.45]},
        {"wheel": "spulse-waterfall canvas", "dy": -500, "at": [0.6, 0.5]},
        {"wheel": "spulse-waterfall canvas", "dy": -300, "at": [0.6, 0.3], "shift": True},
        {"wait": 0.6}, {"eval": STATE},
        {"dblclick": "spulse-iq-time canvas"}, {"dblclick": "spulse-constellation canvas"}, {"dblclick": "spulse-waterfall canvas"},
        {"wait": 0.4}, {"eval": STATE},
    ], wait=4)
    s, back = out2
    iq = s["iq-time"]
    assert iq["view"]["x"] is not None and iq["view"]["y"] is None                  # zoomed in time; the vertical scale follows
    assert 0 <= iq["xr"][0] and iq["xr"][1] - iq["xr"][0] < 0.5 * 127                # the samples shown
    cn = s["constellation"]["view"]
    assert cn["x"] and cn["y"] and abs((cn["x"][1] - cn["x"][0]) - (cn["y"][1] - cn["y"][0])) < 1e-9   # both axes together, equal
    wf = s["waterfall"]
    assert wf["view"]["x"] and wf["view"]["y"] and 0 <= wf["view"]["y"][0] and wf["view"]["y"][1] < 120    # frequencies and rows
    assert all(back[t]["view"] == {"x": None, "y": None} for t in back)             # a double-click on each: automatic again


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "signal.json")], indirect=True)
def test_plots_zoom_and_pan_with_the_keyboard(signals_url):
    keys = lambda *ks: ("(()=>{const w=document.querySelector('spulse-periodogram'); w.canvas.focus();"
                        + "".join(f"w.canvas.dispatchEvent(new KeyboardEvent('keydown',{{key:{k!r},bubbles:true}}));" for k in ks)
                        + "return [w.view.x, w.view.y];})()")
    time.sleep(3)
    zoom, pan, reset = run_actions(signals_url, [
        {"wait": 1}, {"eval": keys("+", "+")}, {"eval": keys("ArrowRight")}, {"eval": keys("0")}], wait=2)
    assert zoom[0] and zoom[1] is None
    assert abs((zoom[0][1] - zoom[0][0]) - 0.64 * 1_000_000) < 1000      # two key presses in a row make 0.8 x 0.8: none is lost
    assert pan[0][0] > zoom[0][0]                                        # right arrow: the view moves right
    assert reset == [None, None]


REFRESH_OF_EACH = """
(async () => {
  await new Promise(r => setTimeout(r, 2500));
  return Object.fromEntries([...document.querySelectorAll('spulse-periodogram')].map(w => [w.widgetId, w.refreshMs]));
})()
"""


def test_refresh_follows_the_page_unless_the_widget_says_otherwise(tmp_path, monkeypatch):
    """page.refresh is the refresh period of every widget that does not set its own; an explicit 0 still means every frame."""
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"page.refresh": 500}))
    monkeypatch.setenv("SPULSE_PROJECT_SETTINGS", str(settings))
    port = random.randint(20000, 40000)
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "signals.py"), "--port", str(port), "--layout",
                             str(ROOT / "tests" / "layouts" / "refresh_page.json")], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/api/info", timeout=1)
                break
            except OSError:
                assert proc.poll() is None, proc.stderr.read().decode()
                time.sleep(0.3)
        assert json.loads(urllib.request.urlopen(url + "/api/settings", timeout=2).read())["values"]["page.refresh"] == 500
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "browser_check.py"), url + "/dashboard", "--wait", "3", "--eval", REFRESH_OF_EACH],
                           capture_output=True, text=True, timeout=60)
        line = next((l for l in r.stdout.splitlines() if l.startswith("eval:")), None)
        assert line, r.stdout[-400:] + r.stderr[-400:]
        assert json.loads(line[len("eval:"):]) == {"follows": 500, "every": 0, "own": 200}
    finally:
        proc.terminate()
        proc.wait(timeout=10)
