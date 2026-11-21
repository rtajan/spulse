"""Gain normalisation: the sink should get finite values, but from a certain point it receives inf."""
import numpy as np
import streampu as spu

N = 8
calls = {"n": 0}

levels = spu.Stateless()
levels.name = "Levels"
task = levels.create_task("generate")
levels.create_socket_out(task, "out", N, spu.float32)


def generate(module, task, frame_id):
    out = np.array(task.sockets[0], copy=False).reshape(-1)
    out[:] = np.arange(1, N + 1)
    if calls["n"] >= 3:
        out[2] = 0
    calls["n"] += 1
    return 0


levels.create_codelet(task, generate)

reference = spu.Stateless()
reference.name = "Reference"
rtask = reference.create_task("generate")
reference.create_socket_out(rtask, "out", N, spu.float32)
reference.create_codelet(rtask, lambda module, task, frame_id: (np.array(task.sockets[0], copy=False).__setitem__(slice(None), 1.0), 0)[1])

lv = task()
ref = rtask()
gain = spu.div(ref, lv)
boosted = spu.mul(gain, gain)
spu.sink_no(N, spu.float32).send(boosted, auto_exec=False)
