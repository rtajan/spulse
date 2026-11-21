"""A chain of arithmetic stages described in stages.json, fed by the front-end samples of signals.pyc.

The sink should receive large positive values, but it receives negative nonsense.
"""
import json
from pathlib import Path

import numpy as np
import streampu as spu

import signals

N = 4
stages = json.loads((Path(__file__).parent / "stages.json").read_text())

ini = spu.initializer(N, dtype=spu.int32)
ini.data_init[0][:] = signals.levels()
fin = spu.finalizer(N, dtype=spu.int32)

x = ini()
for stage in stages:
    value = np.int32(stage["value"])
    x = spu.mul(x, value) if stage["op"] == "mul" else spu.add(x, value)
fin(x)
