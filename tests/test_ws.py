import asyncio
import json
import socket
import time

import pytest

pytest.importorskip("websockets")
from websockets.asyncio.client import connect  # noqa: E402

from spulse.sources import SourceRegistry  # noqa: E402
from spulse.ws import WebSocketHub  # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Env:
    def __init__(self):
        self.reg = SourceRegistry()
        self.reg.add("scalar:x", "scalar")
        self.reg.add("control:g", "control")
        self.reg.publish("control:g", 1)
        self.set_calls = []
        self.port = free_port()
        self.hub = WebSocketHub(self.reg, "127.0.0.1", self.port, on_set=self._on_set,
                                hello=lambda: {"graph_id": "g1"}).start()

    def _on_set(self, source, value):
        if source != "control:g":
            raise KeyError(source)
        self.set_calls.append(value)
        self.reg.publish("control:g", value)
        return value

    def run(self, coro):
        async def go():
            async with connect(f"ws://127.0.0.1:{self.port}") as ws:
                return await coro(ws)
        return asyncio.run(go())


@pytest.fixture
def env():
    e = Env()
    yield e
    e.hub.stop()


async def recv(ws):
    return json.loads(await asyncio.wait_for(ws.recv(), 3))


def test_hello_subscribe_and_latest_value(env):
    async def c(ws):
        hello = await recv(ws)
        assert (hello["op"], hello["protocol"], hello["graph_id"]) == ("hello", 1, "g1")
        await ws.send(json.dumps({"op": "subscribe", "sources": ["control:g"], "id": 1}))
        msgs = [await recv(ws), await recv(ws)]
        assert {"op": "ack", "id": 1, "ok": True} in msgs
        assert {"op": "data", "source": "control:g", "seq": 1, "data": 1} in msgs
    env.run(c)


def test_push_only_to_subscribers_and_coalesce(env):
    async def c(ws):
        await recv(ws)
        await ws.send(json.dumps({"op": "subscribe", "sources": ["scalar:x"], "id": 1}))
        await recv(ws)
        for v in range(50):
            env.reg.publish("scalar:x", v)
        env.reg.publish("control:g", 9)  # not subscribed: never received
        last = None
        while last != 49:
            m = await recv(ws)
            assert m["source"] == "scalar:x"
            last = m["data"]
    env.run(c)


def test_set_and_errors(env):
    async def c(ws):
        await recv(ws)
        await ws.send(json.dumps({"op": "set", "source": "control:g", "value": 4, "id": 7}))
        assert await recv(ws) == {"op": "ack", "id": 7, "ok": True, "value": 4}
        assert env.set_calls == [4]
        await ws.send(json.dumps({"op": "set", "source": "scalar:x", "value": 4, "id": 8}))
        assert (await recv(ws))["ok"] is False
        await ws.send(json.dumps({"op": "subscribe", "sources": ["nope"], "id": 9}))
        assert (await recv(ws))["op"] == "error"
        await ws.send("garbage")
        assert (await recv(ws))["error"] == "bad request"
    env.run(c)


def test_binary_frames_and_demand(env):
    """A vector source publishes bytes: they reach the client as one binary message, unchanged.
    The registry is told when the number of subscribers changes."""
    import numpy as np
    from spulse import frames

    env.reg.add("tap:v", "vector")
    demand = []
    env.reg.on_demand(lambda sid, n: demand.append((sid, n)))
    msg = frames.encode("tap:v", frames.VECTOR, 1, 5, 1.0, np.arange(6, dtype=np.float32))

    async def c(ws):
        await recv(ws)
        await ws.send(json.dumps({"op": "subscribe", "sources": ["tap:v"], "id": 1}))
        await recv(ws)
        env.reg.publish("tap:v", msg)
        got = await asyncio.wait_for(ws.recv(), 3)
        assert isinstance(got, bytes) and got == msg
        await ws.send(json.dumps({"op": "unsubscribe", "sources": ["tap:v"], "id": 2}))
        await recv(ws)
    env.run(c)
    time.sleep(0.2)
    assert demand[0] == ("tap:v", 1) and demand[-1] == ("tap:v", 0)


def test_demand_drops_to_zero_when_a_client_leaves(env):
    env.reg.add("tap:w", "vector")
    demand = []
    env.reg.on_demand(lambda sid, n: demand.append((sid, n)))

    async def c(ws):
        await recv(ws)
        await ws.send(json.dumps({"op": "subscribe", "sources": ["tap:w"], "id": 1}))
        await recv(ws)
    env.run(c)  # the connection closes without unsubscribing
    time.sleep(0.3)
    assert demand[-1] == ("tap:w", 0)


def test_rate_limits_a_source_per_client_and_keeps_the_latest(env):
    """A client asks for at most one value every 0.2 s: it gets about 5 of 100 published in a second,
    and the last one it receives is the latest published."""
    async def c(ws):
        await recv(ws)
        await ws.send(json.dumps({"op": "subscribe", "sources": ["scalar:x"], "id": 1}))
        await recv(ws)
        await ws.send(json.dumps({"op": "rate", "source": "scalar:x", "period": 0.2, "id": 2}))
        assert await recv(ws) == {"op": "ack", "id": 2, "ok": True}
        got = []

        async def reader():
            while True:
                got.append((await recv(ws))["data"])

        task = asyncio.create_task(reader())
        for i in range(100):                      # 100 values in a second
            env.reg.publish("scalar:x", i)
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.5)                  # the last one is still delivered, after its turn
        task.cancel()
        assert 3 <= len(got) <= 9, got            # about one per 0.2 s, not 100
        assert got[-1] == 99                      # the latest value, never a stale one
        assert got == sorted(got)
    env.run(c)


def test_rate_zero_removes_the_limit_and_bad_requests_are_refused(env):
    async def c(ws):
        await recv(ws)
        await ws.send(json.dumps({"op": "subscribe", "sources": ["scalar:x"], "id": 1}))
        await recv(ws)
        await ws.send(json.dumps({"op": "rate", "source": "scalar:x", "period": 5, "id": 2}))
        await recv(ws)
        await ws.send(json.dumps({"op": "rate", "source": "scalar:x", "period": 0, "id": 3}))   # no limit again
        assert (await recv(ws))["ok"] is True
        for i in range(5):
            env.reg.publish("scalar:x", i)
            await asyncio.sleep(0.02)
        seen = [(await recv(ws))["data"] for _ in range(1)]
        assert seen[0] in range(5)
        for bad in ({"source": "nope", "period": 1}, {"source": "scalar:x", "period": -1}, {"source": "scalar:x", "period": "fast"},
                    {"source": "scalar:x", "period": True}):
            await ws.send(json.dumps({"op": "rate", "id": 9, **bad}))
            while (m := await recv(ws)).get("id") != 9:
                pass
            assert m["op"] == "error"
    env.run(c)
