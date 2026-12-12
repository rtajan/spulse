# Pipelines

A StreamPU pipeline cuts the graph into **stages** that run at the same time, each on its own thread(s). Two consecutive stages exchange the frames through a buffer: while a stage processes a frame, the stage before already processes the next ones. SPUlse shows a pipeline like a sequence, by stages.

```python
import streampu as spu

src = spu.source_random(256, dtype=spu.int32)
work = [spu.incrementer(256, ns=20000, dtype=spu.int32) for _ in range(3)]
snk = spu.sink_no(256, spu.int32)

with spu.pipeline(buffer_size=16) as pipeline:
    with spu.stage():                  # stage 0: the source
        x = src.generate()[0]
    with spu.stage(n_threads=2):       # stage 1: the work, on two threads
        for w in work:
            x = w.increment(x)
    with spu.stage():                  # stage 2: an operator and the sink
        snk.send(spu.add(x, x))
```

```
spulse run examples/basics/10_pipeline.py
```

The script has no line about SPUlse: `spulse run` finds the pipeline (a `with spu.pipeline()` block or a `spu.Pipeline`) as it finds a sequence. From Python, give it to `spulse.debug(pipeline)` or `spulse.SPUlse(pipeline)`.

## The graph

- **A block per stage**, titled `▤ Stage 1 · 2 threads`, around its tasks. The loops and conditions of a stage are blocks inside it (see [Control flow blocks](control-flow.md)).
- **A link between two stages is dashed** and says `buffer 16`: the frames go through the buffer of the next stage. Hover it: from which stage to which, and the size of the buffer (in frames).
- **Live flow**: under the link, `buffer 12 / 64` and a gauge give the frames waiting in the buffer, green when it is
  nearly empty, red when it is full; above a task that stops frames (a detector that finds nothing), `⊘ 97 % stopped ·
  8,100/s` gives the share of the frames reaching it that it stops, and their rate. The `flow-trend` widget keeps them
  over time: see [Flow of a pipeline](widgets.md#flow-of-a-pipeline). Give the monitor the `spu.pipeline()` block
  (`SequenceMonitor(pipe)`, not `pipe.pipeline`) so that it knows the size of the buffers.
- **The adaptors are hidden.** StreamPU joins two stages with an adaptor (`Adaptor_m_to_n`): its task `push` ends the first stage, its task `pull` starts the next. The graph draws the link straight from the producer to the consumer instead.

**Adaptors** is a setting of the graph widget, in its gear (off by default): on, the graph shows the `push` and `pull` tasks, and the dashed link goes from `push` to `pull`. In a layout: `{"type": "graph", "props": {"adaptors": true}}`; in the settings: `"graph.adaptors": true`.

## The profile

The table of the tasks has a part per stage, `Stage 1 · 2 threads`, with its share of the time; the shares of the tasks are computed within their stage. The adaptors are listed there even when the graph hides them: the time of a `pull` is the time its stage waits for frames (the stage before is too slow), the time of a `push`, the time it waits for room in the buffer (the stage after is too slow).

The durations are those of the first thread of each stage, as for a sequence on several threads.

## Run, pause, stop

Play, pause and stop work as for a sequence. Paused, the last stage waits, and the stages before it stop once their buffers are full; play restarts them where they were. Stopped, the pipeline can be started again from the page: every module is reset first.

This needs a pystreampu whose `Pipeline.exec` takes a stop condition (`Pipeline.exec(stop_condition)`, <https://github.com/rtajan/pystreampu>). With a pystreampu without it, SPUlse says so at start and the pipeline runs until a source is done: the graph, the profile and the probes still work.

## Probes

With `probes="all"` (what `spulse run` and `spulse.debug()` do), SPUlse builds the pipeline again with a probe on the sockets of each stage that has **one thread**: a probe is written by one thread, and a stage on several threads would clone it. The sockets of a stage with several threads are not observable: give the stage one thread while you look at them. A `spu.Pipeline` built by hand gets no probe (SPUlse cannot read its stages back to build it again): use a `with spu.pipeline()` block.

## What a pipeline cannot do

Step by step, breakpoints and the debug console are not available: the stages run at the same time, so there is no "next task" to stop before. The page says so when asked, and `spulse ctl step` or `break add` answer with the reason. For those, debug a stage as a sequence of its own, then put it back in the pipeline.
