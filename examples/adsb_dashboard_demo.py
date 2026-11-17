"""The ADSB frame synchronization chain, without a radio, in the debugger and profiler page.

Run it with the Python of the ADSB environment (the compiled `adsb` package is there):

    PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py [--port 8050]

then open http://127.0.0.1:8050/. For step-by-step on the ADSB chain (44 tasks):
`--debug` starts paused with a probe on every socket (a click on a task steps, the explorer shows the sockets, the breakpoints stop the chain); see docs/guide/debug.md.

What is real: the chain (`Frame_Synchronizer_ADSB` and its filter bank), hence the graph, the top and the
durations; the "Detection threshold" slider, which sets `frame_sync.threshold` as in app/adsb_radio.py.
What is simulated, for lack of a USRP radio: the gain, the FIFO level, the detected frames and those with a correct CRC,
and the restart requested by "F". The labels say so. The source identifiers are those of
app/adsb_radio.py, which is why the same page works with the real radio: the Controls widget lists them whatever the chain.
"""
import argparse
import math
import time

import numpy as np
import streampu as spu
import adsb
import spulse

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8050)
parser.add_argument("--layout", default=None, help="layout to display (default: the debugger and profiler page of the package)")
parser.add_argument("--debug", action="store_true", help="debug page (graph, socket explorer with plots, breakpoints), a probe on every socket, starts paused")
args = parser.parse_args()

# --- synchronization chain (the one of example/monitor_synchro.py) -----------------------------
frame_us = 120
F = 8
F2 = F // 2
frame_spls = frame_us * F
frame_sync = adsb._cpp.Frame_Synchronizer_ADSB_float32(F, 0.3)

x = np.float32(np.random.randn(frame_spls * 2) * 0.1)
upsampled_prbl = [1, 0] * F2 + [0, 0] * F2 + [1, 0] * F2 + [0, 0] * 4 * F2 + [1, 0] * F2 + [0, 0] * F2 + [1, 0] * F2 + [0, 0] * 6 * F2
d = 14
x[2 * d:2 * d + len(upsampled_prbl)] += upsampled_prbl

y = adsb.filter(x, [1] * F2, complex_data=True)
y.task.module.name = "Front end"
Y = adsb.multirate_split(y, F2, complex_data=True)
x_s = adsb.abs2(x)
y_s = adsb.filter(x_s, [1] * F2)
y_s.task.module.name = "Front end sq"
Y_s = adsb.multirate_split(y_s, F2)

Num, Denom = [], []
for i in range(F2):
    z_d6 = adsb.delay(Y[i], 6, complex_data=True)
    z_d8 = adsb.delay(Y[i], 8, complex_data=True)
    z_d13 = adsb.delay(Y[i], 13, complex_data=True)
    z_d15 = adsb.delay(Y[i], 15, complex_data=True)
    yy = z_d6 + z_d8 + z_d13 + z_d15
    Num.append(adsb.abs2(yy))
    ydenom = adsb.filter(Y_s[i], [F * 2] * 16)
    ydenom.task.module.name = "Energy" + str(i)
    Denom.append(ydenom)
frame_sync.synchronize(*Y, *Num, *Denom)

# --- the radio, simulated --------------------------------------------------------------------------
sim = {"gain": 40.0, "t0": time.time(), "detected": 0, "crc_ok": 0}


def simulate():  # after every batch, on the loop thread
    sim["detected"] += 3
    sim["crc_ok"] += 2


# --- the same declarations as app/adsb_radio.py ------------------------------------------------
# --debug: a probe on every socket, the debug page (graph, socket explorer, breakpoints), paused at start
pulse = spulse.SPUlse(port=args.port, layout=args.layout,
                      probes="all" if args.debug else None, paused=True if args.debug else None)
pulse.add_rate("detected", lambda: sim["detected"], label="Detected frames (simulated)")
pulse.add_rate("crc_ok", lambda: sim["crc_ok"], label="CRC OK frames (simulated)")
pulse.add_control("gain", sim["gain"], 0, 76, step=0.5, label="RX gain", unit="dB",
                  hint="simulated: no radio", on_change=lambda v: sim.__setitem__("gain", v))
pulse.add_control("threshold", 0.3, 0.0, 1.0, step=0.01, label="Detection threshold",
                  on_change=lambda v: setattr(frame_sync, "threshold", v))
pulse.add_control("F", F, 2, 20, step=2, label="F", unit="samples / symbol", live=False,
                  hint="simulated: would restart the receiver", on_change=lambda v: None)
# the FIFO of the threaded radio is declared by SPUlse itself (scalar:fifo.radio_usrp); simulated here
pulse.add_scalar("fifo.radio_usrp", lambda: 8 + 7 * math.sin((time.time() - sim["t0"]) / 4), label="Radio_USRP FIFO (simulated)",
                 unit="frames", min=0, max=64)
# SPUlse builds the sequence, serves the pages and runs it (pause, stop and step by step from the page; Ctrl-C quits)
pulse.run(n=10, sleep=0.01, each=simulate)
