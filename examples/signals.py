"""Deux sources de signal synthétiques (StreamPU seul) observées par des taps : les widgets de signal.

    .venv/bin/python examples/signals.py [--port 8050] [--layout examples/layouts/signal.json] [--no-ws]

Puis ouvrir http://127.0.0.1:8050/dashboard. Une séquence à deux branches :
- « Tone source » : deux sinusoïdes (+0,125 et -0,3 cycle par échantillon) dans du bruit, tap `tone` ;
- « QPSK source » : des symboles QPSK bruités, légèrement tournés, tap `qpsk`.
Les sources sont des modules Python (une tâche, un codelet) : ce sont des générateurs pour la démonstration,
pas des modules de production.
"""
import argparse
import threading
import time

import numpy as np
import streampu as spu
import spulse

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8050)
parser.add_argument("--layout", default=None, help="layout JSON (défaut : celui du paquet)")
parser.add_argument("--fast", action="store_true", help="boucle à pleine vitesse, sans pause (pour mesurer le débit)")
parser.add_argument("--double-tap", action="store_true", help="un second tap sur la socket de la sinusoïde (deux sondes sur le même point)")
parser.add_argument("--no-ws", action="store_true", help="désactive le WebSocket (les pages interrogent en HTTP)")
args = parser.parse_args()

N = 1024  # complex samples per frame (2 N floats, I and Q interleaved)
rng = np.random.default_rng(1)


def python_source(name, make_frame):
    """A source module: one task, ``generate``, whose output socket is filled by ``make_frame(n)`` (complex)."""
    module = spu.Stateless()
    module.name = name
    task = module.create_task("generate " + name.split()[0].lower())  # distinct names: the graph would group identical branches
    module.create_socket_out(task, "out", 2 * N, spu.float32)
    state = {"n": 0}

    def codelet(mod, tsk, frame_id):
        out = np.array(tsk.sockets[0], copy=False).reshape(-1)
        z = make_frame(state["n"])
        state["n"] += N
        out[0::2], out[1::2] = z.real, z.imag
        return 0

    module.create_codelet(task, codelet)
    return task()  # the output socket


def tone_frame(start):
    n = start + np.arange(N)
    noise = 0.05 * (rng.standard_normal(N) + 1j * rng.standard_normal(N))
    return np.exp(2j * np.pi * 0.125 * n) + 0.3 * np.exp(2j * np.pi * -0.3 * n) + noise


def qpsk_frame(start):
    symbols = (rng.choice([-1, 1], N) + 1j * rng.choice([-1, 1], N)) / np.sqrt(2)
    noise = 0.06 * (rng.standard_normal(N) + 1j * rng.standard_normal(N))
    return (symbols + noise) * np.exp(1j * 0.15)


tone = python_source("Tone source", tone_frame)
qpsk = python_source("QPSK source", qpsk_frame)
tap_tone = spulse.tap(tone, "tone", every=5, max_elmts=2 * N, complex=True)
tap_qpsk = spulse.tap(qpsk, "qpsk", every=5, max_elmts=2 * N, complex=True)
tap_wide = spulse.tap(tone, "tone_wide", every=2, max_elmts=2 * N, complex=True) if args.double_tap else None
spu.sink_no(2 * N, spu.float32).send(tone, auto_exec=False)
spu.sink_no(2 * N, spu.float32).send(qpsk, auto_exec=False)

seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
for ltsk in seq.get_tasks_per_threads():
    for tsk in ltsk:
        tsk.stats = True
        tsk.reset()

monitor = spulse.SequenceMonitor(seq, period=1.0, port=args.port, layout=args.layout,
                                 ws_port=False if args.no_ws else None)
monitor.add_tap(tap_tone).add_tap(tap_qpsk)
if tap_wide is not None:
    monitor.add_tap(tap_wide)
run = monitor.add_run_control()
monitor.start()


def loop():
    while run.gate():
        if args.fast:
            run.exec(seq, 200)             # as fast as the sequence goes: what a throughput measure needs
        else:
            run.exec(seq, 20)              # exec_n_times when running, one step at a time when a page steps (debug mode)
            time.sleep(0.02)               # about 1000 frames per second: a frame is read by the pages 20 times a second at most


worker = threading.Thread(target=loop)
worker.start()
try:
    while True:
        time.sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    run.stop()
    worker.join()
    monitor.stop()
