"""``spulse demo``: two synthetic signals observed by SPUlse, to see the tool without writing a script.

A sequence with two branches built from StreamPU modules written in Python: a tone (two sinusoids in noise)
and noisy QPSK symbols, each observed by a tap and ending in a sink. Same signals as examples/signals.py.
"""
from pathlib import Path

import numpy as np

N = 1024  # complex samples per frame (2 N floats, I and Q interleaved)


def _python_source(spu, name, make_frame):
    """A source module: one task whose output socket is filled by ``make_frame(start)`` (complex samples)."""
    module = spu.Stateless()
    module.name = name
    task = module.create_task("generate " + name.split()[0].lower())  # distinct names: identical branches would be grouped
    module.create_socket_out(task, "out", 2 * N, spu.float32)
    state = {"n": 0}

    def codelet(mod, tsk, frame_id):
        out = np.array(tsk.sockets[0], copy=False).reshape(-1)
        z = make_frame(state["n"])
        state["n"] += N
        out[0::2], out[1::2] = z.real, z.imag
        return 0

    module.create_codelet(task, codelet)
    _python_source.keep.append(module)
    return task()


_python_source.keep = []  # the modules must outlive the function


def build(pulse):
    """Create the two branches and their taps, before ``pulse.run``."""
    import streampu as spu

    rng = np.random.default_rng(1)

    def tone(start):
        n = start + np.arange(N)
        noise = 0.05 * (rng.standard_normal(N) + 1j * rng.standard_normal(N))
        return np.exp(2j * np.pi * 0.125 * n) + 0.3 * np.exp(2j * np.pi * -0.3 * n) + noise

    def qpsk(start):
        symbols = (rng.choice([-1, 1], N) + 1j * rng.choice([-1, 1], N)) / np.sqrt(2)
        noise = 0.06 * (rng.standard_normal(N) + 1j * rng.standard_normal(N))
        return (symbols + noise) * np.exp(1j * 0.15)

    t = _python_source(spu, "Tone source", tone)
    q = _python_source(spu, "QPSK source", qpsk)
    pulse.tap(t, "tone", every=5, max_elmts=2 * N, complex=True)
    pulse.tap(q, "qpsk", every=5, max_elmts=2 * N, complex=True)
    sinks = [spu.sink_no(2 * N, spu.float32), spu.sink_no(2 * N, spu.float32)]
    sinks[0].send(t, auto_exec=False)
    sinks[1].send(q, auto_exec=False)
    _python_source.keep.extend(sinks)


def run(port=8050, host="127.0.0.1", layout=None, probes=False, browser=None):
    """Build the demo and serve it until Ctrl-C. Without ``layout``, the page is generated and "Save layout" writes
    ``spulse-demo.layout.json`` in the current folder (read back at the next ``spulse demo``)."""
    from .pulse import SPUlse

    layout = layout or str(Path.cwd() / "spulse-demo.layout.json")
    pulse = SPUlse(port=port, host=host, layout=layout, probes="all" if probes else None, browser=browser)
    build(pulse)
    pulse.run(n=20, sleep=0.02)   # about 1000 frames per second
