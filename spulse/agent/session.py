"""Find, start, talk to and stop a SPUlse session, as the editor contract describes (docs/guide/editor-contract.md).

Nothing here knows about StreamPU or the page: a session is a JSON file (``protocol``, ``url``, ``pid``) and an HTTP API.
Python 3.9 compatible (no dependency), because the MCP front that needs a newer Python is an optional extra.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

PROTOCOL = 1
_children = {}   # pid -> Popen, for the sessions this process started (so that a dead child is reaped, not a zombie)


class AgentError(Exception):
    """A problem to tell the agent in one line (what happened and what to do), never a traceback."""


def state_dir():
    """Where the sessions started by the agent keep their private session file and their log (``$SPULSE_AGENT_DIR``)."""
    d = os.environ.get("SPULSE_AGENT_DIR")
    path = Path(d) if d else Path(tempfile.gettempdir()) / f"spulse-agent-{os.getuid() if hasattr(os, 'getuid') else 'user'}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _pid_alive(pid):
    child = _children.get(pid)
    if child is not None:
        return child.poll() is None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True   # it exists but is not ours to signal
    return True


def read_info(path):
    """The session described by a file, or ``None`` (no file, unreadable, unknown protocol, process gone)."""
    try:
        info = json.loads(Path(path).read_text(encoding="utf-8"))
        if info.get("protocol") != PROTOCOL or not _pid_alive(int(info["pid"])):
            return None
        info["file"] = str(path)
        return info
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def discover(session_file=None, cwd=None):
    """Alive sessions, the newest first: the given file, else the ones the agent started, else ``.spulse/session.json``
    of the working folder (a session started from a terminal)."""
    if session_file:
        one = read_info(session_file)
        return [one] if one else []
    paths = sorted(state_dir().glob("*.json"))
    paths.append(Path(cwd or Path.cwd()) / ".spulse" / "session.json")
    found = [i for i in map(read_info, paths) if i]
    return sorted(found, key=lambda i: i.get("started") or 0, reverse=True)


class Session:
    """The HTTP client of one session."""

    def __init__(self, info, timeout=5.0):
        self.info = info
        self.url = info["url"].rstrip("/")
        self.timeout = timeout

    @property
    def pid(self):
        return self.info["pid"]

    def _call(self, request, timeout):
        try:
            with urllib.request.urlopen(request, timeout=timeout or self.timeout) as r:
                return json.loads(r.read().decode("utf-8") or "null")
        except urllib.error.HTTPError as e:
            try:
                reason = json.loads(e.read().decode("utf-8")).get("error")
            except (ValueError, AttributeError):
                reason = None
            raise AgentError(f"{request.get_method()} {request.selector}: {reason or e.reason} (HTTP {e.code})")
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise AgentError(f"the session at {self.url} does not answer ({getattr(e, 'reason', e)}); is process {self.pid} still running?")

    def get(self, path, timeout=None):
        return self._call(urllib.request.Request(self.url + path), timeout)

    def post(self, path, body, timeout=None):
        req = urllib.request.Request(self.url + path, json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"})
        return self._call(req, timeout)

    def check_protocol(self):
        got = self.get("/api/info").get("protocol")
        if got != PROTOCOL:
            raise AgentError(f"the session speaks protocol {got}, this client knows protocol {PROTOCOL}: update SPUlse or the client")

    def alive(self):
        return _pid_alive(int(self.pid))


def connect(session_file=None, cwd=None):
    """The newest alive session, checked. Raises ``AgentError`` with what to do when there is none."""
    found = discover(session_file, cwd)
    if not found:
        raise AgentError("no SPUlse session found: start one (spulse ctl start SCRIPT) or give --session FILE")
    s = Session(found[0])
    s.check_protocol()
    return s


def tail(path, lines=40, max_bytes=65536, max_line=500):
    """Last ``lines`` lines of a text file, read from its end, each cut to ``max_line`` characters."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    out = data.splitlines()[-lines:] if lines > 0 else []
    return [l if len(l) <= max_line else l[:max_line] + "..." for l in out]


def log_of(info):
    """The log of a session the agent started (next to its private session file), or ``None``."""
    f = info.get("file")
    if not f:
        return None
    log = Path(f).with_suffix(".log")
    return log if log.exists() else None


def launch(script, args=(), probes=True, python=None, timeout=90.0, cwd=None):
    """Start ``spulse run --auto script`` paused and wait for its session. The child has its own process group, never goes
    through a shell (a shell ignores SIGINT for background jobs), and writes its output to a log next to its session file."""
    script = Path(script)
    if not script.is_file():
        raise AgentError(f"no such script: {script}")
    try:
        import streampu  # noqa: F401
    except ImportError:
        if python is None:
            raise AgentError(f"StreamPU is not installed for {sys.executable}: run spulse from the environment that has it (see docs/guide/installation.md)")
    d = state_dir()
    name = f"{int(time.time() * 1000)}-{os.getpid()}"
    session_file, log_file = d / f"{name}.json", d / f"{name}.log"
    env = dict(os.environ, SPULSE_SESSION_FILE=str(session_file), SPULSE_PAUSED="1", SPULSE_NO_BROWSER="1", SPULSE_EDITOR="1",
               PYTHONUNBUFFERED="1")
    if probes:
        env["SPULSE_PROBES"] = "all"
    cmd = [python or sys.executable, "-m", "spulse", "run", "--auto", str(script.resolve()), *map(str, args)]
    with open(log_file, "wb") as log:
        child = subprocess.Popen(cmd, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True)
    _children[child.pid] = child
    deadline = time.time() + timeout
    while time.time() < deadline:
        if child.poll() is not None:
            last = " | ".join(tail(log_file, 4)) or "no output"
            raise AgentError(f"the script ended before its session was ready (exit code {child.returncode}): {last}")
        info = read_info(session_file)
        if info:
            s = Session(info)
            try:
                s.check_protocol()
                return s
            except AgentError:
                pass   # the file is written just before the server answers
        time.sleep(0.1)
    stop(Session({"url": "", "pid": child.pid, "file": str(session_file)}), grace=0.5)
    raise AgentError(f"no session after {timeout:.0f} s (log: {log_file})")


def stop(session, grace=1.5):
    """End a session: SIGINT (the script's own cleanup runs), ``grace`` seconds, then SIGKILL. The whole group is signalled
    when the process leads its own group (a session the agent started); for a session started from a terminal only its
    process is, never the group of the user's shell. Returns ``"stopped"``, ``"killed"`` or ``"gone"``."""
    pid = int(session.pid)
    if not _pid_alive(pid):
        _cleanup(session)
        return "gone"
    group = hasattr(os, "killpg") and _pgid(pid) == pid

    def send(sig):
        try:
            os.killpg(pid, sig) if group else os.kill(pid, sig)
        except OSError:
            pass
    send(signal.SIGINT)
    end, how = time.time() + grace, "stopped"
    while _pid_alive(pid) and time.time() < end:
        time.sleep(0.05)
    if _pid_alive(pid):
        send(signal.SIGKILL)
        how = "killed"
        end = time.time() + 2.0
        while _pid_alive(pid) and time.time() < end:
            time.sleep(0.05)
    _cleanup(session)
    return how


def _pgid(pid):
    try:
        return os.getpgid(pid)
    except OSError:
        return None


def _cleanup(session):
    child = _children.pop(int(session.pid), None)
    if child is not None:
        child.poll()
    f = session.info.get("file")
    if f:
        try:
            Path(f).unlink()   # a killed process leaves its file behind
        except OSError:
            pass
