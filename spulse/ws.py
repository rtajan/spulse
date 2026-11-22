"""WebSocket transport (protocol in ``docs/guide/protocol.md``).

The server runs an asyncio loop in its own thread. Sources are published from other
threads: ``_on_publish`` hands the value to the loop, which keeps only the latest value
per source and per client, so a slow client never delays the sampler or the others.

Shared port: with ``port=None`` the hub listens on no public port. The HTTP server hands it the
connections that ask for a WebSocket (``adopt``), so pages, API and WebSocket share one port.
"""

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor

from .debugger import mark, mark_current

PROTOCOL = 1

try:
    from websockets.exceptions import ConnectionClosed
except ImportError:  # the hub cannot start without websockets: see monitor._start_ws
    ConnectionClosed = Exception


class WebSocketHub:
    def __init__(self, registry, host, port, on_set=None, hello=None):
        """``on_set(source_id, value)`` applies a ``set`` request (blocking calls allowed);
        ``hello()`` returns extra fields for the greeting (e.g. the graph id)."""
        self.registry = registry
        self.host = host
        self.port = port
        self._on_set = on_set
        self._hello = hello or (lambda: {})
        self._loop = None
        self._thread = None
        self._ready = threading.Event()
        self._error = None
        self._clients = {}  # websocket -> _Client
        self._stop = None
        self._factory = None  # protocol factory of the websockets server, to adopt connections

    def start(self):
        self._thread = mark(threading.Thread(target=self._run, name="SPUlse-ws", daemon=True))
        self._thread.start()
        self._ready.wait()
        if self._error is not None:
            raise self._error
        self.registry.listen(self._on_publish)
        return self

    def stop(self):
        self.registry.unlisten(self._on_publish)
        if self._loop is not None and self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        if self._thread is not None:
            self._thread.join(timeout=5)

    def _run(self):
        try:
            asyncio.run(self._main())
        except Exception as e:  # e.g. port in use: reported by start()
            if not self._ready.is_set():
                self._error = e
                self._ready.set()

    async def _main(self):
        from websockets.asyncio.server import serve
        loop = self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        loop.set_default_executor(ThreadPoolExecutor(thread_name_prefix="SPUlse-ws-set", initializer=mark_current))   # a debugger leaves them alone
        # Shared port: listen on an unused loopback port only to get a websockets server, whose protocol factory
        # then serves the sockets the HTTP server hands over. websockets passes that factory to
        # loop.create_server, which is the only place to see it without private APIs.
        host, port = (self.host, self.port) if self.port is not None else ("127.0.0.1", 0)
        create_server = loop.create_server

        def capture(factory, *args, **kwargs):
            self._factory = factory
            return create_server(factory, *args, **kwargs)

        loop.create_server = capture
        try:
            server = await serve(self._handler, host, port, max_size=65536)  # websockets 13 to 17
        finally:
            del loop.create_server
        try:
            self._ready.set()
            await self._stop.wait()
        finally:
            server.close()
            await server.wait_closed()

    @property
    def can_adopt(self):
        return self._factory is not None and self._loop is not None

    def adopt(self, sock, timeout=5.0):
        """Serve ``sock``, a connection accepted by another server whose first bytes (not read: peeked) are a
        WebSocket handshake. From any thread; the hub owns the socket afterwards."""
        if not self.can_adopt:
            raise RuntimeError("this WebSocket hub cannot adopt connections")
        asyncio.run_coroutine_threadsafe(self._adopt(sock), self._loop).result(timeout)

    async def _adopt(self, sock):
        sock.setblocking(False)
        await self._loop.connect_accepted_socket(self._factory, sock)

    def _on_publish(self, id, seq, value):
        loop = self._loop
        if loop is not None:
            loop.call_soon_threadsafe(self._fan_out, id, seq, value)

    def _fan_out(self, id, seq, value):
        for client in self._clients.values():
            if id in client.subs:
                client.push(id, seq, value)

    async def _handler(self, ws):
        client = _Client(ws)
        self._clients[ws] = client
        writer = asyncio.create_task(client.write_loop())
        try:
            await ws.send(json.dumps({"op": "hello", "protocol": PROTOCOL,
                                      "sources": self.registry.describe(), **self._hello()}))
            try:
                async for msg in ws:
                    if isinstance(msg, bytes):
                        continue  # binary frames are server to client only
                    await self._request(client, msg)
            except ConnectionClosed:
                pass  # the client left without a close frame (closed tab, network)
        finally:
            writer.cancel()
            self._clients.pop(ws, None)
            self._demand(client.subs)

    def n_clients(self):
        """Pages connected right now."""
        return len(self._clients)

    def _demand(self, ids):
        """Tell the registry how many clients watch each of ``ids`` (producers may sleep at zero)."""
        for i in ids:
            self.registry.set_demand(i, sum(1 for c in self._clients.values() if i in c.subs))

    async def _request(self, client, text):
        try:
            req = json.loads(text)
            op = req["op"]
        except (ValueError, KeyError, TypeError):
            return client.reply({"op": "error", "error": "bad request"})
        rid = req.get("id")
        if op in ("subscribe", "unsubscribe"):
            ids = req.get("sources")
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                return client.reply({"op": "error", "id": rid, "error": "sources must be a list of ids"})
            unknown = [i for i in ids if not self.registry.has(i)]
            if unknown:
                return client.reply({"op": "error", "id": rid, "error": f"unknown source: {unknown[0]}"})
            for i in ids:
                if op == "subscribe":
                    client.subs.add(i)
                    last = self.registry.latest(i)
                    if last is not None:
                        client.push(i, *last)
                else:
                    client.subs.discard(i)
                    client.periods.pop(i, None)
            self._demand(ids)
            return client.reply({"op": "ack", "id": rid, "ok": True})
        if op == "rate":
            sid, period = req.get("source"), req.get("period")
            if not isinstance(sid, str) or not self.registry.has(sid):
                return client.reply({"op": "error", "id": rid, "error": f"unknown source: {sid}"})
            if isinstance(period, bool) or not isinstance(period, (int, float)) or not 0 <= period <= 3600:
                return client.reply({"op": "error", "id": rid, "error": "period must be a number of seconds between 0 and 3600"})
            if period > 0:
                client.periods[sid] = float(period)
            else:
                client.periods.pop(sid, None)
            return client.reply({"op": "ack", "id": rid, "ok": True})
        if op == "set":
            if self._on_set is None:
                return client.reply({"op": "ack", "id": rid, "ok": False, "error": "read-only"})
            try:
                value = await self._loop.run_in_executor(None, self._on_set, req.get("source"), req.get("value"))
            except KeyError:
                return client.reply({"op": "ack", "id": rid, "ok": False, "error": "unknown control"})
            except Exception as e:
                return client.reply({"op": "ack", "id": rid, "ok": False, "error": str(e)})
            return client.reply({"op": "ack", "id": rid, "ok": True, "value": value})
        client.reply({"op": "error", "id": rid, "error": f"unknown op: {op}"})


