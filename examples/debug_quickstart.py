"""The minimum to debug a sequence: the script builds its modules, then calls `spulse.debug()`.

    .venv/bin/python examples/debug_quickstart.py

The page opens and the sequence waits for ▶; a probe is placed on every socket and the explorer reads their values.
"""
import numpy as np
import streampu as spu

import spulse

N = 256
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
spu.sink_no(N, spu.int32).send(y, auto_exec=False)

spulse.debug()
