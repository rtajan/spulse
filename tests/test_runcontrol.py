import threading
import time

import pytest

from spulse.runcontrol import PAUSED, RUNNING, STOPPED, RunControl


def in_thread(fn):
    out = {}
    t = threading.Thread(target=lambda: out.update(result=fn(), thread=threading.get_ident()))
    t.start()
    return t, out


def test_running_gate_passes():
    run = RunControl()
    assert run.state == RUNNING and run.gate() is True and run.gate_calls == 1


def test_pause_blocks_the_gate_until_resume():
    run = RunControl()
    run.set_state(PAUSED)
    t, out = in_thread(run.gate)
    time.sleep(0.2)
    assert t.is_alive()          # blocked: nothing runs while paused
    run.set_state(RUNNING)
    t.join(2)
    assert out["result"] is True


def test_stop_ends_the_loop_and_is_final():
    run = RunControl()
    run.set_state(PAUSED)
    t, out = in_thread(run.gate)
    time.sleep(0.1)
    run.set_state(STOPPED)       # a paused loop is released and told to end
    t.join(2)
    assert out["result"] is False
    assert run.gate() is False
    with pytest.raises(ValueError):
        run.set_state(RUNNING)
    with pytest.raises(ValueError):
        run.request_reset()


def test_unknown_state_is_refused():
    with pytest.raises(ValueError):
        RunControl().set_state(7)


def test_reset_runs_on_the_loop_thread_at_the_next_gate():
    seen = []
    run = RunControl(reset=lambda: seen.append(threading.get_ident()))
    run.request_reset()
    assert seen == []            # not from the requesting thread
    t, out = in_thread(run.gate)
    t.join(2)
    assert seen == [out["thread"]] and out["result"] is True
    run.gate()
    assert len(seen) == 1        # once per request


def test_reset_while_paused_is_applied_without_resuming():
    seen = []
    run = RunControl(reset=lambda: seen.append(1))
    run.set_state(PAUSED)
    t, out = in_thread(run.gate)
    time.sleep(0.1)
    run.request_reset()
    time.sleep(0.2)
    assert seen == [1] and t.is_alive()   # reset done, still paused
    run.set_state(RUNNING)
    t.join(2)


def test_stop_from_the_script_syncs_the_pages():
    told = []
    run = RunControl(sync=told.append)
    run.stop()
    assert told == [STOPPED] and run.state_name == "stopped"


def test_a_restartable_stop_releases_the_loop_which_waits_to_be_started_again():
    restarts = []
    run = RunControl(restart=lambda: restarts.append(1))
    run.set_state(STOPPED)
    assert run.gate() is False
    t, out = in_thread(run.wait_restart)
    time.sleep(0.1)
    assert t.is_alive() and not restarts          # blocked while stopped
    run.set_state(RUNNING)
    t.join(2)
    assert out["result"] is True and restarts == [1] and run.gate() is True


def test_close_makes_the_stop_final_again():
    run = RunControl(restart=lambda: None)
    run.set_state(STOPPED)
    t, out = in_thread(run.wait_restart)
    time.sleep(0.05)
    run.close()
    t.join(2)
    assert out["result"] is False
    with pytest.raises(ValueError):
        run.set_state(RUNNING)
