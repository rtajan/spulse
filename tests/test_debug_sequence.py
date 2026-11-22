"""The debug mode on a real sequence and the real HTTP API (examples/signals.py), no browser."""
import importlib.util
import json
import random
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest

from spulse import frames

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed")


@pytest.fixture
def server():
    port = random.randint(20000, 40000)
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "signals.py"), "--port", str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/api/info", timeout=1)
                break
            except OSError:
                assert proc.poll() is None, proc.stderr.read().decode()
                time.sleep(0.3)
        time.sleep(1)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def post(url, name, value):
    req = urllib.request.Request(url + "/api/controls", json.dumps({"name": name, "value": value}).encode(),
                                 {"Content-Type": "application/json"})
    try:
        return 200, json.load(urllib.request.urlopen(req, timeout=5))
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def state(url):
    return json.load(urllib.request.urlopen(url + "/api/source?id=state:debug", timeout=5))["data"]


def frame(url, source):
    return frames.decode(urllib.request.urlopen(url + f"/api/source?id={source}", timeout=5).read())


def until(cond, seconds=4):
    end = time.time() + seconds
    while time.time() < end:
        v = cond()
        if v:
            return v
        time.sleep(0.05)
    raise AssertionError("condition not reached")


def test_stepping_a_real_sequence(server):
    url = server
    assert state(url)["can_step"]                                          # the loop calls run.exec
    code, body = post(url, "debug_step", 1)
    assert code == 400 and "pause" in body["error"]                        # running: stepping is refused, with the reason
    post(url, "sequence", 2)                                               # pause
    until(lambda: state(url)["paused"] and not state(url)["mid_frame"])    # at a frame boundary

    seen = []
    for _ in range(4):                                                     # one frame, task by task: the tasks of the sequence in order
        post(url, "debug_step", 1)
        s = until(lambda: state(url)["last"] is not None and (not seen or state(url)["last"] != seen[-1]) and state(url))
        seen.append(s["last"])
    assert seen == [0, 2, 3, 5]                                            # the generators and their sinks: the tasks of the taps (1, 4) run on the way, they are not steps
    assert state(url)["next"] == 0 and not state(url)["mid_frame"]         # the frame is complete: the next one starts with task 0
    f0 = state(url)["frame"]

    post(url, "debug_step", 1)                                             # crosses the frame boundary in one step
    s = until(lambda: state(url)["frame"] == f0 + 1 and state(url))
    assert s["last"] == 0 and s["next"] == 2                          # next skips the tap of task 0

    post(url, "debug_step", 2)                                             # the rest of the frame
    s = until(lambda: state(url)["last"] == 5 and not state(url)["mid_frame"] and state(url))
    assert s["frame"] == f0 + 2                                            # finishing the frame counts it (f0 + 1 was the one entered by the step above)
    f1 = s["frame"]
    post(url, "debug_count", 25)
    post(url, "debug_step", 3)                                             # 25 frames at full speed, then paused again
    until(lambda: state(url)["frame"] == f1 + 25)
    time.sleep(0.3)
    assert state(url)["frame"] == f1 + 25 and state(url)["paused"]

    # the data of the inspected socket: the output of the tone generator is a complex tone at 0.125 cycle per sample
    post(url, "debug_task", 0)
    s = until(lambda: state(url)["selected"]["inspected"] == 0 and state(url)["sockets"] and state(url))
    assert s["sockets"][0]["name"] == "out" and s["sockets"][0]["elmts"] == 2048
    z = frame(url, "debug:socket_iq")
    assert z["kind"] == frames.COMPLEX_VECTOR and z["n"] == 1024
    iq = z["data"][0::2] + 1j * z["data"][1::2]
    assert abs(np.argmax(np.abs(np.fft.fft(iq))) / 1024 - 0.125) < 1 / 1024
    assert frame(url, "debug:socket")["n"] == 2048                         # the same data as plain values

    post(url, "sequence", 1)                                               # resume: back to free running
    until(lambda: not state(url)["paused"])
    code, _ = post(url, "debug_step", 1)
    assert code == 400


