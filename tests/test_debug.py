"""Stepping logic (spulse/stepper.py, spulse/runcontrol.py) on a fake sequence that behaves like StreamPU's:
``exec_step`` runs one task and returns it, then returns None at the end of the frame."""
import threading
import time

import numpy as np
import pytest

from spulse import frames
from spulse.stepper import Stepper
from spulse.runcontrol import PAUSED, RUNNING, STEP_FRAME, STEP_N, STEP_TASK, STOPPED, RunControl


class Dtype:
    name = "float32"


class Socket:
    def __init__(self, name, data, direction="OUT"):
        self.name, self.data, self.direction, self.dtype, self.n_elmts = name, np.asarray(data, dtype=np.float32), direction, Dtype(), len(data)

    def __array__(self, dtype=None, copy=None):
        return self.data


class Module:
    def __init__(self, name):
        self.name = name


class Task:
    def __init__(self, name, sockets=()):
        self.name, self.module, self.sockets = name, Module(name), list(sockets)


class Sequence:
    """The cursor walks the tasks in `order` (indices into `tasks`) and returns None between frames."""

    def __init__(self, tasks, order=None):
        self.tasks, self.order, self.pos, self.log, self.frames = tasks, order or list(range(len(tasks))), 0, [], 0

    def exec_step(self):
        if self.pos == len(self.order):
            self.pos = 0
            self.frames += 1
            return None
        task = self.tasks[self.order[self.pos]]
        self.pos += 1
        self.log.append(task.name)
        return task

    def exec_n_times(self, n):
        self.log.append(f"batch {n}")
        self.frames += n


def make(order=None):
    tasks = [Task("A", [Socket("out", [1, 2, 3, 4])]), Task("B", [Socket("in", [5, 6]), Socket("out", [7, 8])]), Task("C")]
    states, shots = [], []
    stepper = Stepper(tasks, states.append, lambda v, iq: shots.append((v, iq, threading.get_ident())))
    return tasks, Sequence(tasks, order), stepper, states, shots


# --- the stepper alone --------------------------------------------------------------------------

def test_steps_follow_the_tasks_and_the_frame_boundary():
    tasks, seq, st, _, _ = make()
    assert (st.last, st.next, st.mid_frame, st.frame) == (None, 0, False, 0)
    st.step_task(seq)
    assert (st.last, st.next, st.mid_frame) == (0, 1, True)
    st.step_task(seq); st.step_task(seq)
    assert (st.last, st.next, st.mid_frame, st.frame) == (2, 0, False, 0)    # the frame ran, nothing counted yet
    st.step_task(seq)                                                         # the boundary is crossed within one step
    assert (st.last, st.next, st.frame) == (0, 1, 1)
    assert seq.log == ["A", "B", "C", "A"]


def test_finish_frame_from_the_middle_and_from_a_boundary():
    tasks, seq, st, _, _ = make()
    st.step_task(seq)
    st.finish_frame(seq)
    assert seq.log == ["A", "B", "C"] and (st.last, st.frame) == (2, 1)       # the rest of the current frame
    st.finish_frame(seq)
    assert seq.log == ["A", "B", "C", "A", "B", "C"] and st.frame == 2        # at a boundary: a whole frame


def test_run_frames_finishes_the_frame_then_runs_at_full_speed():
    tasks, seq, st, _, _ = make()
    st.step_task(seq)
    st.run_frames(seq, 50)
    assert seq.log == ["A", "B", "C", "batch 50"] and st.frame == 51 and st.last == 2 and not st.mid_frame
    seq.log.clear(); st.run_frames(seq, 3)                                    # not mid-frame: straight to the batch
    assert seq.log == ["batch 3"]


def test_the_order_of_the_frame_is_learned():
    tasks, seq, st, _, _ = make(order=[0, 2, 1])                              # StreamPU runs C before B
    for _ in range(4):
        st.step_task(seq)
    assert st.order == [0, 2, 1] and (st.last, st.frame) == (0, 1) and st.next == 2


