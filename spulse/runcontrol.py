"""Start, pause, stop and statistics reset of a sequence, driven by the loop that runs it.

StreamPU has no way to pause or stop a sequence from outside: ``exec_n_times`` runs its batch
to the end. The script's loop therefore asks SPUlse before every batch::

    run = monitor.add_run_control()
    while run.gate():
        seq.exec_n_times(1000)

``gate()`` blocks while the sequence is paused, returns ``False`` once it is stopped, and
carries out a requested statistics reset between two batches, on the thread that runs the
sequence (the counters of a task must not be reset while it executes). A request is thus
applied at the next batch boundary: the smaller the batch, the quicker the reaction.

A pipeline (``spulse/pipeline.py``) has no batch: ``exec_pipeline`` runs it with a stop condition that StreamPU calls
after each frame of its last stage, and that condition plays the part of ``gate``.
"""

import threading
import time

STOPPED, RUNNING, PAUSED = 0, 1, 2
STEP_TASK, STEP_FRAME, STEP_N = 1, 2, 3   # the values of control:debug_step
NAMES = {STOPPED: "stopped", RUNNING: "running", PAUSED: "paused"}


class RunControl:
    def __init__(self, reset=None, sync=None, stepper=None, paused=False, restart=None):
        """``reset()`` zeroes the statistics (called from ``gate``); ``sync(state)`` tells the
        pages about a state the script itself chose (``stop``); ``stepper`` (``spulse.stepper.Stepper``)
        enables the debug mode: stepping while paused, see ``exec``; ``paused``: start paused, so that no frame
        runs before someone presses play. ``restart()`` makes the sequence startable again (see ``wait_restart``):
        when given, a stopped sequence is not final, its loop waits for a new state instead of ending."""
        self._reset = reset
        self._restart = restart
        self._closed = False
        self._quit = False         # the process is asked to end (``request_quit``), see ``SPUlse.wait``
        self._sync = sync or (lambda state: None)
        self._stepper = stepper
        self._step = None          # (kind, count) asked by a page, waiting for the loop
        self._granted = None       # the step that ``gate`` let through, to be run by ``exec``
        self._capture_pending = False
        self._evals = []           # lines of the debug console waiting for the loop, see ``evaluate``
        self._exec_used = False
        self._cond = threading.Condition()
        self._state = PAUSED if paused else RUNNING   # paused: the loop waits in gate() until a page (or the script) resumes it
        self._reset_pending = False
        self.gate_calls = 0
        self.loop_thread = None    # the thread that runs the sequence (the one a Python debugger stops at a breakpoint), set by exec
        self.no_debug = None       # why there is no debug mode, when it is known (a pipeline): said instead of "not enabled"

    @property
    def state(self):
        return self._state

    @property
    def state_name(self):
        return NAMES[self._state]

    def gate(self):
        """Call before every batch: ``False`` means stop the loop."""
        with self._cond:
            self.gate_calls += 1
            if self._granted is not None:   # a step was let through and the loop did not run it
                self._granted = None
                self._stepper.error = "the loop does not call run.exec(seq, n): stepping is not available"
                self._stepper.can_step = False
            while True:
                if self._reset_pending:
                    self._reset_pending = False
                    if self._reset is not None:
                        self._reset()
                if self._stepper is not None and self._capture_pending:
                    self._capture_pending = False
                    self._stepper.capture()           # on this thread: nothing executes while the loop waits here
                    self._stepper.publish(self._state == PAUSED)
                self._run_evals()
                if self._state == STOPPED:
                    return False
                if self._state == PAUSED and self._step is not None:   # one step, then paused again
                    self._granted, self._step = self._step, None
                    return True
                if self._state == RUNNING:
                    return True
                if self._stepper is not None:
                    self._stepper.publish(True)
                self._cond.wait()  # paused: woken by a new state, a reset request, a step or a new selection

    def _run_evals(self):
        """Answer the console lines that wait (called from ``gate``, with the lock held, the sequence not executing)."""
        while self._evals:
            req = self._evals.pop(0)
            try:
                req["out"] = self._stepper.evaluate(req["text"])
            finally:
                req["done"].set()

    def evaluate(self, text, timeout=5.0):
        """Run a line of the debug console on the thread of the loop (the sockets can only be read there) and return its
        answer, see ``Stepper.evaluate``. Paused, the answer is immediate; running, it comes at the next batch boundary.
        Callable from any thread; raises ``ValueError`` when nobody can answer."""
        if self._stepper is None:
            raise ValueError(self.no_debug or "debug mode is not enabled")
        req = {"text": text, "done": threading.Event(), "out": None}
        with self._cond:
            if self._state == STOPPED:
                raise ValueError("the sequence is stopped")
            self._evals.append(req)
            self._cond.notify_all()
        if not req["done"].wait(timeout):
            with self._cond:
                if req in self._evals:
                    self._evals.remove(req)
            raise ValueError("the loop did not answer: it is not at a gate (a batch is running, or the loop does not call run.gate())")
        return req["out"]

    @property
    def restartable(self):
        return self._restart is not None and not self._closed and not self._quit

    @property
    def quit_requested(self):
        return self._quit

    def request_quit(self):
        """Ask the whole program to end (the second press of the square on the page): the sequence stops for good, a loop that
        waits in ``wait_restart`` is released, and ``SPUlse.wait`` returns. A script that runs its own loop sees ``gate()``
        return ``False`` and ``quit_requested`` become true."""
        with self._cond:
            self._quit = True
            changed = self._state != STOPPED
            self._state = STOPPED
            self._cond.notify_all()
        if changed:
            self._sync(STOPPED)

    def set_state(self, state):
        """Change the state (``RUNNING``, ``PAUSED`` or ``STOPPED``). Stopping is final unless the run control is
        restartable (``restart`` given): then ``RUNNING`` or ``PAUSED`` start it again, see ``wait_restart``."""
        state = int(state)
        if state not in NAMES:
            raise ValueError(f"unknown state {state}")
        with self._cond:
            if self._state == STOPPED and state != STOPPED and not self.restartable:
                raise ValueError("the sequence is stopped")
            self._state = state
            self._cond.notify_all()
        return state

    def wait_restart(self):
        """For the loop that owns the sequence, once ``gate`` returned ``False``: block until a page (or the script) asks for
        ``RUNNING`` or ``PAUSED`` again, then run ``restart()`` (reset of every task and module) on this thread and return
        ``True``. Returns ``False`` when the run control is not restartable or is ``close``d: the loop must end."""
        with self._cond:
            while self._state == STOPPED and self.restartable:
                self._cond.wait()
            if self._state == STOPPED or not self.restartable:
                return False
            self._reset_pending = False
            self._step = self._granted = None
        self._restart()
        return True

    def close(self):
        """Make the stop final and release a loop that waits in ``wait_restart``."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def exec(self, seq, n=1):
        """Run the sequence: call this instead of ``seq.exec_n_times(n)`` in the loop, after ``gate()``.

        Running, it runs ``n`` frames. In debug mode, while paused, it runs the step a page asked for: one task,
        the rest of the frame, or a number of frames (see ``request_step``).
        """
        self._exec_used = True
        self.loop_thread = threading.current_thread()
        if self._stepper is None:
            seq.exec_n_times(n)
            return
        self._stepper.can_step = True
        grant, self._granted = self._granted, None
        if grant is None:
            self._stepper.run_batch(seq, n)
            if self._stepper.hit:
                self._break()
            else:
                self._stepper.publish(False, force=False)
            return
        kind, count = grant
        try:
            if kind == STEP_TASK:
                self._stepper.step_task(seq)
            elif kind == STEP_FRAME:
                self._stepper.finish_frame(seq)
            else:
                self._stepper.run_frames(seq, max(1, int(count)))
            self._stepper.error = None
            self._stepper.capture()
        finally:
            self._stepper.publish(True)

    def exec_pipeline(self, pipeline, sleep=0.0):
        """Run a pipeline (``spulse.pipeline.PipelineView``) until it is stopped or done: call this after a ``gate()`` that
        returned ``True``, instead of ``exec``. Returns once the pipeline has stopped (state ``STOPPED``, or a source is done).

        StreamPU calls the stop condition after each frame of the last stage, on its thread(s). The condition applies a
        requested reset of the statistics (the other stages may be running then: the counters are approximate), waits
        while the pipeline is paused (the last stage stops, the other ones once their buffers are full), returns ``True``
        once it is stopped, and sleeps ``sleep`` seconds between frames.
        """
        self._exec_used = True
        self.loop_thread = threading.current_thread()

        def stop():
            with self._cond:
                while True:
                    if self._reset_pending:
                        self._reset_pending = False
                        if self._reset is not None:
                            self._reset()
                    if self._state == STOPPED:
                        return True
                    if self._state == RUNNING:
                        break
                    self._cond.wait()
            if sleep:
                time.sleep(sleep)
            return False

        pipeline.exec(stop)

    def _break(self):
        """A breakpoint stopped the sequence while it ran: pause it where it is and tell the pages (on the thread of the loop)."""
        with self._cond:
            if self._state == RUNNING:
                self._state = PAUSED
        self._sync(PAUSED)
        self._stepper.error = None
        self._stepper.capture()
        self._stepper.publish(True)

    def set_breakpoints(self, items):
        """Replace the breakpoints (see ``Stepper.set_breakpoints``) and tell the pages. Callable from any thread."""
        if self._stepper is None:
            raise ValueError(self.no_debug or "debug mode is not enabled")
        self._stepper.set_breakpoints(items)
        self._stepper.publish_state(self._state == PAUSED)

    def add_breakpoint(self, task, condition="", socket=None, enabled=True, when="after"):
        """Add a breakpoint on a task (its index, its ``Task``, or its name) and return its id. ``when``: ``"after"`` the task
        has run (default) or ``"before"`` it runs. ``condition``: see ``spulse/breakpoints.py``; empty, it stops every time."""
        if self._stepper is None:
            raise ValueError(self.no_debug or "debug mode is not enabled")
        idx = self._stepper.task_index(task)
        items = [b.to_dict() for b in self._stepper.breakpoints]
        items.append({"task": idx, "condition": condition, "socket": socket, "enabled": enabled, "when": when})
        self.set_breakpoints(items)
        return self._stepper.breakpoints[-1].id

    def request_step(self, kind, count=1):
        """Ask for a step (``STEP_TASK``, ``STEP_FRAME`` or ``STEP_N`` frames); only while paused, taken at the next ``gate``."""
        kind = int(kind)
        if self._stepper is None:
            raise ValueError(self.no_debug or "debug stepping is not enabled")
        if kind not in (STEP_TASK, STEP_FRAME, STEP_N):
            raise ValueError(f"unknown step {kind}")
        with self._cond:
            if self._state != PAUSED:
                raise ValueError("pause the sequence before stepping")
            if not self._exec_used and self.gate_calls > 1:   # paused at start, the loop is still in its first gate: it cannot be judged yet
                raise ValueError("the loop does not call run.exec(seq, n): stepping is not available")
            self._step = (kind, count)
            self._cond.notify_all()

    def set_selection(self, task=None, socket=None):
        """Choose the task (-1: the one that ran last) and the socket whose data are sent to the pages."""
        if self._stepper is None:
            raise ValueError(self.no_debug or "debug stepping is not enabled")
        with self._cond:
            if task is not None:
                self._stepper.selected_task = int(task)
            if socket is not None:
                self._stepper.selected_socket = int(socket)
            self._capture_pending = True
            self._cond.notify_all()

    def stop(self):
        """Stop from the script itself (the pages use ``set_state`` through their control)."""
        self.set_state(STOPPED)
        self._sync(STOPPED)

    def request_reset(self):
        """Ask for a statistics reset at the next gate."""
        with self._cond:
            if self._state == STOPPED:
                raise ValueError("the sequence is stopped")
            self._reset_pending = True
            self._cond.notify_all()