def test_the_tasks_are_listed_with_their_names(server):
    sources = {s["id"]: s for s in json.load(urllib.request.urlopen(server + "/api/sources", timeout=5))}
    assert sources["state:debug"]["type"] == "state"
    assert [t["name"] for t in sources["state:debug"]["tasks"]] == ["generate tone", "observe", "send", "generate qpsk", "observe", "send"]
    assert sources["debug:socket"]["type"] == "vector" and sources["debug:socket_iq"]["type"] == "complex_vector"


def post_bp(url, items):
    req = urllib.request.Request(url + "/api/breakpoints", json.dumps(items).encode(), {"Content-Type": "application/json"})
    try:
        return 200, json.load(urllib.request.urlopen(req, timeout=5))
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_breakpoints_on_a_real_sequence(server):
    url = server
    s = state(url)
    tone = next(w for w in s["workspace"] if w["dir"] == "out" and w["elmts"] == 2048)["task"]
    code, out = post_bp(url, [{"task": tone, "condition": "mean(abs(z)) > 1000"}])         # never true on a unit-amplitude signal
    assert code == 200 and out[0]["condition"].startswith("mean")
    time.sleep(0.6)
    assert state(url)["paused"] is False and state(url)["hit"] is None
    assert post_bp(url, [{"task": tone, "condition": "__import__('os')"}])[0] == 400          # refused, the previous list stays
    assert post_bp(url, [{"task": 999}])[0] == 400
    assert json.load(urllib.request.urlopen(url + "/api/breakpoints", timeout=5))[0]["condition"].startswith("mean")

    code, out = post_bp(url, [{"task": tone, "condition": "max(abs(z)) > 0.5 and frame >= 3"}])   # true: a sinusoid of amplitude 1 plus noise
    assert code == 200
    s = until(lambda: state(url)["hit"] and state(url))
    assert s["paused"] and s["hit"]["task"] == tone and s["last"] == tone and s["mid_frame"]
    bp = s["breakpoints"][0]
    assert bp["hits"] == 1 and bp["evals"] >= 1 and bp["avg_us"] > 0                           # the cost of the condition is measured
    data = frame(url, "debug:socket")
    d = np.asarray(data["data"])
    assert data["n"] == 2048 and np.abs(d[0::2] + 1j * d[1::2]).max() > 0.5       # the data that satisfy the condition
    assert state(url)["frame"] >= 3
    post(url, "sequence", 1)                                                                   # resume: it stops again
    again = until(lambda: state(url)["breakpoints"][0]["hits"] >= 2 and state(url))
    assert again["paused"] and again["hit"]["task"] == tone


