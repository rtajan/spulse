"""The smallest sequence: random integers, doubled, thrown away.

    spulse run examples/basics/01_add.py        (or F5 in VS Code)

No line about SPUlse: `spulse run` debugs whatever the script builds.
"""
import streampu as spu

N = 256
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
spu.sink_no(N, spu.int32).send(y, auto_exec=False)