def test_capture_sends_the_inspected_socket_as_a_vector_and_as_iq():
    tasks, seq, st, _, shots = make()
    st.capture()
    assert shots == []                                                        # nothing ran yet
    st.step_task(seq); st.step_task(seq)                                      # B ran
    st.selected_socket = 1
    st.capture()
    vec, iq, _ = shots[-1]
    assert frames.decode(vec)["id"] == "debug:socket" and frames.decode(vec)["data"].tolist() == [7, 8]
    g = frames.decode(iq)
    assert g["id"] == "debug:socket_iq" and g["kind"] == frames.COMPLEX_VECTOR and g["n"] == 1
    st.selected_task = 0                                                      # another task than the last one
    st.selected_socket = 5                                                    # out of range: the last socket
    st.capture()
    assert frames.decode(shots[-1][0])["data"].tolist() == [1, 2, 3, 4]
    assert st.state(True)["sockets"] == [{"name": "out", "dir": "out", "dtype": "float32", "elmts": 4}]


# --- with the loop ----------------------------------------------------------------------------------

class Loop:
    """A script's loop on its own thread: while run.gate(): run.exec(seq, n)."""

    def __init__(self, run, seq, use_exec=True):
        self.run, self.seq = run, seq
        self.thread = threading.Thread(target=self._go, args=(use_exec,))
        self.thread.start()

    def _go(self, use_exec):
        while self.run.gate():
            if use_exec:
                self.run.exec(self.seq, 5)
            else:
                self.seq.exec_n_times(5)
            time.sleep(0.001)

    def end(self):
        try:
            self.run.stop()
        except ValueError:
            pass
        self.thread.join(3)
        assert not self.thread.is_alive()


def wait_for(cond, seconds=3):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


def setup_loop(use_exec=True):
    tasks, seq, st, states, shots = make()
    run = RunControl(stepper=st)
    loop = Loop(run, seq, use_exec)
    assert wait_for(lambda: seq.frames > 0)
    return tasks, seq, st, states, shots, run, loop


def test_pause_then_step_one_task_at_a_time():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    try:
        run.set_state(PAUSED)
        assert wait_for(lambda: states and states[-1]["paused"])
        time.sleep(0.05)
        seq.log.clear()
        run.request_step(STEP_TASK)
        assert wait_for(lambda: len(seq.log) >= 1)
        time.sleep(0.1)
        assert len(seq.log) == 1                                              # one task, and it waits again
        assert wait_for(lambda: states[-1]["last"] is not None and states[-1]["paused"])
        run.request_step(STEP_TASK)
        assert wait_for(lambda: len(seq.log) == 2)
        time.sleep(0.1)
        assert len(seq.log) == 2
        assert shots and shots[-1][2] == loop.thread.ident                    # the data were copied on the loop's thread
        run.request_step(STEP_FRAME)
        assert wait_for(lambda: states[-1]["frame"] >= 1 and not states[-1]["mid_frame"])
        n = len(seq.log)
        time.sleep(0.1)
        assert len(seq.log) == n                                              # still paused afterwards
    finally:
        loop.end()


def test_run_n_frames_while_paused():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    try:
        run.set_state(PAUSED)
        time.sleep(0.05)
        before = seq.frames
        run.request_step(STEP_N, 40)
        assert wait_for(lambda: seq.frames >= before + 40)
        time.sleep(0.1)
        assert seq.frames < before + 60                                       # and paused again
    finally:
        loop.end()


def test_steps_are_refused_unless_paused_and_unless_the_loop_uses_exec():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    try:
        with pytest.raises(ValueError, match="pause"):
            run.request_step(STEP_TASK)                                       # running
        with pytest.raises(ValueError, match="unknown step"):
            run.set_state(PAUSED); run.request_step(9)
    finally:
        loop.end()
    tasks, seq, st, states, shots, run, loop = setup_loop(use_exec=False)    # a loop that calls exec_n_times itself
    try:
        run.set_state(PAUSED)
        time.sleep(0.05)
        with pytest.raises(ValueError, match="run.exec"):
            run.request_step(STEP_TASK)
    finally:
        loop.end()


