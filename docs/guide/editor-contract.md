# Write an editor integration

An editor integration needs no knowledge of StreamPU or of the page. It starts (or finds) a SPUlse process, then talks to it through two things: the **session file** and the [HTTP API](api-http.md). The VS Code extension is one implementation of this contract; [its Node code](https://github.com/rtajan/spulse/tree/main/vscode/lib) that does not touch the editor (`adapter.js`, `decide.js`, `host.js`) can be reused as it is by an editor that runs JavaScript.

The contract is versioned: `protocol: 1` in the session file and in `GET /api/info`. A client that sees another value must stop and say so, not guess.

## 1. Start a session

```
python -m spulse run [--port PORT] [--auto | --no-auto] script.py [args...]
```

A script that ends without creating a SPUlse (it has no SPUlse line) is then debugged as `spulse.debug()` would; this is the default, `--auto` says it explicitly (older versions of SPUlse need it), `--no-auto` only runs the script. The environment decides the rest:

| Variable | Effect |
| --- | --- |
| `SPULSE_SESSION_FILE` | where the [session file](#2-find-a-session) goes (use a private temporary file per launch, so two sessions are never mixed up); `off` disables it |
| `SPULSE_PAUSED=1` | start paused: no frame runs before the client has set its breakpoints and pressed play |
| `SPULSE_NO_BROWSER=1` | do not open the page in a browser (the editor shows it) |
| `SPULSE_EDITOR=1` | quiet terminal (no banner), and a busy HTTP port is not an error: a free one is taken |
| `SPULSE_PROBES=all` | tap every socket, so any of them can be inspected |
| `PYTHONUNBUFFERED=1` | the script's output reaches the editor's console line by line |

Run the process in its own process group. To stop it, send `SIGINT` (the script's own cleanup runs, as with Ctrl+C), wait about a second and a half, then `SIGKILL` the group: the port is then free.

## 2. Find a session

A session is described by a JSON file, written when the monitor starts and removed at exit. By default it is `.spulse/session.json` in the folder of the script, which is also how an editor finds a session started from a terminal. Schema: [`spulse/schemas/session.schema.json`](https://github.com/rtajan/spulse/blob/main/spulse/schemas/session.schema.json).

```json
{"protocol": 1, "url": "http://127.0.0.1:8050", "host": "127.0.0.1", "port": 8050, "ws_port": 8050,
 "pid": 1234, "script": "/path/seq.py", "started": 1763600000.0}
```

A process that was killed leaves its file behind: a reader accepts the file only if `protocol` is known and `pid` is alive. The file is written atomically, so a watcher never sees half of it.

For a launch, poll the private file until it appears, and give up if the child exits first or after a timeout (the first launch can take a while).

## 3. What a debugger needs from the API

| Need | Call |
| --- | --- |
| Check the protocol | `GET /api/info` → `{"protocol": 1, ...}` |
| Is the sequence in debug mode, and its tasks | `GET /api/sources`: the source `state:debug` exists and carries `tasks: [{id, name, module}]`. If it is missing the sequence is not in debug mode (one thread) |
| Where is it | `GET /api/source?id=state:debug` → `data`: `paused`, `can_step`, `frame`, `steps`, `last`, `next`, `mid_frame`, `selected`, `sockets`, `breakpoints`, `hit`, `error` |
| Run, pause, stop | `GET /api/source?id=control:sequence` → `data`: `0` stopped, `1` running, `2` paused; change it with `POST /api/controls {"name": "sequence", "value": 1}` |
| Step | `POST /api/controls {"name": "debug_step", "value": 1}`: `1` one task, `2` one frame, `3` N frames (`debug_count`) |
| Choose what to inspect | controls `debug_task` (`-1`: the task that ran last) and `debug_socket` |
| Breakpoints | `GET` and `POST /api/breakpoints` (the whole list is replaced) |
| Evaluate an expression | `POST /api/eval {"expr": "max(abs(x))"}` → `{result, type, error}` (same machine only) |

The VS Code adapter polls `state:debug` and `control:sequence` every 250 ms and turns a change into DAP events: paused → `stopped` (reason `breakpoint` if `hit`, `step` after a step, else `pause`), stopped → `terminated`. A client that prefers push can use the [WebSocket](protocol.md) instead, which carries the same sources.

## 4. Show the page

The page is `GET /` of the session `url`. Add `?theme=dark|light` to follow the editor and `host=<name>` to say who embeds it; `#profiler` opens the profiler tab. When the editor is remote (SSH, container, Codespaces), map the URL through its port forwarding first. An editor with no web view opens the same URL in a browser: nothing else is lost but the layout inside the editor.

## What is not part of the contract

The layout and settings files have their own schemas ([layout](layout.md), [settings](settings.md)). Source ids other than `state:debug`, `control:sequence`, `debug_*` are those of the page's widgets and may change between versions.
