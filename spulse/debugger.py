"""Living with a Python debugger (debugpy, pydevd, PyCharm) attached to the script.

A breakpoint in the code of a task stops **every** thread of the process by default, so the pages, ``spulse ctl`` and the status bar of the
editor would stop answering while the sequence is stopped in the code. Two things here:

- ``mark(thread)`` / ``mark_current()`` flag a thread of SPUlse (the servers, the sampler, the taps) as one the debugger must not suspend: the
  flag ``is_pydev_daemon_thread`` is the one pydevd looks at, and nothing else reads it. Only the thread that runs the sequence is stopped.
- ``stopped_in_debugger(thread)`` tells that this thread is waiting in the debugger (a breakpoint, a step), from its stack: pydevd waits in
  ``do_wait_suspend``. SPUlse says so in its state, because the sequence is not running although nobody paused it.
"""
import sys
import threading

WAITING = ("do_wait_suspend", "_do_wait_suspend")


def mark(thread):
    """Flag ``thread`` (not started yet, or running) as a thread of the tooling that a debugger leaves alone. Returns it."""
    try:
        thread.is_pydev_daemon_thread = True
    except Exception:   # a thread type that refuses attributes: it gets suspended, nothing else
        pass
    return thread


def mark_current():
    """``mark`` for the thread that calls it (a worker thread, at its start)."""
    return mark(threading.current_thread())


def stopped_in_debugger(thread):
    """True while ``thread`` waits in a Python debugger (breakpoint, pause, step). False without a debugger, or for ``None``."""
    ident = getattr(thread, "ident", None)
    if ident is None or "pydevd" not in sys.modules and "debugpy" not in sys.modules:
        return False
    frame = sys._current_frames().get(ident)
    while frame is not None:
        code = frame.f_code
        if code.co_name in WAITING and "pydevd" in code.co_filename:
            return True
        frame = frame.f_back
    return False
