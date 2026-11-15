"""Le dashboard ADSB (examples/layouts/adsb_dashboard.json) sur la chaîne de synchronisation de trames, sans radio.

À lancer avec le Python de l'environnement ADSB (le paquet `adsb` compilé y est) :

    PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py [--port 8050]

puis ouvrir http://127.0.0.1:8050/dashboard. Pour le pas à pas sur la chaîne ADSB (44 tâches) :
`--layout examples/layouts/adsb_debug.json` ; voir docs/guide/debug.md.

Ce qui est réel : la chaîne (`Frame_Synchronizer_ADSB` et son banc de filtres), donc le graphe, le top et les
durées ; le curseur « Detection threshold », qui règle `frame_sync.threshold` comme dans app/adsb_radio.py.
Ce qui est simulé, faute de radio USRP : le gain, le niveau de la FIFO, les trames détectées et à CRC correct,
et le redémarrage demandé par « F ». Les libellés le disent. Les identifiants de sources sont ceux de
app/adsb_radio.py, c'est pourquoi le même layout sert avec la vraie radio.
"""
import argparse
import math
import threading
import time

import numpy as np
import streampu as spu
import adsb
import spulse

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8050)
parser.add_argument("--layout", default=None, help="layout à afficher (défaut : examples/layouts/adsb_dashboard.json)")
args = parser.parse_args()

# --- chaîne de synchronisation (celle de example/monitor_synchro.py) -----------------------------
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

seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
for ltsk in seq.get_tasks_per_threads():
    for tsk in ltsk:
        tsk.stats = True
        tsk.reset()

# --- la radio, simulée --------------------------------------------------------------------------
sim = {"gain": 40.0, "t0": time.time(), "detected": 0, "crc_ok": 0}


def loop():
    while run.gate():          # pause, stop, reset of the statistics and the step requests of the pages
        run.exec(seq, 10)      # exec_n_times(10), or the step a page asked for (debug mode)
        sim["detected"] += 3
        sim["crc_ok"] += 2
        time.sleep(0.01)


# --- les mêmes déclarations que app/adsb_radio.py ------------------------------------------------
layout = args.layout or str(spulse.__file__).rsplit("/spulse/", 1)[0] + "/examples/layouts/adsb_dashboard.json"
monitor = spulse.SequenceMonitor(seq, period=1.0, port=args.port, layout=layout)
monitor.add_rate("detected", lambda: sim["detected"], label="Detected frames (simulated)")
monitor.add_rate("crc_ok", lambda: sim["crc_ok"], label="CRC OK frames (simulated)")
monitor.add_control("gain", sim["gain"], 0, 76, step=0.5, label="RX gain", unit="dB",
                    hint="simulated: no radio", on_change=lambda v: sim.__setitem__("gain", v))
monitor.add_control("threshold", 0.3, 0.0, 1.0, step=0.01, label="Detection threshold",
                    on_change=lambda v: setattr(frame_sync, "threshold", v))
monitor.add_control("F", F, 2, 20, step=2, label="F", unit="samples / symbol", live=False,
                    hint="simulated: would restart the receiver", on_change=lambda v: None)
# the FIFO of the threaded radio is declared by SPUlse itself (scalar:fifo.radio_usrp); simulated here
monitor.add_scalar("fifo.radio_usrp", lambda: 8 + 7 * math.sin((time.time() - sim["t0"]) / 4), label="Radio_USRP FIFO (simulated)",
                   unit="frames", min=0, max=64)
run = monitor.add_run_control()   # pause, stop and step by step: possible here because this script owns the loop above
monitor.start()

worker = threading.Thread(target=loop)
worker.start()
try:
    while worker.is_alive():
        time.sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    run.stop()
    worker.join()
    monitor.stop()
