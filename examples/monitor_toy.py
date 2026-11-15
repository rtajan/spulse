"""Toy sequence watched by spulse.SequenceMonitor.

Run it, then open http://127.0.0.1:8050/graph and http://127.0.0.1:8050/top.
Ctrl+C to stop.
"""
import threading
import time

import streampu as spu
import adsb  # only for the toy modules (CRC, modem)
import spulse

F = 10
CRC_POLYNOMIAL = "0xFFF409"
CRC_LENGTH = 24
MSG_LENGTH = 88
FRAME_LENGTH = MSG_LENGTH + CRC_LENGTH

rnd_source = spu.source_random(MSG_LENGTH, dtype=spu.int32)
crc_tx = adsb._cpp.CRC_polynomial_int32(MSG_LENGTH, CRC_POLYNOMIAL, CRC_LENGTH)
crc_rx = adsb._cpp.CRC_polynomial_int32(MSG_LENGTH, CRC_POLYNOMIAL, CRC_LENGTH)
modem = adsb._cpp.Modulator_PPM_int32_float32(FRAME_LENGTH, F)
sw = spu.Switcher(2, FRAME_LENGTH, spu.int32)
sink = spu.sink_no(FRAME_LENGTH, spu.int32)

crc_tx.name = "CRC TX"
crc_rx.name = "CRC RX"

x = rnd_source.generate()[0]
y = crc_tx.build(x)
s = modem.modulate(y)
y_hat = modem.demodulate(s)
crc_rx.check(y_hat)

# Only frames with a valid CRC reach the sink.
sw0, sw1 = sw.commute(y_hat, spu.int8(crc_rx.check.status == 0), auto_exec=False)
sink.send(sw1, auto_exec=False)

seq = spu.Sequence(spu._context_manager._opened_contexts[0]._firsts, 1)
for ltsk in seq.get_tasks_per_threads():
    for tsk in ltsk:
        tsk.stats = True
        tsk.reset()

stop = threading.Event()

def run():
    while not stop.is_set():
        seq.exec_n_times(1000)
        time.sleep(0.01)  # leave some idle time so the load meter moves

monitor = spulse.SequenceMonitor(seq, period=1.0, port=8050)
monitor.start()
worker = threading.Thread(target=run)
worker.start()

try:
    while worker.is_alive():
        time.sleep(0.5)
except KeyboardInterrupt:
    pass
finally:
    stop.set()
    worker.join()
    monitor.stop()

seq.show_stats(True)