def post_json(url, path, body):
    req = urllib.request.Request(url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        return 200, json.load(urllib.request.urlopen(req, timeout=8))
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_spulse_run_as_an_editor_launches_it_paused_with_a_session_file_and_a_python_console(tmp_path):
    """What the VS Code debug adapter does: ``spulse run`` with SPULSE_PAUSED, find the session file, step, ask the console."""
    import os
    session = tmp_path / "session.json"
    port = random.randint(20000, 40000)
    env = {**os.environ, "SPULSE_SESSION_FILE": str(session), "SPULSE_PAUSED": "1", "SPULSE_NO_BROWSER": "1", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "spulse", "run", str(ROOT / "examples" / "signals.py"), "--port", str(port)],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        info = until(lambda: json.loads(session.read_text()) if session.exists() else None, seconds=30)
        assert info["pid"] == proc.pid and info["protocol"] == 1
        url = info["url"]
        s = until(lambda: state(url)["paused"] and state(url))
        assert s["frame"] == 0 and s["last"] is None                          # paused before the first frame: breakpoints can be set first

        post(url, "debug_step", 1)                                            # the tone generator runs
        until(lambda: state(url)["last"] == 0)
        code, r = post_json(url, "/api/eval", {"expr": "x.size"})
        assert code == 200 and r["result"] == "2048" and r["error"] is None
        code, r = post_json(url, "/api/eval", {"expr": "float(abs(z).max()) > 0.9"})
        assert r["result"] == "True"                                          # a tone of amplitude 1 in noise
        code, r = post_json(url, "/api/eval", {"expr": "sock('generate qpsk', 'out').size"})
        assert r["result"] == "2048"                                          # any socket, not only the inspected one
        code, r = post_json(url, "/api/eval", {"expr": "1 +"})
        assert code == 200 and r["error"].startswith("SyntaxError")
        post(url, "sequence", 1)
        until(lambda: not state(url)["paused"])
        proc.send_signal(signal.SIGINT)                                       # how the extension stops it (Ctrl+C)
        assert proc.wait(timeout=15) in (0, 130)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert not session.exists()                                               # removed at exit


def test_run_auto_debugs_a_script_that_has_no_spulse_line(tmp_path):
    """examples/basics/01_add.py has no line about SPUlse: ``spulse run --auto`` does what ``spulse.debug()`` would."""
    import os
    text = (ROOT / "examples" / "basics" / "01_add.py").read_text()
    script = tmp_path / "plain.py"
    script.write_text(text)
    session = tmp_path / "session.json"
    port = random.randint(20000, 40000)
    env = {**os.environ, "SPULSE_SESSION_FILE": str(session), "SPULSE_PAUSED": "1", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "spulse", "run", "--auto", "--port", str(port), str(script)],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        info = until(lambda: json.loads(session.read_text()) if session.exists() else None, seconds=30)
        s = until(lambda: state(info["url"])["paused"] and state(info["url"]))
        assert s["frame"] == 0 and s["last"] is None                              # paused before any frame, probes on the sockets
        assert len([w for w in s["workspace"] if w["tap"]]) > 0
    finally:
        proc.send_signal(signal.SIGINT)
        out = proc.communicate(timeout=15)[0].decode()
    assert str(tmp_path / "plain.layout.json") in out                             # next to the script, not in the spulse package


def test_next_after_the_last_task_wraps_to_the_first_visible_one():
    from spulse.stepper import Stepper
    st = Stepper([object()] * 4, lambda d: None, lambda *a: None)
    st._hidden = {3}                       # a tap after the last task of the frame
    st.order_known = True
    st.last, st._pos = 2, 3                # task 2 ran, task 3 (hidden) is the one that comes next
    assert st.visible(st.next, 1) == 0     # the next frame starts with the first task, not with the hidden tap


def test_an_editor_launch_takes_a_free_port_when_busy_and_keeps_the_terminal_quiet(tmp_path):
    """Two editors on one machine: the second launch must not fail with "Address already in use", and neither prints a banner."""
    import os
    import socket
    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen()
    busy = held.getsockname()[1]
    session = tmp_path / "session.json"
    env = {**os.environ, "SPULSE_SESSION_FILE": str(session), "SPULSE_PAUSED": "1", "SPULSE_NO_BROWSER": "1",
           "SPULSE_EDITOR": "1", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "spulse", "run", "--auto", str(ROOT / "examples" / "basics" / "01_add.py"),
                             "--port", str(busy)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        info = until(lambda: json.loads(session.read_text()) if session.exists() else None, seconds=30)
        assert info["port"] not in (0, busy) and info["url"].endswith(str(info["port"])) and info["ws_port"] == info["port"]
        assert until(lambda: state(info["url"])["paused"], seconds=30)         # the page answers on the port it really got (a loaded machine pauses late)
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=15)
        assert out == b"", out                                                # no "SPUlse: http://..." in the debug console
        assert b"Address already in use" not in err
    finally:
        held.close()
        if proc.poll() is None:
            proc.kill()