def test_changing_the_inspected_socket_while_paused_copies_on_the_loop_thread():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    try:
        run.set_state(PAUSED)
        time.sleep(0.05)
        run.request_step(STEP_TASK)
        assert wait_for(lambda: states[-1]["last"] is not None and states[-1]["paused"])
        n = len(shots)
        run.set_selection(task=1, socket=0)
        assert wait_for(lambda: len(shots) > n)
        assert frames.decode(shots[-1][0])["data"].tolist() == [5, 6]
        assert shots[-1][2] == loop.thread.ident
        assert states[-1]["selected"] == {"task": 1, "socket": 0, "inspected": 1}
    finally:
        loop.end()


def test_stopping_while_paused_ends_the_loop_and_stepping_is_refused_after():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    run.set_state(PAUSED)
    time.sleep(0.05)
    run.set_state(STOPPED)
    loop.thread.join(3)
    assert not loop.thread.is_alive()
    with pytest.raises(ValueError):
        run.request_step(STEP_TASK)


def test_without_a_stepper_exec_is_exec_n_times():
    tasks, seq, _, _, _ = make()
    run = RunControl()
    run.exec(seq, 7)
    assert seq.log == ["batch 7"]
    with pytest.raises(ValueError):
        run.request_step(STEP_TASK)


def test_workspace_lists_every_socket_with_min_and_max_of_the_outputs():
    tasks, seq, st, states, _ = make()
    tasks[1].sockets[0].direction = "IN"
    st.step_task(seq)
    st.publish(True)
    ws = states[-1]["workspace"]
    assert [(w["task"], w["name"], w["dir"], w["elmts"]) for w in ws] == [(0, "out", "out", 4), (1, "in", "in", 2), (1, "out", "out", 2)]
    assert (ws[0]["min"], ws[0]["max"]) == (1.0, 4.0) and (ws[2]["min"], ws[2]["max"]) == (7.0, 8.0)
    assert ws[1]["min"] is None                                  # an input only points to an output: no copy of its range
    assert [(w["status"], w["tap"]) for w in ws] == [(False, False)] * 3   # flags the pages use to hide the status sockets and the taps
    tasks[0].sockets[0].data[:] = [np.nan, 1, 2, 3]
    st.publish(True)
    assert states[-1]["workspace"][0]["min"] is None             # not finite: JSON could not carry it
    st.publish(False)                                            # running: the stats of the last step are kept
    assert states[-1]["workspace"][2]["max"] == 8.0


def test_workspace_gives_the_first_values_of_each_output_for_the_links_of_the_graph():
    tasks, seq, st, states, _ = make()
    tasks[1].sockets[0].direction = "IN"
    st.step_task(seq)
    st.publish(True)
    ws = states[-1]["workspace"]
    assert ws[0]["head"] == [1, 2, 3, 4] and ws[2]["head"] == [7, 8]       # at most 4 values (the size says if there are more)
    assert ws[1]["head"] is None                                           # an input: the output it points to has them
    tasks[0].sockets[0].data[:] = [np.nan, 0.123456, 2, 3]
    st.publish(True)
    assert states[-1]["workspace"][0]["head"] == [None, 0.1235, 2, 3]      # not finite: None; floats keep 4 digits


# --- breakpoints ----------------------------------------------------------------------------------

def test_breakpoint_on_a_task_stops_the_batch_right_after_it():
    tasks, seq, st, states, _ = make()
    st.set_breakpoints([{"task": 1}])
    st.run_batch(seq, 100)
    assert seq.log == ["A", "B"] and st.hit["task"] == 1 and (st.last, st.next, st.mid_frame) == (1, 2, True)
    assert st.breakpoints[0].hits == 1
    st.step_task(seq)
    assert st.hit is None and seq.log == ["A", "B", "C"]                      # moving on clears the stop
    st.run_batch(seq, 100)
    assert seq.log[-2:] == ["A", "B"] and st.hit["task"] == 1                  # the next frame stops at B again
    assert st.frame == 1


