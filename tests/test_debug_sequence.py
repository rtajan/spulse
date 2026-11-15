"""The debug mode on a real sequence and the real HTTP API (examples/signals.py), no browser."""
import importlib.util
import json
import random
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
    for _ in range(6):                                                     # one frame, task by task: the tasks of the sequence in order
        post(url, "debug_step", 1)
        s = until(lambda: state(url)["last"] is not None and (not seen or state(url)["last"] != seen[-1]) and state(url))
        seen.append(s["last"])
    assert seen == [0, 1, 2, 3, 4, 5]                                      # the generators, their taps and their sinks
    assert state(url)["next"] == 0 and not state(url)["mid_frame"]         # the frame is complete: the next one starts with task 0
    f0 = state(url)["frame"]

    post(url, "debug_step", 1)                                             # crosses the frame boundary in one step
    s = until(lambda: state(url)["frame"] == f0 + 1 and state(url))
    assert s["last"] == 0 and s["next"] == 1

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
