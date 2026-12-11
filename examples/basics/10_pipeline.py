"""A pipeline: three stages that run at the same time, each on its own thread(s).

    spulse run examples/basics/10_pipeline.py

The graph draws a block per stage; a link between two stages goes through a buffer (dashed). The push and pull tasks
that StreamPU puts between the stages are hidden: the gear of the graph shows them (Adaptors). The profile groups the
tasks by stage. A pipeline has no step by step: play, pause and stop.
"""
import streampu as spu

N = 256
src = spu.source_random(N, dtype=spu.int32)
work = [spu.incrementer(N, ns=20000, dtype=spu.int32) for _ in range(3)]   # 20 us each: the heavy stage
snk = spu.sink_no(N, spu.int32)

with spu.pipeline(buffer_size=16) as pipeline:
    with spu.stage():                  # stage 0: the source
        x = src.generate()[0]
    with spu.stage(n_threads=2):       # stage 1: the work, on two threads
        for w in work:
            x = w.increment(x)
    with spu.stage():                  # stage 2: an operator and the sink
        snk.send(spu.add(x, x))
