"""Recording a tap: every frame, whole, to a SigMF or raw file. Run in a fresh interpreter: StreamPU keeps a global build context."""
import importlib.util
import json
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed")

SCRIPT = r'''
import glob, json, os, sys, time, numpy as np, streampu as spu, spulse

d = sys.argv[1]
N = 64
with spu.sequence() as seq:
    src = spu.source_random(N, dtype=spu.int32)
    x = src.generate()[0]
    tap = spulse.tap(x, "x", every=50, max_elmts=8)     # the copy for the pages keeps 1 frame in 50, 8 values
    y = spu.add(x, x)
    tap_iq = spulse.tap(y, "iq", complex=True)
seq.exec_n_times(10)                                   # not recorded
info = tap.record(60, d, fmt="sigmf", fs=1e6)
raw = tap_iq.record(60, d, fmt="raw")
seq.exec_n_times(25)
tap.stop_recording(); tap_iq.stop_recording()
seq.exec_n_times(5)                                    # not recorded either
data = np.fromfile(info["path"], np.int32).reshape(-1, N)
meta = json.load(open(info["path"].replace(".sigmf-data", ".sigmf-meta")))
errors = []
try:
    tap.record(0, d)
except ValueError as e:
    errors.append("seconds")
short = tap.record(1e-9, d, fmt="raw")
seq.exec_n_times(2)
print(json.dumps({"frames": info["frames"], "rows": len(data), "bytes": info["bytes"], "done": info["done"],
                  "datatype": meta["global"]["core:datatype"], "fs": meta["global"]["core:sample_rate"],
                  "raw_ext": os.path.splitext(raw["path"])[1], "raw_size": os.path.getsize(raw["path"]),
                  "copied": tap.captured, "errors": errors, "short": [short["frames"], short["done"]],
                  "files": len(glob.glob(os.path.join(d, "*")))}))
'''


def test_a_recording_keeps_every_frame_whole(tmp_path):
    r = subprocess.run([sys.executable, "-c", SCRIPT, str(tmp_path)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["frames"] == out["rows"] == 25 and out["bytes"] == 25 * 64 * 4 and out["done"]
    assert out["datatype"] == "ri32_le" and out["fs"] == 1e6
    assert out["raw_ext"] == ".ci32" and out["raw_size"] == 25 * 64 * 4
    assert out["copied"] == 0                      # no page watched: nothing copied for the pages
    assert out["errors"] == ["seconds"]
    assert out["short"] == [0, True]               # past its end, the first frame closes the file
    assert out["files"] == 4                       # data + meta, the raw file, the short one
