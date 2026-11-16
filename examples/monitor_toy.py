"""Toy sequence watched by spulse.SequenceMonitor.

Run it, then open http://127.0.0.1:8050/ (also /graph and /top).
Ctrl+C to stop.
"""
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

# SPUlse builds the sequence from the tasks above, serves the pages and runs it: 1000 frames per batch, with some
# idle time so the load meter moves. Ctrl-C quits and prints the statistics.
spulse.SPUlse().run(n=1000, sleep=0.01, show_stats=True)
