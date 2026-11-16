"""The socket explorer in the browser: the workspace list, and how the user says what a socket holds (complex, shape)."""
import importlib.util
from pathlib import Path

import pytest

from test_browser import CHROME, ROOT, run_actions
from test_signal_widgets import signals_url  # noqa: F401  (the fixture)

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
]

LAYOUT = str(ROOT / "examples" / "layouts" / "explorer.json")

EXPLORE = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const set = (el, v) => { el.value = v; el.dispatchEvent(new Event('change', {bubbles: true})); };
  const out = {};
  const rows = () => all('.sp-exp .ws tbody tr');
  out.rows = rows().length;
  out.dirs = [...new Set(rows().map(r => r.cells[2].textContent))];
  out.names = [...new Set(rows().map(r => r.cells[1].textContent))];
  out.header = all('.sp-exp .ws th').map(t => t.textContent);
  const tone = rows().find(r => r.cells[0].textContent.includes('Tone source') && r.cells[1].textContent === 'out');
  tone.click();
  await wait(1200);
  out.selected = rows().filter(r => r.classList.contains('sel')).map(r => r.cells[0].textContent + '/' + r.cells[1].textContent);
  out.size = tone.cells[4].textContent;
  out.min = tone.cells[6].textContent;
  out.infoRaw = q('.sp-exp .info').textContent;

  q('.sp-exp .bar input[type=checkbox]').click();                   // the socket holds complex numbers
  await wait(500);
  const shape = q('.sp-exp .bar input[type=text]');
  set(shape, '32x32');
  await wait(600);
  out.infoCx = q('.sp-exp .info').textContent;
  out.readAs = rows().find(r => r.classList.contains('sel')).cells[5].textContent;
  const cv = q('.sp-exp canvas');
  out.canvas = [cv.width > 0, cv.height > 0];
  out.error = q('.sp-exp .info .err') ? q('.sp-exp .info .err').textContent : '';

  set(shape, '30x30');                                              // does not fit: an error, the data stay visible as one row
  await wait(600);
  out.errBad = q('.sp-exp .info .err') ? q('.sp-exp .info .err').textContent : '';
  out.badClass = shape.classList.contains('bad');
  set(shape, '?x64');
  await wait(600);
  out.deduced = q('.sp-exp .info b').textContent;
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [LAYOUT], indirect=True)
def test_socket_explorer_reads_a_socket_as_the_user_describes_it(signals_url):
    out = run_actions(signals_url, [
        {"wait": 1.5}, {"click": "button[data-action=toggle]"}, {"wait": 1.0},
        {"click": "button[data-action=step-task]"}, {"wait": 1.0},
        {"eval": EXPLORE},
    ], wait=3)[-1]
    assert out["rows"] >= 2 and out["dirs"] == ["out"] and "status" not in out["names"]   # outputs only: no input, no status, no tap
    assert out["header"] == ["task", "socket", "dir", "type", "size", "read as", "min", "max"]
    assert out["selected"] == [out["selected"][0]] and "Tone source" in out["selected"][0]
    assert out["size"] == "2048" and out["min"] != "–"                      # 2 x 1024 floats; min of an output socket
    assert "out 1×2048" in out["infoRaw"]                                  # no description: the data in one row
    assert "out 32×32 complex" in out["infoCx"] and out["readAs"] == "32x32 complex"
    assert out["canvas"] == [True, True] and out["error"] == ""
    assert "needs 900 complex values, the socket has 1024" in out["errBad"] and out["badClass"]
    assert out["deduced"].startswith("out 16×64 complex")
    assert out["errors"] == []


SELECT = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const out = {};
  const exp = q('spulse-socket-explorer');
  const tone = all('.sp-exp .ws tbody tr').find(r => r.cells[0].textContent.includes('Tone source') && r.cells[1].textContent === 'out');
  tone.click();
  await wait(1200);
  const cv = q('.sp-exp canvas'), rect = cv.getBoundingClientRect();
  const at = (r, c) => ({clientX: rect.left + 54 + (c + 0.5) * 84, clientY: rect.top + 22 + (r + 0.5) * 20});
  const ptr = (type, p) => cv.dispatchEvent(new PointerEvent(type, {bubbles: true, pointerId: 1, button: 0, ...p}));
  ptr('pointerdown', at(0, 2)); ptr('pointermove', at(0, 4)); ptr('pointerup', at(0, 4));      // drag over three cells of the row
  await wait(200);
  out.selection = q('.sp-exp .info').textContent.match(/selection \\d+×\\d+ \\(\\d+ values?/)[0];
  out.button = q('.sp-exp .bar button').textContent;
  q('.sp-exp .bar button').click();                                                              // Copy selection
  await wait(500);
  const list = JSON.parse(exp.lastCopy), data = exp.frame.data;
  out.list = [list.length, list.every((v, i) => Math.fround(v) === data[2 + i])];                // the values 2, 3, 4 of the frame
  out.flash = q('.sp-exp .info').textContent.includes('copied 3 values as Python list');

  const sel = all('.sp-exp .bar select').find(s => [...s.options].some(o => o.value === 'matlab'));   // another format
  sel.value = 'matlab'; sel.dispatchEvent(new Event('change', {bubbles: true}));
  q('.sp-exp .bar button').click();
  await wait(300);
  out.matlab = /^\\[[^\\],;]+( [^\\],;]+){2}\\]$/.test(exp.lastCopy);

  ptr('pointerdown', {clientX: rect.left + 20, clientY: rect.top + 12});                         // the corner: everything
  await wait(200);
  out.all = q('.sp-exp .info').textContent.match(/selection \\d+×\\d+/)[0];
  q('.sp-exp .grid').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
  await wait(100);
  out.cleared = !/selection/.test(q('.sp-exp .info').textContent) && q('.sp-exp .bar button').textContent === 'Copy all';

  const plot = all('.sp-exp .bar select').find(s => [...s.options].some(o => o.value === 'histogram'));   // the histogram as a plot
  plot.value = 'histogram'; plot.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(1500);
  const h = q('.sp-exp .plot spulse-histogram');
  out.histogram = h ? [!!h.hist, h.hist && h.hist.n, h.hist && h.hist.counts.length] : null;
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [LAYOUT], indirect=True)
def test_select_cells_copy_them_as_a_list_and_plot_a_histogram(signals_url):
    out = run_actions(signals_url, [
        {"wait": 1.5}, {"click": "button[data-action=toggle]"}, {"wait": 1.0},
        {"click": "button[data-action=step-task]"}, {"wait": 1.0},
        {"eval": SELECT},
    ], wait=3)[-1]
    assert out["selection"].startswith("selection 1×3 (3 values")
    assert out["button"] == "Copy selection"
    assert out["list"] == [3, True]                                              # the three cells, as the list of the frame
    assert out["flash"]
    assert out["matlab"]
    assert out["all"] == "selection 1×2048"                                      # the corner of the table selects everything
    assert out["cleared"]
    assert out["histogram"] == [True, 2048, 64]                                  # 2048 values in 64 bins
    assert out["errors"] == []
