"""A sine in noise, observed by a tap: the page shows it as a signal, a spectrum and a waterfall.

    python examples/basics/06_sine.py          then open http://127.0.0.1:8050/
"""
import numpy as np
import streampu as spu
import spulse

N = 1024                                     # complex samples per frame (I, Q interleaved)
rng = np.random.default_rng(1)
t = {"n": 0}

source = spu.Stateless()
source.name = "Sine"
task = source.create_task("generate")
source.create_socket_out(task, "out", 2 * N, spu.float32)


def generate(module, task, frame_id):
    out = np.array(task.sockets[0], copy=False).reshape(-1)
    n = t["n"] + np.arange(N)
    t["n"] += N
    z = np.exp(2j * np.pi * 0.1 * n) + 0.1 * (rng.standard_normal(N) + 1j * rng.standard_normal(N))
    out[0::2], out[1::2] = z.real, z.imag
    return 0


source.create_codelet(task, generate)
y = task()
spulse.tap(y, "sine", complex=True, max_elmts=2 * N)
spu.sink_no(2 * N, spu.float32).send(y, auto_exec=False)

spulse.SPUlse().run(n=10, sleep=0.02)
