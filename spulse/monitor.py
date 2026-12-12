import errno
import json
import math
import os
import socket
import sys
import tempfile
import threading
import time
import uuid
from collections import deque
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import session as _session
from . import settings as _settings
from .dot_parser import align_to_tasks, parse_sequence_dot
from .annotations import annotate_tasks
from .debugger import mark, mark_current, stopped_in_debugger
from .codelets import locate
from .structures import find_structures
from . import pipeline as _pipeline
from .layout import check_layout, is_writable, load_layout, resolve_layout, save_layout, script_layout
from .stepper import Stepper
from .runcontrol import PAUSED, RUNNING, STOPPED, RunControl
from .sources import SourceRegistry
from .tap import TapPump, created_taps

STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_LAYOUT = Path(__file__).parent / "layouts" / "default.json"
PIPELINE_LAYOUT = Path(__file__).parent / "layouts" / "pipeline.json"   # no debugger panes: a pipeline has no step by step


_LOG_KEPT = 500     # lines the log source keeps
_LEVELS = ("info", "warn", "error")


_UNSET = object()   # an argument that was not given: the settings decide


class SequenceMonitor:
    """Sample the task statistics of a StreamPU sequence and serve them over HTTP.

    A background thread reads ``n_calls``, ``avg_duration``, ``min_duration``,
    ``max_duration`` and ``total_duration`` of every task each ``period`` seconds.
    A second thread serves:

    - ``/graph``          the sequence graph,
    - ``/top``            an htop-like view of the tasks,
    - ``/api/graph``      the task-level graph as JSON (plus the raw dot),
    - ``/api/stats``      the latest sample as JSON,
    - ``/api/controls``   the controls (GET) and their update (POST ``{"name": ..., "value": ...}``),
    - ``/dashboard``      the page described by the layout (see ``docs/guide/layout.md``),
    - ``/api/layout``     the layout,
    - ``/api/eval``       POST ``{"expr": "max(abs(x))"}``: a line of Python run on the loop thread (debug console, local only),
    - ``/api/breakpoints`` the breakpoints of the debug mode (GET) and their replacement (POST),
    - ``/api/task_source`` where the Python code of a task is (``?id=`` the task number, local only),
    - ``/api/source``     the latest value of a source (``?id=``),
    - ``/api/info``       protocol version and WebSocket port,
    - ``/api/sources``    the typed sources (see ``docs/guide/sources.md``),
    - ``/spulse.js`` a script other pages can include to embed both views.

    The same data is pushed over a WebSocket to the clients that subscribed to a source. It shares the
    HTTP port by default (one port to open, one SSH tunnel); ``ws_port=<port>`` puts it on a port of its
    own, ``ws_port=False`` disables it. Pages fall back on HTTP polling if the WebSocket is unavailable
    (or the ``websockets`` package is missing).

    With ``stats=True`` (the default) the monitor sets ``stats = True`` on every task whose statistics were off
    (and resets it), so durations are measured without a loop in the script.

    ``layout`` is a dict, a path or a bare name (``"signal"`` finds ``layouts/signal.json`` next to the script,
    see ``spulse.layout.resolve_layout``). Without it, the monitor uses ``<script>.layout.json`` if that file
    exists, else a layout generated from the declared sources. The pages can save their changes to that file,
    and reload it when it changes on disk (``docs/guide/layout.md``).

    Taps (``spulse.tap``) created on the tasks of the sequence are published without ``add_tap``.

    ``avg_duration``, the shares of time and the call rates are measured over the last
    ``window`` seconds (one ``period`` by default), so they follow what the sequence is
    doing now. They come from the differences of the cumulative counters of the tasks,
    which are never reset: ``n_calls`` and the final ``show_stats`` stay exact. Only
    ``min_duration`` / ``max_duration`` are since the start (``avg_duration_total`` is
    the average since the start).

    Modules listed in ``isolate`` form their own part: their share of time is computed
    apart from the rest of the sequence. By default, modules exposing a ``fifo_level``
    (a threaded ``Radio_USRP``) are isolated and the level of their FIFO is sampled.

    Event rates (detected frames, frames with a correct CRC...) declared with ``add_rate``
    are shown on both pages, measured over the same window.

    Parameters of the running sequence can be tuned from the graph page: every control
    declared with ``add_control`` is drawn as a slider.
    """

    def __init__(self, sequence, period=_UNSET, host=_UNSET, port=_UNSET, history=_UNSET, isolate=_UNSET, window=_UNSET,
                 ws_port=_UNSET, layout=None, stats=_UNSET):
        # An argument left out is the setting in force (``spulse/settings.py``: user and project files, then the defaults)
        st = _settings.effective()
        self.settings = st
        values = st["values"]
        period = values["server.period"] if period is _UNSET else period
        host = values["server.host"] if host is _UNSET else host
        port = values["server.port"] if port is _UNSET else port
        history = values["server.history"] if history is _UNSET else history
        isolate = (values["server.isolate"] or None) if isolate is _UNSET else isolate
        window = values["server.window"] if window is _UNSET else window
        ws_port = values["server.wsPort"] if ws_port is _UNSET else ws_port
        stats = values["server.stats"] if stats is _UNSET else stats
        if _pipeline.is_pipeline(sequence):   # a pipeline is shown as a sequence, by stages (spulse/pipeline.py)
            sequence = _pipeline.PipelineView(sequence)
        self.pipeline = sequence if getattr(sequence, "is_pipeline", False) else None
        self.sequence = sequence
        if stats:
            for ltsk in sequence.get_tasks_per_threads():
                for tsk in ltsk:
                    if not tsk.stats:
                        tsk.stats = True
                        tsk.reset()
        self.period = period
        self.host = host
        _session.claim()
        self.port = port
        self.window = period if window is None else window
        self._ws_shared = ws_port is None  # the WebSocket on the HTTP port (see _Server)
        self.ws_port = port if ws_port is None else ws_port
        self.sources = SourceRegistry()
        self._layout = None        # None: generated from the sources (see the layout property)
        self._layout_path = None   # file the layout comes from, or would be saved to
        self._layout_mtime = None
        self._layout_error = None  # the file changed on disk but is not a valid layout
        self._layout_version = 0   # bumped on every reload or save: the pages compare it
        self._layout_note = None
        self._set_layout(layout)
        self._hub = None

        self.tasks = list(sequence.get_tasks_per_threads()[0])
        self._split_parts(isolate)
        self.dot = self._export_dot()
        self.graph = align_to_tasks(parse_sequence_dot(self.dot), self.tasks)
        self._add_socket_types()
        for i, note in annotate_tasks(self.tasks).items():   # value of a constant, slice of a Slicer: written in their block
            for t in self.graph["tasks"]:
                if t["id"] == i:
                    t["note"] = note
        structures = find_structures(self.graph, self.tasks)  # loops and conditions, drawn as blocks (optional)
        if structures:
            self.graph["structures"] = structures
        if self.pipeline is not None:   # stages as blocks, adaptors hidden by default (graph option "adaptors")
            self.graph["pipeline"] = _pipeline.describe(self.graph, self.pipeline)
        # Changes when the monitored process restarts: pages then reload the graph.
        self.graph["id"] = uuid.uuid4().hex
        self.sources.add("graph", "graph")
        self.sources.add("task_stats", "task_stats", period=period)
        self.sources.publish("graph", self._graph_value())
        self._log = deque(maxlen=_LOG_KEPT)   # the lines of the ``records:log`` source (docs/guide/sources.md)
        self._log_total = 0
        self._log_dirty = False
        self._log_lock = threading.Lock()
        self.sources.add("records:log", "records", label="Log")
        self.sources.publish("records:log", {"lines": [], "total": 0})
        self._controls = {}
        self._controls_lock = threading.Lock()
        self._rates = []  # (name, label, counter) declared with add_rate
        self._tables = []  # spulse.Table declared with add_table
        self._scalars = []  # (name, read) declared with add_scalar
        self.run_control = None
        self._taps = {}   # source id -> Tap
        self._tap_pump = None
        self._http_demand = {}  # source id -> time of the last HTTP poll
        self._ws_demand = {}    # source id -> number of WebSocket subscribers
        self._last_request = -1e9   # time of the last request to the API: a page that polls, or an editor
        self.sources.on_demand(self._on_demand)
        self._declare_fifo_scalars()
        self._declare_structures()
        all_tasks = [t for ltsk in sequence.get_tasks_per_threads() for t in ltsk]
        for tap in created_taps():  # the taps of this sequence: no add_tap needed
            if any(tap.task is t for t in all_tasks):
                self.add_tap(tap)

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._history = deque(maxlen=history)
        self._snapshot = None
        self._raw = deque()  # (time, n_calls, total_duration) of the samples of the window
        self._last_avg = {}  # latest windowed average of each task
        self._t0 = None
        self._sampler = mark(threading.Thread(target=self._sample_loop, name="SequenceMonitor-sampler", daemon=True))
        self._server = None
        self._server_thread = None

    @property
    def url(self):
        return f"http://{self.host}:{self.port}"

    def add_control(self, name, value, min, max, step=1, label=None, unit="", on_change=None,
                    live=True, hint="", momentary=False, extra=None):
        """Declare a parameter the graph page can change with a slider.

        ``on_change(value)`` is called from the HTTP thread with the new value, clamped to
        ``[min, max]`` and aligned on ``step``. With ``live=False`` the page only sends the
        value once the slider is released (for changes that are costly to apply); ``hint``
        is shown next to the slider. With ``momentary=True`` the control is an action (a
        ``button`` widget): ``on_change`` is called on every request, even with the same value,
        and the control rests at ``min``.
        """
        ctrl = {"name": name, "label": label or name, "unit": unit, "min": min, "max": max,
                "step": step, "live": bool(live), "hint": hint, "momentary": bool(momentary), **(extra or {})}
        ctrl["value"] = self._fit(ctrl, value)
        with self._controls_lock:
            self._controls[name] = (ctrl, on_change)
        sid = f"control:{name}"
        if not self.sources.has(sid):
            self.sources.add(sid, "control", **{k: v for k, v in ctrl.items() if k != "value"})
        self.sources.publish(sid, ctrl["value"])
        return self

    def log(self, text, level="info"):
        """Add a line to the ``records:log`` source, shown by the ``log`` widget (``level``: ``info``, ``warn`` or ``error``).

        Safe from any thread and cheap (a lock and an append): the lines reach the pages on the next sampling period, so a
        script may call it from a task. Only the last 500 lines are kept; a line is cut to 2000 characters.
        """
        if level not in _LEVELS:
            raise ValueError(f"level must be one of {', '.join(_LEVELS)}")
        text = str(text)
        with self._log_lock:
            self._log.append({"t": time.time(), "level": level, "text": text if len(text) <= 2000 else text[:2000] + "…"})
            self._log_total += 1
            self._log_dirty = True

    def _publish_log(self):
        with self._log_lock:
            if not self._log_dirty:
                return
            value = {"lines": list(self._log), "total": self._log_total}
            self._log_dirty = False
        self.sources.publish("records:log", value)

    def add_rate(self, name, source, label=None):
        """Show how many events per second ``source`` counts, e.g. detected frames.

        ``source`` is a task (its ``n_calls`` is the counter) or a callable returning a
        cumulative count. Declare the rates before ``start``.
        """
        # tasks are callable too: look for their counter first
        counter = (lambda: source.n_calls) if hasattr(source, "n_calls") else source
        self._rates.append((name, label or name, counter))
        self.sources.add(f"scalar:{name}", "scalar", label=label or name, unit="/s")
        return self

    def add_tap(self, tap):
        """Publish a tap (``spulse.Tap``, created before the sequence was built) as a ``vector`` or
        ``complex_vector`` source ``tap:<name>``. It copies frames only while a page subscribes
        to it. Declare it before ``start``. The taps of the sequence are added by the monitor itself:
        calling this again for the same tap does nothing."""
        if self._taps.get(tap.id) is tap:
            return self
        self.sources.add(tap.id, tap.type, **tap.describe())
        self._taps[tap.id] = tap
        self._add_probe(tap)
        return self

    # --- recordings -----------------------------------------------------------------------------

    def record(self, tap, seconds, fmt="sigmf", fs=None, directory=None):
        """Record ``seconds`` seconds of the tap ``tap`` (its name or ``tap:<name>``), every frame whole, to
        ``directory`` (default: ``recordings`` beside the script). See ``Tap.record``. Returns its description."""
        t = self._taps.get(tap if str(tap).startswith("tap:") else f"tap:{tap}")
        if t is None:
            raise KeyError(f"unknown tap: {tap}")
        if directory is None:
            directory = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0] or ".")), "recordings")
        info = t.record(seconds, directory, fmt=fmt, fs=fs)
        self.log(f"recording {seconds:g} s of {t.name} to {info['path']}")
        return info

    def recordings(self):
        """The recordings of every tap, newest last (``GET /api/record``)."""
        out = [dict(r) for t in self._taps.values() for r in getattr(t, "recordings", [])]
        return sorted(out, key=lambda r: r["started"])

    # --- layout ---------------------------------------------------------------------------------

    def _set_layout(self, layout):
        if isinstance(layout, dict):
            errors = check_layout(layout)
            if errors:
                raise ValueError("layout: " + "; ".join(errors))
            self._layout = layout
            return
        if layout is None:
            path = script_layout()
            if path is None:
                return
            exists = path.is_file()
        else:
            path, exists = resolve_layout(layout)
        self._layout_path = path
        if exists:
            self._layout = load_layout(path)
            self._layout_mtime = path.stat().st_mtime_ns
        elif layout is not None:
            self._layout_note = f"layout {layout!r} not found: automatic layout, saving creates {path}"

    @property
    def layout(self):
        """The layout the pages show: the file's, or else the one of the package (debugger and profiler tabs), which
        does not depend on the sequence: its widgets bind to what the script declares. For a pipeline, the graph and the
        profiler, without the panes of the debugger."""
        if self._layout is not None:
            return self._layout
        return load_layout(PIPELINE_LAYOUT if getattr(self, "pipeline", None) is not None else DEFAULT_LAYOUT)

    def settings_info(self, writable=True):
        """What ``GET /api/settings`` shows: the settings in force, the layer each value comes from, the problems of the files
        and where the project file is (the pages read the defaults of the properties of the widgets here)."""
        st = _settings.effective()
        return {"values": st["values"], "where": st["where"], "problems": st["problems"],
                "project": str(_settings.project_path()), "user": str(_settings.user_path()),
                "writable": bool(writable and os.access(_settings.project_path().parent if _settings.project_path().parent.exists()
                                                         else Path.cwd(), os.W_OK))}

    def layout_info(self):
        """Where the layout comes from, whether it can be saved, and its version (pages poll it to reload)."""
        p = self._layout_path
        return {"version": self._layout_version, "path": str(p) if p else None, "auto": self._layout is None,
                "exists": bool(p and p.is_file()), "writable": is_writable(p), "error": self._layout_error}

    def save_layout(self, layout):
        """Write ``layout`` to the layout file (``ValueError`` if invalid, ``RuntimeError`` without a file)."""
        if self._layout_path is None:
            raise RuntimeError("no layout file: give layout=... to SequenceMonitor")
        save_layout(self._layout_path, layout)
        self._layout = layout
        self._layout_mtime = self._layout_path.stat().st_mtime_ns
        self._layout_error = None
        self._layout_version += 1
        return self.layout_info()

    def check_layout_file(self):
        """Reload the layout file if it changed on disk (called every period by the sampler). An invalid file
        keeps the previous layout and is reported by ``layout_info()["error"]``."""
        p = self._layout_path
        if p is None:
            return False
        try:
            mtime = p.stat().st_mtime_ns
        except OSError:
            return False
        if mtime == self._layout_mtime:
            return False
        self._layout_mtime = mtime
        for attempt in range(3):  # an editor may still be writing it: read again before calling it broken
            try:
                self._layout = load_layout(p)
                self._layout_error = None
                break
            except (ValueError, OSError) as e:  # JSONDecodeError is a ValueError
                msg = str(e)
                self._layout_error = msg if p.name in msg else f"{p.name}: {msg}"
                time.sleep(0.1)
                try:
                    self._layout_mtime = p.stat().st_mtime_ns
                except OSError:
                    pass
        self._layout_version += 1
        if self._layout_error:
            self.log(f"layout {p.name} refused: {self._layout_error}", "error")
        else:
            self.log(f"layout {p.name} reloaded")
        return True

    def _graph_value(self):
        return {**self.graph, "dot": self.dot, "period": self.period}

    def _add_probe(self, tap):
        """Tell the graph where the tap is attached: the task and socket it observes, and its own task.

        The graph then draws it as a probe on that task instead of a box of its own. Task ids are the
        indices of ``self.tasks``; a tap whose task is not found (another thread) stays a plain box.
        """
        def index(task):
            return next((i for i, t in enumerate(self.tasks) if t is task), None)

        target, own = index(tap.source_task), index(tap.task)
        if target is None or own is None:
            return
        probe = {"id": tap.id, "name": tap.name, "type": tap.type, "task": target, "socket": tap.source_socket,
                 "tap_task": own, **tap.describe()}
        self.graph.setdefault("probes", []).append(probe)
        self.sources.publish("graph", self._graph_value())

    def taps(self):
        """State of the taps: name, whether they copy, frames seen and copied, frames published."""
        return [{"name": t.name, "enabled": t.enabled, "calls": t.calls, "captured": t.captured, "published": t.seq,
                 **t.describe()} for t in self._taps.values()]

    def has_pages(self, within=5.0):
        """A page (or an editor) is watching: a WebSocket is open, or the API was asked in the last ``within`` seconds."""
        hub = self._hub
        if hub is not None and hub.n_clients() > 0:
            return True
        return time.monotonic() - self._last_request < within

    def _on_demand(self, source_id, n):
        self._ws_demand[source_id] = n
        self._refresh_tap(source_id)

    def _refresh_tap(self, source_id):
        """A tap copies while a WebSocket client subscribes to it or a page polled it in the last 5 s."""
        tap = self._taps.get(source_id)
        if tap is not None:
            tap.enabled = (self._ws_demand.get(source_id, 0) > 0
                           or time.monotonic() - self._http_demand.get(source_id, -1e9) < 5.0)

    def add_run_control(self, debug=True, paused=False, restartable=False):
        """Let the pages start, pause and stop the sequence, reset its statistics and, with ``debug``, run it step by step.

        Returns a ``RunControl``: the loop that runs the sequence must call ``gate()`` before every batch and
        ``exec(seq, n)`` instead of ``seq.exec_n_times(n)`` (``while run.gate(): run.exec(seq, 1000)``), see
        ``spulse/runcontrol.py``. Declares the controls ``control:sequence`` (0 stopped, 1 running, 2 paused) and
        ``control:sequence_reset`` (an action), used by the ``sequence-control`` widget. Stopping is final, unless
        ``restartable``: the loop then calls ``run.wait_restart()`` after ``gate()`` returned ``False``, and a page can start the
        sequence again (every task and module is reset first, see ``reset_sequence``).
        With ``debug`` the pages can also run the paused sequence one task, one frame or N frames at a time, and
        look at the sockets of the task that ran (``spulse/stepper.py``, ``docs/guide/debug.md``).
        ``paused`` starts the sequence paused: no frame runs until a page presses play (or the script calls
        ``run.set_state(RUNNING)``), so none is missed while the page opens. Declare it before ``start``.
        """
        stepper = None
        if self.pipeline is not None:   # several stages run at the same time: no "next task" to step to
            debug = False
        if debug:
            stepper = Stepper(self.tasks, lambda state: self.sources.publish("state:debug", state), self._publish_debug_frames)
        if stepper is not None:
            stepper.structure_hidden = set(getattr(self, "_structure_hidden", ()))
            ctrl = self._controls.get("structures")
            stepper.show_structures = not ctrl or bool(ctrl[0]["value"])
        run = RunControl(reset=self.reset_stats, sync=self._sync_sequence, stepper=stepper, paused=paused,
                         restart=self.reset_sequence if restartable else None)
        self.add_control("sequence", PAUSED if paused else RUNNING, STOPPED, PAUSED, step=1, label="Sequence", live=False,
                         hint="0 stopped, 1 running, 2 paused", on_change=run.set_state,
                         extra={"restartable": bool(restartable)})
        self.add_control("sequence_reset", 0, 0, 1, label="Reset statistics", momentary=True,
                         on_change=lambda v: run.request_reset())
        self.run_control = run
        if self.pipeline is not None:
            run.no_debug = ("not available for a pipeline: its stages run at the same time, so there is no step by step, "
                            "no breakpoint and no debug console (the graph, the profile and the probes are)")
        if debug:
            self._declare_debug(run, stepper)
        return run

    def breakpoints(self):
        """The breakpoints of the debug mode, with their counters (``GET /api/breakpoints``)."""
        run = self.run_control
        if run is None or run._stepper is None:
            return []
        return [b.to_dict() for b in run._stepper.breakpoints]

    def evaluate(self, text):
        """One line of the debug console (``POST /api/eval``), see ``Stepper.evaluate``."""
        if self.run_control is None:
            raise ValueError("no debug mode: call add_run_control() first")
        return self.run_control.evaluate(text)

    def set_breakpoints(self, items):
        """Replace the breakpoints (``POST /api/breakpoints``): a list of ``{task, socket, condition, enabled, id}``."""
        if self.run_control is None:
            raise ValueError("no debug mode: call add_run_control() first")
        self.run_control.set_breakpoints(items)

    def _declare_structures(self):
        """The control ``structures``: whether the graph draws loops and conditions as blocks (spulse/structures.py).
        The step by step follows it: with blocks, a step does not stop on the hidden Switcher and Iterator tasks."""
        hidden = set((self.graph.get("structures") or {}).get("hidden", []))
        if not hidden:
            return
        self._structure_hidden = hidden
        self.add_control("structures", 1, 0, 1, label="Structures", hint="1: loops and conditions drawn as blocks; steps skip their tasks",
                         on_change=self._set_structures)

    def _set_structures(self, value):
        stepper = getattr(self.run_control, "_stepper", None) if self.run_control is not None else None
        if stepper is not None:
            stepper.show_structures = bool(value)
            try:
                stepper.publish(self.run_control.state_name == "paused")  # the position names visible tasks only
            except Exception:
                pass

    def _publish_debug_frames(self, vector, complex_vector):
        self.sources.publish("debug:socket", vector)
        if complex_vector is not None:
            self.sources.publish("debug:socket_iq", complex_vector)

    def _declare_debug(self, run, stepper):
        """Sources and controls of the debug mode: the position (``state:debug``), the data of the inspected socket
        (``debug:socket``, and ``debug:socket_iq`` read as interleaved I and Q) and the commands."""
        tasks = [{"id": i, "name": t.name, "module": t.module.name} for i, t in enumerate(self.tasks)]
        self.sources.add("state:debug", "state", label="Debug", tasks=tasks)
        self.sources.add("debug:socket", "vector", label="Debug socket")
        self.sources.add("debug:socket_iq", "complex_vector", label="Debug socket (I/Q)")
        n_sockets = max((len(t.sockets) for t in self.tasks), default=1)
        # on_change runs with the lock of the controls held: the count is kept apart, never read back through the controls
        count = {"n": 10}
        self.add_control("debug_step", 0, 0, 3, label="Debug step", momentary=True, hint="1 task, 2 frame, 3 N frames",
                         on_change=lambda v: run.request_step(v, count["n"]))
        self.add_control("debug_count", 10, 1, 10000, label="Frames per run", on_change=lambda v: count.__setitem__("n", v))
        self.add_control("debug_task", -1, -1, max(0, len(self.tasks) - 1), label="Inspected task", hint="-1: the one that ran last",
                         on_change=lambda v: run.set_selection(task=v))
        self.add_control("debug_socket", 0, 0, max(0, n_sockets - 1), label="Inspected socket",
                         on_change=lambda v: run.set_selection(socket=v))
        stepper.publish(False)

    def _run_state(self):
        """``"running"``, ``"paused"`` or ``"stopped"`` once ``add_run_control`` was called, else ``None``."""
        return self.run_control.state_name if self.run_control is not None else None

    def _sync_sequence(self, state):
        with self._controls_lock:
            ctrl, _ = self._controls["sequence"]
            ctrl["value"] = state
        self.sources.publish("control:sequence", state)
        self.log("sequence " + {RUNNING: "running", PAUSED: "paused", STOPPED: "stopped"}.get(state, f"state {state}"))

    def reset_stats(self):
        """Zero the counters and durations of every task. Must run on the thread that runs the
        sequence, between two batches: ``RunControl.gate`` does it."""
        for tsk in self.tasks:
            tsk.reset()

    def reset_sequence(self):
        """Bring the sequence back to its initial state so that it can run again: the statistics of every task, then every
        module that inherits from ``Interface_reset`` (sources, sinks, controllers, iterators, probes...). Runs on the thread
        of the loop, nothing executes meanwhile (``RunControl.wait_restart`` does it)."""
        self.reset_stats()
        try:
            from streampu._ext.interfaces import Interface_reset
        except Exception:
            Interface_reset = None
        seen = set()
        for modules in self.sequence.get_modules_per_threads():
            for m in modules:
                if id(m) in seen:
                    continue
                seen.add(id(m))
                native = Interface_reset is not None and type(m).__module__.startswith("streampu")
                # a StreamPU module: only those that inherit from Interface_reset; a pure Python stand-in: its `reset`
                if (isinstance(m, Interface_reset) if native else callable(getattr(m, "reset", None))):
                    m.reset()
        stepper = getattr(self.run_control, "_stepper", None) if self.run_control is not None else None
        if stepper is not None:
            stepper.restart()

    def add_scalar(self, name, read, label=None, unit="", min=None, max=None):
        """Publish a quantity as the source ``scalar:<name>``, read every ``period``.

        ``read()`` returns a number; it runs on the sampler thread, so it must be quick and
        must not block. ``min`` and ``max`` give the default bounds of a gauge. Declare
        scalars before ``start``.
        """
        meta = {"label": label or name, "unit": unit}
        if min is not None:
            meta["min"] = min
        if max is not None:
            meta["max"] = max
        self.sources.add(f"scalar:{name}", "scalar", **meta)
        self._scalars.append((name, read))
        return self

    def add_table(self, table):
        """Publish a ``spulse.Table`` (objects updated by key) as the source ``records:<name>``, for the ``object-table``
        and ``map`` widgets. The table is published once a sampling period, only when it changed."""
        if any(t is table for t in self._tables):
            return self
        self.sources.add(table.id, "records", **table.describe())
        self._tables.append(table)
        self.sources.publish(table.id, table.value(force=True))
        return self

    def _declare_fifo_scalars(self):
        """The FIFO of an isolated module (a threaded radio) is the scalar ``scalar:fifo.<module>``."""
        for p in self.parts:
            mdl = p["module"]
            if mdl is not None and hasattr(mdl, "fifo_level"):
                slug = "".join(c if c.isalnum() else "_" for c in p["name"]).lower()
                self.sources.add(f"scalar:fifo.{slug}", "scalar", label=f"{p['name']} FIFO", unit="",
                                 min=0, max=mdl.fifo_capacity)
                p["scalar"] = f"scalar:fifo.{slug}"

    @staticmethod
    def _fit(ctrl, value):
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("not a finite number")
        lo, hi, step = ctrl["min"], ctrl["max"], ctrl["step"]
        value = min(max(value, lo), hi)
        if step:
            value = min(lo + round((value - lo) / step) * step, hi)
        if all(float(v).is_integer() for v in (lo, step or 1)):
            return int(round(value))
        return round(value, 9)

    def controls(self):
        with self._controls_lock:
            return [dict(ctrl) for ctrl, _ in self._controls.values()]

    def control_values(self):
        with self._controls_lock:
            return {name: ctrl["value"] for name, (ctrl, _) in self._controls.items()}

    def set_control(self, name, value):
        """Change a control (``KeyError`` if unknown) and return the value actually applied."""
        with self._controls_lock:
            ctrl, on_change = self._controls[name]
            value = self._fit(ctrl, value)
            if ctrl["momentary"]:
                if on_change is not None:
                    on_change(value)
                return value
            if value != ctrl["value"]:
                if on_change is not None:
                    on_change(value)
                ctrl["value"] = value
                self.sources.publish(f"control:{name}", value)
            return value

    def _split_parts(self, isolate):
        """Part 0 is the processing; every isolated module gets a part of its own. In a pipeline, a part per stage."""
        if self.pipeline is not None:
            view = self.pipeline
            self.parts = [{"name": view.stage_label(s), "module": None, "stage": s, "threads": view.threads[s]}
                          for s in range(len(view.stages))]
            self._part_of = list(view.stage_of)
            return
        self.parts = [{"name": "Processing", "module": None}]
        self._part_of = []
        for tsk in self.tasks:
            mdl = tsk.module
            if isolate is None:
                isolated = hasattr(mdl, "fifo_level")
            else:
                isolated = any(mdl is m for m in isolate)
            part = 0
            if isolated:
                part = next((i for i, p in enumerate(self.parts) if p["module"] is mdl), None)
                if part is None:
                    part = len(self.parts)
                    self.parts.append({"name": mdl.name, "module": mdl})
            self._part_of.append(part)

    def _add_socket_types(self):
        """The dot has no socket types: read them from the tasks (graph ids index ``self.tasks``).

        Also sums the size of the output sockets (all frames): only they own a buffer,
        input and forward sockets point to the output they are bound to.
        """
        mem = 0
        for t in self.graph["tasks"]:
            if t["id"] >= len(self.tasks):
                continue
            by_name = {s.name: s for s in self.tasks[t["id"]].sockets}
            for s in t["sockets"]:
                sckt = by_name.get(s["name"])
                if sckt is None:
                    continue
                n_frames = max(1, sckt.task.module.n_frames)
                s.update({
                    "dtype": sckt.dtype.name,
                    "elmts": sckt.n_elmts // n_frames,  # per frame
                    "bytes": sckt.n_elmts * sckt.dtype.size // n_frames,
                    "n_frames": n_frames,
                })
                if s["dir"] == "out":
                    mem += sckt.n_elmts * sckt.dtype.size
        self.graph["socket_bytes"] = mem

    def _export_dot(self):
        fd, path = tempfile.mkstemp(suffix=".dot")
        os.close(fd)
        try:
            self.sequence.export_dot(path)
            return Path(path).read_text()
        finally:
            os.unlink(path)

    def _producers(self):
        """For each task, the tasks whose outputs it reads (its data producers), from the graph; cached per graph.

        A link from the data outputs of a ``Switcher`` is left out: the consumers of the path not taken are not
        called, without any frame being stopped. So is a link from the push of a pipeline buffer: the frames waiting
        in the buffer are not stopped (they are its level).
        """
        if getattr(self, "_producers_of", (None,))[0] != self.graph["id"]:
            producers = {}
            switchers = {t["id"] for t in self.graph["tasks"]
                         if str(t.get("module_class") or t.get("module") or "").startswith(("Switcher", "Adaptor", "Adp_"))}
            for e in self.graph["edges"]:
                if e["source"] in switchers:
                    continue
                if e["source"] != e["target"]:
                    producers.setdefault(e["target"], set()).add(e["source"])
            self._producers_of = (self.graph["id"], producers)
        return self._producers_of[1]

    @staticmethod
    def _stopped(producers, n_calls):
        """Frames that reached each task (all its producers ran) and that it did not complete: it stopped them
        (``processing_aborted``, e.g. a detector that found no preamble). ``None`` for a task without producer."""
        out = []
        for i, n in enumerate(n_calls):
            src = producers.get(i)
            out.append(max(0, min(n_calls[j] for j in src) - n) if src else None)
        return out

    def sample(self):
        """Read the current statistics of every task (called by the sampler thread)."""
        now = time.time()
        n_calls = [tsk.n_calls for tsk in self.tasks]
        levels = self.pipeline.buffer_levels() if self.pipeline is not None else None
        producers = self._producers()
        # avg_duration divides by n_calls in integer nanoseconds: never read durations
        # before the first call (SIGFPE on x86).
        total = [tsk.total_duration if n else 0.0 for tsk, n in zip(self.tasks, n_calls)]

        # Oldest sample of the window: the statistics are computed on what happened since.
        counts = [counter() for _, _, counter in self._rates]
        self._raw.append((now, n_calls, total, counts))
        while len(self._raw) > 2 and now - self._raw[1][0] >= self.window:
            self._raw.popleft()
        t_ref, n_ref, total_ref, counts_ref = self._raw[0]
        dt = now - t_ref

        rates = []
        for (name, label, _), count, ref in zip(self._rates, counts, counts_ref):
            d_count = count - ref
            if d_count < 0:  # the counter was reset meanwhile
                d_count = count
            rates.append({"name": name, "label": label, "total": count,
                          "per_sec": d_count / dt if dt > 0 else 0.0})

        stopped, stopped_ref = self._stopped(producers, n_calls), self._stopped(producers, n_ref)
        tasks = []
        for i, tsk in enumerate(self.tasks):
            d_calls = n_calls[i] - n_ref[i]
            d_total = total[i] - total_ref[i]
            if dt <= 0 or d_calls < 0 or d_total < 0:  # first sample, or the task was reset meanwhile
                d_calls, d_total = n_calls[i], total[i]
            if d_calls > 0:
                self._last_avg[i] = d_total / d_calls
            tasks.append({
                "id": i,
                "n_calls": n_calls[i],
                "calls_per_sec": d_calls / dt if dt > 0 else 0.0,
                # a task not called during the window keeps its latest average
                "avg_duration": self._last_avg.get(i, 0.0),
                "avg_duration_total": tsk.avg_duration if n_calls[i] else 0.0,
                "min_duration": tsk.min_duration if n_calls[i] else 0.0,
                "max_duration": tsk.max_duration if n_calls[i] else 0.0,
                "total_duration": total[i],
                "window_duration": d_total,
                "part": self._part_of[i],
            })
            if stopped[i] is not None:   # frames this task stopped, in total and over the window
                d_stop = stopped[i] - stopped_ref[i] if dt > 0 and stopped[i] >= stopped_ref[i] else stopped[i]
                reached = d_calls + d_stop
                tasks[-1].update({"stopped": stopped[i], "stopped_per_sec": d_stop / dt if dt > 0 else 0.0,
                                  "stopped_ratio": d_stop / reached if reached > 0 else 0.0})
        totals = [0.0] * len(self.parts)      # since the start
        w_totals = [0.0] * len(self.parts)    # over the window
        for t in tasks:
            totals[t["part"]] += t["total_duration"]
            w_totals[t["part"]] += t["window_duration"]
        for t in tasks:
            w_total = w_totals[t["part"]]
            t["share"] = t["window_duration"] / w_total if w_total else 0.0
        all_total = sum(w_totals)
        parts = []
        for p, total, w_total in zip(self.parts, totals, w_totals):
            mdl = p["module"]
            fifo = None
            if mdl is not None and hasattr(mdl, "fifo_level"):
                fifo = {"level": mdl.fifo_level, "capacity": mdl.fifo_capacity}
            parts.append({
                "name": p["name"],
                **({"stage": p["stage"], "threads": p["threads"]} if "stage" in p else {}),
                "isolated": mdl is not None,
                "total_duration": total,
                "thread_share": w_total / all_total if all_total else 0.0,
                "fifo": fifo,
            })
        snapshot = {
            "time": now,
            "uptime": now - self._t0,
            "period": self.period,
            "window": dt,  # seconds the averages, shares and rates are measured on
            "graph_id": self.graph["id"],
            "running": not self.sequence.is_done() and self._run_state() in (None, "running"),
            # processing only, isolated parts excluded; every stage of a pipeline
            "total_duration": sum(totals) if self.pipeline is not None else totals[0],
            "parts": parts,
            "rates": rates,
            "tasks": tasks,
        }
        if levels is not None:   # frames waiting in the buffer between the stages s and s + 1
            snapshot["buffers"] = [{"stages": [s, s + 1], "size": self.pipeline.buffers[s], "level": lv}
                                   for s, lv in enumerate(levels)]
        if self.run_control is not None:  # the pages show "paused" and "stopped" rather than a bare "running" flag
            snapshot["state"] = self._run_state()
        return snapshot

    def _sample_loop(self):
        while not self._stop_event.is_set():
            snap = self.sample()
            with self._lock:
                self._snapshot = snap
                self._history.append({"time": snap["time"],
                                      "rates": [r["per_sec"] for r in snap["rates"]],
                                      "avg_duration": [t["avg_duration"] for t in snap["tasks"]],
                                      "calls_per_sec": [t["calls_per_sec"] for t in snap["tasks"]]})
            self._follow_debugger()
            self.sources.publish("task_stats", {**snap, "controls": self.controls()})
            self._publish_log()
            for t in self._tables:
                v = t.value()
                if v is not None:
                    self.sources.publish(t.id, v)
            for r in snap["rates"]:
                self.sources.publish(f"scalar:{r['name']}", r["per_sec"])
            for p, part in zip(self.parts, snap["parts"]):
                if "scalar" in p and part["fifo"] is not None:
                    self.sources.publish(p["scalar"], part["fifo"]["level"])
            for name, read in self._scalars:
                try:
                    self.sources.publish(f"scalar:{name}", float(read()))
                except Exception as e:  # a failing reader must not stop the sampler
                    print(f"spulse: scalar {name!r} failed: {e}")
            try:
                self.check_layout_file()
            except Exception as e:  # never stop the sampler
                print(f"spulse: layout reload failed: {e}")
            self._stop_event.wait(self.period)

    def _follow_debugger(self):
        """Say in the debug state when the thread of the loop waits in a Python debugger (a breakpoint in the code of a task): the
        sequence is not running although nobody paused it, and the durations measured meanwhile include the wait."""
        run = getattr(self, "run_control", None)
        stepper = getattr(run, "_stepper", None)
        if stepper is None:
            return
        waiting = stopped_in_debugger(getattr(run, "loop_thread", None))
        if waiting != stepper.in_debugger:
            stepper.in_debugger = waiting
            stepper.publish_state(run.state == PAUSED)

    def snapshot(self):
        with self._lock:
            return self._snapshot

    def history(self):
        with self._lock:
            return list(self._history)

    def start(self):
        self._t0 = time.time()
        self._sampler.start()
        try:
            self._server = _Server((self.host, self.port), _make_handler(self))
        except OSError as e:
            if e.errno != errno.EADDRINUSE or not _under_editor():
                raise
            # Another session (another window, another editor) holds the port: nobody types this URL under an editor,
            # which reads the session file, so take a free port instead of failing the launch.
            self._server = _Server((self.host, 0), _make_handler(self))
        self.port = self._server.server_address[1]   # the real one when 0 was asked
        if self._ws_shared:
            self.ws_port = self.port
        self._server.monitor = self
        self._server.daemon_threads = True
        self._server_thread = mark(threading.Thread(target=self._server.serve_forever,
                                                    name="SequenceMonitor-http", daemon=True))
        self._server_thread.start()
        self._start_ws()
        self._session_file = _session.write(self)
        if self._taps:
            self._tap_pump = TapPump(self.sources, list(self._taps.values()), refresh=self._refresh_tap)
            self._tap_pump.start()
        say = print if _chatty() else _quiet   # the editor opens the page itself: nothing to tell its console
        say(f"SPUlse: {self.url}/", flush=True)
        if self._layout_note:
            say(f"spulse: {self._layout_note}", flush=True)
        elif self._layout_path is not None and self._layout is not None:
            say(f"spulse: layout {self._layout_path}", flush=True)
        elif self._layout_path is not None:
            say(f"spulse: automatic layout; saving from the page creates {self._layout_path}", flush=True)
        else:
            say("spulse: automatic layout (give layout=... to save changes from the page)", flush=True)
        return self

    def _start_ws(self):
        if self.ws_port is False:
            self.ws_port = None
            return
        try:
            from .ws import WebSocketHub
        except ImportError:
            self.ws_port = None
            print("spulse: package 'websockets' not installed, pages poll over HTTP", flush=True)
            return
        try:
            self._hub = WebSocketHub(self.sources, self.host, None if self._ws_shared else self.ws_port, on_set=self._ws_set,
                                     hello=lambda: {"graph_id": self.graph["id"]}).start()
        except Exception as e:  # port in use, websockets missing or too old...
            where = "on the HTTP port" if self._ws_shared else f"on port {self.ws_port}"
            self.ws_port = None
            print(f"spulse: WebSocket unavailable {where} ({e}), pages poll over HTTP", flush=True)
            return
        if self._ws_shared and not self._hub.can_adopt:  # a websockets release this hub does not know
            self._hub.stop()
            self._hub = None
            self.ws_port = None
            print("spulse: this version of websockets cannot share the HTTP port: give ws_port=<port>; pages poll over HTTP",
                  flush=True)

    def _ws_set(self, source, value):
        kind, _, name = str(source).partition(":")
        if kind != "control":
            raise KeyError(source)
        if isinstance(value, bool):
            raise ValueError("not a number")
        return self.set_control(name, value)

    def stop(self):
        self._stop_event.set()
        for t in self._taps.values():   # a recording in progress is closed: its file stays readable
            if hasattr(t, "stop_recording"):
                t.stop_recording()
        if getattr(self, "_session_file", None) is not None:
            _session.remove(self._session_file, os.getpid())
            self._session_file = None
        if self._tap_pump is not None:
            self._tap_pump.stop()
        if self._hub is not None:
            self._hub.stop()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._sampler.is_alive():
            self._sampler.join()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def _websocket_request(sock, wait=2.0):
    """Whether the connection asks for a WebSocket: its first bytes are peeked, not read, so that the HTTP
    handler or the WebSocket hub reads the request whole."""
    deadline = time.monotonic() + wait
    data = b""
    try:
        sock.settimeout(wait)
        while True:
            data = sock.recv(4096, socket.MSG_PEEK)
            if not data or b"\r\n\r\n" in data or len(data) >= 4096 or time.monotonic() > deadline:
                break
            time.sleep(0.005)   # headers still on their way
    except OSError:
        return False
    finally:
        try:
            sock.settimeout(None)
        except OSError:
            pass
    head = data.split(b"\r\n\r\n", 1)[0].lower().replace(b"upgrade:websocket", b"upgrade: websocket")
    return head.startswith(b"get ") and b"\r\nupgrade: websocket" in head


