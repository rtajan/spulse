# SPUlse in VS Code: progress

Plan: [plan-vscode.md](../plan-vscode.md). Guide: [vscode.md](../guide/vscode.md).

Status (20 November 2026): levels 2 and 3 started together, in this order: Python side, adapter, extension. **The extension has not been run in VS Code yet** (no Node.js or VS Code on the development machine used): it is checked for syntax and its adapter is tested against a fake monitor.

## Why a console that runs Python

The wish: once the debugger is stopped, ask Python for the content of a socket. The plan's `evaluate` only had the breakpoint conditions (a small, checked language). So SPUlse gets a real console: `POST /api/eval`, run on the thread of the loop at a gate (nothing executes then), with `x`, `z`, `s`, `sock(task, socket)`, `frame`, `np`. Because it runs any Python, only a page on the same machine may use it, like writes of the layout.

## Deliverables

| What | Where |
| --- | --- |
| Console: `Stepper.evaluate`, queue in `RunControl.evaluate`/`gate`, `POST /api/eval` | `spulse/stepper.py`, `runcontrol.py`, `monitor.py` |
| Session file `.spulse/session.json` (pid checked, atomic write, removed at exit) | `spulse/session.py` |
| `spulse run` and the environment `SPULSE_PAUSED`, `SPULSE_PROBES` | `spulse/cli.py`, `pulse.py` |
| Debug adapter (DAP): launch/attach, function breakpoints, stack, Variables, evaluate, step/continue/pause | `vscode/lib/adapter.js` |
| Process and HTTP, no VS Code API | `vscode/lib/host.js` |
| Extension: commands, debug type `spulse`, panel, status bar, JSON schemas | `vscode/extension.js`, `vscode/package.json` |
| Copies of the schemas for the extension | `vscode/schemas/` |

Also fixed: a sequence that **starts paused** refused its first step ("the loop does not call run.exec"), because no batch had run yet. It was true of the page too.

## Verified

- `pytest tests` (Python): console on the loop thread (reads, assignments, errors, bounded result, refused when stopped), session file, `spulse run`, environment of a launch, first step after a paused start.
- `tests/test_debug_sequence.py::test_spulse_run_as_an_editor...`: a real StreamPU sequence (`examples/signals.py`) launched with `spulse run`, paused at frame 0, session file found, one step, `/api/eval` reads the socket (`x.size`, `abs(z).max()`, `sock(...)`), SIGINT removes the session file.
- `tests/js/adapter_test.js` (JavaScriptCore): initialize, launch, breakpoints by name with `before`, ambiguous and unknown names, a bad condition refused with its reason, resume at `configurationDone`, stop on breakpoint, Variables, evaluate and its errors, steps, continue and pause, termination, disconnect.
- Syntax of `extension.js` and `host.js` (JavaScriptCore `checkSyntax`).

## Not verified

- The extension itself in VS Code: activation, the debug type, the webview panel (CSP of the iframe), `asExternalUri` over Remote-SSH, the status bar.
- Writes through the editor's port forwarding: the console is refused if the request does not look local (risk of the plan).
- `host.js` against a real process (HTTP client, launch, stop): same logic as the Python test, not run in Node.

## How to check

1. Python and adapter tests: `.venv/bin/python -m pytest tests -q`
2. The console without the editor:
   ```
   .venv/bin/python -m spulse run examples/signals.py --port 8050 &
   curl -s -X POST -d '{"name":"debug_step","value":1}' localhost:8050/api/controls     # SPULSE_PAUSED=1 to start paused
   curl -s -X POST -d '{"expr":"x.size"}' localhost:8050/api/eval                          # {"result": "2048", ...}
   ```
3. In VS Code: open the `vscode/` folder, **F5**; in the new window open the project, open `examples/signals.py`, **F5** with the *SPUlse* debugger. Expect: the status bar says *paused*, **Step Over** moves the task in the call stack, Variables lists the sockets with their values, and `max(abs(z))` in the Debug Console prints a number. Add a function breakpoint `before generate tone` with the condition `frame > 3`: it stops there.

## Next

Run it in VS Code and fix what the real editor shows; then the tree view (tasks with their share of time, probes, breakpoints), the settings UI from the schema, and a test that the schema copies in `vscode/schemas/` equal the package's.
