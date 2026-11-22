"""SPUlse next to a Python debugger: its threads are left running, and a loop stopped at a breakpoint is told (spulse/debugger.py)."""
import glob
import importlib.util
import json
import os
import random
import socket
import subprocess
import sys
import textwrap
import threading
import time
import urllib.request
from pathlib import Path

import pytest

import spulse
from spulse.debugger import mark, mark_current, stopped_in_debugger

ROOT = Path(__file__).resolve().parent.parent


def test_mark_flags_a_thread_for_the_debugger():
    t = mark(threading.Thread(target=lambda: None))
    assert t.is_pydev_daemon_thread is True
    seen = []
    w = threading.Thread(target=lambda: (mark_current(), seen.append(threading.current_thread().is_pydev_daemon_thread)))
    w.start(); w.join()
    assert seen == [True]


def test_no_debugger_no_stop():
    assert stopped_in_debugger(None) is False
    assert stopped_in_debugger(threading.current_thread()) is False


def test_a_thread_waiting_like_pydevd_is_seen_as_stopped(monkeypatch):
    """pydevd waits in a function called do_wait_suspend, in one of its files: a stand-in with the same name and file name."""
    monkeypatch.setitem(sys.modules, "pydevd", type(sys)("pydevd"))
    release = threading.Event()
    ns = {"release": release}
    exec(compile("def do_wait_suspend():\n    release.wait(10)\n\ndef task():\n    do_wait_suspend()\n", "/site-packages/pydevd.py", "exec"), ns)
    other = threading.Thread(target=release.wait, args=(10,))
    stopped = threading.Thread(target=ns["task"])
    stopped.start(); other.start()
    time.sleep(0.2)
    try:
        assert stopped_in_debugger(stopped) is True
        assert stopped_in_debugger(other) is False    # a thread that just waits is not in the debugger
    finally:
        release.set(); stopped.join(); other.join()
    assert stopped_in_debugger(stopped) is False      # gone


def test_the_threads_of_the_monitor_are_flagged():
    from fake_sequence import FakeSequence
    pulse = spulse.SPUlse(FakeSequence(), port=random.randint(20000, 40000), ws_port=False, layout={"version": 1, "widgets": []}, browser=False)
    pulse.start(n=1)
    try:
        m = pulse.monitor
        assert m._sampler.is_pydev_daemon_thread and m._server_thread.is_pydev_daemon_thread
        assert not getattr(pulse._worker, "is_pydev_daemon_thread", False)    # the loop is the one a debugger stops
    finally:
        pulse.stop()


# --- with a real debugger -----------------------------------------------------------------------------------------

def _debugpy_path():
    """A folder to put on PYTHONPATH to import debugpy: none when the environment has it, else the copy of the Python extension of VS Code."""
    if importlib.util.find_spec("debugpy"):
        return ""
    found = sorted(glob.glob(os.path.expanduser("~/.vscode/extensions/ms-python.debugpy-*/bundled/libs")))
    return found[-1] if found else None


DEBUGPY = _debugpy_path()
TARGET = textwrap.dedent('''
    import sys
    import streampu as spu
    import spulse

    count = {"n": 0}
    source = spu.Stateless()
    task = source.create_task("generate")
    source.create_socket_out(task, "out", 8, spu.float32)


    def generate(module, task, frame_id):
        count["n"] += 1     # the breakpoint
        return 0


    source.create_codelet(task, generate)
    y = task()
    spu.sink_no(8, spu.float32).send(y, auto_exec=False)
    spulse.SPUlse(port=int(sys.argv[1]), browser=False).run(n=1, sleep=0.01)
''')


class Dap:
    """The few requests of the Debug Adapter Protocol needed to set a breakpoint and let it go."""

    def __init__(self, port):
        for _ in range(60):
            try:
                self.sock = socket.create_connection(("127.0.0.1", port))
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("debugpy does not listen")
        self.sock.settimeout(20)
        self.f = self.sock.makefile("rwb", buffering=0)
        self.seq = 0

    def send(self, command, arguments=None):
        self.seq += 1
        body = json.dumps({"seq": self.seq, "type": "request", "command": command, "arguments": arguments or {}}).encode()
        self.f.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)

    def read(self):
        n = 0
        while True:
            line = self.f.readline()
            if line.strip() == b"" and n:
                return json.loads(self.f.read(n))
            if line.lower().startswith(b"content-length"):
                n = int(line.split(b":")[1])

    def wait(self, accept):
        while True:
            m = self.read()
            if accept(m):
                return m


def _get(url, path, timeout=3):
    return json.load(urllib.request.urlopen(url + path, timeout=timeout))


def _until(cond, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        value = cond()
        if value:
            return value
        time.sleep(0.2)
    return None


@pytest.mark.skipif(importlib.util.find_spec("streampu") is None or DEBUGPY is None, reason="streampu or debugpy not available")
def test_a_breakpoint_in_a_task_leaves_spulse_alive_and_says_so(tmp_path):
    script = tmp_path / "target.py"
    script.write_text(TARGET)
    line = next(i for i, l in enumerate(script.read_text().splitlines(), 1) if "# the breakpoint" in l)
    dbg_port, port = random.randint(41000, 45000), random.randint(30000, 40000)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (DEBUGPY, os.environ.get("PYTHONPATH", "")) if p))
    proc = subprocess.Popen([sys.executable, "-m", "debugpy", "--listen", str(dbg_port), "--wait-for-client", str(script), str(port)],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}"
    try:
        dap = Dap(dbg_port)
        dap.send("initialize", {"adapterID": "test", "clientID": "test", "linesStartAt1": True, "columnsStartAt1": True, "pathFormat": "path"})
        dap.wait(lambda m: m.get("command") == "initialize" and m.get("type") == "response")
        dap.send("attach", {"justMyCode": False})
        dap.wait(lambda m: m.get("event") == "initialized")
        # after some frames, so that the servers of SPUlse are up when the loop stops
        dap.send("setBreakpoints", {"source": {"path": str(script)}, "breakpoints": [{"line": line, "condition": "count['n'] > 60"}]})
        dap.wait(lambda m: m.get("command") == "setBreakpoints" and m.get("type") == "response")
        dap.send("configurationDone")
        stopped = dap.wait(lambda m: m.get("event") == "stopped")
        thread = stopped["body"]["threadId"]

        # the pages still answer, at once, and the state says where the loop is
        t0 = time.time()
        assert _get(url, "/api/info")["protocol"] == 1
        assert time.time() - t0 < 1.0
        state = _until(lambda: (lambda d: d if d.get("debugger") else None)(_get(url, "/api/source?id=state:debug")["data"]))
        assert state is not None, "the debug state never said the loop is in the debugger"
        frame = state["frame"]
        time.sleep(1.2)
        assert _get(url, "/api/source?id=state:debug")["data"]["frame"] == frame      # nothing runs meanwhile

        # let it go: the sequence runs again and the state says so
        dap.send("setBreakpoints", {"source": {"path": str(script)}, "breakpoints": []})
        dap.send("continue", {"threadId": thread})
        assert _until(lambda: (lambda d: d["frame"] > frame and not d.get("debugger"))(_get(url, "/api/source?id=state:debug")["data"]))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
