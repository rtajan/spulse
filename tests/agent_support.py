"""Shared by the agent tests: a fake SPUlse session server (what the HTTP API answers) and small helpers."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import pytest

from spulse.agent import Agent, session as sess

TASKS = [
    {"id": 0, "name": "generate", "module": "Source_random"},
    {"id": 1, "name": "perform", "module": "Binaryop<add>"},
    {"id": 2, "name": "observe", "module": "Tap Binaryop_add_.perform.out"},
    {"id": 3, "name": "perform", "module": "Binaryop<mul>"},
    {"id": 4, "name": "send", "module": "Sink_NO"},
]


def _rows(task, names):
    return [{"task": task, "index": i, "name": n, "dir": d, "dtype": "int32", "elmts": 8, "min": 0, "max": 2, "head": [0, 2], "status": False, "tap": False}
            for i, (n, d) in enumerate(names)] + [{"task": task, "index": len(names), "name": "status", "dir": "out", "dtype": "int32",
                                                  "elmts": 1, "min": 0, "max": 0, "head": [0], "status": True, "tap": False}]


class Fake:
    """What the HTTP server answers, and what the tests change."""

    def __init__(self):
        self.protocol = 1
        self.run, self.frame, self.last, self.next, self.hit, self.steps = 2, 0, None, 0, None, 0
        self.sources = []     # what the script declares, besides the automatic sources
        self.bps, self.posted, self.controls, self.exprs = [], [], [], []
        self.on_play = None
        self.on_step = None
        self.eval_result = {"result": "array([0, 0], dtype=int32)", "type": "ndarray", "error": None}
        self.debug = True
        self.stats = {"tasks": [{"id": 0, "n_calls": 10, "calls_per_sec": 100.0, "avg_duration": 1e-6, "share": 0.1, "total_duration": 1e-5},
                                {"id": 2, "n_calls": 10, "calls_per_sec": 100.0, "avg_duration": 1e-6, "share": 0.5, "total_duration": 1e-5},
                                {"id": 3, "n_calls": 10, "calls_per_sec": 100.0, "avg_duration": 4e-6, "share": 0.4, "total_duration": 4e-5}], "window": 1.0, "running": False}

    def debug_state(self):
        rows = _rows(1, [("in0", "in"), ("in1", "in"), ("out", "out")]) + _rows(3, [("in0", "in"), ("in1", "in"), ("out", "out")])
        return {"paused": self.run == 2, "can_step": True, "frame": self.frame, "steps": self.steps, "last": self.last, "next": self.next,
                "mid_frame": False, "hit": self.hit, "error": None, "workspace": rows, "breakpoints": self.bps, "selected": {}, "sockets": []}

    def get(self, path, query):
        if path == "/api/info":
            return {"protocol": self.protocol}
        if path == "/api/sources":
            return ([{"id": "graph", "type": "graph"}] + self.sources
                    + ([{"id": "state:debug", "type": "state", "tasks": TASKS}] if self.debug else []))
        if path == "/api/source":
            return {"data": self.run} if query == "id=control:sequence" else {"data": self.debug_state() if self.debug else None}
        if path == "/api/graph":
            socks = lambda: [{"dir": "in", "name": "in0", "dtype": "int32", "elmts": 8}, {"dir": "out", "name": "out", "dtype": "int32", "elmts": 8},
                             {"dir": "out", "name": "status", "dtype": "int32", "elmts": 1}]
            return {"tasks": [dict(t, sockets=socks()) for t in TASKS],
                    "edges": [{"source": 0, "target": 1, "sockets": [["out", "in0"]]}, {"source": 1, "target": 2, "sockets": [["out", "in"]]},
                              {"source": 1, "target": 3, "sockets": [["out", "in0"]]}, {"source": 3, "target": 4, "sockets": [["out", "in0"]]}],
                    "structures": {"blocks": [{"id": 0, "kind": "for", "label": "for x3", "parent": None, "tasks": [1, 2, 3]}]}}
        if path == "/api/breakpoints":
            return self.bps
        if path == "/api/stats":
            return self.stats
        raise KeyError(path)

    def post(self, path, body):
        if path == "/api/controls":
            self.controls.append((body["name"], body["value"]))
            if body["name"] == "sequence":
                self.run = body["value"]
                if body["value"] == 1 and self.on_play:
                    self.on_play(self)
            if body["name"] == "debug_step" and self.on_step:
                self.on_step(self)
            return []
        if path == "/api/breakpoints":
            self.posted.append(body)
            for b in body:
                if b.get("condition") == "bad(":
                    raise ValueError("invalid breakpoints: syntax error: invalid syntax")
            self.bps = [dict(b, id=i + 1, hits=0, error=None) for i, b in enumerate(body)]
            return self.bps
        if path == "/api/eval":
            self.exprs.append(body["expr"])
            if "'size'" in body["expr"]:
                return {"result": "{'size': 8, 'dtype': 'int32', 'nan': 0, 'min': '0', 'max': '2', 'mean': '1.0', 'head': ['2', '0']}", "type": "dict", "error": None}
            return self.eval_result
        raise KeyError(path)


@pytest.fixture
def fake():
    state = Fake()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            self._send(200, state.get(u.path, u.query))

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            try:
                self._send(200, state.post(urlparse(self.path).path, body))
            except ValueError as e:
                self._send(400, {"error": str(e)})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    yield state
    server.shutdown()


@pytest.fixture
def agent(fake):
    return Agent(sess.Session({"url": fake.url, "pid": os.getpid(), "protocol": 1}, timeout=3))


@pytest.fixture(autouse=True)
def agent_dir(tmp_path, monkeypatch):
    d = tmp_path / "agent"
    monkeypatch.setenv("SPULSE_AGENT_DIR", str(d))
    return d


def _hit_after_mul(f):
    f.run, f.frame, f.last, f.next = 2, f.frame + 1, 3, 4
    f.hit = {"id": 1, "task": 3, "when": "after", "condition": "max(abs(x)) == 0", "error": None}


def _info_file(d, name, pid, protocol=1, started=1.0, url="http://127.0.0.1:1"):
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(json.dumps({"protocol": protocol, "url": url, "host": "127.0.0.1", "port": 1, "pid": pid, "started": started}))
    return p


def _spawn(code):
    p = subprocess.Popen([sys.executable, "-c", code], start_new_session=True)
    sess._children[p.pid] = p
    return p
