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

LAYOUT = str(ROOT / "tests" / "layouts" / "explorer.json")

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

  // the format of the copy and the plot are settings of the widget (its gear): it is built again with them
  const gear = async (field, value) => {
    q('spulse-socket-explorer .sp-gear').click(); await wait(300);
    const input = q('.sp-inspector #sp-f-' + field);
    input.value = value; input.dispatchEvent(new Event('input', {bubbles: true}));
    await wait(1500);
  };
  out.noPlotOrCopyInTheBar = !all('.sp-exp .bar select').some(s => [...s.options].some(o => o.value === 'matlab' || o.value === 'histogram'));
  await gear('copyAs', 'matlab');
  const exp2 = q('spulse-socket-explorer'), cv2 = q('.sp-exp canvas'), rect2 = cv2.getBoundingClientRect();
  const at2 = (r, c) => ({clientX: rect2.left + 54 + (c + 0.5) * 84, clientY: rect2.top + 22 + (r + 0.5) * 20});
  const ptr2 = (type, p) => cv2.dispatchEvent(new PointerEvent(type, {bubbles: true, pointerId: 1, button: 0, ...p}));
  ptr2('pointerdown', at2(0, 2)); ptr2('pointermove', at2(0, 4)); ptr2('pointerup', at2(0, 4));
  await wait(200);
  q('.sp-exp .bar button').click();
  await wait(300);
  out.matlab = /^\\[[^\\],;]+( [^\\],;]+){2}\\]$/.test(exp2.lastCopy);

  ptr2('pointerdown', {clientX: rect2.left + 20, clientY: rect2.top + 12});                      // the corner: everything
  await wait(200);
  out.all = q('.sp-exp .info').textContent.match(/selection \\d+×\\d+/)[0];
  q('.sp-exp .grid').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
  await wait(100);
  out.cleared = !/selection/.test(q('.sp-exp .info').textContent) && q('.sp-exp .bar button').textContent === 'Copy all';

  await gear('plot', 'histogram');                                                              // the histogram as a plot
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
    assert out["noPlotOrCopyInTheBar"]                                           # those two are in the gear
    assert out["matlab"]
    assert out["all"] == "selection 1×2048"                                      # the corner of the table selects everything
    assert out["cleared"]
    assert out["histogram"] == [True, 2048, 64]                                  # 2048 values in 64 bins
    assert out["errors"] == []


SPLIT = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const out = {};
  out.widgets = all('.spulse-widget').map(w => w.localName.replace('spulse-', ''));
  out.listInExplorer = !!q('spulse-socket-explorer .ws:not([hidden])');
  const rows = () => all('spulse-socket-list tbody tr');
  out.rows = rows().length;
  const tone = rows().find(r => r.cells[0].textContent.includes('Tone source') && r.cells[1].textContent === 'out');
  tone.click();
  await wait(1200);
  out.selected = rows().filter(r => r.classList.contains('sel')).length;       // the list shows the choice...
  out.info = q('spulse-socket-explorer .info b').textContent;                  // ...and the explorer follows it
  out.canvas = q('spulse-socket-explorer canvas').width > 0;
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "explorer-split.json")], indirect=True)
def test_socket_list_and_explorer_are_two_widgets(signals_url):
    out = run_actions(signals_url, [
        {"wait": 1.5}, {"click": "button[data-action=toggle]"}, {"wait": 1.0},
        {"click": "button[data-action=step-task]"}, {"wait": 1.0},
        {"eval": SPLIT},
    ], wait=3)[-1]
    assert out["widgets"] == ["sequence-control", "graph", "socket-list", "socket-explorer"]
    assert not out["listInExplorer"]                 # the explorer has no list of its own
    assert out["rows"] >= 2
    assert out["selected"] == 1
    assert out["info"].startswith("out ")            # the values of the socket chosen in the other widget
    assert out["canvas"]
    assert out["errors"] == []


