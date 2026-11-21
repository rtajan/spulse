"""periodogram with peaks and a readout: the strongest lines are marked, and the pointer reads the spectrum.

    .venv/bin/python examples/widgets/peaks.py

Three tones at 0.05, 0.2 and 0.31 cycle per sample, of amplitudes 1, 0.5 and 0.1, in noise. `peaks: 3` marks them with their frequency and
level; move the pointer over the spectrum for the value under it (`readout`).
"""
import numpy as np
import spulse
from _common import N, port, source

rng = np.random.default_rng(5)
n0 = {"n": 0}


def tones(out):
    n = n0["n"] + np.arange(N)
    n0["n"] += N
    out[:] = np.sin(2 * np.pi * 0.05 * n) + 0.5 * np.sin(2 * np.pi * 0.2 * n) + 0.1 * np.sin(2 * np.pi * 0.31 * n) + 0.01 * rng.standard_normal(N)


LAYOUT = {"version": 1, "widgets": [
    {"id": "spectrum", "type": "periodogram", "source": "tap:tones", "x": 0, "y": 0, "w": 12, "h": 9, "props": {"nfft": 2048, "peaks": 3, "ymin": -90, "ymax": 10}},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT)
pulse.tap(source("Tones", tones), "tones", every=5, max_elmts=N)
pulse.run(n=10, sleep=0.02)