def test_a_disabled_breakpoint_does_not_stop_and_the_batch_is_fast_again():
    tasks, seq, st, _, _ = make()
    st.set_breakpoints([{"task": 1, "enabled": False}])
    st.run_batch(seq, 30)
    assert seq.log == ["batch 30"] and st.hit is None


def test_conditional_breakpoint_looks_at_the_data_of_the_task():
    tasks, seq, st, _, _ = make()
    st.set_breakpoints([{"task": 0, "condition": "max(x) > 100"}])
    st.run_batch(seq, 5)
    assert st.hit is None and seq.log.count("A") == 5 and st.frame == 5        # never true: the sequence ran its 5 frames
    assert st.breakpoints[0].evals == 5 and st.breakpoints[0].hits == 0
    tasks[0].sockets[0].data[2] = 500
    st.run_batch(seq, 5)
    assert st.hit["task"] == 0 and st.breakpoints[0].hits == 1 and st.mid_frame


def test_condition_names_x_z_s_frame_and_n():
    tasks, seq, st, _, _ = make()
    tasks[1].sockets[0].direction = "IN"
    # A.out = [1, 2, 3, 4]: z = [1+2j, 3+4j]; B has in = [5, 6], out = [7, 8]
    ok = ["x[0] == 1 and n == 4", "abs(z[1]) == 5", "mean(x) == 2.5", "any(x > 3) and not any(isnan(x))"]
    for cond in ok:
        st.set_breakpoints([{"task": 0, "condition": cond}])
        st.hit = None
        st.run_batch(seq, 1)
        assert st.hit is not None, cond
        st.finish_frame(seq)
    st.set_breakpoints([{"task": 1, "condition": "s[0][0] == 5 and frame >= 0"}])      # an input of the task, by index
    st.hit = None
    st.run_batch(seq, 1)
    assert st.hit["task"] == 1
    st.set_breakpoints([{"task": 1, "socket": 0, "condition": "x[1] == 6"}])             # the socket chosen as x
    st.hit = None
    st.run_batch(seq, 1)
    assert st.hit["task"] == 1


@pytest.mark.parametrize("cond", ["__import__('os')", "x.max() > 1", "open('f')", "x ** 2 > 1", "[0] * 10", "'a'", "lambda: 1", "x[0] = 1",
                                  "unknown > 1", "(x for x in s)", "max(x, key=abs)", "x if 1 else 2", "y > 1", "a" * 400])
def test_conditions_that_could_run_code_are_refused(cond):
    tasks, seq, st, _, _ = make()
    with pytest.raises(ValueError):
        st.set_breakpoints([{"task": 0, "condition": cond}])
    assert st.breakpoints == []                                                # nothing changed


def test_a_condition_that_fails_stops_and_is_disabled_with_its_error():
    tasks, seq, st, states, _ = make()
    st.set_breakpoints([{"task": 0, "condition": "x[10] > 0"}])
    st.run_batch(seq, 5)
    bp = st.breakpoints[0]
    assert st.hit["error"].startswith("IndexError") and not bp.enabled and bp.error
    st.publish(True)
    assert states[-1]["breakpoints"][0]["error"] == bp.error and states[-1]["hit"]["id"] == bp.id


def test_counters_follow_a_breakpoint_that_keeps_its_id_and_cost_is_measured():
    tasks, seq, st, _, _ = make()
    st.set_breakpoints([{"task": 0, "condition": "max(x) > 100"}])
    st.run_batch(seq, 20)
    bp = st.breakpoints[0]
    assert bp.evals == 20 and bp.to_dict()["avg_us"] > 0
    st.set_breakpoints([{"id": bp.id, "task": 0, "condition": "max(x) > 100", "enabled": False}])
    assert st.breakpoints[0].evals == 20                                       # same id, same condition: counters kept
    st.set_breakpoints([{"id": bp.id, "task": 0, "condition": "max(x) > 200"}])
    assert st.breakpoints[0].evals == 0                                        # another condition: counters start again
    with pytest.raises(ValueError, match="no task 9"):
        st.set_breakpoints([{"task": 9}])


