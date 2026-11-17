"""SPUlse on a real StreamPU chain: the sequence built by SPUlse, probes on every output socket."""
import json
import random
import time
import urllib.request

import pytest

spu = pytest.importorskip("streampu")
import spulse  # noqa: E402
from spulse.tap import probe_all, tasks_from  # noqa: E402

N = 256


def chain():
    """source -> add -> cast -> sink; returns the first task."""
    src = spu.source_random(N, dtype=spu.int32)
    x = src.generate()[0]
    y = spu.add(x, x)
    z = spu.cast(y, spu.float32)
    spu.sink_no(N, spu.float32).send(z, auto_exec=False)
    return src.generate


def _get(url):
    with urllib.request.urlopen(url, timeout=3) as r:
        return r.read()


def test_tasks_from_walks_the_chain_in_order():
    first = chain()
    names = [t.module.name.split("<")[0] for t in tasks_from([first])]
    assert names[0] == "Source_random" and names[-1] == "Sink_NO" and len(names) == 4


def test_probe_all_puts_an_idle_probe_on_every_data_output():
    first = chain()
    taps = probe_all([first])
    sockets = sorted(t.source_socket for t in taps)
    assert sockets == ["out", "out", "out_count", "out_data"]      # no status socket, nothing on the sink
    assert all(t.auto and not t.enabled for t in taps)
    assert len({t.name for t in taps}) == len(taps)
    seq = spu.Sequence([first], 1)
    seq.exec_n_times(10)
    assert all(t.calls == 10 and t.captured == 0 for t in taps)   # idle: counted, not copied


def test_spulse_builds_the_sequence_with_probes_and_a_page_observes_one():
    first = chain()
    pulse = spulse.SPUlse(firsts=[first], probes="all", port=random.randint(20000, 40000), ws_port=False, browser=False)
    pulse.start(n=10, sleep=0.001)
    try:
        graph = json.loads(_get(pulse.url + "/api/graph"))
        probes = graph.get("probes", [])
        assert len(probes) == 4 and all(p["auto"] for p in probes)
        layout = json.loads(_get(pulse.url + "/api/layout"))
        widgets = [w for t in layout["tabs"] for w in t["widgets"]]
        assert not any(w.get("source", "").startswith("tap:") for w in widgets)  # probes are not all put on the page
        sid = probes[0]["id"]
        _get(pulse.url + "/api/source?id=" + sid)            # a page polls it: the tap copies
        for _ in range(50):
            body = _get(pulse.url + "/api/source?id=" + sid)
            if body[:1] != b"{":                              # a binary frame, not {"data": null}
                break
            time.sleep(0.05)
        assert body[:1] != b"{"
        state = {t["name"]: t for t in json.loads(_get(pulse.url + "/api/taps"))}
        assert state[probes[0]["name"]]["captured"] > 0
        assert sum(t["captured"] for t in state.values()) == state[probes[0]["name"]]["captured"]  # only the observed one
    finally:
        pulse.stop()


def test_spulse_steps_the_sequence_it_runs():
    first = chain()
    pulse = spulse.SPUlse(firsts=[first], port=random.randint(20000, 40000), ws_port=False, browser=False)
    pulse.start(n=5, sleep=0.001)
    try:
        pulse.set_control("sequence", 2)                         # pause, as the page does
        time.sleep(0.2)
        pulse.set_control("debug_step", 1)                       # next task
        for _ in range(50):
            pos = pulse.monitor.sources.latest("state:debug")[1]
            if pos.get("mid_frame"):
                break
            time.sleep(0.05)
        assert pos["can_step"] and pos["mid_frame"] and pos["last"] is not None
    finally:
        pulse.stop()


def test_probe_all_skips_the_sockets_a_tap_already_observes():
    first = chain()
    add_out = tasks_from([first])[1]                                 # the add task: source -> add -> cast -> sink
    spulse.tap(add_out["out"], "declared")
    taps = probe_all([first])
    assert all(not (t.source_task is add_out and t.source_socket == "out") for t in taps)
    assert sorted(t.source_socket for t in taps) == ["out", "out_count", "out_data"]
