"""A slider on the page changes a value of the sequence while it runs.

    python examples/basics/05_slider.py        then open http://127.0.0.1:8050/
"""
import streampu as spu
import spulse

N = 4
ini = spu.initializer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)

x = ini()
y = inc(x)
fin(y)



def set_start(value):
    ini.data_init[0][:] = value          # what the initializer sends at every frame


pulse = spulse.SPUlse()
pulse.add_control("start", 0, 0, 100, on_change=set_start)
pulse.run(n=1, sleep=0.05)
