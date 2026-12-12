"""``SPUlse``: build the sequence, serve the pages and run the loop, in a few lines.

    pulse = spulse.SPUlse(layout="signal")          # the sequence is built from the tasks of the script
    pulse.tap(tone, "tone", complex=True)           # in any order: the sequence is only built by start/run
    pulse.add_control("gain", 40, 0, 60, on_change=set_gain)
    pulse.run(n=20, sleep=0.02)                     # serves, runs, pauses and steps from the page; Ctrl-C quits

``SequenceMonitor`` stays the lower-level piece, for scripts that build their sequence and own their loop:
``SPUlse`` creates one in ``start`` and replays the declarations on it (``pulse.monitor``).
"""

import os
import sys
import threading
import time
import traceback
import webbrowser

from .debugger import mark
from .monitor import SequenceMonitor, _chatty, _quiet, _under_editor
from . import pipeline as _pipeline
from . import session as _session
from . import settings
from .tap import Tap, created_taps, probe_all, script_firsts
from .table import Table

_MONITOR_OPTIONS = ("period", "host", "port", "history", "isolate", "window", "ws_port", "layout", "stats")


def _auto_browser():
    """Open a browser only for a person at a terminal of this machine (not under SSH, a test or a service)."""
    if os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY") or os.environ.get("SPULSE_NO_BROWSER"):
        return False
    if not sys.stdout.isatty():
        return False
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return True


