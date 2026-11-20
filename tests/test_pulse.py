"""SPUlse: the sequence, the pages and the loop in a few lines (on the stand-in sequence, without StreamPU)."""
import json
import random
import threading
import time
import urllib.request

import pytest

import spulse
from spulse.tap import tasks_from
from fake_sequence import FakeSequence


def _port():
    return random.randint(20000, 40000)


def _wait(cond, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_declarations_made_before_start_are_replayed_on_the_monitor():
    seq = FakeSequence()
    gains = []
    pulse = spulse.SPUlse(seq, port=_port(), ws_port=False, layout={"version": 1, "widgets": []}, browser=False)
    pulse.add_control("gain", 10, 0, 60, on_change=gains.append).add_rate("frames", lambda: seq.frames)
    pulse.add_scalar("x", lambda: 1.0)
    assert pulse.monitor is None
    pulse.start(n=5)
    try:
        assert {c["name"] for c in pulse.controls()} >= {"gain", "sequence", "debug_step"}   # delegated to the monitor
        assert pulse.set_control("gain", 20) == 20 and gains == [20]
        assert _wait(lambda: seq.frames >= 50)
        info = json.loads(urllib.request.urlopen(pulse.url + "/api/sources", timeout=2).read())
        assert {"scalar:frames", "scalar:x", "control:gain"} <= {s["id"] for s in info}
    finally:
        pulse.stop()
    assert pulse.run_control.state_name == "stopped"


def test_the_page_pauses_and_stops_the_loop_of_spulse():
    seq = FakeSequence()
    pulse = spulse.SPUlse(seq, port=_port(), ws_port=False, browser=False).start(n=1, sleep=0.001)
    try:
        assert _wait(lambda: seq.frames > 0)
        pulse.set_control("sequence", 2)          # paused, as the page does
        time.sleep(0.05)
        frozen = seq.frames
        time.sleep(0.1)
        assert seq.frames == frozen
        pulse.set_control("sequence", 0)          # stopped: the loop waits to be started again
        time.sleep(0.1)
        stopped = seq.frames
        time.sleep(0.1)
        assert seq.frames == stopped and not pulse._finished.is_set()
    finally:
        pulse.stop()
    assert pulse._finished.is_set()


def test_a_stopped_sequence_starts_again_after_a_reset_of_tasks_and_modules():
    seq = FakeSequence()
    pulse = spulse.SPUlse(seq, port=_port(), ws_port=False, browser=False).start(n=1, sleep=0.001)
    try:
        assert _wait(lambda: seq.frames > 5)
        before = [t.resets for t in seq.tasks]
        pulse.set_control("sequence", 0)
        time.sleep(0.1)
        stopped = seq.frames
        assert [m.resets for m in (t.module for t in seq.tasks)] == [0, 0]
        pulse.set_control("sequence", 1)          # start again
        assert _wait(lambda: seq.frames > stopped)
        assert [m.resets for m in (t.module for t in seq.tasks)] == [1, 1]   # every module that inherits Interface_reset
        assert all(t.resets > b for t, b in zip(seq.tasks, before))          # and every task
        assert pulse.run_control.state_name == "running"
    finally:
        pulse.stop()


def test_each_runs_after_every_batch_and_run_returns_when_the_sequence_is_done():
    seq = FakeSequence(frames=30)
    batches = []
    t0 = time.time()
    spulse.SPUlse(seq, port=_port(), ws_port=False, browser=False).run(n=10, each=lambda: batches.append(seq.frames),
                                                                     keep_serving=False, show_stats=True)
    assert batches == [10, 20, 30] and seq.stats_shown
    assert time.time() - t0 < 3


def test_an_error_of_the_loop_is_raised_by_run():
    seq = FakeSequence()
    seq.fail_at = 3
    with pytest.raises(RuntimeError, match="codelet failed"):
        spulse.SPUlse(seq, port=_port(), ws_port=False, browser=False).run(n=1, keep_serving=False)


def test_options_are_checked():
    with pytest.raises(TypeError, match="unknown option"):
        spulse.SPUlse(FakeSequence(), prot=8050)
    with pytest.raises(ValueError, match="probes must be"):
        spulse.SPUlse(probes="some")


def test_without_loop_the_script_runs_the_sequence():
    seq = FakeSequence()
    pulse = spulse.SPUlse(seq, port=_port(), ws_port=False, browser=False).start(loop=False)
    try:
        run = pulse.run_control
        for _ in range(3):
            assert run.gate()
            run.exec(pulse.sequence, 2)
        assert seq.frames == 6
    finally:
        pulse.stop()


# --- probes: walking the graph -----------------------------------------------------------------------

class _Sock:
    def __init__(self, task, name, src=None):
        self.task, self.name, self._src = task, name, src

    def get_bound_socket(self):
        if self._src is None:
            raise RuntimeError("not bound")
        return self._src

    def get_bound_sockets(self):  # must not be used: unsafe in StreamPU 1.0.3
        raise AssertionError("get_bound_sockets called")


class _Task:
    def __init__(self, name):
        self.name, self.inputs, self.forwards = name, [], []

    def out(self):
        return _Sock(self, "out")


def test_tasks_from_follows_the_data_once_per_task():
    a, b, c, d, lone = (_Task(n) for n in ["a", "b", "c", "d", "lone"])
    b.inputs = [_Sock(b, "in", a.out())]
    c.inputs = [_Sock(c, "in", a.out())]
    d.inputs = [_Sock(d, "in", b.out())]
    d.forwards = [_Sock(d, "fwd", c.out())]       # forward sockets carry data too
    lone.inputs = [_Sock(lone, "in")]              # not bound: not part of the graph
    found = tasks_from([a], candidates=[d, lone, c, b, a])
    assert {t.name for t in found} == {"a", "b", "c", "d"} and found[0] is a
    assert found.index(b) < found.index(d)


def test_starting_paused_runs_no_frame_until_play():
    seq = FakeSequence()
    pulse = spulse.SPUlse(seq, port=_port(), ws_port=False, browser=False, paused=True).start(n=1, sleep=0.001)
    try:
        time.sleep(0.3)
        assert seq.frames == 0 and pulse.run_control.state_name == "paused"           # nothing ran before play
        assert next(c for c in pulse.monitor.controls() if c["name"] == "sequence")["value"] == 2                      # and the page sees "paused"
        pulse.set_control("sequence", 1)                                                # play
        assert _wait(lambda: seq.frames > 0)
    finally:
        pulse.stop()


def test_paused_at_start_is_the_default_only_when_the_page_opens_by_itself():
    seq = FakeSequence()
    pulse = spulse.SPUlse(seq, port=_port(), ws_port=False, browser=False).start(n=1, sleep=0.001)    # a test or a service: it runs
    try:
        assert _wait(lambda: seq.frames > 0)
    finally:
        pulse.stop()


def test_session_file_is_written_at_start_and_removed_at_stop(session_file):
    import os
    from spulse import session
    from spulse.monitor import SequenceMonitor
    from fake_sequence import FakeSequence
    m = SequenceMonitor(FakeSequence(), port=0)
    m.start()
    try:
        info = session.read()
        assert info["pid"] == os.getpid() and info["protocol"] == 1 and info["url"].startswith("http://")
    finally:
        m.stop()
    assert not session_file.exists()
    assert session.read() is None


def test_a_stale_session_file_is_ignored(session_file):
    import json
    from spulse import session
    session_file.parent.mkdir(parents=True)
    session_file.write_text(json.dumps({"pid": 2 ** 22 + 12345, "url": "http://x"}))
    assert session.read() is None


def test_the_environment_of_an_editor_launch_sets_paused_and_probes(monkeypatch):
    monkeypatch.setenv("SPULSE_PAUSED", "1")
    monkeypatch.setenv("SPULSE_PROBES", "all")
    p = spulse.SPUlse(port=0)
    assert p._paused is True and p.probes == "all"
    assert spulse.SPUlse(FakeSequence(), port=0).probes == "all"                        # a built sequence is rebuilt with probes
    assert spulse.SPUlse(FakeSequence(), port=0, paused=False)._paused is False       # the code wins
    monkeypatch.setenv("SPULSE_PAUSED", "0")
    assert spulse.SPUlse(FakeSequence(), port=0)._paused is False
