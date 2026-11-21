"""An `if` / `else` block: which branch runs depends on the data.

    spulse run examples/basics/04_if.py
"""
import streampu as spu

N = 4
ini = spu.initializer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)
inc.name = "then branch"
alt = spu.incrementer(N, dtype=spu.int32)
alt.name = "else branch"

x = ini()
with spu.If(x[0] > 5, x) as b:
    b.value = inc(x)
with spu.Else() as b:
    b.value = alt(x)
fin(x)
