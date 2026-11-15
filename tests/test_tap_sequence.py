"""A tap inside a real StreamPU sequence. Run in a fresh interpreter: StreamPU keeps a global build context."""
import importlib.util
import json
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed")

SCRIPT = r'''
import json, numpy as np, streampu as spu, spulse

N = 64
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)                        # every value is even
sink = spu.sink_no(N, spu.int32)
tap = spulse.tap(y, "y", every=4, max_elmts=16)
tap_iq = spulse.tap(y, "y_iq", max_elmts=16, complex=True)
sink.send(y, auto_exec=False)
seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
names = [t.name for l in seq.get_tasks_per_threads() for t in l]

out = {"tasks": names, "describe": tap.describe(), "type": [tap.type, tap_iq.type]}
seq.exec_n_times(40)
out["disabled_captured"] = tap.captured
tap.enabled = True
seq.exec_n_times(40)
out["calls"], out["captured"] = tap.calls, tap.captured
from spulse import frames
msg = tap.take_encoded()
f = frames.decode(msg)
out["frame"] = {"id": f["id"], "n": f["n"], "even": bool(np.all(f["data"] % 2 == 0)), "kind": f["kind"], "frame": f["frame"]}
tap_iq.enabled = True
seq.exec_n_times(1)
g = frames.decode(tap_iq.take_encoded())
out["iq"] = {"n": g["n"], "floats": int(g["data"].size), "kind": g["kind"]}
errors = []
for make in (lambda: spulse.tap(y, "bad name"), lambda: spulse.tap(y, "z", every=0)):
    try:
        make()
    except ValueError as e:
        errors.append(str(e)[:20])
out["errors"] = len(errors)
print("RESULT" + json.dumps(out))
'''


def test_tap_in_a_sequence():
    r = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(next(l for l in r.stdout.splitlines() if l.startswith("RESULT"))[len("RESULT"):])
    assert out["tasks"].count("observe") == 2                     # the taps are tasks of the sequence
    assert out["type"] == ["vector", "complex_vector"]
    assert out["disabled_captured"] == 0                           # disabled: counts, copies nothing
    assert out["calls"] >= 80 and out["captured"] == 10            # one frame out of 4 over 40 enabled frames
    assert out["frame"]["id"] == "tap:y" and out["frame"]["n"] == 16 and out["frame"]["even"] and out["frame"]["kind"] == 1
    assert out["iq"] == {"n": 8, "floats": 16, "kind": 2}          # 16 floats = 8 complex samples
    assert out["errors"] == 2
