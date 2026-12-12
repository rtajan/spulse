"""StreamPU pipelines: a graph split into stages that run at the same time, each on its own thread(s).

A pipeline is built with ``with spu.pipeline(): with spu.stage(): ...`` (a ``PipelineBuilder``) or with
``spu.Pipeline(firsts, lasts, sep_stages, ...)``. Each stage is a sequence; two consecutive stages exchange the frames
through an adaptor (``Adaptor_m_to_n``) whose ``push`` task ends the first stage and whose ``pull`` task starts the next.

SPUlse shows a pipeline like a sequence, with:

- ``PipelineView``: what ``SequenceMonitor`` reads from a sequence (tasks, modules, dot, ``is_done``), for a pipeline.
  Its tasks are those of the first thread of each stage, stage after stage;
- ``describe``: the stages and the adaptors for the graph. The adaptors are hidden by default: the links that cross
  two stages go straight from the producer to the consumer, drawn as a buffer (option ``graph.adaptors``);
- ``rebuild_with_probes``: a built pipeline takes no new task; to observe its sockets, SPUlse unbinds the adaptors,
  puts the probes and builds a second pipeline from the same stages.

What a pipeline cannot do: step by step and data breakpoints (several threads run at the same time). It is run with
``Pipeline.exec(stop_condition)`` (pystreampu, branch ``develop``; without it the pipeline runs to its end, see
``PipelineView.can_stop``): the condition pauses it (it blocks: the last stage
waits, the other ones wait once their buffers are full) and stops it (see ``RunControl.exec_pipeline``).
"""

import re

_ADAPTOR = re.compile(r"^Adaptor")


def is_pipeline(obj):
    """True for a built ``Pipeline`` or a ``with spu.pipeline()`` block (``PipelineBuilder``)."""
    return type(obj).__name__ in ("Pipeline", "PipelineBuilder", "_Pipeline")


def _built(obj):
    """The C++ pipeline of a ``PipelineBuilder`` (its ``pipeline``), or the pipeline itself."""
    return obj.pipeline if type(obj).__name__ == "PipelineBuilder" else obj


def is_adaptor(task):
    """True for the ``push`` and ``pull`` tasks of the adaptors that StreamPU puts between the stages."""
    return bool(_ADAPTOR.match(type(task.module).__name__))


