"""A `for` block: the body runs 10 times per frame. The graph draws it as one box.

    spulse run examples/basics/03_for_loop.py
"""
import streampu as spu

N = 10
ini = spu.initializer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)

x = ini()
with spu.For(10, x) as loop:
    loop.next = inc(x)
fin(x)