class _Client:
    """Outgoing queue of one client: replies in order, data coalesced per source.

    A client may ask for at most one value every ``period`` seconds of a source (``rate`` request):
    the latest value waits for its turn, and a newer one replaces it, so what arrives is always current.
    """

    def __init__(self, ws):
        self.ws = ws
        self.subs = set()
        self.periods = {}   # source id -> minimum seconds between two values sent (absent: no limit)
        self._replies = []
        self._latest = {}   # source id -> (seq, value)
        self._sent = {}     # source id -> loop time of the last value sent
        self._wake = asyncio.Event()

    def reply(self, msg):
        self._replies.append(json.dumps(msg))
        self._wake.set()

    def push(self, id, seq, value):
        self._latest[id] = (seq, value)
        self._wake.set()

    async def write_loop(self):
        loop = asyncio.get_running_loop()
        try:
            while True:
                await self._wake.wait()
                self._wake.clear()
                while True:
                    replies, self._replies = self._replies, []
                    for text in replies:
                        await self.ws.send(text)
                    now = loop.time()
                    wait = None
                    for id, (seq, value) in list(self._latest.items()):
                        due = self._sent.get(id, -1e9) + self.periods.get(id, 0.0)
                        if now < due:
                            wait = due - now if wait is None else min(wait, due - now)
                            continue
                        del self._latest[id]
                        self._sent[id] = now
                        if isinstance(value, (bytes, bytearray)):  # a frame of a vector source: sent as is, binary
                            await self.ws.send(bytes(value))
                        else:
                            await self.ws.send(json.dumps({"op": "data", "source": id, "seq": seq, "data": value}))
                    if wait is None:
                        break
                    await asyncio.sleep(wait)  # something waits for its turn; newer values replace it meanwhile
        except Exception:
            pass  # connection closed: the handler cleans up
