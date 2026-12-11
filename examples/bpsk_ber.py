"""Uncoded BPSK over an AWGN channel: the bit error rate against Eb/N0, measured by a StreamPU sequence.

    .venv/bin/python examples/bpsk_ber.py [--port 8050]        then open http://127.0.0.1:8050/

The sequence, one frame of N bits at a time:

    Bits (random 0/1) -> 1 - 2b (BPSK: 0 -> +1, 1 -> -1) -> AWGN (I and Q) -> I < 0 (decision) -> b != b^ -> sum -> BER meter

The Eb/N0 slider sets the noise of the channel. Es = Eb = 1, so N0 = 10^(-Eb/N0 / 10) and each of I and Q gets a noise of
variance N0 / 2. The decision only reads I; Q only carries noise, so that the constellation shows the two clouds around
+1 and -1 growing as Eb/N0 goes down.

Step the slider (0.5 dB at a time) and wait a few seconds on each value: `ber-curve` gets one point per value, the mean of
what was measured there, next to the theory 0.5 erfc(sqrt(Eb/N0)) (dashed). Above 8 dB the errors are rare: wait longer.
*Clear* on the curve starts again.
"""
import argparse
import math

import numpy as np
import streampu as spu
import spulse

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8050)
args = parser.parse_args()

N = 8192                          # bits per frame
SHOWN = 1024                      # symbols the constellation and the histogram receive per frame
EBN0_MIN, EBN0_MAX = 0.0, 10.0
rng = np.random.default_rng(7)
level = {"ebn0": 4.0}


def sigma():
    """Standard deviation of the noise on I and on Q: sqrt(N0 / 2), with Eb = 1."""
    return math.sqrt(0.5 * 10 ** (-level["ebn0"] / 10))


def theory(ebn0_db):
    return 0.5 * math.erfc(math.sqrt(10 ** (ebn0_db / 10)))


# --- the sequence ------------------------------------------------------------------------------------------------------

bits = spu.source_random(N, dtype=spu.int32).generate()[0]                     # 0 or 1
symbols = spu.cast(spu.add(spu.mul(bits, np.full(N, -2, np.int32)), np.ones(N, np.int32)), spu.float32)   # 1 - 2b

channel = spu.Stateless()
channel.name = "AWGN"
add_noise = channel.create_task("add_noise")
channel.create_socket_in(add_noise, "x", N, spu.float32)
channel.create_socket_out(add_noise, "y", 2 * N, spu.float32)                  # I and Q interleaved


def awgn(module, task, frame_id):
    x = np.array(task.sockets[0], copy=False).reshape(-1)
    y = np.array(task.sockets[1], copy=False).reshape(-1)
    noise = rng.standard_normal(2 * N, dtype=np.float32) * np.float32(sigma())
    y[0::2] = x + noise[0::2]
    y[1::2] = noise[1::2]
    return 0


channel.create_codelet(add_noise, awgn)
received = add_noise(symbols)

# I < 0 -> 1. Compared in float32, then cast: with output_dtype=int32 the inputs would be cast first (-0.9 -> 0, not < 0)
decided = spu.cast(spu.less(received[0::2], np.zeros(N, np.float32)), spu.int32)
errors = spu.sum(spu.not_equal(bits, decided))

count = {"errors": 0, "bits": 0, "read_errors": 0, "read_bits": 0}            # since the last change of Eb/N0
meter = spu.Stateless()
meter.name = "BER meter"
accumulate = meter.create_task("accumulate")
meter.create_socket_in(accumulate, "errors", 1, spu.int32)


def add_errors(module, task, frame_id):
    count["errors"] += int(np.array(task.sockets[0], copy=False).reshape(-1)[0])
    count["bits"] += N
    return 0


meter.create_codelet(accumulate, add_errors)
accumulate(errors)

# --- the page ----------------------------------------------------------------------------------------------------------


def on_ebn0(value):
    level["ebn0"] = value
    count.update(errors=0, bits=0, read_errors=0, read_bits=0)
    pulse.log(f"Eb/N0 = {value:g} dB, theory {theory(value):.2e}")