BORDERS = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const place = id => { const w = all('.spulse-widget').find(e => e.localName === 'spulse-' + id); return w.style.gridColumn + ' | ' + w.style.gridRow; };
  const drag = async (el, dx, dy) => {
    const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const ev = (type, ox, oy) => el.dispatchEvent(new PointerEvent(type, {bubbles: true, clientX: x + ox, clientY: y + oy, button: 0, pointerId: 7}));
    ev('pointerdown', 0, 0); await wait(50); ev('pointermove', dx, dy); await wait(50); ev('pointerup', dx, dy); await wait(300);
  };
  const out = {};
  out.before = ['graph', 'socket-list', 'socket-explorer'].map(place);
  out.borders = [all('.sp-split-h').length, all('.sp-split-v').length];

  // the border between the list and the values (the horizontal one at the width of the column): 2 rows down
  const h = all('.sp-split-h').find(b => { const r = b.getBoundingClientRect(), l = q('spulse-socket-list').getBoundingClientRect(); return Math.abs(r.top - l.bottom) < 12 && r.left >= l.left - 2; });
  await drag(h, 0, 96);
  out.afterH = ['socket-list', 'socket-explorer'].map(place);

  // the border between the graph and the column: one column to the left, every widget of the column follows
  const v = all('.sp-split-v')[0];
  await drag(v, -(q('spulse-graph').getBoundingClientRect().width / 4 + 2), 0);
  out.afterV = ['graph', 'socket-list', 'socket-explorer'].map(place);

  // the corner of the list: it takes rows from the explorer under it
  await drag(q('spulse-socket-list .sp-resize'), 0, 96);
  out.afterCorner = ['socket-list', 'socket-explorer'].map(place);
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "explorer-split.json")], indirect=True)
def test_borders_resize_the_widgets_on_both_sides(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": BORDERS}], wait=3)[-1]
    assert out["before"] == ["1 / span 4 | 3 / span 16", "5 / span 8 | 3 / span 6", "5 / span 8 | 9 / span 10"]
    assert out["borders"][0] >= 1 and out["borders"][1] >= 1
    assert out["afterH"] == ["5 / span 8 | 3 / span 8", "5 / span 8 | 11 / span 8"]        # the list grows by 2, the explorer gives them
    assert out["afterV"] == ["1 / span 3 | 3 / span 16", "4 / span 9 | 3 / span 8", "4 / span 9 | 11 / span 8"]   # the whole column is wider
    assert out["afterCorner"] == ["4 / span 9 | 3 / span 10", "4 / span 9 | 13 / span 6"]  # the explorer under the list gives 2 more
    assert out["errors"] == []


COMPOSE = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const types = () => all('.spulse-widget').map(w => w.localName.replace('spulse-', ''));
  const menu = async () => { q('.sp-page').dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: 300, clientY: 120})); await wait(200); };
  const item = text => all('.sp-menu button').find(b => b.textContent === text);
  const out = {};
  out.before = types();
  out.noButtons = all('.sp-tabs .sp-tool').length;                            // no toolbar in the tab bar
  await menu();
  out.saveDisabled = item('Save the page').disabled;                           // nothing to save yet
  out.menu = all('.sp-menu button[data-type]').map(b => b.dataset.type);
  all('.sp-menu button').find(b => b.dataset.type === 'breakpoints').click();
  await wait(500);
  out.added = types();
  out.dirty = /•/.test(q('.sp-status').textContent);
  const fresh = all('.spulse-widget').pop();
  out.below = parseInt(fresh.style.gridRow) > 18;                              // under everything
  all('spulse-socket-list .sp-remove')[0].click();                             // remove the list
  await wait(300);
  out.removed = types();
  await menu();
  out.saveEnabled = !item('Save the page').disabled;
  item('Reset to the saved page').click();
  await wait(800);
  out.reset = types();
  out.cleanAgain = !/•/.test(q('.sp-status').textContent);
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "explorer-split.json")], indirect=True)
def test_the_user_composes_the_page_add_remove_reset(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": COMPOSE}], wait=3)[-1]
    base = ["sequence-control", "graph", "socket-list", "socket-explorer"]
    assert out["before"] == base
    assert out["noButtons"] == 0 and out["saveDisabled"]                         # no buttons; nothing to save yet
    assert "breakpoints" in out["menu"] and "socket-list" in out["menu"]
    assert out["added"] == base + ["breakpoints"]
    assert out["dirty"] and out["saveEnabled"] and out["below"]
    assert out["removed"] == ["sequence-control", "graph", "socket-explorer", "breakpoints"]
    assert out["reset"] == base                                                  # Reset shows the saved page again
    assert out["cleanAgain"]
    assert out["errors"] == []


TOP_SCROLL = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const top = document.querySelector('spulse-top');
  await wait(500);
  const b = top.querySelector('.sp-body');
  const rows = top.querySelectorAll('table.procs tbody tr').length;
  const first = top.querySelector('table.procs tbody tr');
  b.scrollTop = 0;
  const fits = b.scrollHeight <= b.clientHeight + 1;
  b.scrollTop = b.scrollHeight;                                   // go to the bottom
  const last = top.querySelector('table.procs tbody tr:last-child').getBoundingClientRect(), box = b.getBoundingClientRect();
  b.scrollTop = 0;
  const f = first.getBoundingClientRect();
  return {rows, overflow: getComputedStyle(b).overflowY, fits, lastReachable: last.bottom <= box.bottom + 1, firstVisible: f.top >= box.top - 1};
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "top-small.json")], indirect=True)
def test_top_scrolls_instead_of_cutting_its_tasks(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": TOP_SCROLL}], wait=3)[-1]
    assert out["overflow"] == "auto"
    assert out["rows"] >= 3 and not out["fits"]       # the widget is too small for its table...
    assert out["lastReachable"] and out["firstVisible"]   # ...and both ends can be reached by scrolling


FLOAT = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const run = document.querySelector('spulse-sequence-control');
  const g = run.querySelector('.grab');
  const at = () => { const r = run.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; };
  const out = {position: getComputedStyle(run).position, handle: !!g, grip: getComputedStyle(run.querySelector('.sp-grip')).display};
  await wait(600);
  const gr = document.querySelector('spulse-graph').getBoundingClientRect(), rr = run.getBoundingClientRect();
  out.overGraph = rr.left >= gr.left && rr.right <= gr.right && rr.top >= gr.top && rr.top < gr.top + 40;   // on the graph, at its top
  out.centred = Math.abs((rr.left + rr.right) / 2 - (gr.left + gr.right) / 2) < 6;
  const before = at(), r = g.getBoundingClientRect();
  const ev = (t, x, y) => g.dispatchEvent(new PointerEvent(t, {bubbles: true, clientX: x, clientY: y, button: 0, pointerId: 5}));
  ev('pointerdown', r.x + 5, r.y + 5); ev('pointermove', r.x - 200, r.y + 150); ev('pointerup', r.x - 200, r.y + 150);
  await wait(200);
  out.moved = [at()[0] - before[0] < -100, at()[1] - before[1] > 100];
  out.saved = !!localStorage.getItem('spulse-float-run');
  out.list = run.nextElementSibling !== null;
  out.errors = [...document.querySelectorAll('.sp-err:not([hidden])')].map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "floating.json")], indirect=True)
