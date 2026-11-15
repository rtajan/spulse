"""Séquence jouet qui n'utilise que StreamPU, observée par spulse.SequenceMonitor.

    .venv/bin/python examples/monitor_streampu.py

Puis ouvrir http://127.0.0.1:8050/graph et http://127.0.0.1:8050/top. Ctrl+C pour arrêter.
Un curseur « Charge » règle le temps passé à ne rien faire entre deux lots.
"""
import threading
import time

import streampu as spu
import spulse

N = 2048

src = spu.source_random(N, dtype=spu.int32)
sink = spu.sink_no(N, spu.int32)

x = src.generate()[0]
y = spu.add(x, x)
z = spu.cast(y, spu.float32)
w = spu.mul(z, z)
sink.send(spu.cast(w, spu.int32), auto_exec=False)

seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
for ltsk in seq.get_tasks_per_threads():
    for tsk in ltsk:
        tsk.stats = True
        tsk.reset()

idle = [0.01]
stop = threading.Event()


def run():
    while not stop.is_set():
        seq.exec_n_times(1000)
        time.sleep(idle[0])


monitor = spulse.SequenceMonitor(seq, period=1.0, port=8050)
monitor.add_control("idle", 10, 0, 100, unit="ms", label="Pause",
                    on_change=lambda v: idle.__setitem__(0, v / 1000))
monitor.start()
worker = threading.Thread(target=run)
worker.start()

try:
    while worker.is_alive():
        time.sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    stop.set()
    worker.join()
    monitor.stop()

seq.show_stats(True)
