"""A counter: the initializer sends a value and the incrementer adds one."""
import streampu as spu
import spulse

N = 4
ini = spu.initializer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)

x = ini()
y = inc(x)
fin(y)

pulse = spulse.SPUlse()
pulse.run(n=1, sleep=0.05)
