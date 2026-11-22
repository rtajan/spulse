"""Breakpoints in the browser, on the real sequence of examples/signals.py: from the graph and from the widget."""
import importlib.util
from pathlib import Path

import pytest

from test_browser import CHROME, ROOT, run_actions
from test_signal_widgets import signals_url  # noqa: F401  (the fixture)

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
]

LAYOUT = str(ROOT / "tests" / "layouts" / "breakpoints.json")

SNAP = """(() => {
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const hit = q('.sp-bp .hit');
  return {
    state: q('spulse-sequence-control .state').textContent.trim(),
    hit: hit && !hit.hidden ? hit.textContent : null,
    rows: all('.sp-bp tbody tr').length,
    dots: all('spulse-graph .dbg-bp').length,
    stats: all('.sp-bp td.stats').map(t => t.textContent),
    msg: q('.sp-bp .msg') && !q('.sp-bp .msg').hidden ? q('.sp-bp .msg').textContent : '',
    ran: all('spulse-graph g.node.dbg-last').map(n => n.textContent.replace(/\\s+/g, ' ').trim().slice(0, 30)),
  };
})()"""

ALT_CLICK = """(() => {
  const n = [...document.querySelectorAll('spulse-graph g.node')].find(g => g.textContent.includes('Tone source'));
  n.dispatchEvent(new MouseEvent('click', {bubbles: true, altKey: true}));
  return true;
})()"""

ADD_CONDITION = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const cond = document.querySelector('.sp-bp input.cond');
  cond.value = 'max(abs(x)) > 0.5'; cond.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(300);
  return true;
})()"""

BAD_CONDITION = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const cond = document.querySelector('.sp-bp input.cond');
  cond.value = 'x.max() > 1'; cond.dispatchEvent(new Event('change', {bubbles: true}));
  await wait(400);
  return true;
})()"""


@pytest.mark.parametrize("signals_url", [LAYOUT], indirect=True)
def test_breakpoint_from_the_graph_then_a_condition_from_the_widget(signals_url):
    res = run_actions(signals_url, [
        {"wait": 1.5}, {"eval": SNAP},                                  # running, no breakpoint
        {"eval": ALT_CLICK}, {"wait": 1.5}, {"eval": SNAP},             # Alt-click on a task: a breakpoint, the sequence stops at once
        {"eval": ADD_CONDITION}, {"wait": 0.4},                         # a condition on its data (it is never true for this one)
        {"click": "button[data-action=toggle]"}, {"wait": 1.5}, {"eval": SNAP},   # resume: it runs, the condition is checked
        {"eval": BAD_CONDITION}, {"wait": 0.4}, {"eval": SNAP},         # a condition that is refused says why
    ], wait=3)
    start, _, stopped, _, running, _, bad = res
    assert start["state"] == "Running" and start["rows"] == 0 and start["dots"] == 0
    assert stopped["state"] == "Paused" and stopped["rows"] == 1 and stopped["dots"] == 1   # the dot is on the task in the graph
    assert stopped["hit"] and "Tone source" in stopped["hit"] and stopped["hit"].startswith("Stopped after")
    assert any("Tone source" in r for r in stopped["ran"])                  # and the position is right after it
    assert running["rows"] == 1 and running["dots"] == 1
    assert running["state"] in ("Paused", "Running")
    assert "only these functions can be called" in bad["msg"]                # refused by the server, said in the widget
    assert bad["rows"] == 1