def _under_editor():
    """True in a process started by an editor extension (it sets ``SPULSE_EDITOR``): a quiet terminal, a free port if busy."""
    return bool(os.environ.get("SPULSE_EDITOR"))


def _chatty():
    """Whether the start-up lines (URL, layout, paused, probes) are printed: not from an editor extension, nor under a debugger
    (the editor's Debug Console shows them as noise: the page and the status bar say it already)."""
    return not _under_editor() and not any(m in sys.modules for m in ("debugpy", "pydevd"))


def _quiet(*args, **kwargs):
    pass


class _Server(ThreadingHTTPServer):
    """The HTTP server of the monitor; with a shared port, it hands WebSocket connections to the hub."""
    daemon_threads = True
    monitor = None

    def process_request_thread(self, request, client_address):
        mark_current()   # a request is answered even while a Python debugger holds the loop at a breakpoint
        m = self.monitor
        hub = m._hub if m is not None and m._ws_shared else None
        if hub is not None and hub.can_adopt and _websocket_request(request):
            try:
                hub.adopt(request)
                return            # the hub owns the socket now: do not close it
            except Exception as e:
                print(f"spulse: WebSocket connection refused ({e})", flush=True)
        super().process_request_thread(request, client_address)


def _make_handler(monitor):
    pages = {"/": "dashboard.html", "/embed": "index.html", "/graph": "graph.html", "/top": "top.html", "/dashboard": "dashboard.html"}

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

        def log_message(self, *args):
            pass

        def guess_type(self, path):
            # Pages embedding spulse.js may not declare a charset themselves.
            ctype = super().guess_type(path)
            return ctype + "; charset=utf-8" if ctype.startswith(("text/", "application/javascript")) else ctype

        def end_headers(self):
            # Allow any page (another site, a dashboard...) to fetch the API and embed the views.
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def _json(self, payload, code=200):
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def translate_path(self, path):
            page = pages.get(urlparse(path).path)
            if page is None and path.startswith("/spulse/"):  # modules: /spulse/sdk/engine.js
                path = path[len("/spulse"):]
            return super().translate_path("/" + page if page else path)

        def _task_source(self, raw):
            """Where the Python code of a task is (``{kind, file, line, name}``); 404 with the reason when there is none."""
            if not self._local():   # a path of the machine, like the settings: only a page on the same machine reads it
                return self._json({"error": "only a page on the same machine can read the source of a task"}, 403)
            try:
                task = monitor.tasks[int(raw)]
            except (ValueError, IndexError):
                return self._json({"error": f"unknown task: {raw}"}, 404)
            found = locate(task)
            return self._json(found, 200 if found["kind"] == "python" else 404)

        def do_GET(self):
            monitor._last_request = time.monotonic()
            path = urlparse(self.path).path
            if path == "/api/graph":
                return self._json(monitor._graph_value())
            if path == "/api/record":
                return self._json(monitor.recordings())
            if path == "/api/task_source":
                return self._task_source(parse_qs(urlparse(self.path).query).get("id", [""])[0])
            if path == "/api/layout":
                return self._json(monitor.layout)
            if path == "/api/settings":
                return self._json(monitor.settings_info(self._local()))
            if path == "/api/layout/info":
                info = monitor.layout_info()
                if not self._local():
                    info["writable"] = False
                    info["why"] = "only a page on the same machine can save the layout"
                return self._json(info)
            if path == "/api/source":
                sid = parse_qs(urlparse(self.path).query).get("id", [""])[0]
                if not monitor.sources.has(sid):
                    return self._json({"error": f"unknown source: {sid}"}, 404)
                last = monitor.sources.latest(sid)
                if sid in monitor._taps:  # polling counts as watching for a few seconds
                    monitor._http_demand[sid] = time.monotonic()
                    monitor._refresh_tap(sid)
                if last and isinstance(last[1], (bytes, bytearray)):  # a frame: same bytes as on the WebSocket
                    body = bytes(last[1])
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("X-Spulse-Seq", str(last[0]))
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    return self.wfile.write(body)
                return self._json({"id": sid, "seq": last[0] if last else 0, "data": last[1] if last else None})
            if path == "/api/taps":
                return self._json(monitor.taps())
            if path == "/api/breakpoints":
                return self._json(monitor.breakpoints())
            if path == "/api/info":
                # ws_same_port: the page opens the WebSocket on the address it was loaded from (works behind a tunnel)
                return self._json({"protocol": 1, "ws_port": monitor.ws_port,
                                   "ws_same_port": bool(monitor._ws_shared and monitor.ws_port)})
            if path == "/api/sources":
                return self._json(monitor.sources.describe())
            if path == "/api/stats":
                snap = monitor.snapshot()
                # controls are read now, not at sampling time: every page follows the sliders
                return self._json(snap and {**snap, "controls": monitor.controls()})
            if path == "/api/controls":
                return self._json(monitor.controls())
            if path == "/api/history":
                return self._json(monitor.history())
            return super().do_GET()

        def do_OPTIONS(self):  # CORS preflight of the POST below
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _local(self):
            return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

        def _record(self):
            """Start a recording: ``{"tap", "seconds", "format", "fs"}``. It writes to the disk of this machine: local pages only."""
            if not self._local():
                return self._json({"error": "only a page on the same machine can record"}, 403)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 4096:
                    raise ValueError("missing or oversized body")
                req = json.loads(self.rfile.read(length))
                seconds = float(req.get("seconds", 5))
                if not 0 < seconds <= 3600:
                    raise ValueError("seconds must be in ]0, 3600]")
                fs = req.get("fs")
                info = monitor.record(req["tap"], seconds, fmt=req.get("format", "sigmf"),
                                      fs=float(fs) if fs not in (None, "", 0) else None)
            except KeyError as e:
                return self._json({"error": f"unknown or missing tap: {e}"}, 404)
            except (ValueError, TypeError, RuntimeError) as e:
                return self._json({"error": str(e)}, 400)
            return self._json(info)

        def _quit(self):
            """The second press of the square: end the program. It kills the process of the script, so only this machine may ask."""
            if not self._local():
                return self._json({"error": "only a page on the same machine can end the program"}, 403)
            if monitor.run_control is None:
                return self._json({"error": "no run control: nothing to end"}, 409)
            monitor.run_control.request_quit()
            monitor.log("quit requested from a page")
            return self._json({"ok": True})

        def _save_layout(self):
            if not self._local():
                return self._json({"error": "only a page on the same machine can save the layout"}, 403)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 1 << 20:
                    raise ValueError("missing or oversized body")
                layout = json.loads(self.rfile.read(length))
                return self._json(monitor.save_layout(layout))
            except RuntimeError as e:
                return self._json({"error": str(e)}, 409)
            except (ValueError, TypeError) as e:
                return self._json({"error": f"invalid layout: {e}"}, 400)
            except OSError as e:
                return self._json({"error": f"cannot write the layout: {e}"}, 500)

        def _save_settings(self):
            if not self._local():
                return self._json({"error": "only a page on the same machine can write the settings"}, 403)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 65536:
                    raise ValueError("missing or oversized body")
                req = json.loads(self.rfile.read(length))
                if not isinstance(req, dict):
                    raise ValueError('expected {"set": {key: value}, "unset": [key]}')
                path = _settings.save_project(req.get("set") or {}, req.get("unset") or ())
            except (ValueError, TypeError) as e:
                return self._json({"error": f"invalid settings: {e}"}, 400)
            except OSError as e:
                return self._json({"error": f"cannot write the settings: {e}"}, 500)
            monitor.settings = _settings.effective()
            return self._json({**monitor.settings_info(True), "path": str(path)})

        def _set_breakpoints(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 65536:
                    raise ValueError("missing or oversized body")
                items = json.loads(self.rfile.read(length))
                if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
                    raise ValueError("expected a list of breakpoints")
                monitor.set_breakpoints(items)
            except (ValueError, KeyError, TypeError) as e:
                return self._json({"error": f"invalid breakpoints: {e}"}, 400)
            return self._json(monitor.breakpoints())

        def _eval(self):
            if not self._local():
                return self._json({"error": "only a page on the same machine can use the console"}, 403)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 8192:
                    raise ValueError("missing or oversized body")
                text = json.loads(self.rfile.read(length)).get("expr")
                if not isinstance(text, str):
                    raise ValueError('expected {"expr": "..."}')
                return self._json(monitor.evaluate(text))
            except (ValueError, TypeError, AttributeError) as e:
                return self._json({"error": str(e)}, 409 if "loop" in str(e) or "stopped" in str(e) or "debug mode" in str(e) else 400)

        def do_POST(self):
            monitor._last_request = time.monotonic()
            if urlparse(self.path).path == "/api/eval":
                return self._eval()
            if urlparse(self.path).path == "/api/layout":
                return self._save_layout()
            if urlparse(self.path).path == "/api/breakpoints":
                return self._set_breakpoints()
            if urlparse(self.path).path == "/api/settings":
                return self._save_settings()
            if urlparse(self.path).path == "/api/quit":
                return self._quit()
            if urlparse(self.path).path == "/api/record":
                return self._record()
            if urlparse(self.path).path != "/api/controls":
                return self._json({"error": "not found"}, 404)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 4096:
                    raise ValueError("missing or oversized body")
                req = json.loads(self.rfile.read(length))
                name, value = req["name"], req["value"]
                if isinstance(value, bool):
                    raise ValueError("not a number")
            except (ValueError, KeyError, TypeError) as e:
                return self._json({"error": f"bad request: {e}"}, 400)
            try:
                monitor.set_control(name, value)
            except KeyError:
                return self._json({"error": f"unknown control: {name}"}, 404)
            except (ValueError, TypeError) as e:
                return self._json({"error": f"bad value: {e}"}, 400)
            except Exception as e:  # raised by on_change
                return self._json({"error": str(e)}, 500)
            return self._json(monitor.controls())

    return Handler
