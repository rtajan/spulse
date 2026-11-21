"""A `while` block: the condition is tested before each iteration, the body may not run at all.

    spulse run examples/basics/04_while.py
"""
import streampu as spu

N = 4
ini = spu.initializer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)

x = ini()
with spu.While(lambda v: v[0] < 10, x) as loop:
    loop.next = inc(x)
fin(x)
