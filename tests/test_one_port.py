"""The WebSocket on the HTTP port: one port to open, one SSH tunnel, the page connects to the address it came from."""
import asyncio
import json
import socket
import threading
import urllib.request

import pytest

pytest.importorskip("websockets")
from websockets.asyncio.client import connect  # noqa: E402

import spulse  # noqa: E402
from fake_sequence import FakeSequence  # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def monitor():
    m = spulse.SequenceMonitor(FakeSequence(), period=0.05, port=free_port(), layout={"version": 1, "widgets": []})
    m.add_control("gain", 10, 0, 60)
    m.start()
    yield m
    m.stop()


def get(url):
    with urllib.request.urlopen(url, timeout=3) as r:
        return json.loads(r.read())


async def talk(url):
    """What a page does: hello, subscribe, set a control, until the new value and a sample of the stats arrived."""
    async with connect(url, open_timeout=3) as ws:
        hello = json.loads(await asyncio.wait_for(ws.recv(), 3))
        await ws.send(json.dumps({"op": "subscribe", "sources": ["control:gain", "task_stats"], "id": 1}))
        await ws.send(json.dumps({"op": "set", "source": "control:gain", "value": 42, "id": 2}))
        seen = {}
        while not ({"control:gain", "task_stats"} <= set(seen) and seen["control:gain"] == 42):
            m = json.loads(await asyncio.wait_for(ws.recv(), 3))
            if m.get("op") == "data":
                seen[m["source"]] = m["data"]
        return hello, seen


def test_websocket_and_pages_share_the_http_port(monitor):
    info = get(monitor.url + "/api/info")
    assert info["ws_port"] == monitor.port and info["ws_same_port"] is True
    hello, seen = asyncio.run(talk(f"ws://127.0.0.1:{monitor.port}/ws"))
    assert hello["op"] == "hello" and seen["control:gain"] == 42 and seen["task_stats"]["tasks"] is not None
    assert get(monitor.url + "/api/controls")[0]["value"] == 42      # HTTP still answers, on the same port
    with urllib.request.urlopen(monitor.url + "/", timeout=3) as r:
        assert b"engine.js" in r.read()


def test_many_clients_and_http_at_once(monitor):
    async def several():
        return await asyncio.gather(*(talk(f"ws://127.0.0.1:{monitor.port}/ws") for _ in range(5)))
    results = []
    t = threading.Thread(target=lambda: results.extend(asyncio.run(several())))
    t.start()
    for _ in range(20):
        assert get(monitor.url + "/api/info")["protocol"] == 1
    t.join(10)
    assert len(results) == 5 and all(seen["control:gain"] == 42 for _, seen in results)


def _relay(listener, target):
    """A minimal TCP tunnel, like ssh -L: every connection to `listener` is piped to `target`."""
    def pipe(a, b):
        try:
            while True:
                d = a.recv(65536)
                if not d:
                    break
                b.sendall(d)
        except OSError:
            pass
        finally:
            for s in (a, b):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    while True:
        try:
            c, _ = listener.accept()
        except OSError:
            return
        u = socket.create_connection(target)
        threading.Thread(target=pipe, args=(c, u), daemon=True).start()
        threading.Thread(target=pipe, args=(u, c), daemon=True).start()


def test_through_a_tunnel_on_another_port(monitor):
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    threading.Thread(target=_relay, args=(listener, ("127.0.0.1", monitor.port)), daemon=True).start()
    try:
        assert get(f"http://127.0.0.1:{port}/api/info")["ws_same_port"]
        _, seen = asyncio.run(talk(f"ws://127.0.0.1:{port}/ws"))   # the page uses the address it was loaded from
        assert seen["control:gain"] == 42
    finally:
        listener.close()


def test_a_websocket_port_of_its_own_still_works():
    m = spulse.SequenceMonitor(FakeSequence(), period=0.05, port=free_port(), ws_port=free_port(),
                               layout={"version": 1, "widgets": []})
    m.add_control("gain", 10, 0, 60)
    m.start()
    try:
        info = get(m.url + "/api/info")
        assert info["ws_port"] != m.port and info["ws_same_port"] is False
        _, seen = asyncio.run(talk(f"ws://127.0.0.1:{info['ws_port']}"))
        assert seen["control:gain"] == 42
    finally:
        m.stop()
