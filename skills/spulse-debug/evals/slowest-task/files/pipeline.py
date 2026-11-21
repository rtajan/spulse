"""A four-stage receiver. It runs slower than it should: which stage takes the most time?"""
import time

import numpy as np
import streampu as spu

N = 256
modules = []                            # a module must stay alive as long as its task is used


def stage(name, work):
    m = spu.Stateless()
    modules.append(m)
    m.name = name
    t = m.create_task("process")
    m.create_socket_in(t, "in", N, spu.float32)
    m.create_socket_out(t, "out", N, spu.float32)

    def codelet(module, task, frame_id):
        a = np.array(task.sockets[0], copy=False).reshape(-1)
        b = np.array(task.sockets[1], copy=False).reshape(-1)
        b[:] = work(a)
        return 0
    m.create_codelet(t, codelet)
    return t


def equalise(a):
    time.sleep(0.004)
    return a * 0.5


src = spu.Stateless()
src.name = "Antenna"
st = src.create_task("generate")
src.create_socket_out(st, "out", N, spu.float32)
src.create_codelet(st, lambda module, task, frame_id: (np.array(task.sockets[0], copy=False).__setitem__(slice(None), 1.0), 0)[1])

x = st()
x = stage("Slow decoder", lambda a: a + 1.0)(x)
x = stage("Equaliser", equalise)(x)
x = stage("Fast filter", lambda a: a * 2.0)(x)
spu.sink_no(N, spu.float32).send(x, auto_exec=False)
