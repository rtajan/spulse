"""``.spulse/session.json``: how an editor finds the SPUlse session of a project, even one started from a terminal.

Written when the monitor starts and removed when it stops (``$SPULSE_SESSION_FILE`` moves it, ``off`` disables it)::

    {"protocol": 1, "url": "http://127.0.0.1:8050", "host": "127.0.0.1", "port": 8050, "ws_port": 8050,
     "pid": 1234, "script": "/path/seq.py", "started": 1763600000.0}

A file left by a process that died is stale: readers check that ``pid`` is alive (``read`` does).
"""
import atexit
import json
import os
import sys
import time
from pathlib import Path

from .layout import script_dir

PROTOCOL = 1
claimed = False   # a SPUlse or a SequenceMonitor exists in this process: ``spulse run --auto`` then leaves the script alone


def claim():
    global claimed
    claimed = True


def path():
    """Where the session file goes, or ``None`` when it is disabled."""
    env = os.environ.get("SPULSE_SESSION_FILE")
    if env == "off":
        return None
    if env:
        return Path(env)
    return Path(script_dir() or Path.cwd()) / ".spulse" / "session.json"


def write(monitor):
    """Write the file for ``monitor`` and remove it at exit. Returns its path, or ``None`` (disabled, or not writable:
    a read-only folder must not stop the sequence)."""
    p = path()
    if p is None:
        return None
    script = sys.argv[0] if sys.argv and sys.argv[0] and Path(sys.argv[0]).exists() else None
    info = {"protocol": PROTOCOL, "url": monitor.url, "host": monitor.host, "port": monitor.port, "ws_port": monitor.ws_port,
            "pid": os.getpid(), "script": str(Path(script).resolve()) if script else None, "started": time.time()}
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, p)   # an editor watching the folder never sees half a file
    except OSError:
        return None
    atexit.register(remove, p, os.getpid())
    return p


def remove(p, pid=None):
    """Remove the file if it is still ours (another session may have replaced it)."""
    try:
        if pid is not None and json.loads(Path(p).read_text(encoding="utf-8")).get("pid") != pid:
            return
        Path(p).unlink()
    except (OSError, ValueError):
        pass


def read(p=None):
    """The session described by the file, or ``None`` when there is none or its process is gone."""
    p = Path(p) if p else path()
    try:
        info = json.loads(p.read_text(encoding="utf-8"))
        os.kill(int(info["pid"]), 0)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return info
