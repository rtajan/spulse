"""Receiver chain: the sink should get 2x^2, but it only ever sees zeros."""
import streampu as spu

N = 8
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
a = spu.add(x, x)        
b = spu.sub(a, a)        
c = spu.mul(a, b)        
spu.sink_no(N, spu.int32).send(c, auto_exec=False)