def test_stepping_n_frames_stops_at_a_breakpoint():
    tasks, seq, st, _, _ = make()
    st.set_breakpoints([{"task": 2}])
    st.run_frames(seq, 50)
    assert st.hit["task"] == 2 and seq.frames == 0 and seq.log == ["A", "B", "C"]
    st.set_breakpoints([])
    st.run_frames(seq, 50)
    assert seq.frames == 50 and st.hit is None


def test_a_running_loop_pauses_at_a_breakpoint_and_tells_the_pages():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    try:
        tasks[1].sockets[0].direction = "IN"
        run.add_breakpoint("B", "x[0] > 6")                                    # B.out = [7, 8]; by name
        assert wait_for(lambda: states[-1]["paused"] and states[-1]["hit"] is not None)
        assert run.state == PAUSED and states[-1]["hit"]["task"] == 1 and states[-1]["last"] == 1
        assert states[-1]["breakpoints"][0]["hits"] == 1
        n = len(seq.log)
        time.sleep(0.15)
        assert len(seq.log) == n                                               # it really waits
        assert shots and frames.decode(shots[-1][0])["data"].tolist()           # the data of the task that stopped are copied
        run.set_state(RUNNING)
        assert wait_for(lambda: states[-1]["hit"] is not None and len(seq.log) > n + 2)   # it runs on and stops again
    finally:
        loop.end()


# --- breakpoints before a task ----------------------------------------------------------------------

def test_a_breakpoint_before_a_task_stops_without_running_it_and_resumes_through_it():
    tasks, seq, st, states, _ = make()
    st.finish_frame(seq)                                                      # one frame: the order of the tasks is known
    seq.log.clear()
    st.set_breakpoints([{"task": 1, "when": "before"}])
    st.run_batch(seq, 100)
    assert seq.log == ["A"] and st.hit["task"] == 1 and st.hit["when"] == "before"
    assert (st.last, st.next, st.mid_frame) == (0, 1, True)                    # B has not run; it is next
    assert st.inspected() == 1                                                 # the pages look at the task about to run
    st.run_batch(seq, 100)                                                     # resume: B runs now (no second stop at once)...
    assert seq.log[:3] == ["A", "B", "C"]
    assert st.hit["task"] == 1 and seq.log.count("B") == 1 and seq.log[-1] == "A"   # ...and the next frame stops before B again


def test_stepping_stops_before_a_task_then_steps_through_it():
    tasks, seq, st, _, _ = make()
    st.finish_frame(seq)
    seq.log.clear()
    st.set_breakpoints([{"task": 1, "when": "before"}])
    st.step_task(seq)                                                          # A
    st.step_task(seq)                                                          # stops before B: nothing runs
    assert seq.log == ["A"] and st.hit["when"] == "before"
    st.step_task(seq)                                                          # B runs
    assert seq.log == ["A", "B"] and st.hit is None


def test_before_a_task_at_the_frame_boundary_and_the_first_frame_is_a_guess():
    tasks, seq, st, _, _ = make()
    st.set_breakpoints([{"task": 0, "when": "before"}])
    st.run_batch(seq, 2)                                                       # the order of a frame is learned by the first one: no stop in it
    assert seq.log == ["A", "B", "C"] and st.hit["task"] == 0 and st.frame == 1   # then it stops before A of the second frame
    tasks, seq, st, _, _ = make()
    st.finish_frame(seq)
    seq.log.clear()
    st.set_breakpoints([{"task": 0, "when": "before"}])
    st.run_batch(seq, 5)                                                       # at a boundary: before the first task of the frame
    assert seq.log == [] and st.hit["task"] == 0 and not st.mid_frame


def test_a_condition_before_a_task_reads_its_inputs():
    tasks, seq, st, _, _ = make()
    tasks[1].sockets[0].direction = "IN"
    st.finish_frame(seq)
    st.set_breakpoints([{"task": 1, "when": "before", "condition": "x[0] == 5"}])      # B.in = [5, 6]: the input is the default x
    st.run_batch(seq, 3)
    assert st.hit["task"] == 1 and st.hit["when"] == "before"
    st.set_breakpoints([{"task": 1, "when": "after", "condition": "x[0] == 7"}])       # after: the output [7, 8]
    st.hit = None
    st.run_batch(seq, 3)
    assert st.hit["task"] == 1 and st.hit["when"] == "after" and seq.log[-1] == "B"
    with pytest.raises(ValueError, match="when"):
        st.set_breakpoints([{"task": 1, "when": "during"}])


