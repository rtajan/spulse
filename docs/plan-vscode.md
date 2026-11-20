# Plan: SPUlse in VS Code

Status: levels 2 and 3 started on 20 November 2026 (see [progress/vscode.md](progress/vscode.md)): console, session file, `spulse run`, adapter and extension written, **not yet run in VS Code**. Level 1 (guide and `.vscode/` example) is not done. Written on 17 November 2026. It is a sub-plan of [plan-spulse.md](plan-spulse.md): when a decision here changes, update both.

Goal: use the debugger and the profiler from inside VS Code, with the editor's own conventions (settings, schemas, status bar, debug toolbar), without changing what SPUlse is: a Python process that serves a web page and an API.

Non-goals: replacing `debugpy` (debugging the Python code of the script stays the editor's job); a second UI to maintain next to the web page (the page stays the single UI); a build step (project rule: no bundler, no compiled TypeScript, so the extension is plain JavaScript).

## What exists and what the work builds on

| Piece | Where | Use for VS Code |
| --- | --- | --- |
| HTTP API: controls, breakpoints, graph, settings, layout | [api-http.md](guide/api-http.md), `/api/settings` | everything the extension drives |
| WebSocket, typed sources, binary frames | [protocol.md](guide/protocol.md) | live state (`state:debug`, stats) |
| Debug mode: step, step frame, N frames, breakpoints before/after a task with a condition | [debug.md](guide/debug.md) | maps onto the debug adapter (level 3) |
| Settings schema listing every option, generated | [settings.schema.json](../spulse/schemas/settings.schema.json), [settings.md](guide/settings.md) | `contributes.configuration` and `jsonValidation` |
| Layout schema | [layout.schema.json](../spulse/schemas/layout.schema.json) | `jsonValidation` |
| One page, Debugger and Profiler tabs, `#id` in the address | [layout.md](guide/layout.md) | a tab per webview |
| Writes (layout, settings, breakpoints) only from a page on the same machine | `_local()` in `monitor.py` | must still work through VS Code's port forwarding (to check) |

## Level 1: without code (about half a day, with the guide)

Deliverable: `docs/guide/vscode.md`, and a `.vscode/` example in the repository.

1. **Open the page in an editor tab**: command *Simple Browser: Show* on `http://127.0.0.1:8050/` (and `#profiler`). With Remote-SSH the port is forwarded by the editor.
2. **Schemas**: `json.schemas` in `.vscode/settings.json` for `.spulse/settings.json` (settings schema) and `*.layout.json` / `layouts/*.json` (layout schema): completion and checks with no extension.
3. **Launch**: a `tasks.json` that runs the script with the project's `.venv` and `SPULSE_PORT`, and a `launch.json` (`debugpy`) with `env` set the same way, so the Python code can be debugged while the page is open.
4. Ignore: `.spulse/` is already in `.gitignore` (it belongs to the analysed project).

Verification: open a script, run the task, open the page in the editor tab, edit `.spulse/settings.json` and get completion for `server.port` and `graph.structures`.

Open point: does the WebSocket work inside the Simple Browser (a webview)? If not, the pages fall back on HTTP polling (a red badge says so), which is enough for level 1.

## Level 2: a light extension (about 3 days)

A `vscode/` folder (CommonJS JavaScript, `package.json`, no build), published as a `.vsix` built by `vsce package`, not part of the Python wheel.

Deliverables, in this order:

1. **Commands**: `SPUlse: Start` (run the script of the active editor with the right interpreter), `Stop`, `Open panel`, `Open profiler`.
2. **Panel**: a `WebviewPanel` with an iframe on `vscode.env.asExternalUri(url)` (so it also works remote); the colours follow the editor theme through `?theme=light|dark` (the page already reads it, and `page.theme` in the settings).
3. **Session discovery**: SPUlse writes `.spulse/session.json` (`url`, `pid`, `script`) at start and removes it at exit; the extension watches it, so it finds a session started from a terminal too.
4. **Status bar**: sequence state (running, paused, stopped), frames per second, the current task when paused; fed by the WebSocket (`control:sequence`, `state:debug`, `task_stats`).
5. **Tree view** in the side bar: tasks (with their share of time), probes (click: open the panel on it), declared controls, breakpoints.
6. **Settings**: `contributes.configuration` generated from `settings.schema.json` by a script (the same generator as `settings.md`), written to `.spulse/settings.json` through `POST /api/settings` or the file, so the editor's Settings UI and the gear *Save as default* agree.
7. **Launch configuration**: `type: "spulse"` in `launch.json` (script, args, env, `launch.paused`, `launch.probes`).

Changes on the SPUlse side:

- `.spulse/session.json` (above).
- `?embed=1`: no tab bar and no status bar, for a narrow panel (optional).
- The `spulse` command gets `spulse run script.py` (sets the port, writes the session file, no browser), so the extension does not guess the interpreter or the flags.
- A short, versioned description of the API for the extension (`/api/info` already gives `protocol: 1`): the extension refuses a server whose protocol it does not know.

Verification: start from the editor, the panel opens paused, step with the page's buttons and with the status bar, change `server.port` in the Settings UI and see `.spulse/settings.json` change; same over Remote-SSH.

## Level 3: a debug adapter (DAP) (about 2 weeks, only if level 2 is not enough)

The editor's native debug toolbar and panels drive the sequence. An inline debug adapter in the extension, talking to the API.

| DAP | SPUlse |
| --- | --- |
| `continue` / `pause` | `control:sequence` running / paused |
| `next` | `debug_step` = 1 (one visible task) |
| `stepIn` | `debug_step` = 2 (the rest of the frame) |
| `threads`, `stackTrace` | one thread (the sequence); one frame: the task that ran last and the next one (`state:debug`) |
| `scopes`, `variables` | the sockets of the inspected task (`debug_task`, `debug:socket`): name, type, size, values; min and max |
| function breakpoints | a breakpoint *before* or *after* a task named `Module.task`, with the condition on its data (`/api/breakpoints`) |
| `stopped` event | the position published in `state:debug`, and the breakpoint that hit |
| `evaluate` (Debug Console, watch) | **decision of 20 November 2026**: real Python (`POST /api/eval`: `x`, `z`, `s`, `sock(task, socket)`), run on the loop thread, local machine only; not the restricted language of the conditions |

Open problems:

- Tasks have no line of source: function breakpoints and a virtual document (the graph as text) stand in for the gutter; decide which one before building.
- The hidden tasks (blocks of control flow) are not steps: the adapter reuses the `structures` setting, which is already what the page does.
- The adapter runs next to `debugpy`: use a compound launch configuration (Python script + SPUlse), so that stopping one stops the other.
- `evaluate` must stay bounded: it runs on the loop thread while paused, as the page's conditions do.

Verification: a breakpoint with a condition stops the ADSB chain in the editor, the sockets of the task are in the Variables view, *Next* walks the tasks in the order of the graph.

## Order and decisions to take

1. Level 1 now: it costs little and already shows whether the page is comfortable inside the editor.
2. Level 2 when a user wants one-click start and the status bar.
3. Level 3 only after living with level 2.

To decide before level 2: the name of the extension and of its publisher; whether it ships in the repository (`vscode/`) or in its own one; the minimum VS Code version (webview and `asExternalUri` need a recent one); whether `spulse run` is a new command or an option of `spulse demo`.

## Risks

| Risk | Answer |
| --- | --- |
| Writes refused through port forwarding (the page is not seen as local) | check at level 1; if refused, a token in `session.json` that the extension sends |
| WebSocket blocked in a webview | HTTP polling fallback already exists; measure the cost |
| The extension and the Python package drift apart | the extension reads `protocol` and refuses an unknown one; the schemas are generated from the package |
| A second UI to maintain | none: the extension only hosts and drives the page, level 3 adds a view of the same state |

## How to follow it

At each level: a `docs/progress/vscode.md` (status, deliverables, what is verified or not, how to replay, with the exact commands) and the guide `docs/guide/vscode.md`, as for the other steps.
