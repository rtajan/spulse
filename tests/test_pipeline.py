"""Pipelines: the dot read by stages, the adaptors hidden behind links, the run control, and SPUlse on a real pipeline."""
import importlib.util
import json
import random
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from spulse import pipeline as pl
from spulse.dot_parser import parse_sequence_dot
from spulse.runcontrol import PAUSED, RUNNING, STOPPED, RunControl

DATA = Path(__file__).resolve().parent / "data"


def _wait(cond, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.02)
    return False


# --- the dot of a pipeline (tests/data/pipeline.dot: initializer | 3 incrementers on 2 threads | finalizer) ----------

def test_dot_of_a_pipeline_numbers_the_tasks_stage_after_stage():
    g = parse_sequence_dot((DATA / "pipeline.dot").read_text())
    assert [(t["id"], t["stage"], t["name"]) for t in g["tasks"]] == [
        (0, 0, "initialize"), (1, 0, "push"), (2, 1, "pull"), (3, 1, "increment"), (4, 1, "increment"),
        (5, 1, "increment"), (6, 1, "push"), (7, 2, "pull"), (8, 2, "finalize")]
    assert g["stages"] == [{"id": 0, "threads": 1}, {"id": 1, "threads": 2}, {"id": 2, "threads": 1}]
    adaptor = {(e["source"], e["target"]) for e in g["edges"] if e.get("adaptor")}
    assert adaptor == {(1, 2), (6, 7)}           # push -> pull, dashed in the dot
    assert {"source": 3, "target": 4, "sockets": [["out", "in"]]} in g["edges"]


def test_dot_of_a_sequence_has_no_stage():
    dot = (DATA / "pipeline.dot").read_text()
    g = parse_sequence_dot(dot.replace("Pipeline stage", "Something else"))
    assert "stages" not in g and all("stage" not in t for t in g["tasks"])


def _Module(cls, name=None):
    """A module whose class is named ``cls`` (``is_adaptor`` reads the class name)."""
    m = type(cls, (), {})()
    m.name = name or cls
    return m


class _Task:
    def __init__(self, name, module):
        self.name, self.module = name, module


class _View:
    """What ``describe`` reads from a ``PipelineView``, for the pipeline of tests/data/pipeline.dot."""

    def __init__(self):
        ini, inc, fin = _Module("Initializer"), _Module("Incrementer"), _Module("Finalizer")
        a0, a1 = _Module("Adaptor_m_to_n", "Adp_m_to_n_0"), _Module("Adaptor_m_to_n", "Adp_m_to_n_1")
        self.tasks = [_Task("initialize", ini), _Task("push", a0), _Task("pull", a0), _Task("increment", inc),
                      _Task("increment", inc), _Task("increment", inc), _Task("push", a1), _Task("pull", a1),
                      _Task("finalize", fin)]
        self.stage_of = [0, 0, 1, 1, 1, 1, 1, 2, 2]
        self.stages = [None] * 3
        self.threads = [1, 2, 1]
        self.buffers = [16, 4]

    stage_label = pl.PipelineView.stage_label


def test_describe_hides_the_adaptors_behind_links_through_a_buffer():
    g = parse_sequence_dot((DATA / "pipeline.dot").read_text())
    d = pl.describe(g, _View())
    assert d["adaptors"] == [1, 2, 6, 7]
    assert [s["label"] for s in d["stages"]] == ["Stage 0 · 1 thread", "Stage 1 · 2 threads", "Stage 2 · 1 thread"]
    assert [s["tasks"] for s in d["stages"]] == [[0, 1], [2, 3, 4, 5, 6], [7, 8]]
    assert [s["buffer"] for s in d["stages"]] == [None, 16, 4]
    assert sorted((e["source"], e["target"], e["buffer"], tuple(e["stages"])) for e in d["edges"]) == [
        (0, 3, 16, (0, 1)), (5, 8, 4, (1, 2))]
    assert all(e["sockets"] == [["out", "in"]] for e in d["edges"])


# --- the run control of a pipeline (a stand-in that calls the stop condition like StreamPU) ----------------------------

class _FakePipeline:
    is_pipeline = True

    def __init__(self):
        self.frames = 0

    def exec(self, stop):
        while True:
            self.frames += 1
            if stop():
                return


