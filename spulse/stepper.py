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

import math
import time

import numpy as np

from . import frames
from .breakpoints import Breakpoint
from .tap import created_taps

MAX_ELMTS = 65536   # values kept of the inspected socket (a frame of the protocol stays small)
HEAD_ELMTS = 4              # values of a socket shown on the links of the graph ("head" of the workspace)
CONSOLE_CHARS = 8000        # characters of a console result
STATS_MAX_ELMTS = 1 << 20   # a socket bigger than this is listed in the workspace without min and max


def _plain(v):
    """A value of a socket as a JSON number: an integer stays one, a float keeps 4 significant digits, a non-finite one is None."""
    if isinstance(v, (np.integer, int)):
        return int(v)
    v = float(v)
    return float(f"{v:.4g}") if math.isfinite(v) else None


class Stepper:
    def __init__(self, tasks, publish_state, publish_frames):
        """``tasks``: the tasks of the sequence, in the order of the graph ids.
        ``publish_state(dict)`` and ``publish_frames(vector_bytes, complex_bytes_or_None)`` tell the pages."""
        self.tasks = tasks
        self._publish_state = publish_state
        self._publish_frames = publish_frames
        self.order = list(range(len(tasks)))   # tasks in the order of their first run in a frame, learned at the first frame boundary
        self._trace = list(self.order)          # every task run by a frame, in order: a loop makes a task appear several times
        self._pos = 0                           # position in ``_trace`` of the task that runs next
        self._frame_tasks = []
        self.in_debugger = False                # the loop waits in a Python debugger (a breakpoint in the code of a task), see debugger.py
        self.frame = 0                          # frames completed
        self.steps = 0                          # tasks run by steps: a loop can come back to the same position, this still changes
        self.last = None                        # index of the task that ran last
        self.selected_task = -1                 # task whose sockets are copied: -1 is the one that ran last
        self.selected_socket = 0
        self.error = None
        self.can_step = False
        self._seq_no = 0
        self._published_at = 0.0
        self.breakpoints = []                   # list of Breakpoint, replaced as a whole (never changed in place)
        self._hidden = None                     # tap tasks, see hidden()
        self.structure_hidden = set()           # Switcher / Iterator tasks that the graph draws as blocks (spulse/structures.py)
        self.show_structures = True             # the graph shows those blocks: then a step does not stop on their tasks
        self._prechecked = None                 # task whose "before" breakpoints were looked at since the last task ran
        self.order_known = False                # the order of a frame is known after the first frame boundary
        self.hit = None                         # the breakpoint that stopped the sequence: {id, task, error}
        self._workspace = None                  # every socket of the sequence, see workspace()
        self._console = {}                      # names assigned in the debug console, see evaluate()

    def restart(self):
        """The sequence starts again from its first frame."""
        self.frame = 0
        self.last = None
        self._pos = 0
        self.hit = None
        self.error = None
        self._prechecked = None

    # --- position ---------------------------------------------------------------------------------

    def index(self, task):
        return next((i for i, t in enumerate(self.tasks) if t is task), None)

    @property
    def next(self):
        """Index of the task that the next step runs."""
        if self.last is None or self._pos >= len(self._trace):
            return self._trace[0]
        return self._trace[self._pos]

    def hidden(self):
        """Indices of the tasks the pages do not show: the ones SPUlse inserted to observe sockets (taps and probes) and,
        while the graph draws loops and conditions as blocks, their Switcher and Iterator tasks. They run with their
        neighbours: a step does not stop on them and the pages do not name them."""
        if self._hidden is None:
            modules = [t.module for t in created_taps()]
            self._hidden = {i for i, t in enumerate(self.tasks) if any(m is t.module for m in modules)}
        return self._hidden | self.structure_hidden if self.show_structures else self._hidden

    def visible(self, idx, direction):
        """The task to show for position ``idx``: itself, or, if it is a tap task, the nearest one before it (``direction``
        -1: the task it observes) or after it (+1, wrapping to the first task of the next frame)."""
        hid = self.hidden()
        if idx is None or idx not in hid or idx not in self.order:
            return idx
        k = self.order.index(idx)
        while 0 <= k < len(self.order) and self.order[k] in hid:
            k += direction
        if 0 <= k < len(self.order):
            return self.order[k]
        if direction > 0:   # only hidden tasks remain until the end of the frame: the next frame starts with the first one
            return next((i for i in self.order if i not in hid), idx)
        return idx

    @property
    def mid_frame(self):
        return self.last is not None and 0 < self._pos < len(self._trace)

    def _note(self, task):
        idx = self.index(task)
        self.last = idx
        self.steps += 1
        if self._pos >= len(self._trace):   # after a batch of frames at full speed: this task starts a new frame
            self._pos = 0
        if self._pos < len(self._trace) and self._trace[self._pos] == idx:
            self._pos += 1
        elif idx in self._trace[self._pos:]:   # the frame took another path (a loop ran fewer times): resynchronise
            self._pos = self._trace.index(idx, self._pos) + 1
        else:
            self._pos += 1
        self._frame_tasks.append(idx)

    def _stop_at(self, idx, bps):
        """The first breakpoint of ``bps`` on task ``idx`` whose condition holds becomes ``self.hit``."""
        for bp in bps:
            if bp.task == idx and bp.check(self.tasks[idx], self.frame):
                self.hit = {"id": bp.id, "task": idx, "when": bp.when, "error": bp.error, "condition": bp.condition}
                return True
        return False

    def _after(self, task):
        """A task has run: note it, then see whether a breakpoint after it stops the sequence. Returns True when it does."""
        self._note(task)
        self._prechecked = None
        return self._stop_at(self.last, [b for b in self.breakpoints if b.when == "after"])

    def _before(self, idx):
        """About to run task ``idx`` (the one that comes next): does a breakpoint before it stop the sequence? Looked at once
        per task: after the stop, or after the frame boundary, the same task is not looked at again. Only once the order
        of a frame is known (after its first boundary), before that the next task is a guess."""
        if self._prechecked == idx or not self.order_known:
            return False
        self._prechecked = idx
        return self._stop_at(idx, [b for b in self.breakpoints if b.when == "before"])

    def _end_frame(self):
        self.frame += 1
        if self._frame_tasks and None not in self._frame_tasks:
            self._trace = self._frame_tasks   # the sequence of tasks StreamPU really runs, loops unrolled
            self.order = list(dict.fromkeys(self._trace))
            self.order_known = True
        self._frame_tasks = []
        self._pos = 0

    # --- steps ------------------------------------------------------------------------------------

    def step_task(self, seq):
        """Run one task (the tasks of the taps run on the way: they are not a step of their own)."""
        self.hit = None
        hid = self.hidden()
        for _ in range(len(self._trace) + 3):
            nxt = self.next
            if nxt not in hid and self._before(nxt):
                return
            task = seq.exec_step()
            if task is None:                 # the frame boundary: nothing ran, the next frame starts
                self._end_frame()
                continue
            if self._after(task) or self.last not in hid:
                return

    def finish_frame(self, seq):
        """Run until the end of the frame; from a frame boundary, run the whole next frame."""
        started = False
        self.hit = None
        for _ in range(2 * len(self._trace) + 10):
            if self._before(self.next):
                return
            task = seq.exec_step()
            if task is None:
                self._end_frame()
                if started:
                    return
                continue
            started = True
            if self._after(task):
                return

    def run_frames(self, seq, n):
        """Finish the current frame by steps (so that the position stays right), then run ``n`` frames at full speed."""
        self.hit = None
        if self.mid_frame:
            self.finish_frame(seq)
            if self.hit:
                return
        self._prechecked = None
        if any(b.enabled for b in self.breakpoints):   # a breakpoint needs to see every task: step instead of running a batch
            for _ in range(n):
                self.finish_frame(seq)
                if self.hit:
                    return
            return
        seq.exec_n_times(n)
        self.frame += n
        self.last = self._trace[-1]
        self._pos = len(self._trace)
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

    def workspace(self):
        """Every socket of every task, like the variables of a MATLAB workspace: where it is, its type and size and,
        for the sockets that own a buffer (outputs and forwards), the min and max of the values they hold. ``status`` marks
        the return code of a task and ``tap`` the tasks SPUlse inserted to observe a socket (the pages hide both). Min and max are
        refreshed by ``refresh_workspace`` (a step), not here: this returns what the last step saw."""
        if self._workspace is None:
            self._workspace = []
            taps = [t.module for t in created_taps()]
            for i, task in enumerate(self.tasks):
                is_tap = any(m is task.module for m in taps)   # the task SPUlse inserted to observe a socket
                for k, s in enumerate(task.sockets):
                    direction = str(s.direction).split(".")[-1].lower()   # in, out or fwd
                    self._workspace.append({"task": i, "index": k, "name": s.name, "dir": direction,
                                            "dtype": s.dtype.name, "elmts": s.n_elmts, "min": None, "max": None, "head": None,
                                            "status": s.name == "status", "tap": is_tap})
        return self._workspace

    def refresh_workspace(self):
        """Read min and max of the output sockets. Runs on the thread of the loop, with the sequence not running."""
        for item in self.workspace():
            if item["dir"] not in ("out", "fwd"):
                continue
            try:   # the first values, even of a socket too big for min and max
                a = np.array(self.tasks[item["task"]].sockets[item["index"]], copy=False).reshape(-1)
                item["head"] = [_plain(v) for v in a[:HEAD_ELMTS]]
            except Exception:
                item["head"] = None
            if item["elmts"] > STATS_MAX_ELMTS:
                continue
            try:
                lo, hi = float(a.min()), float(a.max())
                item["min"] = lo if math.isfinite(lo) else None
                item["max"] = hi if math.isfinite(hi) else None
            except Exception:   # empty or not numeric
                item["min"] = item["max"] = None

    def evaluate(self, text):
        """Run a line of Python typed in a debug console and return ``{"result", "type", "error"}`` (strings or ``None``).

        Runs on the thread of the loop, with the sequence not executing, so the sockets can be read. Names:
          ``x``, ``z``, ``s``  as in a breakpoint condition, for the inspected task (see spulse/breakpoints.py)
          ``sock(task, socket=0)``  a copy of any socket, as a flat array: the task is an index or ``"Module.task"``,
                                    the socket an index or its name
          ``frame``, ``task`` (index of the inspected task), ``np``
        What is assigned stays for the next lines of the same session (``a = x * 2`` then ``a.max()``). Copies are made
        only for the names the line uses. The console is local to the machine (see ``/api/eval``): it runs any Python."""
        text = (text or "").strip()
        if not text:
            return {"result": "", "type": None, "error": None}
        if len(text) > 4000:
            return {"result": None, "type": None, "error": "line too long (4000 characters at most)"}
        ns = self._console
        ns.update(np=np, frame=self.frame, task=self.inspected())
        try:
            try:
                code, is_expr = compile(text, "<console>", "eval"), True
            except SyntaxError:
                code, is_expr = compile(text, "<console>", "exec"), False
            used = set(code.co_names)
            idx = ns["task"]
            if idx is not None and used & {"x", "z", "s"}:
                socks = [np.array(s, copy=False).reshape(-1).copy() for s in self.tasks[idx].sockets]
                k = min(max(0, self.selected_socket), len(socks) - 1)   # the socket the pages show
                ns["s"], ns["x"] = socks, (socks[k] if socks else np.zeros(0))
                m = ns["x"].size - ns["x"].size % 2
                ns["z"] = ns["x"][0:m:2] + 1j * ns["x"][1:m:2]
            ns["sock"] = self._sock
            value = eval(code, ns) if is_expr else exec(code, ns)   # noqa: S307  (a local console: any Python is intended)
        except Exception as e:
            return {"result": None, "type": None, "error": f"{type(e).__name__}: {e}"}
        if value is None:
            return {"result": "", "type": None, "error": None}
        with np.printoptions(threshold=64, edgeitems=4, precision=6, linewidth=100):
            text = str(value) if isinstance(value, np.generic) else repr(value)
        return {"result": text[:CONSOLE_CHARS] + ("..." if len(text) > CONSOLE_CHARS else ""), "type": type(value).__name__, "error": None}

    def _sock(self, task, socket=0):
        """``sock(task, socket)`` of the console: a flat copy of a socket."""
        t = self.tasks[self.task_index(task)]
        k = socket if isinstance(socket, int) else next((i for i, s in enumerate(t.sockets) if s.name == socket), None)
        if k is None:
            raise KeyError(f"task {t.name} has no socket {socket!r}: " + ", ".join(s.name for s in t.sockets))
        return np.array(t.sockets[k], copy=False).reshape(-1).copy()

    def set_breakpoints(self, items):
        """Replace the breakpoints by ``items`` (dicts with ``task``, and ``socket``, ``condition``, ``enabled``, ``id``).
        The counters of a breakpoint that keeps its id are kept. Raises ``ValueError`` before changing anything."""
        old = {b.id: b for b in self.breakpoints}
        new, used = [], set()
        for it in items:
            task = int(it["task"])
            if not 0 <= task < len(self.tasks):
                raise ValueError(f"no task {task}")
            bid = it.get("id")
            if bid is None or int(bid) in used:
                bid = max([b.id for b in old.values()] + list(used) + [0]) + 1
            used.add(int(bid))
            bp = Breakpoint(bid, task, it.get("condition", ""), it.get("socket"), it.get("enabled", True), it.get("when", "after"))
            prev = old.get(bp.id)
            if prev is not None and (prev.task, prev.condition, prev.socket, prev.when) == (bp.task, bp.condition, bp.socket, bp.when):
                bp.hits, bp.evals, bp.seconds = prev.hits, prev.evals, prev.seconds
            new.append(bp)
        self.breakpoints = new

    def task_index(self, task):
        """Index of a task given as an index, a ``Task`` or a name (it must be unique)."""
        if isinstance(task, int):
            return task
        i = self.index(task)
        if i is not None:
            return i
        found = [k for k, t in enumerate(self.tasks) if t.name == task or f"{t.module.name}.{t.name}" == task]
        if len(found) != 1:
            raise ValueError(f"task {task!r}: {'no such task' if not found else 'several tasks have this name, use the Task or its index'}")
        return found[0]

    def inspected(self):
        """The task whose sockets are copied: the chosen one, else the one a breakpoint stopped before, else the last that ran."""
        if self.selected_task >= 0:
            return self.selected_task
        if self.hit and self.hit.get("when") == "before":
            return self.hit["task"]
        return self.visible(self.last, -1)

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
            "paused": paused, "can_step": self.can_step, "frame": self.frame, "steps": self.steps,
            "last": self.visible(self.last, -1), "next": self.visible(self.next, 1), "mid_frame": self.mid_frame,
            "selected": {"task": self.selected_task, "socket": self.selected_socket, "inspected": idx},
            "sockets": self.sockets_of(idx) if idx is not None else [],
            "workspace": self.workspace(),
            "breakpoints": [b.to_dict() for b in self.breakpoints], "hit": self.hit,
            "error": self.error, "debugger": self.in_debugger,
        }

    def publish_state(self, paused):
        """Send the state without touching the sockets (callable from a thread that is not the loop's)."""
        self._publish_state(self.state(paused))

    def publish(self, paused, force=True):
        """Send the state; while running it is throttled (a batch is much shorter than what a page can follow)."""
        now = time.monotonic()
        if not force and now - self._published_at < 0.25:
            return
        self._published_at = now
        if paused:
            self.refresh_workspace()
        self._publish_state(self.state(paused))
