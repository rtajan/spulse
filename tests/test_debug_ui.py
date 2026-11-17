"""The debug mode in the browser with real mouse clicks: the step bar, the marks on the graph, the socket inspector."""
import importlib.util
from pathlib import Path

import pytest

from test_browser import CHROME, ROOT, run_actions
from test_signal_widgets import signals_url  # noqa: F401  (the fixture)

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed"),
    pytest.mark.skipif(not Path(CHROME).exists(), reason="Chrome not found (CHROME=...)"),
]

LAYOUT = str(ROOT / "tests" / "layouts" / "debug.json")

SNAPSHOT = """(() => {
  const marked = c => [...document.querySelectorAll('spulse-graph g.node.' + c)].map(n => n.textContent.replace(/\\s+/g, ' ').trim().slice(0, 48));
  const disabled = a => document.querySelector('button[data-action=' + a + ']').disabled;
  const q = s => document.querySelector(s);
  return {
    next: marked('dbg-next'), last: marked('dbg-last'),
    steps: [disabled('step-task'), disabled('step-frame'), disabled('run-n')],
    pos: q('spulse-sequence-control .state').dataset.pos, state: q('spulse-sequence-control .state').textContent.trim(),
    warn: q('spulse-sequence-control .state').dataset.note, info: q('.sp-dbgi .info').textContent,
    rows: document.querySelectorAll('.sp-dbgi tbody tr').length,
    graphPill: [...document.querySelectorAll('spulse-graph .pill')].map(p => p.textContent.trim()).filter(t => /running|paused|stopped/.test(t)),
  };
})()"""


@pytest.mark.parametrize("signals_url", [LAYOUT], indirect=True)
def test_step_by_step_in_the_browser(signals_url):
    running, paused, step1, step2, frame_end, resumed = run_actions(signals_url, [
        {"wait": 1.5}, {"eval": SNAPSHOT},                                          # running: nothing marked, the steps are disabled
        {"click": "button[data-action=toggle]"}, {"wait": 1.2}, {"eval": SNAPSHOT},  # pause
        {"click": "button[data-action=step-task]"}, {"wait": 0.9}, {"eval": SNAPSHOT},   # one task
        {"click": "button[data-action=step-task]"}, {"wait": 0.9}, {"eval": SNAPSHOT},   # another one
        {"click": "button[data-action=step-frame]"}, {"wait": 1.0}, {"eval": SNAPSHOT},  # the rest of the frame
        {"click": "button[data-action=toggle]"}, {"wait": 1.2}, {"eval": SNAPSHOT},      # resume
    ], wait=3)

    assert running["state"] == "Running" and running["steps"] == [True, True, True]      # stepping is for a paused sequence
    assert running["next"] == [] and running["last"] == [] and running["warn"] == "pause to step"
    assert running["graphPill"] == ["running"]

    assert paused["state"] == "Paused" and paused["steps"] == [False, False, False]     # the step buttons come alive
    assert len(paused["next"]) == 1 and "next" in paused["pos"] and paused["graphPill"] == ["paused"]

    assert len(step1["next"]) == 1 and len(step1["last"]) == 1                          # the graph marks the task that ran and the next one
    assert step1["pos"] != step2["pos"]                                                 # and they move with each step
    assert step2["info"].startswith("Inspecting #") and step2["rows"] > 0               # the inspector shows the socket of the task that ran
    assert "next frame starts with" in frame_end["pos"] and frame_end["state"] == "Paused"

    assert resumed["state"] == "Running" and resumed["next"] == [] and resumed["last"] == []   # the marks go away when it runs again
    assert resumed["steps"] == [True, True, True]
