"""A `do ... while` block: the body runs once, then the condition decides whether it runs again.

    spulse run examples/basics/05_do_while.py
"""
import streampu as spu

N = 4
ini = spu.initializer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)

x = ini()
with spu.DoWhile(lambda v: v[0] < 10, x) as loop:
    loop.next = inc(x)
fin(x)
