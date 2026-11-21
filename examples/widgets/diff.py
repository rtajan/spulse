"""socket-diff: two frames compared element by element.

    .venv/bin/python examples/widgets/diff.py

`reference` is a ramp, `received` is the same ramp. Turn the switch on: three elements of `received` are wrong, and the widget says
how many differ, where the first one is, and by how much. `tol` is how far apart two elements may be and still count as equal.
"""
import numpy as np
import spulse
from _common import N, port, source

fault = {"on": 0}


def reference(out):
    out[:] = np.arange(N) / N


def received(out):
    out[:] = np.arange(N) / N
    if fault["on"]:
        out[[100, 101, 700]] += 0.5


LAYOUT = {"version": 1, "widgets": [
    {"id": "diff", "type": "socket-diff", "title": "received against reference", "sources": {"a": "tap:received", "b": "tap:reference"},
     "x": 0, "y": 0, "w": 9, "h": 8, "props": {"tol": 0}},
    {"id": "fault", "type": "toggle", "source": "control:fault", "x": 9, "y": 0, "w": 3, "h": 2},
    {"id": "led", "type": "status-led", "title": "Link", "source": "control:fault", "x": 9, "y": 2, "w": 3, "h": 2, "props": {"label": "Errors injected", "direction": "below", "good": 0.5}},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT)
pulse.tap(source("Reference", reference), "reference", every=5, max_elmts=N)
pulse.tap(source("Received", received), "received", every=5, max_elmts=N)
pulse.add_control("fault", 0, 0, 1, label="Inject errors", on_change=lambda v: fault.update(on=v))
pulse.run(n=10, sleep=0.02)
