"""Stepping logic (spulse/debug.py, spulse/runcontrol.py) on a fake sequence that behaves like StreamPU's:
``exec_step`` runs one task and returns it, then returns None at the end of the frame."""
import threading
import time

import numpy as np
import pytest

from spulse import frames
from spulse.debug import Stepper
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
