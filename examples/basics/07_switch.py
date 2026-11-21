"""A `switch` block: the value of a socket picks the path, `default` takes the others.

    spulse run examples/basics/07_switch.py

Change `ini.data_init` (or see 08_slider.py) to send another value and watch the path change.
"""
import streampu as spu

N = 4
ini = spu.initializer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)
inc.name = "case 0"
alt = spu.incrementer(N, dtype=spu.int32)
alt.name = "case 1"
other = spu.incrementer(N, dtype=spu.int32)
other.name = "default"

x = ini()
with spu.Switch(x[0], x) as sw:
    with sw.Case(0):
        sw.value = inc(x)
    with sw.Case(1):
        sw.value = alt(x)
    with sw.Default():
        sw.value = other(x)
fin(x)