BEFORE = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const n = [...document.querySelectorAll('spulse-graph g.node')].find(g => g.textContent.includes('QPSK source'));
  n.dispatchEvent(new MouseEvent('click', {bubbles: true, altKey: true, shiftKey: true}));      // Alt+Shift: before the task
  await wait(1800);
  const cx = [...document.querySelectorAll('spulse-graph .dbg-bp')].map(c => +c.getAttribute('cx'));
  const hit = document.querySelector('.sp-bp .hit');
  return {state: document.querySelector('spulse-sequence-control .state').textContent.trim(), cx,
          hit: hit && !hit.hidden ? hit.textContent : null,
          when: [...document.querySelectorAll('.sp-bp tbody select[aria-label^="Stop"]')].map(s => s.value),
          pos: document.querySelector('spulse-sequence-control .state').dataset.pos,
          next: [...document.querySelectorAll('spulse-graph g.node.dbg-next')].map(g => g.textContent.replace(/\\s+/g, ' ').trim().slice(0, 30)),
          last: [...document.querySelectorAll('spulse-graph g.node.dbg-last')].map(g => g.textContent.replace(/\\s+/g, ' ').trim().slice(0, 30))};
})()"""


@pytest.mark.parametrize("signals_url", [LAYOUT], indirect=True)
def test_breakpoint_before_a_task_from_the_graph(signals_url):
    # one step first, so that the order of the tasks of a frame is known; then Alt+Shift-click
    out = run_actions(signals_url, [
        {"wait": 1.5}, {"click": "button[data-action=toggle]"}, {"wait": 0.8},
        {"click": "button[data-action=step-frame]"}, {"wait": 0.8}, {"click": "button[data-action=step-frame]"}, {"wait": 0.8},
        {"click": "button[data-action=toggle]"}, {"wait": 0.5},
        {"eval": BEFORE},
    ], wait=3)[-1]
    assert out["state"] == "Paused" and out["hit"].startswith("Stopped before") and "QPSK source" in out["hit"]
    assert out["when"] == ["before"] and len(out["cx"]) == 1 and out["cx"][0] == 0    # the dot sits at the left of the box
    assert any("QPSK source" in n for n in out["next"])                                # the task has not run: it is the next one
    assert not any("QPSK source" in n for n in out["last"])


RIGHT_CLICK = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const node = [...document.querySelectorAll('spulse-graph g.node')].find(g => g.textContent.includes('Tone source'));
  const r = node.getBoundingClientRect();
  const ev = new MouseEvent('contextmenu', {bubbles: true, cancelable: true, button: 2, clientX: r.x + 30, clientY: r.y + 20});
  node.dispatchEvent(ev);
  await wait(200);
  const menu = document.querySelector('.sp-taskmenu');
  const out = {prevented: ev.defaultPrevented, menu: !!menu, title: menu ? menu.querySelector('h4').textContent : ''};
  const input = menu.querySelector('input'); input.value = 'max(abs(x)) > 0.5';
  menu.querySelector('button[data-when=before]').click();
  await wait(600);
  out.closed = !document.querySelector('.sp-taskmenu');
  out.rows = [...document.querySelectorAll('.sp-bp tbody tr')].map(t => [t.querySelector('select[aria-label^=Stop]').value, t.querySelector('input.cond').value]);
  out.dots = [...document.querySelectorAll('spulse-graph .dbg-bp')].map(c => +c.getAttribute('cx'));
  // the menu lists the breakpoint of the task; a bad condition is refused and the menu stays
  node.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, button: 2, clientX: r.x + 30, clientY: r.y + 20}));
  await wait(200);
  const m2 = document.querySelector('.sp-taskmenu');
  out.have = [...m2.querySelectorAll('.have span')].map(s => s.textContent);
  m2.querySelector('input').value = 'x.max()';
  m2.querySelector('button[data-when=after]').click();
  await wait(500);
  out.refused = !!document.querySelector('.sp-taskmenu') && /functions/.test(document.querySelector('.sp-taskmenu .hint').textContent);
  m2.querySelector('.have button').click();                                    // remove the breakpoint from the menu
  await wait(600);
  out.removed = document.querySelectorAll('.sp-bp tbody tr').length;
  out.escape = (() => { node.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, clientX: r.x + 30, clientY: r.y + 20}));
    const had = !!document.querySelector('.sp-taskmenu');
    document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
    return [had, !document.querySelector('.sp-taskmenu')]; })();
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [LAYOUT], indirect=True)
def test_right_click_on_a_task_adds_a_breakpoint(signals_url):
    out = run_actions(signals_url, [{"wait": 1.5}, {"eval": RIGHT_CLICK}], wait=3)[-1]
    assert out["prevented"] and out["menu"] and "Tone source" in out["title"]            # no browser menu: ours
    assert out["closed"] and out["rows"] == [["before", "max(abs(x)) > 0.5"]] and out["dots"] == [0]
    assert out["have"] == ["before if max(abs(x)) > 0.5"]
    assert out["refused"]
    assert out["removed"] == 0
    assert out["escape"] == [True, True]


OPEN_CODE = """(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const links = [];
  document.addEventListener('click', e => { const a = e.target.closest && e.target.closest('a[href^="vscode://"]'); if (a) { e.preventDefault(); links.push(a.getAttribute('href')); } }, true);
  const node = [...document.querySelectorAll('spulse-graph g.node')].find(g => g.textContent.includes('Tone source'));
  const r = node.getBoundingClientRect();
  // right click: the menu has the button
  node.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, button: 2, clientX: r.x + 30, clientY: r.y + 20}));
  await wait(200);
  const button = document.querySelector('.sp-taskmenu button[data-action=open-code]');
  const out = {button: !!button};
  button.click();
  await wait(500);
  out.afterMenu = links.slice();
  out.menuClosed = !document.querySelector('.sp-taskmenu');
  // F12 with nothing selected does nothing; a click selects the task, then F12 opens its code
  document.dispatchEvent(new KeyboardEvent('keydown', {key: 'F12', bubbles: true, cancelable: true}));
  await wait(300);
  out.noSelection = links.length;
  node.dispatchEvent(new MouseEvent('click', {bubbles: true}));
  await wait(100);
  const key = new KeyboardEvent('keydown', {key: 'F12', bubbles: true, cancelable: true});
  document.dispatchEvent(key);
  await wait(500);
  out.afterKey = links.slice(links.length - 1);
  out.prevented = key.defaultPrevented;
  return out;
})()"""


@pytest.mark.parametrize("signals_url", [LAYOUT], indirect=True)
def test_the_code_of_a_task_opens_from_the_menu_and_from_f12(signals_url):
    out = run_actions(signals_url, [{"wait": 1.5}, {"eval": OPEN_CODE}], wait=3)[-1]
    assert out["button"] and out["menuClosed"]
    assert len(out["afterMenu"]) == 1 and out["afterMenu"][0].startswith("vscode://file/")
    assert "signals.py" in out["afterMenu"][0]                  # the codelet of the tone source is in the example
    assert out["noSelection"] == 1                              # F12 without a selected task did nothing more
    assert out["afterKey"] == out["afterMenu"] and out["prevented"]
