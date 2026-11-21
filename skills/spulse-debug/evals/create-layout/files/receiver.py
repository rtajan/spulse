"""A noisy tone goes through a gain stage; the script declares a gain control, two quantities and a tap."""
import numpy as np
import streampu as spu
import spulse

N = 1024
rng = np.random.default_rng(3)
t = {"n": 0}
quality = {"snr": 12.0, "ber": 1e-3}

source = spu.Stateless()
source.name = "Tone"
task = source.create_task("generate")
source.create_socket_out(task, "out", N, spu.float32)


def generate(module, task, frame_id):
    out = np.array(task.sockets[0], copy=False).reshape(-1)
    n = t["n"] + np.arange(N)
    t["n"] += N
    out[:] = np.sin(2 * np.pi * 0.05 * n) + 0.1 * rng.standard_normal(N)
    return 0


source.create_codelet(task, generate)

gain = {"value": 1.0}
x = task()
y = spu.mul(x, np.float32(1.0))
spu.sink_no(N, spu.float32).send(y, auto_exec=False)

spulse.tap(y, "wave")

pulse = spulse.SPUlse()
pulse.add_control("gain", 10, 0, 40, unit="dB", on_change=lambda v: gain.update(value=v))
pulse.add_scalar("snr", lambda: quality["snr"], label="SNR", unit="dB", min=0, max=40)
pulse.add_scalar("ber", lambda: quality["ber"], label="Bit error rate")
pulse.run(n=10, sleep=0.01)
