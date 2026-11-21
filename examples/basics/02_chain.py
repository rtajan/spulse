"""A few tasks in a row, with a branch: good to step through one task at a time.

    spulse run examples/basics/02_chain.py
"""
import streampu as spu

N = 8
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
a = spu.add(x, x)        # 2x
b = spu.sub(a, x)        # x again
c = spu.mul(a, b)        # 2x^2
spu.sink_no(N, spu.int32).send(c, auto_exec=False)