def ber_since_last_read():
    """The rate over the bits counted since the previous reading (once per period): what `ber-curve` averages."""
    e, b = count["errors"], count["bits"]
    de, db = e - count["read_errors"], b - count["read_bits"]
    count["read_errors"], count["read_bits"] = e, b
    return de / db if db > 0 else 0.0


BER_TAB = [
    {"id": "intro", "type": "text", "x": 0, "y": 0, "w": 5, "h": 2, "props": {"text":
        "## Uncoded BPSK over AWGN\nStep **Eb/N0** and wait a few seconds on each value: one point per value, the theory dashed."}},
    {"id": "ebn0", "type": "slider", "source": "control:ebn0", "x": 5, "y": 0, "w": 5, "h": 2},
    {"id": "run", "type": "sequence-control", "x": 10, "y": 0, "w": 2, "h": 2},
    {"id": "constellation", "type": "constellation", "title": "Received symbols", "source": "tap:received", "x": 0, "y": 2, "w": 4, "h": 9,
     "props": {"range": 3, "trail": 2, "pointSize": 2, "ideal": [[1, 0], [-1, 0]]}},
    {"id": "curve", "type": "ber-curve", "title": "BER against Eb/N0", "sources": {"x": "control:ebn0", "y": "scalar:ber"},
     "x": 4, "y": 2, "w": 8, "h": 9,
     "props": {"xlabel": "Eb/N0 (dB)", "digits": 1, "settle": 2, "floor": 1e-7,
               "ref": [[x / 4, theory(x / 4)] for x in range(int(4 * EBN0_MIN), int(4 * EBN0_MAX) + 1)]}},
    {"id": "histogram", "type": "histogram", "title": "I received", "source": "tap:received", "x": 0, "y": 11, "w": 4, "h": 6,
     "props": {"of": "re", "bins": 80, "min": -4, "max": 4}},
    {"id": "ber_point", "type": "kpi", "source": "scalar:ber_point", "x": 4, "y": 11, "w": 3, "h": 3, "props": {"digits": 6}},
    {"id": "theory", "type": "kpi", "source": "scalar:ber_theory", "x": 4, "y": 14, "w": 3, "h": 3, "props": {"digits": 6}},
    {"id": "errors", "type": "kpi", "source": "scalar:errors", "x": 7, "y": 11, "w": 2, "h": 3, "props": {"digits": 0}},
    {"id": "bits", "type": "kpi", "source": "scalar:bits", "x": 7, "y": 14, "w": 2, "h": 3, "props": {"digits": 0}},
    {"id": "log", "type": "log", "x": 9, "y": 11, "w": 3, "h": 6},
]
CHAIN_TAB = [                                     # the tasks of the sequence, coloured by their share of time, and their table
    {"id": "graph", "type": "graph", "x": 0, "y": 0, "w": 7, "h": 18},
    {"id": "top", "type": "top", "x": 7, "y": 0, "w": 5, "h": 18},
]
LAYOUT = {"version": 1, "title": "BPSK BER", "grid": {"cols": 12, "rowHeight": 40, "gap": 8}, "tabs": [
    {"id": "ber", "title": "BER", "widgets": BER_TAB},
    {"id": "chain", "title": "Chain", "widgets": CHAIN_TAB},
]}

pulse = spulse.SPUlse(port=args.port, layout=LAYOUT, period=0.5, paused=False)
pulse.tap(received, "received", every=5, max_elmts=2 * SHOWN, complex=True)
pulse.add_control("ebn0", level["ebn0"], EBN0_MIN, EBN0_MAX, step=0.5, label="Eb/N0", unit="dB", on_change=on_ebn0)
pulse.add_scalar("ber", ber_since_last_read, label="Bit error rate")
pulse.add_scalar("ber_point", lambda: count["errors"] / count["bits"] if count["bits"] else 0.0, label="BER at this Eb/N0")
pulse.add_scalar("ber_theory", lambda: theory(level["ebn0"]), label="BER, theory")
pulse.add_scalar("errors", lambda: count["errors"], label="Errors counted")
pulse.add_scalar("bits", lambda: count["bits"], label="Bits sent")
pulse.log(f"{N} bits per frame, Eb/N0 = {level['ebn0']:g} dB")
pulse.run(n=10, sleep=0.002)