def test_workspace_flags_status_sockets_taps_and_reads_forward_sockets(monkeypatch):
    import spulse.stepper as debug_module

    tasks, seq, st, states, _ = make()
    tasks[0].sockets.append(Socket("status", [0]))
    tasks[2].sockets.append(Socket("out", [1, 2]))
    tasks[1].sockets[1].direction = "directions.FWD"                       # a forward socket owns data like an output
    monkeypatch.setattr(debug_module, "created_taps", lambda: [type("T", (), {"module": tasks[2].module})()])   # C is a tap's task
    st.step_task(seq)
    st.publish(True)
    ws = {(w["task"], w["name"]): w for w in states[-1]["workspace"]}
    assert ws[(0, "status")]["status"] is True and ws[(0, "out")]["status"] is False
    assert ws[(1, "out")]["dir"] == "fwd" and ws[(1, "out")]["min"] == 7.0
    assert all(w["tap"] for w in states[-1]["workspace"] if w["task"] == 2) and not ws[(0, "out")]["tap"]


# --- the tasks of the taps are not steps ------------------------------------------------------------

def test_stepping_skips_the_tasks_of_the_taps(monkeypatch):
    import spulse.stepper as debug_module

    tasks = [Task("A", [Socket("out", [1, 2])]), Task("tapA", [Socket("in", [1, 2])]), Task("B", [Socket("out", [3, 4])]), Task("C")]
    seq = Sequence(tasks)
    states = []
    st = Stepper(tasks, states.append, lambda v, iq: None)
    monkeypatch.setattr(debug_module, "created_taps", lambda: [type("T", (), {"module": tasks[1].module})()])
    st.step_task(seq)                                                     # A
    assert seq.log == ["A"] and st.state(True)["last"] == 0 and st.state(True)["next"] == 2   # the tap is not "next": B is
    st.step_task(seq)                                                     # the tap runs on the way, then B: one step
    assert seq.log == ["A", "tapA", "B"] and st.state(True)["last"] == 2 and st.state(True)["next"] == 3
    st.step_task(seq); st.step_task(seq)                                  # C, then the next frame's A across the boundary
    assert seq.log == ["A", "tapA", "B", "C", "A"] and st.state(True)["last"] == 0
    # a tap that ends a frame: the position shows the task it observes
    tasks2 = [Task("A", [Socket("out", [1])]), Task("tapA", [Socket("in", [1])])]
    seq2, st2 = Sequence(tasks2), Stepper(tasks2, lambda s: None, lambda v, iq: None)
    monkeypatch.setattr(debug_module, "created_taps", lambda: [type("T", (), {"module": tasks2[1].module})()])
    st2.step_task(seq2); st2.step_task(seq2)
    assert st2.state(True)["last"] == 0 and st2.inspected() == 0          # "ran A", not "ran the tap"


def test_a_breakpoint_before_a_task_ignores_the_taps_between(monkeypatch):
    import spulse.stepper as debug_module

    tasks = [Task("A", [Socket("out", [1, 2])]), Task("tapA", [Socket("in", [1, 2])]), Task("B", [Socket("in", [3, 4])])]
    seq, st = Sequence(tasks), Stepper(tasks, lambda s: None, lambda v, iq: None)
    monkeypatch.setattr(debug_module, "created_taps", lambda: [type("T", (), {"module": tasks[1].module})()])
    st.finish_frame(seq)
    seq.log.clear()
    st.set_breakpoints([{"task": 2, "when": "before"}])
    st.step_task(seq)                                                     # A
    st.step_task(seq)                                                     # the tap runs, then the stop before B
    assert seq.log == ["A", "tapA"] and st.hit["task"] == 2 and st.state(True)["next"] == 2


