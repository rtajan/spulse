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
"""

import threading

STOPPED, RUNNING, PAUSED = 0, 1, 2
NAMES = {STOPPED: "stopped", RUNNING: "running", PAUSED: "paused"}


class RunControl:
    def __init__(self, reset=None, sync=None):
        """``reset()`` zeroes the statistics (called from ``gate``); ``sync(state)`` tells the
        pages about a state the script itself chose (``stop``)."""
        self._reset = reset
        self._sync = sync or (lambda state: None)
        self._cond = threading.Condition()
        self._state = RUNNING
        self._reset_pending = False
        self.gate_calls = 0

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
            while True:
                if self._reset_pending:
                    self._reset_pending = False
                    if self._reset is not None:
                        self._reset()
                if self._state == STOPPED:
                    return False
                if self._state == RUNNING:
                    return True
                self._cond.wait()  # paused: woken by a new state or a reset request

    def set_state(self, state):
        """Change the state (``RUNNING``, ``PAUSED`` or ``STOPPED``); stopping is final."""
        state = int(state)
        if state not in NAMES:
            raise ValueError(f"unknown state {state}")
        with self._cond:
            if self._state == STOPPED and state != STOPPED:
                raise ValueError("the sequence is stopped")
            self._state = state
            self._cond.notify_all()
        return state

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
