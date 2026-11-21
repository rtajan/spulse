"""alerts and log: conditions on quantities, and the messages of the script.

    .venv/bin/python examples/widgets/alerts_log.py

Raise the temperature past 70: the alert holds, the change is listed with its time, and the script writes to the log with
`pulse.log(text, level)` (`info`, `warn`, `error`). The log also shows what SPUlse says: the sequence paused, the layout reloaded.
"""
import numpy as np
import spulse
from _common import port, source

source("Idle", lambda out: out.fill(0))
state = {"temperature": 50.0}


def on_temperature(value):
    state["temperature"] = value
    pulse.log(f"temperature set to {value:g} °C", "error" if value > 85 else "warn" if value > 70 else "info")


LAYOUT = {"version": 1, "widgets": [
    {"id": "temperature", "type": "slider", "source": "control:temperature", "x": 0, "y": 0, "w": 12, "h": 2},
    {"id": "alerts", "type": "alerts", "x": 0, "y": 2, "w": 6, "h": 6,
     "props": {"rules": [{"source": "scalar:temperature", "op": ">", "value": 70, "label": "Temperature above 70"},
                         {"source": "scalar:temperature", "op": ">", "value": 85, "label": "Temperature above 85"}]}},
    {"id": "log", "type": "log", "x": 6, "y": 2, "w": 6, "h": 6},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT)
pulse.add_control("temperature", state["temperature"], 20, 100, label="Temperature", unit="°C", on_change=on_temperature)
pulse.add_scalar("temperature", lambda: state["temperature"], label="Temperature", unit="°C")
pulse.log("script started")
pulse.run(n=10, sleep=0.05)