# --- the hidden tasks of the control flow blocks are not steps either ---------------------------------

def test_stepping_skips_the_switcher_tasks_drawn_as_blocks():
    tasks = [Task("src"), Task("select"), Task("body"), Task("commute"), Task("sink")]
    seq = Sequence(tasks)
    st = Stepper(tasks, lambda s: None, lambda v, iq: None)
    st.structure_hidden = {1, 3}                                           # select and commute: a for block around "body"
    st.step_task(seq)                                                      # src
    assert seq.log == ["src"] and st.state(True)["next"] == 2             # the next visible task is the body, not select
    st.step_task(seq)                                                      # select runs on the way, then the body
    assert seq.log == ["src", "select", "body"] and st.state(True)["last"] == 2 and st.state(True)["next"] == 4
    st.step_task(seq)                                                      # commute on the way, then the sink
    assert seq.log == ["src", "select", "body", "commute", "sink"]


def test_with_the_blocks_off_every_task_is_a_step():
    tasks = [Task("src"), Task("select"), Task("body")]
    seq = Sequence(tasks)
    st = Stepper(tasks, lambda s: None, lambda v, iq: None)
    st.structure_hidden = {1}
    st.show_structures = False                                             # the graph shows the plain view
    st.step_task(seq); st.step_task(seq)
    assert seq.log == ["src", "select"] and st.state(True)["last"] == 1


# --- the debug console ---------------------------------------------------------------------------

def test_console_reads_the_sockets_of_the_inspected_task_on_the_loop_thread():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    try:
        run.set_state(PAUSED)
        time.sleep(0.05)
        run.request_step(STEP_TASK)
        assert wait_for(lambda: states[-1]["last"] is not None and states[-1]["paused"])
        out = run.evaluate("x.tolist()")
        assert out["error"] is None and out["type"] == "list"
        assert out["result"] in ("[1.0, 2.0, 3.0, 4.0]", "[7.0, 8.0]", "[]")      # the output of the task that ran last
        assert run.evaluate("float(sock('A', 'out').sum())")["result"] == "10.0"
        assert run.evaluate("sock(1, 0).tolist()")["result"] == "[5.0, 6.0]"
        assert "no socket" in run.evaluate("sock('B', 'nope')")["error"]
    finally:
        loop.end()


def test_console_keeps_what_is_assigned_and_reports_errors():
    tasks, seq, st, states, shots, run, loop = setup_loop()
    try:
        run.set_state(PAUSED)
        time.sleep(0.05)
        assert run.evaluate("a = sock('A', 0) * 2")["error"] is None
        assert run.evaluate("a.max()")["result"] == "8.0"
        assert run.evaluate("1 +")["error"].startswith("SyntaxError")
        assert run.evaluate("1 / 0")["error"].startswith("ZeroDivisionError")
        assert run.evaluate("")["result"] == ""
        assert len(run.evaluate("np.arange(100000)")["result"]) < 8100            # a result stays bounded
    finally:
        loop.end()


def test_console_refuses_when_nobody_can_answer():
    run = RunControl(stepper=Stepper([], lambda s: None, lambda v, iq: None))
    run.set_state(STOPPED)
    with pytest.raises(ValueError, match="stopped"):
        run.evaluate("1")
    with pytest.raises(ValueError, match="debug mode"):
        RunControl().evaluate("1")
    running = RunControl(stepper=Stepper([], lambda s: None, lambda v, iq: None))
    with pytest.raises(ValueError, match="gate"):
        running.evaluate("1", timeout=0.1)                                       # no loop calls gate()


def test_a_step_is_possible_when_the_sequence_starts_paused():
    """No batch ever ran, so the loop was never seen calling exec: the first step must still be accepted."""
    tasks, seq, st, states, shots = make()
    run = RunControl(stepper=st, paused=True)
    loop = Loop(run, seq, True)
    try:
        assert wait_for(lambda: states and states[-1]["paused"])
        assert seq.frames == 0
        run.request_step(STEP_TASK)
        assert wait_for(lambda: seq.log == ["A"])
    finally:
        loop.end()
