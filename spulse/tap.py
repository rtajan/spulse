"""Taps: copy a socket of the sequence so that widgets can show it.

StreamPU has no hook on tasks (see ``private/docs/progress/phase-2.md``). A tap is therefore a small
module inserted in the sequence, a ``Stateless`` with a Python codelet bound to the socket
(an output can feed several tasks). It runs on the thread that runs the sequence, right
after the task that produces the socket, so the data it reads are consistent: no other
thread ever reads the buffer of a socket.

Costs, measured by ``scripts/tap_prototype.py``: about 0.2 us per frame when it only counts,
about 2 us when it copies 8 KiB. The codelet needs the GIL on every frame.

A tap must be declared **before** the ``Sequence`` is built: a built sequence takes no
new task. It copies one frame out of ``every`` and only while someone watches it
(``enabled``): ``SequenceMonitor`` enables it as long as a page subscribes to its source.
"""

import re
import threading
import weakref
import time

import numpy as np

from . import frames
from .debugger import mark

_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


class TapBuffer:
    """Frames written by one thread (the sequence) and read by another, without lock.

    ``depth`` slots are written in turn; ``published`` counts the frames completed. A reader
    copies the slot of the latest frame, then checks that the writer did not come around to
    it in the meantime (``published`` moved by ``depth - 1`` or more): torn frames are dropped.

    The sequence writes in bursts (a batch of frames in a millisecond) and the reader can lose
    the GIL in the middle of its copy, so ``depth`` is large enough to cover a burst: a reader
    discards a frame only if the writer wrote ``depth - 1`` more frames while it copied.
    """

    def __init__(self, max_elmts, depth=32):
        self.max_elmts = max_elmts
        self.depth = depth
        self._slots = np.zeros((depth, max_elmts), dtype=np.float32)
        self._n = [0] * depth        # valid elements of each slot
        self._meta = [(0, 0.0)] * depth  # (frame index, capture time) of each slot
        self.published = 0
        self._taken = 0

    def write(self, flat, frame, now):
        """Copy ``flat`` (any numeric dtype, truncated to ``max_elmts``). Only the writer thread calls this."""
        n = min(flat.size, self.max_elmts)
        slot = self.published % self.depth
        np.copyto(self._slots[slot, :n], flat[:n], casting="unsafe")
        self._n[slot] = n
        self._meta[slot] = (frame, now)
        self.published += 1  # publishes the slot (a single store)

    def take(self):
        """The latest frame if it is new since the last call, as ``(frame, time, array)``; else ``None``."""
        for _ in range(3):
            pub = self.published
            if pub == self._taken:
                return None
            slot = (pub - 1) % self.depth
            n, meta = self._n[slot], self._meta[slot]
            data = self._slots[slot, :n].copy()
            if self.published - pub < self.depth - 1:  # the writer has not reached this slot again
                self._taken = pub
                return meta[0], meta[1], data
        return None


_created = []  # weak references to every Tap, in creation order: SequenceMonitor publishes those of its sequence


def created_taps():
    """The taps created so far and still alive, oldest first."""
    alive = [r() for r in _created]
    return [t for t in alive if t is not None]


