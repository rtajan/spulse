"""Le minimum pour déboguer une séquence : le script construit ses modules, puis `spulse.debug()`.

    .venv/bin/python examples/debug_quickstart.py

La page s'ouvre, la séquence attend ▶ ; une sonde est posée sur chaque socket, l'explorateur lit leurs valeurs.
"""
import numpy as np
import streampu as spu

import spulse

N = 256
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
spu.sink_no(N, spu.int32).send(y, auto_exec=False)

spulse.debug()
