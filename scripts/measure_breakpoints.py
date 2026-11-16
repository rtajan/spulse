"""Cost of the breakpoints on a 3-task sequence of 2048 int32 per frame (the chain of tap_prototype.py).

    .venv/bin/python scripts/measure_breakpoints.py

Four cases, in microseconds per frame (best of 5 runs of 20 000 frames):
  batch         exec_n_times, what a running sequence does with no breakpoint
  stepped       one exec_step per task, what it does as soon as a breakpoint is enabled (no check)
  bp task       a breakpoint on a task, without condition (never reached: disabled after the first stop is not needed, it is on a task that is not run)
  bp condition  a condition on the data of a task, never true: max(abs(x)) > 1e9
"""
import time

import streampu as spu

from spulse.stepper import Stepper

N = 2048
src = spu.source_random(N, dtype=spu.int32)
sink = spu.sink_no(N, spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
sink.send(y, auto_exec=False)
seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
tasks = [t for l in seq.get_tasks_per_threads() for t in l]
stepper = Stepper(tasks, lambda s: None, lambda v, iq: None)
add = next(i for i, t in enumerate(tasks) if "add" in t.module.name.lower())


def measure(label, bps, frames=20000):
    stepper.set_breakpoints(bps)
    stepper.run_batch(seq, 2000)
    best = 1e9
    for _ in range(5):
        t0 = time.perf_counter()
        stepper.run_batch(seq, frames)
        best = min(best, time.perf_counter() - t0)
    assert stepper.hit is None
    print(f"{label:14s} {best / frames * 1e6:8.2f} us per frame")


measure("batch", [])
measure("stepped", [{"task": add, "enabled": False}])   # disabled: still the fast path (a batch)
stepper.breakpoints = []
t0 = time.perf_counter()
for _ in range(20000):
    stepper.finish_frame(seq)
print(f"{'stepped':14s} {(time.perf_counter() - t0) / 20000 * 1e6:8.2f} us per frame (exec_step per task, no breakpoint)")
measure("bp condition", [{"task": add, "condition": "max(abs(x)) > 1000000000"}])
measure("bp cheap", [{"task": add, "condition": "x[0] > 1000000000"}])
print("tasks:", [t.name for t in tasks])
