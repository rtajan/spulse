"""trend: a quantity over the last half minute, with a limit that warns and one that alarms.

    .venv/bin/python examples/widgets/trend.py

A temperature wanders up and down. The orange line is `warn`, the red one `alarm`. The wheel zooms the time axis, a double click goes back.
"""
import numpy as np
import spulse
from _common import port, source

source("Idle", lambda out: out.fill(0))
rng = np.random.default_rng(4)
temperature = {"value": 50.0}


def read():
    temperature["value"] = float(np.clip(temperature["value"] + rng.normal(0, 1.5), 20, 95))
    return temperature["value"]


LAYOUT = {"version": 1, "widgets": [
    {"id": "trend", "type": "trend", "source": "scalar:temperature", "x": 0, "y": 0, "w": 9, "h": 8,
     "props": {"window": 30, "warn": 70, "alarm": 85, "unit": "°C"}},
    {"id": "now", "type": "kpi", "source": "scalar:temperature", "x": 9, "y": 0, "w": 3, "h": 2},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT, period=0.25)
pulse.add_scalar("temperature", read, label="Temperature", unit="°C")
pulse.run(n=10, sleep=0.05)
