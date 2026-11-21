"""A router sends each frame down `case 0`, `case 1` or `default` according to a selector. Does `case 1` ever run?"""
import numpy as np
import streampu as spu

N = 4
calls = {"n": 0}

selector = spu.Stateless()
selector.name = "Selector"
stask = selector.create_task("generate")
selector.create_socket_out(stask, "out", N, spu.int32)


def generate(module, task, frame_id):
    out = np.array(task.sockets[0], copy=False).reshape(-1)
    out[:] = 0
    out[0] = 2 * (calls["n"] % 2)
    calls["n"] += 1
    return 0


selector.create_codelet(stask, generate)

ini = spu.initializer(N, dtype=spu.int32)
fin = spu.finalizer(N, dtype=spu.int32)
inc = spu.incrementer(N, dtype=spu.int32)
inc.name = "case 0"
alt = spu.incrementer(N, dtype=spu.int32)
alt.name = "case 1"
other = spu.incrementer(N, dtype=spu.int32)
other.name = "default"

sel = stask()
x = ini()
with spu.Switch(sel[0], x) as sw:
    with sw.Case(0):
        sw.value = inc(x)
    with sw.Case(1):
        sw.value = alt(x)
    with sw.Default():
        sw.value = other(x)
fin(x)
