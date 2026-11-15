import asyncio
import json
import socket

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
