"""What the small widget examples share: the port, and a source module made of one task."""
import argparse

import numpy as np
import streampu as spu

N = 1024   # samples per frame


def port():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8050)
    return ap.parse_args().port


def source(name, make, size=N):
    """A module with one task whose output (``size`` floats) is filled by ``make(out)`` on every frame, wired to a sink.
    Returns the output socket, to tap."""
    module = spu.Stateless()
    module.name = name
    task = module.create_task("generate")
    module.create_socket_out(task, "out", size, spu.float32)

    def codelet(mod, tsk, frame_id):
        make(np.array(tsk.sockets[0], copy=False).reshape(-1))
        return 0

    module.create_codelet(task, codelet)
    out = task()
    spu.sink_no(size, spu.float32).send(out, auto_exec=False)
    return out