class PipelineView:
    """A pipeline seen as ``SequenceMonitor`` sees a sequence.

    ``get_tasks_per_threads()[0]`` holds the tasks of the first thread of every stage, stage after stage (the ids of the
    graph and of the statistics); the other lists, the tasks of the other threads of the stages. ``stage_of[i]`` is the
    stage of the task ``i``, ``threads[s]`` the number of threads of the stage ``s``, ``buffers[s]`` the size of the
    buffer between the stages ``s`` and ``s + 1`` (``None`` when it is not known).
    """

    is_pipeline = True

    def __init__(self, pipeline, buffers=None):
        self.source = pipeline           # what the script gave: a PipelineBuilder or a Pipeline
        self.pipeline = _built(pipeline)
        self.stages = list(self.pipeline.stages)
        self.threads = [len(st.get_tasks_per_threads()) for st in self.stages]
        if buffers is None:
            size = getattr(pipeline, "_buffer_size", None)
            descs = list(getattr(pipeline, "_stages", []))[1:]
            buffers = [size if getattr(d, "buffer_size", None) is None else d.buffer_size for d in descs] if descs else None
        self.buffers = list(buffers) if buffers else [None] * max(0, len(self.stages) - 1)
        self.tasks = []
        self.stage_of = []
        others = []
        self._pushes, self._pulls = [], []   # per stage: the push and pull tasks of all its threads
        for s, st in enumerate(self.stages):
            per_thread = st.get_tasks_per_threads()
            self.tasks.extend(per_thread[0])
            self.stage_of.extend([s] * len(per_thread[0]))
            others.extend(list(ts) for ts in per_thread[1:])
            every = [t for ts in per_thread for t in ts if is_adaptor(t)]
            self._pushes.append([t for t in every if t.name.startswith("push")])
            self._pulls.append([t for t in every if t.name.startswith("pull")])
        self._per_threads = [list(self.tasks)] + others

    # --- what SequenceMonitor and SPUlse read from a sequence -------------------------------------------------------

    def get_tasks_per_threads(self):
        return self._per_threads

    def buffer_levels(self):
        """The frames waiting in each buffer: ``levels[s]`` for the one between the stages ``s`` and ``s + 1``.

        The frames pushed by the stage ``s`` (all its threads) minus the frames pulled by the stage ``s + 1``, from the
        counters of the tasks (their statistics must be on). The counters are read one after the other while the stages
        run: the level is exact to within a frame, and kept between 0 and the size of the buffer when it is known.
        """
        levels = []
        for s in range(len(self.stages) - 1):
            pulled = sum(t.n_calls for t in self._pulls[s + 1])   # read first: a frame pulled was pushed before
            pushed = sum(t.n_calls for t in self._pushes[s])
            level = max(0, pushed - pulled)
            size = self.buffers[s] if s < len(self.buffers) else None
            levels.append(min(level, size) if size else level)
        return levels

    def get_modules_per_threads(self):
        return self.pipeline.get_modules_per_threads()

    def export_dot(self, path):
        self.pipeline.export_dot(path)

    def is_done(self):
        """A pipeline is done when a stage is (its source reached the end of its file)."""
        return any(st.is_done() for st in self.stages)

    def show_stats(self, *args):
        """One table per stage, on the standard output (the arguments of ``Sequence.show_stats`` do not apply)."""
        self.pipeline.show_stats()

    def exec(self, stop_condition):
        self.pipeline.exec(stop_condition)

    def can_stop(self):
        """True when this pystreampu runs a pipeline with a stop condition (``Pipeline.exec(stop_condition)``)."""
        doc = getattr(type(self.pipeline).exec, "__doc__", "") or ""
        return "stop_condition" in doc

    def stage_label(self, s):
        n = self.threads[s]
        return f"Stage {s} · {n} thread{'s' if n > 1 else ''}"


def describe(graph, view):
    """What the graph needs to draw ``view`` (a ``PipelineView``) by stages, ``graph`` aligned on ``view.tasks``:

    - ``stages``: ``{"id", "label", "threads", "tasks", "buffer"}`` per stage (``buffer``: size of its input buffer);
    - ``adaptors``: the ids of the ``push`` and ``pull`` tasks;
    - ``edges``: the links that replace them, from the producer of a ``push`` to the consumers of the matching
      ``pull`` (``in<k>`` of ``push`` is ``out<k>`` of ``pull``), with ``"buffer": size`` and ``"stages": [s, s + 1]``.

    The ``push -> pull`` links of ``graph`` (``"adaptor": True``) get their ``buffer`` and ``stages`` too.
    """
    ids_of = {}
    for i, s in enumerate(view.stage_of):
        ids_of.setdefault(s, []).append(i)
    stages = []
    for s in range(len(view.stages)):
        stages.append({"id": s, "label": view.stage_label(s), "threads": view.threads[s], "tasks": ids_of.get(s, []),
                       "buffer": view.buffers[s - 1] if s > 0 and s - 1 < len(view.buffers) else None})
    adaptors = [i for i, t in enumerate(view.tasks) if is_adaptor(t)]
    kind = {i: view.tasks[i].name for i in adaptors}          # "push" or "pull"
    module = {i: view.tasks[i].module.name for i in adaptors}   # Adp_m_to_n_<k>: the same for the push and the pull of an adaptor
    incoming, outgoing = {}, {}                                # push id -> [(producer, out socket, k)], pull id -> [(k, consumer, in socket)]
    for e in graph["edges"]:
        for a, b in e["sockets"]:
            if kind.get(e["target"], "").startswith("push") and b.startswith("in"):
                incoming.setdefault(e["target"], []).append((e["source"], a, b[2:]))
            if kind.get(e["source"], "").startswith("pull") and a.startswith("out"):
                outgoing.setdefault(e["source"], []).append((a[3:], e["target"], b))
    merged = {}
    for push, feeds in incoming.items():
        pulls = [p for p in adaptors if kind[p].startswith("pull") and module[p] == module[push]]
        for pull in pulls:
            for producer, out_name, k in feeds:
                for k2, consumer, in_name in outgoing.get(pull, []):
                    if k2 != k:
                        continue
                    key = (producer, consumer)
                    if key not in merged:
                        s0, s1 = view.stage_of[producer], view.stage_of[consumer]
                        merged[key] = {"source": producer, "target": consumer, "sockets": [], "stages": [s0, s1],
                                       "buffer": stages[s1]["buffer"] if s1 < len(stages) else None}
                    merged[key]["sockets"].append([out_name, in_name])
    for e in graph["edges"]:   # the push -> pull links, drawn when the adaptors are shown: the buffer they go through
        if e.get("adaptor") and e["target"] < len(view.stage_of):
            s1 = view.stage_of[e["target"]]
            e["stages"] = [view.stage_of[e["source"]], s1]
            e["buffer"] = stages[s1]["buffer"] if s1 < len(stages) else None
    return {"stages": stages, "adaptors": adaptors, "edges": list(merged.values())}


