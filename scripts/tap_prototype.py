import sys, time, threading
import numpy as np
import streampu as spu

N = 2048
mode = sys.argv[1]   # base | tap_noop | tap_copy

src = spu.source_random(N, dtype=spu.int32)
sink = spu.sink_no(N, spu.int32)
x = src.generate()[0]
y = spu.add(x, x)

ring = np.zeros((64, N), dtype=np.int32)
count = [0]
if mode != "base":
    m = spu.Stateless()
    m.name = "Tap"
    t = m.create_task("observe")
    m.create_socket_in(t, "in", N, spu.int32)
    sock = t.sockets[0]
    view = np.array(sock, copy=False)
    def codelet(mod, task, frame_id):
        count[0] += 1
        if mode == "tap_copy":
            np.copyto(ring[count[0] % 64], np.array(task.sockets[0], copy=False).reshape(-1)[:N])
        return 0
    m.create_codelet(t, codelet)
    t(y)   # bind the tapped socket as the input of the Python task (fan-out)
sink.send(spu.cast(y, spu.int32), auto_exec=False) if False else sink.send(y, auto_exec=False)

seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
tasks = [t for l in seq.get_tasks_per_threads() for t in l]
print(mode, "tasks:", [t.name for t in tasks])
seq.exec_n_times(2000)
best = 1e9
for _ in range(5):
    t0 = time.perf_counter(); seq.exec_n_times(20000); dt = time.perf_counter() - t0
    best = min(best, dt)
print(f"{mode}: {best/20000*1e6:.2f} us per frame (sequence of {len(tasks)} tasks), tap calls={count[0]}")
