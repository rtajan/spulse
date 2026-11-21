"""The ``records:log`` source: lines from the script, from SPUlse, and what the pages get."""
import json
import threading
import time
import urllib.request

import pytest

import spulse
from fake_sequence import FakeSequence


def read(monitor, path):
    with urllib.request.urlopen(monitor.url + path, timeout=5) as r:
        return json.loads(r.read())


@pytest.fixture
def monitor():
    m = spulse.SequenceMonitor(FakeSequence(), port=0, ws_port=False, period=0.05, layout={"version": 1, "widgets": []})
    m.start()
    yield m
    m.stop()


def lines(monitor):
    return (read(monitor, "/api/source?id=records:log")["data"] or {}).get("lines", [])


def wait_for(predicate, timeout=3):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_the_log_is_a_source_that_starts_empty(monitor):
    src = next(s for s in read(monitor, "/api/sources") if s["id"] == "records:log")
    assert src["type"] == "records" and src["label"] == "Log"
    assert read(monitor, "/api/source?id=records:log")["data"] == {"lines": [], "total": 0}


def test_a_line_reaches_the_page_on_the_next_period_with_its_level(monitor):
    monitor.log("link up")
    monitor.log("weak", "warn")
    assert wait_for(lambda: len(lines(monitor)) == 2)
    got = lines(monitor)
    assert [(l["level"], l["text"]) for l in got] == [("info", "link up"), ("warn", "weak")]
    assert all(abs(l["t"] - time.time()) < 5 for l in got)


def test_a_wrong_level_is_refused(monitor):
    with pytest.raises(ValueError, match="level must be one of info, warn, error"):
        monitor.log("x", "debug")


def test_only_the_last_lines_are_kept_and_long_ones_are_cut(monitor):
    for i in range(700):
        monitor.log(f"line {i}")
    monitor.log("x" * 5000)
    assert wait_for(lambda: len(lines(monitor)) == 500)
    value = read(monitor, "/api/source?id=records:log")["data"]
    assert value["total"] == 701 and value["lines"][-2]["text"] == "line 699" and len(value["lines"][-1]["text"]) == 2001


def test_logging_from_several_threads_loses_nothing(monitor):
    def work(k):
        for i in range(50):
            monitor.log(f"t{k} {i}")
    threads = [threading.Thread(target=work, args=(k,)) for k in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert wait_for(lambda: read(monitor, "/api/source?id=records:log")["data"]["total"] == 200)


def test_spulse_events_are_logged_when_the_layout_file_changes(tmp_path):
    path = tmp_path / "page.layout.json"
    path.write_text(json.dumps({"version": 1, "widgets": []}))
    m = spulse.SequenceMonitor(FakeSequence(), port=0, ws_port=False, period=0.05, layout=str(path))
    m.start()
    try:
        time.sleep(0.2)
        path.write_text("{ broken")
        assert wait_for(lambda: any("refused" in l["text"] for l in lines(m)))
        path.write_text(json.dumps({"version": 1, "widgets": []}))
        assert wait_for(lambda: any("reloaded" in l["text"] and l["level"] == "info" for l in lines(m)))
        assert next(l for l in lines(m) if "refused" in l["text"])["level"] == "error"
    finally:
        m.stop()
