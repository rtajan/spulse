"""Debug mode: run the sequence task by task and look at the data of the task that just ran.

StreamPU runs a sequence one task at a time with ``Sequence.exec_step()``: it executes the next task and
returns it, then returns ``None`` at the end of the frame (a step that does nothing: the frame boundary) before
the next frame begins. The ``Stepper`` below drives that, keeps the position, and copies the sockets of the
task that ran. Everything here runs on the thread that runs the sequence (the loop calling
``RunControl.exec``): the buffers of the sockets are read by the thread that just executed the task, never
by another one, and nothing runs while the sequence waits in ``RunControl.gate``.

Costs, measured: about 0.4 us per Python call to ``exec_step``, i.e. 12.3 us per frame instead of 9.8 for
``exec_n_times`` on a 5-task chain. It is a mode for tuning, not for production.
"""

import time

import numpy as np

from . import frames

MAX_ELMTS = 65536   # values kept of the inspected socket (a frame of the protocol stays small)


class Stepper:
    def __init__(self, tasks, publish_state, publish_frames):
        """``tasks``: the tasks of the sequence, in the order of the graph ids.
        ``publish_state(dict)`` and ``publish_frames(vector_bytes, complex_bytes_or_None)`` tell the pages."""
        self.tasks = tasks
        self._publish_state = publish_state
        self._publish_frames = publish_frames
        self.order = list(range(len(tasks)))   # order in which a frame runs its tasks, learned at the first frame boundary
        self._frame_tasks = []
        self.frame = 0                          # frames completed
        self.last = None                        # index of the task that ran last
        self.selected_task = -1                 # task whose sockets are copied: -1 is the one that ran last
        self.selected_socket = 0
        self.error = None
        self.can_step = False
        self._seq_no = 0
        self._published_at = 0.0

    # --- position ---------------------------------------------------------------------------------

    def index(self, task):
        return next((i for i, t in enumerate(self.tasks) if t is task), None)

    @property
    def next(self):
        """Index of the task that the next step runs."""
        if self.last is None or self.last == self.order[-1]:
            return self.order[0]
        return self.order[self.order.index(self.last) + 1] if self.last in self.order else self.order[0]

    @property
    def mid_frame(self):
        return self.last is not None and self.last != self.order[-1]

    def _note(self, task):
        idx = self.index(task)
        self.last = idx
        self._frame_tasks.append(idx)

    def _end_frame(self):
        self.frame += 1
        if self._frame_tasks and None not in self._frame_tasks:
            self.order = self._frame_tasks   # the order StreamPU really uses
        self._frame_tasks = []

    # --- steps ------------------------------------------------------------------------------------

    def step_task(self, seq):
        """Run one task."""
        task = seq.exec_step()
        if task is None:                 # the frame boundary: nothing ran, the next frame starts
            self._end_frame()
            task = seq.exec_step()
        if task is not None:
            self._note(task)

    def finish_frame(self, seq):
        """Run until the end of the frame; from a frame boundary, run the whole next frame."""
        started = False
        for _ in range(10 * len(self.tasks) + 10):
            task = seq.exec_step()
            if task is None:
                self._end_frame()
                if started:
                    return
                continue
            started = True
            self._note(task)

    def run_frames(self, seq, n):
        """Finish the current frame by steps (so that the position stays right), then run ``n`` frames at full speed."""
        if self.mid_frame:
            self.finish_frame(seq)
        seq.exec_n_times(n)
        self.frame += n
        self.last = self.order[-1]
        self._frame_tasks = []

    def run_batch(self, seq, n):
        """Free running (not stepping): same as ``run_frames``."""
        self.run_frames(seq, n)

    # --- data of the task that ran --------------------------------------------------------------------

    def sockets_of(self, idx):
        out = []
        for s in self.tasks[idx].sockets:
            direction = str(s.direction).split(".")[-1].lower()
            out.append({"name": s.name, "dir": direction, "dtype": s.dtype.name, "elmts": s.n_elmts})
        return out

    def inspected(self):
        return self.selected_task if self.selected_task >= 0 else self.last

    def capture(self):
        """Copy the selected socket of the inspected task and send it to the pages as a vector and as a complex vector."""
        idx = self.inspected()
        if idx is None:
            return
        socks = self.tasks[idx].sockets
        if not socks:
            return
        k = min(max(0, self.selected_socket), len(socks) - 1)
        try:
            flat = np.array(socks[k], copy=False).reshape(-1)[:MAX_ELMTS]
            data = flat.astype(np.float32)
        except Exception as e:   # a socket that is not numeric
            self.error = f"cannot read socket {socks[k].name}: {e}"
            return
        self.error = None
        self._seq_no += 1
        now = time.time()
        vec = frames.encode("debug:socket", frames.VECTOR, self._seq_no, self.frame, now, data)
        iq = None
        if data.size >= 2:
            even = data[: data.size - data.size % 2]
            iq = frames.encode("debug:socket_iq", frames.COMPLEX_VECTOR, self._seq_no, self.frame, now, even)
        self._publish_frames(vec, iq)

    # --- state for the pages ----------------------------------------------------------------------------

    def state(self, paused):
        idx = self.inspected()
        return {
            "paused": paused, "can_step": self.can_step, "frame": self.frame,
            "last": self.last, "next": self.next, "mid_frame": self.mid_frame,
            "selected": {"task": self.selected_task, "socket": self.selected_socket, "inspected": idx},
            "sockets": self.sockets_of(idx) if idx is not None else [],
            "error": self.error,
        }

    def publish(self, paused, force=True):
        """Send the state; while running it is throttled (a batch is much shorter than what a page can follow)."""
        now = time.monotonic()
        if not force and now - self._published_at < 0.25:
            return
        self._published_at = now
        self._publish_state(self.state(paused))
