# SPUlse in VS Code

The extension in [`vscode/`](../../vscode/) makes SPUlse a debugger of the editor for a StreamPU sequence: the debug toolbar steps through the tasks, the Variables view shows the sockets of the task, breakpoints stop on a task or on its data, and the Debug Console is a Python prompt on the sockets.

It is plain JavaScript (no build) and only talks to the HTTP API of the running SPUlse; the page stays the single UI and opens in an editor tab.

## Install

```
cd vscode && npx @vscode/vsce package      # builds spulse-0.1.0.vsix
code --install-extension spulse-0.1.0.vsix
```

To try it without installing: open the `vscode/` folder in VS Code and press **F5** (a second window opens, the Extension Development Host). Open your project in that window.

The Python interpreter that runs the script must have `spulse` and `streampu` (`spulse.python` setting; else the interpreter chosen with the Python extension, else `.venv/bin/python` of the folder). Over Remote-SSH the extension runs next to the code, and the page goes through the editor's port forwarding.

## Debug a script

Open a script that creates a `SPUlse` (see [getting started](getting-started.md)) and press **F5**, or run *SPUlse: Debug the current script*. Or in `.vscode/launch.json`:

```json
{ "type": "spulse", "request": "launch", "name": "SPUlse: seq", "script": "${file}", "probes": true, "stopOnEntry": true }
```

| Property | Meaning |
| --- | --- |
| `script`, `args`, `cwd`, `env`, `python` | what to run |
| `port` | HTTP port of the page (default: the setting `server.port`) |
| `probes` | a probe on every socket, so any socket can be inspected (default `true`) |
| `stopOnEntry` | stop before the first task (default `false`: run until a breakpoint) |

The script starts **paused** (`SPULSE_PAUSED=1`, no frame is lost), the editor sets the breakpoints, then lets it run. `request: "attach"` joins a session that is already running (the one in `.spulse/session.json`, or `url`).

| Editor | SPUlse |
| --- | --- |
| Continue / Pause | the sequence runs / pauses |
| Step Over | one task (the same step as the page) |
| Step Into | the rest of the frame |
| Step Out | N frames (*Frames per run* of the page) |
| Breakpoints view, *+ Function breakpoint* | `Module.task` stops after the task, `before Module.task` before it; the *expression* of the breakpoint is a [condition](debug.md#breakpoints) such as `max(abs(x)) > 0.8` |
| Call stack | the task that ran last and the next one |
| Variables | the sockets of the inspected task: type, size, first values, min and max; expand a socket for its values |

Tasks have no line of source, so there is no gutter breakpoint: a function breakpoint names the task.

## The Debug Console

While the sequence is paused, type Python in the Debug Console (or add it to *Watch*). It runs on the thread of the sequence, so the buffers can be read safely.

```
> x.shape                          # the selected socket of the inspected task, a flat numpy array
> max(abs(z))                      # z: the same values as complex numbers (I, Q interleaved)
> sock("Source.generate", "out")[:8]     # any socket of any task: a copy
> sock(3, 0).std()
> a = sock(3, 0) * 2               # what is assigned stays for the next lines
> frame                            # frames completed
```

`s` is the list of the sockets of the inspected task. Pick another task or socket with the page (*Inspected task*), or by clicking in the graph. A result is cut at 8000 characters. The console runs **any Python**: it is only available to a page or editor on the same machine (see [HTTP API](api-http.md)). While the sequence runs, a line is answered at the end of the current batch.

## The page in the editor

*SPUlse: Open the debugger page* and *Open the profiler page* open the page in a side panel (colours follow the editor theme). The status bar shows the state (running, paused), the frame number, and opens the panel on a click. It also finds a session started from a terminal: `.spulse/session.json` at the root of the script folder (written at start, removed at exit).

JSON files get completion and checks: `.spulse/settings.json` (all the [settings](settings.md)) and layouts (`*.layout.json`, `layouts/*.json`).

## What is not there yet

A tree view of tasks and probes in the side bar, and a settings UI generated from the schema (the JSON file with completion does the job). See [plan-vscode.md](../plan-vscode.md).
