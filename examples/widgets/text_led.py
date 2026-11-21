"""text and status-led: a title, a control, and pastilles that turn green, orange or red.

    .venv/bin/python examples/widgets/text_led.py

Move the slider: the level follows it, and its pastille goes red below 10 and orange below 20. The switch is a 0/1 control:
a control is green when on, with no threshold to give.
"""
import numpy as np
import spulse
from _common import port, source

source("Idle", lambda out: out.fill(0))
state = {"level": 25}

LAYOUT = {"version": 1, "widgets": [
    {"id": "title", "type": "text", "x": 0, "y": 0, "w": 12, "h": 2,
     "props": {"text": "# Status\nA **level** and a **switch**; green is good, orange asks for attention, red is a problem.", "size": "large"}},
    {"id": "level", "type": "slider", "source": "control:level", "x": 0, "y": 2, "w": 8, "h": 2},
    {"id": "led", "type": "status-led", "title": "Level", "source": "scalar:level", "x": 8, "y": 2, "w": 4, "h": 2, "props": {"good": 20, "warn": 10, "digits": 0}},
    {"id": "enabled", "type": "toggle", "source": "control:enabled", "x": 0, "y": 4, "w": 8, "h": 2},
    {"id": "led2", "type": "status-led", "title": "Enabled", "source": "control:enabled", "x": 8, "y": 4, "w": 4, "h": 2},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT)
pulse.add_control("level", state["level"], 0, 40, label="Level", on_change=lambda v: state.update(level=v))
pulse.add_control("enabled", 1, 0, 1, label="Enabled")
pulse.add_scalar("level", lambda: state["level"], label="Level", min=0, max=40)
pulse.run(n=10, sleep=0.05)
