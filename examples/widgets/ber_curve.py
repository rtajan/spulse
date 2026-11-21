"""ber-curve: an error rate against the parameter you sweep.

    .venv/bin/python examples/widgets/ber_curve.py

Move the Eb/N0 slider by steps and wait a few seconds on each: the curve gets one point per value, the mean of what was measured
there, next to the theory (dashed). A rate of zero sits on the `floor`, as an empty circle. *Clear* starts again.
"""
import math

import numpy as np
import spulse
from _common import port, source

source("Idle", lambda out: out.fill(0))
rng = np.random.default_rng(3)
level = {"ebn0": 4.0}


def theory(db):
    return 0.5 * math.erfc(math.sqrt(10 ** (db / 10)))


def measure():
    return theory(level["ebn0"]) * math.exp(rng.normal(0, 0.15))      # the theory, with a little measurement noise


LAYOUT = {"version": 1, "widgets": [
    {"id": "slider", "type": "slider", "source": "control:ebn0", "x": 0, "y": 0, "w": 12, "h": 2},
    {"id": "curve", "type": "ber-curve", "title": "BPSK", "sources": {"x": "control:ebn0", "y": "scalar:ber"}, "x": 0, "y": 2, "w": 12, "h": 9,
     "props": {"xlabel": "Eb/N0 (dB)", "digits": 1, "settle": 1, "ref": [[db / 2, theory(db / 2)] for db in range(0, 25)]}},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT, period=0.5)
pulse.add_control("ebn0", level["ebn0"], 0, 12, step=0.5, label="Eb/N0", unit="dB", on_change=lambda v: level.update(ebn0=v))
pulse.add_scalar("ber", measure, label="Bit error rate")
pulse.run(n=10, sleep=0.05)