def rebuild_with_probes(pipeline, probe_all):
    """A built pipeline takes no new task: unbind its adaptors, put the probes (``probe_all(firsts, skip)``) on the
    sockets of the tasks, and build a second pipeline from the same stages, each probe in the stage of the task it
    observes. Returns ``(PipelineView, probes)``; the first pipeline is not executed. Only for a ``with spu.pipeline()``
    block (it keeps the description of its stages); another pipeline is kept, without probes. The stages with several
    threads get no probe: a probe would be cloned on each thread, and it is written by one thread only."""
    import streampu as spu

    if type(pipeline).__name__ != "PipelineBuilder" or not getattr(pipeline, "_sep_stages", None):
        return PipelineView(pipeline), []
    old = pipeline.pipeline
    sep = [[list(f), list(lasts), list(x)] for f, lasts, x in pipeline._sep_stages]
    stage_of, threads, tasks = {}, [], []
    for s, stage in enumerate(old.stages):
        per_thread = stage.get_tasks_per_threads()
        threads.append(len(per_thread))
        for t in per_thread[0]:
            stage_of[id(t)] = s
            tasks.append(t)

    def skip(task):
        s = stage_of.get(id(task))
        return is_adaptor(task) or s is None or threads[s] > 1

    old.unbind_adaptors()
    # the tasks created in the `with` block (an operator) are not in the main context of the script: look among the stages
    probes = probe_all(list(pipeline._pipeline_firsts), skip=skip, candidates=tasks)
    if not probes:
        old.bind_adaptors()
        return PipelineView(pipeline), []
    for p in probes:
        s = stage_of.get(id(p.source_task))
        if s is None:
            continue
        # as the builder says it, a last task has no consumer in its stage: the probe is one, and it is a last task itself
        # (the exploration of a stage stops at its last tasks, it would not reach the probe)
        sep[s][1] = [t for t in sep[s][1] if t is not p.source_task] + [p.task]
    descs = list(pipeline._stages)
    later = descs[1:]
    built = spu.Pipeline(
        list(pipeline._pipeline_firsts),
        list(pipeline._pipeline_lasts) + [p.task for p in probes],
        sep,
        [d.n_threads for d in descs],
        [pipeline._buffer_size if d.buffer_size is None else d.buffer_size for d in later],
        [pipeline._active_waiting if d.active_waiting is None else d.active_waiting for d in later],
        [d.thread_pinning for d in descs],
        [d.puids for d in descs] if any(d.puids for d in descs) else [],
    )
    buffers = [pipeline._buffer_size if d.buffer_size is None else d.buffer_size for d in later]
    return PipelineView(built, buffers), probes
