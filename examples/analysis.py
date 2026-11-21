"""A small link to analyse: the widgets for measures, comparisons and logs (StreamPU only).

    .venv/bin/python examples/analysis.py [--port 8050] [--layout analysis]

Three sources, three taps, one control and two quantities:
- "Baseband": two-level symbols shaped by a half-sine pulse, 8 samples per symbol, in noise: tap `baseband`;
- "QPSK": noisy, slightly rotated QPSK symbols, tap `qpsk`; "Reference": the same symbols without the noise, tap `reference`;
- the control `snr_db` sets the noise of the two noisy sources; the quantities `snr` and `ber` are what the link would measure
  at that level. Sweep the control and `ber-curve` draws the error rate against it.
"""
import argparse
import math
import time
import numpy as np
import streampu as spu
import spulse

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8050)
parser.add_argument("--layout", default=None, help="layout: path or name (default: analysis.layout.json if it exists)")
args = parser.parse_args()

N, SPS = 1024, 8
rng = np.random.default_rng(2)
level = {"snr_db": 12.0}
last = {"clean": np.zeros(N, complex)}
pulse_shape = np.sin(np.pi * (np.arange(SPS) + 0.5) / SPS)


def noise_amplitude():
    return 10 ** (-level["snr_db"] / 20)


def source(name, size, make):
    """A source module with one task, ``generate``, whose output socket (``size`` floats) is filled by ``make(out)``."""
    module = spu.Stateless()
    module.name = name
    task = module.create_task("generate " + name.split()[0].lower())
    module.create_socket_out(task, "out", size, spu.float32)

    def codelet(mod, tsk, frame_id):
        make(np.array(tsk.sockets[0], copy=False).reshape(-1))
        return 0

    module.create_codelet(task, codelet)
    return task()


def baseband(out):
    bits = rng.choice([-1.0, 1.0], N // SPS)
    out[:] = np.repeat(bits, SPS) * np.tile(pulse_shape, N // SPS) + noise_amplitude() * rng.standard_normal(N)


def qpsk(out):
    clean = (rng.choice([-1, 1], N) + 1j * rng.choice([-1, 1], N)) / np.sqrt(2) * np.exp(1j * 0.15)
    last["clean"] = clean
    z = clean + noise_amplitude() * (rng.standard_normal(N) + 1j * rng.standard_normal(N)) / np.sqrt(2)
    out[0::2], out[1::2] = z.real, z.imag


def reference(out):
    out[0::2], out[1::2] = last["clean"].real, last["clean"].imag


pulse = spulse.SPUlse(port=args.port, layout=args.layout, paused=False)   # a live demo: no frame waits for play
wave = source("Baseband", N, baseband)
iq = source("QPSK", 2 * N, qpsk)
ref = source("Reference", 2 * N, reference)
pulse.tap(wave, "baseband", every=5, max_elmts=N)
pulse.tap(iq, "qpsk", every=5, max_elmts=2 * N, complex=True)
pulse.tap(ref, "reference", every=5, max_elmts=2 * N, complex=True)
for s, size in ((wave, N), (iq, 2 * N), (ref, 2 * N)):
    spu.sink_no(size, spu.float32).send(s, auto_exec=False)


def on_snr(value):
    level["snr_db"] = value
    pulse.log(f"snr set to {value:g} dB", "warn" if value < 6 else "info")


def ber():
    return max(0.5 * math.erfc(math.sqrt(10 ** (level["snr_db"] / 10))), 0.0)   # what QPSK would measure at that SNR


pulse.add_control("snr_db", level["snr_db"], 0, 20, step=0.5, label="SNR", unit="dB", on_change=on_snr)
pulse.add_scalar("snr", lambda: level["snr_db"] + 0.3 * math.sin(time.time()), label="Measured SNR", unit="dB", min=0, max=20)
pulse.add_scalar("ber", ber, label="Bit error rate")
pulse.log("link started")
pulse.run(n=20, sleep=0.02)
