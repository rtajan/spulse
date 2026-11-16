# Progress — Smooth usage, point 7: a single port, `spulse` command

Follow-up of [smooth-usage.md](smooth-usage.md) (points 1 to 6), from the [proposal](../proposals/smooth-usage.md). Delivered on 16 November 2026.

## Deliverables

| Delivered | Files |
| --- | --- |
| **WebSocket on the HTTP port** by default: the HTTP server spots WebSocket requests without consuming them and hands them to the hub, which no longer publishes a port | `spulse/monitor.py` (`_Server`, `_websocket_request`), `spulse/ws.py` (`adopt`) |
| **The page connects to its own address** (`/api/info`: `ws_same_port`): an SSH tunnel or a proxy on another port works | `sdk/connection.js`, `static/spulse.js` |
| `ws_port=<port>` keeps a separate port; `ws_port=False` turns the WebSocket off | `spulse/monitor.py` |
| **`spulse demo`**: two synthetic signals, generated page, layout that can be saved in the current folder | `spulse/demo.py`, `spulse/cli.py` |
| **`spulse check`**: checking of layout files, unknown widget types as a warning | `spulse/cli.py` |
| `spulse --version`, `python -m spulse` | `spulse/__main__.py`, `pyproject.toml` (`[project.scripts]`) |
| Guides | [remote-access.md](../guide/remote-access.md), [command.md](../guide/command.md) |

## Choices made

- **Detection by lookahead** (`MSG_PEEK`) in the request's thread: HTTP requests do not change path, nothing is copied for the WebSocket (the hub receives the socket itself).
- **The hub obtains `websockets`' connection factory** by intercepting `loop.create_server` while it creates its server (on an unused loopback port): the only way without a private API to serve an already accepted socket. If a future version of `websockets` changes this, the server says so and the pages fall back to HTTP.
- **`/ws` path** on the page side, for readability; the server accepts a WebSocket request on any path.
- **`spulse demo`** reuses the signals of `examples/signals.py`, which remains the script example.

## Verified

In the development workspace (StreamPU 1.3.0 built, Chrome):
- `tests/test_one_port.py` (4): WebSocket and pages on the same port, 5 WebSocket clients and HTTP requests at the same time, **through a TCP tunnel on another port** (like `ssh -L`), separate port still possible. With `websockets` 13.1, 14.2, 15.0.1, 16.0 and 17.4, plus `tests/test_ws.py`.
- `tests/test_cli.py` (5): `check` on the examples and on faulty files (overlap, broken JSON, missing file, unknown type), exit codes, `--version`, `spulse demo` really served.
- In Chrome: `spulse demo`, page opened directly then through a tunnel on another port: "● live" status line in both cases, WebSocket on `ws://127.0.0.1:<page port>/ws`.
- Whole suite: 111 passed, 8 skipped.

**Not verified**: on the Mac (the machine disconnected during this step). Existing guides (`getting-started.md`, `protocol.md`, `api-http.md`, guide index) and README updated afterwards.

## How to check

```
.venv/bin/pip install -e .                     # installs the spulse command
.venv/bin/spulse check examples/layouts/*.json my_layout.json
.venv/bin/spulse demo
ssh -L 9000:127.0.0.1:8050 <this machine>      # from another machine, then http://127.0.0.1:9000/
.venv/bin/python -m pytest -q tests/test_one_port.py tests/test_cli.py
```
1. `spulse check`: "ok" for the examples; `my_layout.json` (the trial file with deliberate errors) is "ok" with a warning about the `nope` type: its other faults (unknown source, refused property) only show in the page.
2. `spulse demo`: the page opens, the status line says "● live"; a single port listening (`lsof -iTCP -sTCP:LISTEN | grep python`: 8050 only, plus an internal loopback port).
3. Through the tunnel: same page, "● live" too.