class Tap:
    def __init__(self, socket, name, every=1, max_elmts=4096, complex=False, fps=20, auto=False):
        """Insert a tap on ``socket`` (an output socket of a task).

        ``every``: capture one frame out of ``every``. ``max_elmts``: elements kept per frame (for
        a complex vector, interleaved I and Q: two per sample). ``fps``: frames per second sent
        to the pages at most.
        """
        import streampu as spu

        if not _NAME.match(name):
            raise ValueError(f"tap name must match {_NAME.pattern}: {name!r}")
        if every < 1 or max_elmts < 1 or fps <= 0:
            raise ValueError("every and max_elmts must be >= 1 and fps > 0")
        n_frames = socket.task.module.n_frames
        if n_frames != 1:
            raise ValueError(f"taps support sockets of modules with n_frames == 1, this one has {n_frames}")
        if complex and socket.n_elmts % 2:
            raise ValueError("a complex tap needs an even number of elements (I and Q interleaved)")
        self.name = name
        self.auto = bool(auto)  # placed by probes="all": drawn dimmer in the graph until observed
        self.id = f"tap:{name}"
        self.kind = frames.COMPLEX_VECTOR if complex else frames.VECTOR
        self.every = every
        self.fps = fps
        self.dtype = socket.dtype.name
        self.elmts = socket.n_elmts  # per frame
        self.max_elmts = min(max_elmts, self.elmts)
        if complex:
            self.max_elmts -= self.max_elmts % 2
        self.enabled = False
        self._last_copy = 0.0  # time of the last copy: a probe copies no faster than the pages are fed
        self.calls = 0        # frames that went through the tap
        self.captured = 0     # frames copied
        self.buffer = TapBuffer(self.max_elmts)
        self.seq = 0          # frames published to the pages

        module = spu.Stateless()
        module.name = f"Tap {name}"
        task = module.create_task("observe")
        module.create_socket_in(task, "in", socket.n_elmts, socket.dtype)
        module.create_codelet(task, self._codelet)
        self.module, self.task = module, task
        self.source_task, self.source_socket = socket.task, socket.name  # where the tap is attached (for the graph)
        task(socket, auto_exec=False)  # bind: from now on the tap is part of the sequence
        _created.append(weakref.ref(self))

    @property
    def type(self):
        return "complex_vector" if self.kind == frames.COMPLEX_VECTOR else "vector"

    def describe(self):
        return {"name": self.name, "every": self.every, "fps": self.fps, "dtype": self.dtype,
                "elmts": self.max_elmts, "frame_elmts": self.elmts, "auto": self.auto}

    def _codelet(self, module, task, frame_id):
        # runs on the thread of the sequence, for every frame: keep it as short as possible
        self.calls += 1
        if self.enabled and (self.calls - 1) % self.every == 0:
            now = time.time()
            if self.auto and now - self._last_copy < 1.0 / self.fps:  # probes="all": copy at the rate of the pages
                return 0
            self._last_copy = now
            flat = np.array(task.sockets[0], copy=False).reshape(-1)
            self.buffer.write(flat, self.calls - 1, now)
            self.captured += 1
        return 0

    def take_encoded(self):
        """Latest new frame as a binary message, or ``None`` (called by the pump thread)."""
        got = self.buffer.take()
        if got is None:
            return None
        frame, when, data = got
        self.seq += 1
        return frames.encode(self.id, self.kind, self.seq, frame, when, data)


class TapPump(threading.Thread):
    """Publishes the frames of the enabled taps, at most ``fps`` times a second each."""

    def __init__(self, registry, taps, refresh=None, tick=0.02):
        super().__init__(name="SPUlse-taps", daemon=True)
        mark(self)   # a Python debugger at a breakpoint in a task leaves the pump alone
        self.registry = registry
        self.taps = taps
        self._tick = tick
        self._refresh = refresh  # called every tick: lets a poll that stopped switch its tap off
        self._stop_event = threading.Event()
        self._next = {}

    def run(self):
        while not self._stop_event.wait(self._tick):
            now = time.monotonic()
            for tap in self.taps:
                if self._refresh is not None:
                    self._refresh(tap.id)
                if not tap.enabled or now < self._next.get(tap.id, 0):
                    continue
                msg = tap.take_encoded()
                if msg is not None:
                    self._next[tap.id] = now + 1.0 / tap.fps
                    self.registry.publish(tap.id, msg)

    def stop(self):
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=2)


# --- probes on every socket ------------------------------------------------------------------------

def _direction(socket):
    return str(socket.direction).split(".")[-1].upper()


def _script_tasks():
    """Every task of the modules the script created (StreamPU records them in its main context)."""
    import streampu as spu

    try:
        modules = list(spu._context_manager._opened_contexts[0]._mdl_stack)
    except AttributeError:
        return []
    tasks, seen = [], set()
    for mdl in modules:
        for tsk in mdl.tasks:
            if id(tsk) not in seen:
                seen.add(id(tsk))
                tasks.append(tsk)
    return tasks


