"""flow-trend: how full the buffers of a pipeline are, over time.

    .venv/bin/python examples/widgets/flow.py

The first stage sends a frame every 2.5 ms or so (a sleep of 2 ms and its overhead); the next stage takes the time the
slider says for each one. Below that, it keeps up and its buffer stays empty; above, the buffer fills to its 64 frames
and the first stage waits for room. The graph writes
the level under the link between the stages; the curve keeps the last minute.
"""
import time

import streampu as spu
import spulse
from _common import port

N = 64
state = {"work_ms": 1.0}
modules = []


def task(name, run):
    module = spu.Stateless()
    module.name = name
    task = module.create_task("process")
    module.create_socket_in(task, "in", N, spu.float32)
    module.create_codelet(task, lambda m, t, f: run() or 0)
    modules.append(module)   # a module must outlive the block that builds the pipeline
    return task


def paced():
    time.sleep(0.002)   # about 400 frames per second, with the overhead of the sleep


def work():
    time.sleep(state["work_ms"] / 1000)


pace, busy = task("Pace", paced), task("Work", work)   # modules made before the blocks
with spu.pipeline(buffer_size=64) as pipe:
    with spu.stage():
        x = spu.source_random(N, dtype=spu.float32).generate()[0]
        pace(x)
    with spu.stage():
        busy(x)

LAYOUT = {"version": 1, "widgets": [
    {"id": "work", "type": "slider", "source": "control:work_ms", "x": 0, "y": 0, "w": 4, "h": 2},
    {"id": "graph", "type": "graph", "x": 4, "y": 0, "w": 8, "h": 6},
    {"id": "fill", "type": "flow-trend", "title": "Buffer fill", "x": 0, "y": 6, "w": 12, "h": 5, "props": {"show": "buffers", "window": 60}},
]}

pulse = spulse.SPUlse(pipe, port=port(), layout=LAYOUT)
pulse.add_control("work_ms", state["work_ms"], 0, 4, step=0.1, label="Work per frame", unit="ms",
                  on_change=lambda v: state.update(work_ms=float(v)))
pulse.run()
