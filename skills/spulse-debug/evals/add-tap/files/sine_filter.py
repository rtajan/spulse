"""A sine in noise goes through a gain stage."""
import numpy as np
import streampu as spu
import spulse

N = 1024
rng = np.random.default_rng(3)
t = {"n": 0}

source = spu.Stateless()
source.name = "Sine"
task = source.create_task("generate")
source.create_socket_out(task, "out", N, spu.float32)


def generate(module, task, frame_id):
    out = np.array(task.sockets[0], copy=False).reshape(-1)
    n = t["n"] + np.arange(N)
    t["n"] += N
    out[:] = np.sin(2 * np.pi * 0.05 * n) + 0.1 * rng.standard_normal(N)
    return 0


source.create_codelet(task, generate)

x = task()
y = spu.mul(x, np.float32(0.5))
spu.sink_no(N, spu.float32).send(y, auto_exec=False)

pulse = spulse.SPUlse()
pulse.run(n=10, sleep=0.01)