def script_firsts():
    """The first tasks of the graph the script created (the main StreamPU context)."""
    import streampu as spu

    try:
        firsts = list(spu._context_manager._opened_contexts[0]._firsts)
    except AttributeError as e:  # another version of StreamPU
        raise RuntimeError("cannot find the tasks of the script: give SPUlse(firsts=[...]) or a built sequence") from e
    if not firsts:
        raise RuntimeError("no task yet: create the modules and bind them before SPUlse.start/run")
    return firsts


def tasks_from(firsts, candidates=None):
    """The tasks fed, directly or not, by ``firsts``: ``firsts`` first, then each task as soon as one of its input
    or forward sockets is bound to a task already found.

    Only what the Python layer of StreamPU itself uses: ``task.inputs``, ``task.forwards`` and
    ``Socket.get_bound_socket()``. ``Socket.get_bound_sockets()`` (the other direction) is not safe: in
    StreamPU 1.0.3 the list it returns frees its sockets a second time when Python drops it (abort,
    "pointer being freed was not allocated"). ``candidates``: the tasks to look among (default: every task of
    the script). Tasks only bound by control (``Task.bind``) are missed.
    """
    candidates = _script_tasks() if candidates is None else list(candidates)
    order = list(firsts)
    reached = {id(t) for t in order}
    changed = True
    while changed:
        changed = False
        for tsk in candidates:
            if id(tsk) in reached:
                continue
            for sckt in list(tsk.inputs) + list(tsk.forwards):
                try:
                    src = sckt.get_bound_socket().task
                except Exception:  # not bound
                    continue
                if id(src) in reached:
                    reached.add(id(tsk))
                    order.append(tsk)
                    changed = True
                    break
    return order


def _probe_name(tsk, sckt, used):
    raw = f"{tsk.module.name}.{tsk.name}.{sckt.name}"
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw).strip("_.") or "probe"
    base, k = name, 2
    while name in used:
        name, k = f"{base}-{k}", k + 1
    used.add(name)
    return name


def probe_all(firsts=None, every=1, max_elmts=4096, fps=20, skip=None, candidates=None):
    """Put an idle tap on every output socket reachable from ``firsts`` and return the taps. Without ``firsts``: the graph
    the script has bound so far (``script_firsts()``).

    Must run before the sequence is built. An idle tap only counts frames (about 0.2 us per frame, with
    the GIL); it copies while a page observes it. Skipped: the sockets a tap already observes, the ``status`` sockets (return code of a task), modules with ``n_frames != 1``, the taps themselves, and the tasks for which ``skip(task)`` is true.
    ``candidates``: the tasks to look among (see ``tasks_from``; default: every task of the script's main context).
    """
    firsts = script_firsts() if firsts is None else firsts
    used = {t.name for t in created_taps()}
    # sockets a declared tap already observes: no second probe on them
    observed = {(id(t.source_task), t.source_socket) for t in created_taps()}
    taps = []
    for tsk in tasks_from(firsts, candidates):
        mdl = tsk.module
        if getattr(mdl, "n_frames", 1) != 1:
            continue
        if any(t.module is mdl for t in created_taps()) or (skip is not None and skip(tsk)):
            continue
        for sckt in tsk.sockets:
            if _direction(sckt) != "OUT" or sckt.name == "status" or sckt.n_elmts < 1:  # status: the return code of the task
                continue
            if (id(tsk), sckt.name) in observed:
                continue
            try:
                taps.append(Tap(sckt, _probe_name(tsk, sckt, used), every=every, max_elmts=max_elmts, fps=fps, auto=True))
            except Exception as e:  # a socket a tap cannot read: leave it
                print(f"spulse: no probe on {tsk.module.name}.{tsk.name}.{sckt.name}: {e}")
    return taps
