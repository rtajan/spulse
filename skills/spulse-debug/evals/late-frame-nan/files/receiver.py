"""Gain estimation of a receiver. After it has been running for a few seconds, NaN values reach the sinks."""
import numpy as np
import streampu as spu

import levels_lib

N = 8
modules = []                            # a module must stay alive as long as its task is used


def source(name, levels):
    m = spu.Stateless()
    modules.append(m)
    m.name = name
    t = m.create_task("generate")
    m.create_socket_out(t, "out", N, spu.float32)
    calls = {"n": 0}

    def codelet(module, task, frame_id):
        out = np.array(task.sockets[0], copy=False).reshape(-1)
        out[:] = levels(calls["n"])
        calls["n"] += 1
        return 0
    m.create_codelet(t, codelet)
    return t


num = source("Numerator", levels_lib.numerator)()
den = source("Denominator", levels_lib.denominator)()

energy = spu.mul(num, den)              # also reaches a sink
ratio = spu.div(num, den)
smooth = spu.mul(ratio, np.float32(0.5))
level = spu.add(smooth, np.float32(1.0))

spu.sink_no(N, spu.float32).send(level, auto_exec=False)
spu.sink_no(N, spu.float32).send(energy, auto_exec=False)
