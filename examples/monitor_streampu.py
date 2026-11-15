"""Séquence jouet qui n'utilise que StreamPU, observée par spulse.SequenceMonitor.

    .venv/bin/python examples/monitor_streampu.py

Puis ouvrir http://127.0.0.1:8050/graph, /top et /dashboard (page décrite par un layout, option --layout). Ctrl+C pour arrêter.
Un curseur « Charge » règle le temps passé à ne rien faire entre deux lots.
"""
import argparse
import threading
import time

import streampu as spu
import spulse

N = 2048

parser = argparse.ArgumentParser()
parser.add_argument("--layout", help="layout JSON de la page /dashboard (défaut : celui du paquet)")
parser.add_argument("--port", type=int, default=8050, help="port HTTP (le WebSocket prend le suivant)")
parser.add_argument("--no-ws", action="store_true", help="désactive le WebSocket (les pages interrogent en HTTP)")
args = parser.parse_args()

src = spu.source_random(N, dtype=spu.int32)
sink = spu.sink_no(N, spu.int32)

x = src.generate()[0]
y = spu.add(x, x)
z = spu.cast(y, spu.float32)
w = spu.mul(z, z)
sink.send(spu.cast(w, spu.int32), auto_exec=False)

# Taps copy a socket for the pages (see docs/guide/taps.md). They must exist before the Sequence is built.
tap_z = spulse.tap(z, "z", every=10, max_elmts=512)                    # the float32 socket as a vector
tap_iq = spulse.tap(z, "z_iq", every=10, max_elmts=512, complex=True)  # the same socket as interleaved I and Q

seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
for ltsk in seq.get_tasks_per_threads():
    for tsk in ltsk:
        tsk.stats = True
        tsk.reset()

state = {"idle": 0.01, "enabled": 1, "batch": 1000, "busy": 0.0, "wall": 1e-9}
burst = threading.Event()


def run():
    while run_control.gate():
        t0 = time.perf_counter()
        if state["enabled"]:
            seq.exec_n_times(20000 if burst.is_set() else state["batch"])
            burst.clear()
        busy = time.perf_counter() - t0
        time.sleep(state["idle"])
        # share of time spent working, over a sliding window
        state["busy"] = 0.9 * state["busy"] + busy
        state["wall"] = 0.9 * state["wall"] + (time.perf_counter() - t0)


monitor = spulse.SequenceMonitor(seq, period=1.0, port=args.port, layout=args.layout,
                                 ws_port=False if args.no_ws else None)
monitor.add_control("idle", 10, 0, 100, unit="ms", label="Pause", hint="time between two batches",
                    on_change=lambda v: state.__setitem__("idle", v / 1000))
monitor.add_control("enabled", 1, 0, 1, label="Compute", hint="off: keep looping without working", on_change=lambda v: state.__setitem__("enabled", v))
monitor.add_control("batch", 1000, 1000, 4000, step=1000, label="Batch size", unit="frames", live=False,
                    on_change=lambda v: state.__setitem__("batch", v))
monitor.add_control("burst", 0, 0, 1, label="Burst", momentary=True, on_change=lambda v: burst.set())
monitor.add_tap(tap_z).add_tap(tap_iq)
monitor.add_rate("frames", sink.send, label="Frames")
monitor.add_scalar("duty", lambda: 100 * state["busy"] / state["wall"], label="Duty cycle", unit="%", min=0, max=100)
run_control = monitor.add_run_control()
monitor.start()
worker = threading.Thread(target=run)
worker.start()

try:
    while True:  # stay up after a stop from the page, so that it shows "Stopped"; Ctrl+C to quit
        time.sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    run_control.stop()
    worker.join()
    monitor.stop()

seq.show_stats(True)
