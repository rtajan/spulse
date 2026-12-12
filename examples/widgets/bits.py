"""bit-viewer, recorder and the threshold of iq-time: the bits of a frame with their fields, and a recording.

    .venv/bin/python examples/widgets/bits.py

A source sends frames of a small protocol as soft values (+1 for a 1, -1 for a 0, plus noise): an 8-bit sync word,
a 4-bit type, a 16-bit address, a 12-bit counter, 4 characters of text and a 16-bit checksum. The bit viewer decides
each bit against 0 and decodes the fields. The samples in time show the threshold of the decision: drag the line (or
move the slider) to change it, and watch the bits go wrong once it leaves the gap between -1 and +1. The recorder
writes a few seconds of the soft values to ``recordings/`` beside this script, as SigMF.
"""
import numpy as np
import spulse
from _common import port, source

N = 88
rng = np.random.default_rng(7)
state = {"count": 0, "threshold": 0.0, "noise": 0.25}


def bits_of(value, n):
    return [(value >> (n - 1 - k)) & 1 for k in range(n)]


def make(out):
    state["count"] = (state["count"] + 1) % 4096
    b = bits_of(0xA7, 8) + bits_of(3, 4) + bits_of(0x1F2E, 16) + bits_of(state["count"], 12)
    for c in "SPU!":
        b += bits_of(ord(c), 8)
    b += bits_of(sum(b) * 2654435761 % 65536, 16)   # a checksum of the bits before it
    soft = 2.0 * np.array(b, np.float32) - 1 + rng.normal(0, state["noise"], N).astype(np.float32)
    decided = (soft > state["threshold"]).astype(np.float32)   # the decision the threshold drives
    out[:N] = soft
    out[N:] = decided


x = source("Frames", make, size=2 * N)
soft = x   # one socket: the soft values, then the decided bits
tap = spulse.tap(soft, "frame", max_elmts=2 * N)

FIELDS = [{"name": "sync", "start": 0, "len": 8, "format": "hex"}, {"name": "type", "start": 8, "len": 4, "format": "dec"},
          {"name": "address", "start": 12, "len": 16, "format": "hex"}, {"name": "counter", "start": 28, "len": 12, "format": "dec"},
          {"name": "text", "start": 40, "len": 32, "format": "ascii"}, {"name": "checksum", "start": 72, "len": 16, "format": "hex"}]
LAYOUT = {"version": 1, "widgets": [
    {"id": "bits", "type": "bit-viewer", "title": "Decided bits", "source": "tap:frame", "x": 0, "y": 0, "w": 8, "h": 6,
     "props": {"offset": N, "length": N, "bitsPerRow": 40, "group": 4, "fields": FIELDS}},
    {"id": "rec", "type": "recorder", "source": "tap:frame", "x": 8, "y": 0, "w": 4, "h": 4, "props": {"seconds": 2, "fs": 1000}},
    {"id": "threshold", "type": "slider", "source": "control:threshold", "x": 8, "y": 4, "w": 4, "h": 2},
    {"id": "soft", "type": "iq-time", "title": "Soft values", "x": 0, "y": 6, "w": 12, "h": 6,
     "sources": {"source": "tap:frame", "threshold": "control:threshold"}, "props": {"samples": N, "thresholdLabel": "decision"}},
]}

pulse = spulse.SPUlse(port=port(), layout=LAYOUT)
pulse.add_control("threshold", 0.0, -1.5, 1.5, step=0.05, label="Decision threshold",
                  on_change=lambda v: state.update(threshold=float(v)))
pulse.run(n=1, sleep=0.001)