def test_exec_pipeline_runs_pauses_and_stops():
    resets = []
    run = RunControl(reset=lambda: resets.append(1))
    pipe = _FakePipeline()
    worker = threading.Thread(target=run.exec_pipeline, args=(pipe, 0.001), daemon=True)
    worker.start()
    assert _wait(lambda: pipe.frames > 5)
    run.set_state(PAUSED)
    time.sleep(0.05)
    frozen = pipe.frames
    time.sleep(0.1)
    assert pipe.frames <= frozen + 1              # the condition blocks while paused
    run.request_reset()
    assert _wait(lambda: resets)                  # a reset is applied even while paused
    run.set_state(RUNNING)
    assert _wait(lambda: pipe.frames > frozen + 5)
    run.set_state(STOPPED)
    worker.join(2)
    assert not worker.is_alive()                  # the condition returned True: exec returned


def test_no_step_for_a_pipeline_says_why():
    run = RunControl(paused=True)
    run.no_debug = "not available for a pipeline"
    with pytest.raises(ValueError, match="not available for a pipeline"):
        run.request_step(1)


# --- SPUlse on a real pipeline -------------------------------------------------------------------------------------------

def _streampu_runs_pipelines_with_a_condition():
    if importlib.util.find_spec("streampu") is None:
        return False
    import streampu as spu
    return "stop_condition" in (spu._ext.core._Pipeline.exec.__doc__ or "")


real = pytest.mark.skipif(not _streampu_runs_pipelines_with_a_condition(),
                          reason="needs a streampu with Pipeline.exec(stop_condition)")


def _pipeline():
    import streampu as spu

    N = 16
    src = spu.initializer(N, dtype=spu.int32)
    incs = [spu.incrementer(N, dtype=spu.int32) for _ in range(3)]
    fin = spu.finalizer(N, dtype=spu.int32)
    with spu.pipeline(buffer_size=8) as pipe:
        with spu.stage():
            x = src.initialize()
        with spu.stage(n_threads=2):
            for inc in incs:
                x = inc.increment(x)
        with spu.stage():
            y = spu.add(x, x)
            fin.finalize(y)
    return pipe


def _get(url, path):
    return json.load(urllib.request.urlopen(url + path, timeout=5))


@real
def test_spulse_shows_runs_pauses_and_stops_a_pipeline():
    import spulse

    port = random.randint(20000, 40000)
    pulse = spulse.SPUlse(_pipeline(), probes="all", paused=True, browser=False, port=port, ws_port=False,
                          layout={"version": 1, "widgets": []})
    pulse.start(sleep=0.001)
    url = f"http://127.0.0.1:{port}"
    fin = next(t for t in pulse.monitor.tasks if t.name == "finalize")
    try:
        graph = _get(url, "/api/source?id=graph")["data"]
        stages = graph["pipeline"]["stages"]
        assert [s["threads"] for s in stages] == [1, 2, 1]
        assert [s["buffer"] for s in stages] == [None, 8, 8]
        names = {t["id"]: t["name"] for t in graph["tasks"]}
        assert {names[i] for i in graph["pipeline"]["adaptors"]} == {"push", "pull"}
        hops = {(names[e["source"]], names[e["target"]]) for e in graph["pipeline"]["edges"]}
        assert hops == {("initialize", "increment"), ("increment", "perform")}
        # probes: on the stages with one thread only (initialize, the adder), not on the adaptors
        probed = {names[p["task"]] for p in graph.get("probes", [])}
        assert probed == {"initialize", "perform"}

        assert pulse.run_control.state_name == "paused"
        pulse.run_control.set_state(RUNNING)
        assert _wait(lambda: fin.n_calls > 20)        # frames reach the last stage
        snap = pulse.monitor.sample()
        assert [p["name"] for p in snap["parts"]] == ["Stage 0 · 1 thread", "Stage 1 · 2 threads", "Stage 2 · 1 thread"]
        assert {t["part"] for t in snap["tasks"]} == {0, 1, 2}

        pulse.run_control.set_state(PAUSED)
        time.sleep(0.2)
        calls = fin.n_calls
        time.sleep(0.2)
        assert fin.n_calls <= calls + 2               # paused: the last stage waits

        with pytest.raises(ValueError, match="pipeline"):
            pulse.run_control.request_step(1)

        pulse.run_control.set_state(STOPPED)
        assert _wait(lambda: pulse._worker is not None and pulse.run_control.state_name == "stopped")
        pulse.run_control.set_state(RUNNING)                               # started again: reset, then a new exec
        assert _wait(lambda: fin.n_calls > 20)
    finally:
        pulse.stop()