class SPUlse:
    """Observe and drive a StreamPU sequence from the browser.

    ``sequence``: a built ``spu.Sequence``, the one to observe: define it first, then give it. A pipeline (``with
    spu.pipeline()`` block or ``spu.Pipeline``) is observed by stages, without step by step (see ``spulse/pipeline.py``). Without it, SPUlse builds
    one in ``start``/``run`` from ``firsts`` (by default the first tasks of the script) with ``n_threads`` threads, after
    the taps of the script and the probes. ``probes="all"`` puts an idle tap on every output socket (see ``spulse.tap.probe_all``): every socket
    of the graph can then be observed with a click, for about 0.2 us per probe and per frame (shown in the graph).
    Other keywords go to ``SequenceMonitor`` (``layout``, ``port``, ``period``...). ``browser``: open the page at
    start (default: when run from a terminal of this machine). ``paused``: start with the sequence paused, so that no frame
    runs before the page is open and play is pressed; by default it is paused when the page opens by itself (a person at
    a terminal) and runs otherwise (a test, a service, SSH).
    """

    def __init__(self, sequence=None, *, firsts=None, n_threads=None, probes=None, browser=None, paused=None, **options):
        unknown = set(options) - set(_MONITOR_OPTIONS)
        if unknown:
            raise TypeError(f"unknown option(s): {', '.join(sorted(unknown))}")
        # What the code does not say comes from the settings (user and project files, then the defaults): see spulse/settings.py
        values = settings.effective()["values"]
        n_threads = values["launch.threads"] if n_threads is None else n_threads
        browser = values["launch.browser"] if browser is None else browser
        self.exit_when_stopped = float(values["launch.exitWhenStopped"])
        if paused is None:   # what an editor launch asks for (the VS Code debugger) is above the settings, below the code
            env = os.environ.get("SPULSE_PAUSED")
            paused = (env == "1") if env in ("0", "1") else values["launch.paused"]
        if probes is None and (values["launch.probes"] == "all" or os.environ.get("SPULSE_PROBES") == "all"):
            probes = "all"
        if probes not in (None, "all"):
            raise ValueError('probes must be None or "all"')
        _session.claim()
        self._sequence = sequence
        self._paused = paused
        self._firsts = firsts
        self.n_threads = n_threads
        self.probes = probes
        self.browser = browser
        if "port" not in options and os.environ.get("SPULSE_PORT"):   # the port without a line of code (a second script, a test)
            options["port"] = int(os.environ["SPULSE_PORT"])
        self.options = options
        self._pending = []        # declarations made before start, replayed on the monitor
        self.monitor = None
        self.run_control = None
        self.probe_taps = []
        self._worker = None
        self._finished = threading.Event()
        self.error = None         # exception raised by the loop, if any

    # --- declarations ----------------------------------------------------------------------------

    def _declare(self, name, *args, **kwargs):
        if self.monitor is not None:
            getattr(self.monitor, name)(*args, **kwargs)
        else:
            self._pending.append((name, args, kwargs))
        return self

    def add_control(self, *args, **kwargs):
        """See ``SequenceMonitor.add_control``."""
        return self._declare("add_control", *args, **kwargs)

    def add_rate(self, *args, **kwargs):
        """See ``SequenceMonitor.add_rate``."""
        return self._declare("add_rate", *args, **kwargs)

    def add_scalar(self, *args, **kwargs):
        """See ``SequenceMonitor.add_scalar``."""
        return self._declare("add_scalar", *args, **kwargs)

    def log(self, *args, **kwargs):
        """See ``SequenceMonitor.log``: a line for the ``log`` widget."""
        return self._declare("log", *args, **kwargs)

    def table(self, name, **kwargs):
        """A table of objects updated by key, published as ``records:<name>`` (see ``spulse.Table``). Returns the table."""
        t = Table(name, **kwargs)
        self._declare("add_table", t)
        return t

    def tap(self, socket, name, **kwargs):
        """Observe ``socket`` as the source ``tap:<name>`` (see ``spulse.Tap``); before ``start``. Returns the tap."""
        if self.monitor is not None:
            raise RuntimeError("taps go before start: a built sequence takes no new task")
        return Tap(socket, name, **kwargs)

    # --- building --------------------------------------------------------------------------------

    @property
    def sequence(self):
        return self._sequence

    def build(self):
        """Build the sequence (once): probes first, then ``spu.Sequence(firsts, n_threads)``."""
        if _pipeline.is_pipeline(self._sequence):   # a pipeline: probes put by building it again, see spulse/pipeline.py
            if self.probes == "all":
                self._sequence, self.probe_taps = _pipeline.rebuild_with_probes(self._sequence, probe_all)
            else:
                self._sequence = _pipeline.PipelineView(self._sequence)
            return self._sequence
        if self._sequence is not None and self.probes == "all" and not self.probe_taps:
            self._sequence = self._rebuild_with_probes(self._sequence)
        if self._sequence is None:
            import streampu as spu

            firsts = list(self._firsts) if self._firsts is not None else script_firsts()
            if self.probes == "all":
                self.probe_taps = probe_all(firsts)
            self._sequence = spu.Sequence(firsts, self.n_threads)
        return self._sequence

    def _rebuild_with_probes(self, built):
        """A built sequence takes no new task: put the probes on its sockets, then build a second sequence from the same
        first tasks (and last tasks, exclusions, threads of the ``with spu.sequence()`` block when it is one). The first
        one is dropped, it is not executed."""
        import streampu as spu

        if hasattr(built, "_firsts_tasks"):              # SequenceBuilder: same description, probes added
            firsts = list(built._firsts_tasks)
            self.probe_taps = probe_all(firsts)
            if not self.probe_taps:
                return built
            return spu.Sequence(firsts, list(built._lasts_tasks), list(built._exclusions), built._n_threads,
                                built._thread_pinning, built._sequence_pinning_policy, built._tasks_inplace)
        firsts = [t for t in built.first_tasks[0]]
        self.probe_taps = probe_all(firsts)
        if not self.probe_taps:
            return built
        return spu.Sequence(firsts, len(built.get_tasks_per_threads()))

    @property
    def url(self):
        if self.monitor is not None:
            return self.monitor.url
        return f"http://{self.options.get('host', '127.0.0.1')}:{self.options.get('port', 8050)}"

    # --- running ---------------------------------------------------------------------------------

    def start(self, n=1, sleep=0.0, each=None, loop=True, debug=None):
        """Build, serve the pages and, with ``loop``, run the sequence in a thread: ``n`` frames per batch,
        ``sleep`` seconds between batches, ``each()`` called after every batch (on the loop thread). The pages
        pause, stop, reset and step it. Without ``loop`` the script runs it: ``while pulse.run_control.gate():
        pulse.run_control.exec(pulse.sequence, n)``. ``debug`` (default: one thread) enables step by step."""
        if self.monitor is not None:
            raise RuntimeError("already started")
        seq = self.build()
        self.monitor = SequenceMonitor(seq, **self.options)
        for name, args, kwargs in self._pending:
            getattr(self.monitor, name)(*args, **kwargs)
        self._pending.clear()
        if debug is None:
            debug = self.n_threads == 1 and len(seq.get_tasks_per_threads()) == 1
        opens = bool(self.browser or (self.browser is None and _auto_browser()))
        paused = opens if self._paused is None else bool(self._paused)
        self.run_control = self.monitor.add_run_control(debug=debug, paused=paused, restartable=loop)
        self.monitor.start()
        say = print if _chatty() else _quiet   # the editor shows the state itself
        if paused:
            say("spulse: paused at start, press play on the page (no frame is lost)", flush=True)
        n_probes = sum(1 for t in created_taps() if getattr(t, "auto", False))   # asked with probes="all", or by spulse.probe_all()
        if n_probes:
            say(f"spulse: {n_probes} probes (idle until observed; their cost is shown in the graph)", flush=True)
        if loop:
            self._finished.clear()
            self._worker = threading.Thread(target=self._loop, args=(n, sleep, each), name="SPUlse-loop", daemon=True)
            self._worker.start()
        if opens:
            mark(threading.Thread(target=webbrowser.open, args=(self.monitor.url + "/",), daemon=True)).start()
        return self

    def _loop(self, n, sleep, each):
        run, seq = self.run_control, self._sequence
        try:
            if getattr(seq, "is_pipeline", False):
                self._loop_pipeline(sleep)
                return
            while True:
                while run.gate():
                    run.exec(seq, n)
                    if each is not None:
                        each()
                    if seq.is_done():
                        run.stop()
                        print("spulse: the sequence is done; start it again from the page, or Ctrl-C to quit", flush=True)
                        break
                    if sleep:
                        time.sleep(sleep)
                if not run.wait_restart():   # stopped from the page: wait to be started again (every task and module is reset)
                    break
        except Exception as e:
            self.error = e
            traceback.print_exc()
            print("spulse: the loop stopped on this error; the page stays up (Ctrl-C to quit)", flush=True)
            try:
                run.close()
                run.stop()
            except Exception:
                pass
        finally:
            self._finished.set()

    def _loop_pipeline(self, sleep):
        """The loop of a pipeline: no batch, it runs until stopped from the page or done (``RunControl.exec_pipeline``);
        ``n`` and ``each`` do not apply. A pystreampu without ``Pipeline.exec(stop_condition)`` runs it to its end."""
        run, pipe = self.run_control, self._sequence
        can_stop = pipe.can_stop()
        if not can_stop:
            print("spulse: this pystreampu cannot pause or stop a pipeline (Pipeline.exec(stop_condition) is missing): "
                  "it runs until a source is done", flush=True)
        while True:
            if run.gate():
                if can_stop:
                    run.exec_pipeline(pipe, sleep)
                else:
                    pipe.pipeline.exec()
                if run.state_name != "stopped":   # it ended by itself: a source is done
                    run.stop()
                    print("spulse: the pipeline is done; start it again from the page, or Ctrl-C to quit", flush=True)
            if not run.wait_restart():
                break

    def wait(self, keep_serving=True):
        """Block until Ctrl-C, until a page presses the square of a stopped sequence (quit), or, with ``launch.exitWhenStopped``
        set, until the sequence has been stopped for that many seconds with no page connected. With ``keep_serving=False``,
        return as soon as the loop ends (stopped from the page, sequence done or an error); a sequence stopped from the page
        can be started again until then."""
        stopped_since = None
        try:
            while True:
                run = self.run_control
                if run is not None and run.quit_requested:
                    say = print if _chatty() else _quiet
                    say("spulse: ended from the page", flush=True)
                    return
                if not keep_serving and (self._worker is None or self._finished.is_set()
                                         or (run is not None and run.state_name == "stopped")):
                    return
                if self.exit_when_stopped > 0 and run is not None and run.state_name == "stopped" and not self.monitor.has_pages():
                    stopped_since = time.monotonic() if stopped_since is None else stopped_since
                    if time.monotonic() - stopped_since >= self.exit_when_stopped:
                        say = print if _chatty() else _quiet
                        say(f"spulse: stopped and no page for {self.exit_when_stopped:g} s, ending", flush=True)
                        return
                else:
                    stopped_since = None
                time.sleep(0.2)
        except KeyboardInterrupt:
            if not _under_editor():
                print()

    def stop(self, show_stats=False):
        """Stop the loop, the server and the sampler. ``show_stats`` prints the statistics of the tasks."""
        if self.run_control is not None and self.run_control.state_name != "stopped":
            self.run_control.stop()
        if self.run_control is not None:
            self.run_control.close()
        if self._worker is not None:
            self._worker.join()
            self._worker = None
        if self.monitor is not None:
            self.monitor.stop()
        if show_stats and self._sequence is not None:
            self._sequence.show_stats(True)

    def run(self, n=1, sleep=0.0, each=None, keep_serving=True, show_stats=False, debug=None):
        """``start``, ``wait``, then ``stop``: the whole life of the script in one call. The page stays up after
        the end of the sequence until Ctrl-C (``keep_serving=False`` returns at once)."""
        self.start(n=n, sleep=sleep, each=each, debug=debug)
        try:
            self.wait(keep_serving)
        finally:
            self.stop(show_stats=show_stats)
        if self.error is not None:
            raise self.error
        return self

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    def __getattr__(self, name):  # layout_info, taps, set_control... of the monitor, once started
        monitor = self.__dict__.get("monitor")
        if monitor is not None and not name.startswith("_"):
            return getattr(monitor, name)
        raise AttributeError(name)


def debug(sequence=None, *, probes=True, paused=True, n=1, sleep=0.005, **options):
    """The debug page for the sequence of the script, in one call: every socket can be observed (a probe on each),
    the sequence starts paused, and the page has the graph, the socket explorer (tables, plots, how to read a socket)
    and the breakpoints. Not for real time: stepping and probes slow the sequence down.

        import spulse
        ...                  # the StreamPU modules of the script, bound as usual
        spulse.debug()

    ``sequence``: a built ``spu.Sequence`` (SPUlse puts the probes on its sockets and builds a second sequence from the same tasks).
    ``probes=False``: no probe on the sockets. ``paused=False``: run at once. ``n``, ``sleep``: frames per batch and
    seconds between batches (a frame every few milliseconds by default, so that the page can follow). The other
    keywords go to ``SPUlse`` (``layout``, ``port``, ``firsts``, ``n_threads``...). Blocks until Ctrl-C; returns the
    ``SPUlse``. The page (graph settings) can hide the probes, not remove them.
    """
    pulse = SPUlse(sequence, probes="all" if probes else None, paused=paused, **options)
    pulse.run(n=n, sleep=sleep)
    return pulse
