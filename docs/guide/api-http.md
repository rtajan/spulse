# HTTP API

Server of the `SequenceMonitor`. CORS open (`*`), no cache.

| Method | Path | Response |
| --- | --- | --- |
| GET | `/` (or `/dashboard`) | the page described by the [layout](layout.md), or generated from the sources |
| GET | `/graph`, `/top`, `/embed` | original HTML pages; `/embed`: integration and API list |
| GET | `/spulse.js` | integration script |
| GET | `/api/graph` | task graph (`tasks`, `edges`, `subsequences`, `socket_bytes`, `id`, `dot`, `period`) |
| GET | `/api/layout` | the layout displayed by `/` |
| GET | `/api/layout/info` | `{version, path, auto, exists, writable, error}`: layout file, version (increases at each reload or save), file error if it is invalid; `writable` is false outside the local machine (`why` says why) |
| POST | `/api/layout` | a complete layout: checked then written to the file (old one kept as `.bak`); returns `/api/layout/info`. 400 invalid layout, 403 outside the local machine, 409 no file (layout given as a dict) |
| GET | `/api/source?id=<source>` | `{id, seq, data}`: last value of a source (404 if unknown; `seq` 0 and `data` null before the first one); for a tap, the binary frame (`application/octet-stream`, `X-Spulse-Seq` header) |
| GET | `/spulse/...` | SDK modules (`/spulse/sdk/engine.js`, `/spulse/sdk/widget.js`) and widgets |
| GET | `/api/task_source` | where the Python code of a task is: `?id=<task number>` gives `{kind: "python", file, line, name}`, or 404 `{kind: "native", error}` for a native task (C++) or an unknown number; only for a page on the same machine (403 otherwise) |
| GET, POST | `/api/breakpoints` | the [breakpoints](debug.md#breakpoints) of the debug mode: `[{id, task, when, socket, condition, enabled, hits, evals, avg_us, error}]` (`when`: `after` or `before`); POST replaces the whole list (`[{task, when?, socket?, condition?, enabled?, id?}]`), 400 with the reason if a condition or a task is refused (nothing changes) |
| POST | `/api/eval` | `{"expr": "max(abs(x))"}`: one line of Python run on the loop thread, for the debug console. Answer `{result, type, error}` (text, bounded to 8000 characters). Names: `x`, `z`, `s` (the inspected task), `sock(task, socket)` (a copy of any socket), `frame`, `np`; what is assigned stays. Same-machine pages only (403 otherwise: it runs any Python); 409 when the loop cannot answer (stopped, not in debug mode, a batch that does not end) |
| POST | `/api/quit` | ends the program (the second press of the square of the bar on a stopped sequence): the sequence stops for good and `SPUlse.wait()` returns, which closes the server. `{"ok": true}`. Same-machine pages only (403 otherwise: it kills the process); 409 without `add_run_control()` |
| GET, POST | `/api/record` | [recordings of taps](widgets.md#recording-a-tap): GET lists them (`[{tap, path, format, seconds, frames, bytes, started, done, error}]`); POST `{"tap": "rx", "seconds": 5, "format": "sigmf", "fs": 4e6}` starts one and returns it. 400 invalid body or a tap already recording, 404 unknown tap, 403 outside the local machine (it writes on its disk) |
| GET | `/api/taps` | state of the [taps](taps.md): `enabled`, `calls`, `captured`, `published` |
| GET | `/api/info` | `{"protocol": 1, "ws_port": <port or null>, "ws_same_port": <bool>}`; with `ws_same_port`, the WebSocket is on the HTTP port and the page opens it on its own address (`/ws`), see [remote access](remote-access.md) |
| GET | `/api/sources` | description of the [typed sources](sources.md) |
| GET | `/api/stats` | last sample + `controls` (`null` before the first sample) |
| GET | `/api/history` | last samples (rates, mean durations, calls/s) |
| GET | `/api/controls` | declared controls |
| POST | `/api/controls` | `{"name": ..., "value": ...}`; returns the list of controls. 400 invalid value or body, 404 unknown control, 500 `on_change` error |

If `add_run_control` was called, `/api/stats` also contains `state` (`running`, `paused` or `stopped`) and `running` is true only in the `running` state.

`/api/stats` contains: `time`, `uptime`, `period`, `window`, `graph_id` (changes when the process restarts), `running`, `total_duration`, `parts`, `rates`, `tasks` (`n_calls`, `calls_per_sec`, `avg_duration`, `min_duration`, `max_duration`, `share`...).

`/api/graph`, `/api/stats`, `/api/history` and `/api/controls` are those of the original and remain served (page fallback, external scripts). The data pushed over [WebSocket](protocol.md) has the same content.
