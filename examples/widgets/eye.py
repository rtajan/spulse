"""eye-diagram: symbols laid over each other. The more noise, the more closed the eye.

    .venv/bin/python examples/widgets/eye.py

Two-level symbols shaped by a half-sine pulse, 8 samples per symbol (`sps`). The slider sets the noise; `offset` moves the eye sideways
if the symbols do not start at the first sample.
"""
import numpy as np
import spulse
from _common import N, port, source

SPS = 8
rng = np.random.default_rng(1)
pulse_shape = np.sin(np.pi * (np.arange(SPS) + 0.5) / SPS)
noise = {"sigma": 0.1}


def baseband(out):
    bits = rng.choice([-1.0, 1.0], N // SPS)
    out[:] = np.repeat(bits, SPS) * np.tile(pulse_shape, N // SPS) + noise["sigma"] * rng.standard_normal(N)


LAYOUT = {"version": 1, "widgets": [
    {"id": "eye", "type": "eye-diagram", "source": "tap:baseband", "x": 0, "y": 0, "w": 8, "h": 9, "props": {"sps": SPS, "span": 2, "trail": 3}},
    {"id": "noise", "type": "slider", "source": "control:noise", "x": 8, "y": 0, "w": 4, "h": 2},
    {"id": "wave", "type": "iq-time", "source": "tap:baseband", "x": 8, "y": 2, "w": 4, "h": 7, "props": {"samples": 64}},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT)
pulse.tap(source("Baseband", baseband), "baseband", every=5, max_elmts=N)
pulse.add_control("noise", noise["sigma"], 0, 1, step=0.05, label="Noise", on_change=lambda v: noise.update(sigma=v))
pulse.run(n=10, sleep=0.02)