def test_the_sequence_control_floats_and_is_dragged_by_its_handle(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": FLOAT}], wait=3)[-1]
    assert out["position"] == "absolute" and out["handle"]
    assert out["grip"] == "none"                      # the grid grip is replaced by the handle
    assert out["overGraph"] and out["centred"]        # it floats on the graph, at its top centre
    assert out["moved"] == [True, True]
    assert out["saved"]
    assert out["errors"] == []


SIDE = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const w = s => Math.round(q(s).getBoundingClientRect().width);
  const out = {};
  out.inSide = all('.sp-side .spulse-widget').map(e => e.localName.replace('spulse-', ''));
  out.inMain = all('.sp-page > spulse-dashboard > .spulse-widget').map(e => e.localName.replace('spulse-', ''));
  out.title = q('.sp-side-head span').textContent;
  out.width = w('.sp-side');
  out.beside = q('.sp-side').getBoundingClientRect().right <= q('spulse-graph').getBoundingClientRect().left + 1;   // the graph is to the right
  const graph0 = w('spulse-graph');

  // the border between the two stacked widgets of the column moves; the graph does not
  const h = all('.sp-side .sp-split-h')[0];
  out.border = !!h;
  const drag = async (el, dx, dy) => {
    const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const ev = (type, ox, oy) => el.dispatchEvent(new PointerEvent(type, {bubbles: true, clientX: x + ox, clientY: y + oy, button: 0, pointerId: 9}));
    ev('pointerdown', 0, 0); await wait(50); ev('pointermove', dx, dy); await wait(50); ev('pointerup', dx, dy); await wait(300);
  };
  const rowOf = id => all('.spulse-widget').find(e => e.localName === 'spulse-' + id).style.gridRow;
  const before = [rowOf('socket-list'), rowOf('socket-explorer')];
  await drag(h, 0, 96);
  out.moved = before[0] !== rowOf('socket-list') && before[1] !== rowOf('socket-explorer');

  // the width of the column
  await drag(q('.sp-sizer'), 60, 0);
  out.wider = w('.sp-side') - out.width;
  out.dirty = /•/.test(q('.sp-status').textContent);

  // fold, then show again
  q('.sp-side .sp-fold').click();
  await wait(400);
  out.folded = [getComputedStyle(q('.sp-side')).display, getComputedStyle(q('.sp-rail')).display, w('spulse-graph') > graph0];
  q('.sp-rail .sp-fold').click();
  await wait(400);
  out.shown = [getComputedStyle(q('.sp-side')).display, getComputedStyle(q('.sp-rail')).display];
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "side.json")], indirect=True)
def test_widgets_in_a_foldable_column_on_the_left(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": SIDE}], wait=3)[-1]
    assert out["inSide"] == ["socket-list", "socket-explorer"] and out["inMain"] == ["graph"]
    assert out["title"] == "Debugger" and abs(out["width"] - 360) <= 2
    assert out["beside"]
    assert out["border"] and out["moved"]                # stacked widgets of the column are resized by their border
    assert 50 <= out["wider"] <= 70 and out["dirty"]     # the width of the column follows the sizer and counts as a change
    assert out["folded"] == ["none", "flex", True]       # folded: the rail is shown, the graph takes the room
    assert out["shown"] == ["block", "none"]
    assert out["errors"] == []


TABS = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const out = {};
  const run = q('spulse-sequence-control');
  out.first = !!run;
  run.__mine = true;                                                           // a mark that a new widget would not have
  q('button[data-tab=profiler]').click();
  await wait(1200);
  const again = q('spulse-sequence-control');
  out.sameOnSecondTab = !!again && again.__mine === true && all('spulse-sequence-control').length === 1;
  out.visible = !!again && again.getBoundingClientRect().width > 0 && getComputedStyle(again).visibility === 'visible';
  out.profilerHasItsOwn = all('spulse-top').length === 1;                      // the page of the tab is the other one
  q('button[data-tab=debugger]').click();
  await wait(1000);
  out.sameBack = q('spulse-sequence-control') === run && all('spulse-sequence-control').length === 1;
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "spulse" / "layouts" / "default.json")], indirect=True)
def test_the_sequence_control_is_the_same_widget_on_every_tab(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": TABS}], wait=3)[-1]
    assert out["first"] and out["sameOnSecondTab"] and out["visible"]
    assert out["profilerHasItsOwn"] and out["sameBack"]
    assert out["errors"] == []


TOP_COLUMNS = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const heads = () => all('spulse-top th').map(t => t.dataset.key);
  const out = {};
  await wait(800);
  out.all = heads();
  // choose the columns with the right click on a header
  q('spulse-top th').dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: 60, clientY: 60}));
  await wait(150);
  const box = lab => all('.colmenu label').find(l => l.textContent === lab).querySelector('input');
  box('Calls/s').click(); box('Min').click(); box('Max').click();
  await wait(300);
  out.chosen = heads();
  out.cells = q('spulse-top tbody tr') ? q('spulse-top tbody tr').children.length : 0;      // the rows follow
  // the width of a column: drag the edge of the Task header
  const th = all('spulse-top th').find(t => t.dataset.key === 'name'), rz = th.querySelector('.rz');
  const wrap = q('spulse-top .tablewrap');
  out.fits = wrap.scrollWidth <= wrap.clientWidth + 1;                       // by default the table fits the widget
  const w0 = Math.round(th.getBoundingClientRect().width);
  const r = rz.getBoundingClientRect(), ev = (t, dx) => rz.dispatchEvent(new PointerEvent(t, {bubbles: true, clientX: r.x + 3 + dx, clientY: r.y + 5, button: 0, pointerId: 4}));
  ev('pointerdown', 0); await wait(50); ev('pointermove', 70); await wait(50); ev('pointerup', 70); await wait(300);
  out.wider = Math.round(th.getBoundingClientRect().width) - w0;
  out.dirty = /•/.test(q('.sp-status').textContent);
  // a name that does not fit ends with an ellipsis
  const cell = q('spulse-top tbody tr td.module');
  out.ellipsis = getComputedStyle(cell).textOverflow === 'ellipsis' && getComputedStyle(cell).overflow === 'hidden' && !!cell.title;
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "top-small.json")], indirect=True)
def test_top_columns_are_chosen_resized_and_truncated(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": TOP_COLUMNS}], wait=3)[-1]
    assert out["all"] == ["id", "module", "name", "n_calls", "calls_per_sec", "avg_duration", "min_duration", "max_duration", "share"]
    assert out["chosen"] == ["id", "module", "name", "n_calls", "avg_duration", "share"]
    assert out["cells"] == 6 and out["fits"]
    assert 60 <= out["wider"] <= 80 and out["dirty"]      # dragging the edge of a header widens it, and counts as a change
    assert out["ellipsis"]
    assert out["errors"] == []


LIST_WIDTHS = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const out = {};
  await wait(800);
  const wrap = q('spulse-socket-list .sp-sl');
  out.fits = wrap.scrollWidth <= wrap.clientWidth + 1;                          // all the columns are on show by default
  out.heads = all('spulse-socket-list th').map(t => t.textContent);
  const th = q('spulse-socket-list th[data-key=socket]'), rz = th.querySelector('.rz');
  const w0 = Math.round(th.getBoundingClientRect().width);
  const r = rz.getBoundingClientRect(), ev = (t, dx) => rz.dispatchEvent(new PointerEvent(t, {bubbles: true, clientX: r.x + 3 + dx, clientY: r.y + 5, button: 0, pointerId: 6}));
  ev('pointerdown', 0); await wait(50); ev('pointermove', 40); await wait(50); ev('pointerup', 40); await wait(300);
  out.wider = Math.round(q('spulse-socket-list th[data-key=socket]').getBoundingClientRect().width) - w0;
  out.dirty = /•/.test(q('.sp-status').textContent);
  const cell = q('spulse-socket-list tbody td');
  out.ellipsis = getComputedStyle(cell).textOverflow === 'ellipsis' && !!cell.title;
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "tests" / "layouts" / "floating.json")], indirect=True)
def test_socket_list_columns_fit_and_are_resized(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"click": "button[data-action=toggle]"}, {"wait": 1.0}, {"eval": LIST_WIDTHS}], wait=3)[-1]
    assert out["fits"] and out["heads"] == ["task", "socket", "dir", "type", "size", "read as", "min", "max"]
    assert 30 <= out["wider"] <= 50 and out["dirty"]
    assert out["ellipsis"] and out["errors"] == []


NO_SCROLL = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const page = () => document.documentElement.scrollHeight <= window.innerHeight + 1 && document.body.scrollHeight <= window.innerHeight + 1;
  const out = {};
  await wait(800);
  out.debuggerFits = page();
  out.canvasHeight = Math.round(q('spulse-graph').getBoundingClientRect().height);
  q('button[data-tab=profiler]').click();
  await wait(1200);
  out.profilerFits = page();
  const top = q('spulse-top .sp-body');
  out.topScrolls = getComputedStyle(top).overflowY === 'auto';                 // a table widget scrolls inside its frame
  out.errors = all('.sp-err:not([hidden])').map(e => e.textContent);
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [str(ROOT / "spulse" / "layouts" / "default.json")], indirect=True)
def test_the_page_fits_the_window_and_does_not_scroll(signals_url):
    out = run_actions(signals_url, [{"wait": 2.5}, {"eval": NO_SCROLL}], wait=3)[-1]
    assert out["debuggerFits"] and out["profilerFits"]
    assert out["canvasHeight"] > 150                  # the graph takes what the window leaves
    assert out["topScrolls"] and out["errors"] == []
