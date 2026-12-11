# SPUlse in VS Code

The extension in [`vscode/`](https://github.com/rtajan/spulse/tree/main/vscode) makes SPUlse a debugger of the editor for a StreamPU sequence: the debug toolbar steps through the tasks, the Variables view shows the sockets of the task, breakpoints stop on a task or on its data, and the Debug Console is a Python prompt on the sockets.

It is plain JavaScript (no build) and only talks to the HTTP API of the running SPUlse; the page stays the single UI and opens in an editor tab.

## Install

Installing the extension in VS Code, its forks (Cursor, VSCodium, Windsurf), remote setups and the other editors is in [IDEs](ides.md). In short:

```
git clone https://github.com/rtajan/spulse.git
cd spulse/vscode && npx @vscode/vsce package      # builds spulse-0.1.0.vsix
code --install-extension spulse-0.1.0.vsix
```

The steps, the update and the check are in [IDEs](ides.md#option-b-build-the-package-from-a-clone-of-the-repository).

The Python interpreter that runs the script must have `spulse` and `streampu` (`spulse.python` setting; else the interpreter chosen with the Python extension, else `.venv/bin/python` of the folder). Over Remote-SSH the extension runs next to the code, and the page goes through the editor's port forwarding.

## Debug a script

Open a script that builds its StreamPU modules (it may have no line about SPUlse at all: [examples/basics/01_add.py](https://github.com/rtajan/spulse/blob/main/examples/basics/01_add.py) works as it is) and press **F5**, or run *SPUlse: Debug the current script*. Or in `.vscode/launch.json`:

```json
{ "type": "spulse", "request": "launch", "name": "SPUlse: seq", "script": "${file}", "probes": true, "stopOnEntry": true }
```

| Property | Meaning |
| --- | --- |
| `script`, `args`, `cwd`, `env`, `python` | what to run |
| `port` | HTTP port of the page (default: the setting `server.port`). If it is already taken, for example by a session in another editor, the launch takes a free port instead of failing |
| `auto` | a script that creates no `SPUlse` is debugged anyway, as `spulse.debug()` would: **no line about SPUlse in the script** (default `true`) |
| `probes` | a probe on every socket, so any socket can be inspected (default `true`) |
| `stopOnEntry` | stop before the first task (default `true` on launch: the sequence starts paused and does not run until you press continue; `false`: run until a breakpoint) |

The page opens in a tab of the active editor group (no split; `spulse.splitEditor` to put it beside the code) and the two side bars are closed (`spulse.collapseSideBars`). Setting `spulse.openPanelOnLaunch` turns the automatic opening off. The tab closes when the session ends (stop button or end of the script); `spulse.closePanelOnStop` set to `false` keeps it open. The function breakpoints stay in the Breakpoints view after the session, as in any VS Code debugger, and apply again at the next session of the same script. `spulse.clearBreakpointsOnStop` set to `true` removes the ones that name a task of the sequence when the session ends (another debugger's breakpoints are never touched). The script starts **paused** (`SPULSE_PAUSED=1`, no frame is lost), the editor sets the breakpoints, then lets it run. `request: "attach"` joins a session that is already running (the one in `.spulse/session.json`, or `url`).

| Editor | SPUlse |
| --- | --- |
| Continue / Pause | the sequence runs / pauses |
| Step Over | one task (the same step as the page) |
| Step Into | the rest of the frame |
| Step Out | N frames (*Frames per run* of the page) |
| Breakpoints view, *+ Function breakpoint* | `Module.task` stops after the task, `before Module.task` before it, `#5` or `before #5` for a task by its number (the number is in the SPUlse view and in `spulse ctl graph`); the *expression* of the breakpoint is a [condition](debug.md#breakpoints) such as `max(abs(x)) > 0.8` |
| Call stack | the task that ran last and the next one |
| Variables | the sockets of the inspected task: type, size, first values, min and max; expand a socket for its values |

Tasks have no line of source, so there is no gutter breakpoint: a function breakpoint names the task.

## The SPUlse view

While a session runs, the **SPUlse** view of *Run and Debug* (under Variables and Breakpoints) lists what the page shows, read-only and refreshed every second:

| Group | Content |
| --- | --- |
| *Tasks* | every task as `Module.task`, heaviest first: `#id`, share of the time and mean duration per call. The tooltip gives the calls per second. While the sequence is paused nothing ran in the last second, so the share is the one of the whole run |
| *Breakpoints* | each breakpoint with its condition and how many times it stopped; a disabled one is greyed, one whose condition failed shows the error |
| *Probes* | the [taps](taps.md): the task and socket they observe, *live* while a page reads them |

Tasks that a probe inserts to observe a socket are not listed, as in the graph. The view reads the monitor only while it is visible.

**Breakpoints from the view.** On a task, the dot at the right of the row toggles a breakpoint *before* it, and the right-click menu *Toggle a breakpoint after this task* does the same *after* it; a task that has breakpoints shows `● before` or `● after` (`○` when disabled). On a breakpoint, the bin removes it and the right-click menu enables or disables it. During a debug session of the editor these are the editor's own function breakpoints, so they also appear in the Breakpoints view, where you can give them a condition (and a condition you gave is kept when you disable one here). Without a session of the editor (a script run in a terminal) the view writes straight to the running script. A breakpoint changed elsewhere during a session (the bar of the page, `spulse ctl`) is copied to the editor's Breakpoints view within a couple of seconds, so the next edit there does not undo it; the editor does not give a disabled function breakpoint to the debugger, so one disabled in the editor, or on the page, is dropped from the list of the running script. When two tasks share a name (two `Sink_NO.send`), their breakpoints are named by number, `#5` or `before #5`, which you can type in the Breakpoints view too.

**Open the code of a task.** Right-click a task and choose *Open the code of this task*, or select it and press **F12**: the editor opens the Python function that runs the task, at its `def` line. SPUlse knows it because `import spulse` wraps `create_codelet` of StreamPU, so the script must import `spulse` **before** it creates its modules. A task of a native module (`Binaryop`, `Source`… in C++) has no Python function: a message says so. To step through the code of a task, run the script under a Python debugger (a `debugpy` launch of the same script), put a breakpoint on the line the command opens, and use the SPUlse breakpoints to reach the task. The monitor answers [`/api/task_source`](api-http.md) only to a page on the same machine.

The same is available **on the graph of the SPUlse page**: click a task to select it, then press **F12**, or right-click it and choose *Open the code of the task (F12)* in its menu. In the editor the page asks the editor to open the file; in a browser on the same machine the page opens a `vscode://file/` link. F12 needs the page to have the focus (click it first).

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

F5 on a script that builds a [pipeline](pipelines.md) stops at once with the reason: a pipeline has no step by step. Run it with `spulse run`; the SPUlse view and the page then show its tasks, its profile and its stages.

A tree view of tasks and probes in the side bar, and a settings UI generated from the schema (the JSON file with completion does the job).

## The debug toolbar

In the editor, the toolbar of VS Code (continue, pause, step over, step out, restart, stop) drives the sequence, so the panel opens the page with `?host=vscode` and the `sequence-control` widget is not built there. The layout file is not changed (the widget comes back in a browser tab). Check: start a debug session, open the panel, and see the graph without SPUlse's own toolbar while the editor's toolbar steps the tasks.
