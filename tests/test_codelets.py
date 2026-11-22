"""The Python function of a task, found again from the task (spulse/codelets.py) and served on /api/task_source."""
import functools
import importlib.util
import json
import random
import urllib.error
import urllib.request

import pytest

import spulse
from spulse.codelets import _function, locate

pytestmark = pytest.mark.skipif(importlib.util.find_spec("streampu") is None, reason="streampu not installed")


def test_the_function_behind_a_codelet():
    def plain(module, task, frame):
        return 0

    class Gen:
        def method(self, module, task, frame):
            return 0

        def __call__(self, module, task, frame):
            return 0

    assert _function(plain) is plain
    assert _function(functools.partial(plain, 1)) is plain
    assert _function(Gen().method) is Gen.method
    assert _function(Gen()) is Gen.__call__


def _sequence():
    import streampu as spu

    def generate(module, task, frame):
        return 0

    source = spu.Stateless()
    task = source.create_task("generate")
    source.create_socket_out(task, "out", 4, spu.float32)
    source.create_codelet(task, generate)
    y = task()
    z = spu.add(y, y)
    spu.sink_no(4, spu.float32).send(z, auto_exec=False)
    return spu.Sequence(task), generate, task


def test_a_python_task_is_located_and_a_native_one_is_not():
    seq, generate, task = _sequence()
    found = locate(task)
    assert found["kind"] == "python" and found["file"] == __file__
    assert found["line"] == generate.__code__.co_firstlineno and found["name"].endswith("generate")
    native = [t for t in seq.get_tasks_per_threads()[0] if t.module.name != task.module.name]
    assert native and locate(native[0])["kind"] == "native" and "native" in locate(native[0])["error"]


def test_the_monitor_serves_the_source_of_a_task():
    seq, generate, task = _sequence()
    pulse = spulse.SPUlse(seq, port=random.randint(20000, 40000), ws_port=False, layout={"version": 1, "widgets": []}, browser=False)
    pulse.start(n=1)
    try:
        def get(i):
            try:
                return 200, json.load(urllib.request.urlopen(f"{pulse.url}/api/task_source?id={i}", timeout=5))
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)

        names = [t.name for t in pulse.monitor.tasks]
        code, body = get(names.index("generate"))
        assert code == 200 and body["file"] == __file__ and body["line"] == generate.__code__.co_firstlineno
        assert len(names) > 1 and get(1 - names.index("generate") if len(names) == 2 else len(names) - 1)[0] == 404   # a native task
        assert get(999)[0] == 404 and get("x")[0] == 404
    finally:
        pulse.stop()
