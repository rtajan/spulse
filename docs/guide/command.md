# The `spulse` command

Installed with the package (`pip install -e .`); `python -m spulse` does the same thing.

## `spulse demo`

Two synthetic signals (a sinusoid in noise and noisy QPSK symbols) observed by SPUlse, to see the tool without writing a script. Needs StreamPU in the same environment.

```
spulse demo                      # http://127.0.0.1:8050/, opened by itself from a terminal
spulse demo --probes             # a probe on every socket of the graph
spulse demo --port 9000 --host 0.0.0.0 --no-browser
```

Without `--layout`, the page is generated; **Save layout** saves it to `spulse-demo.layout.json` in the current folder, picked up at the next launch. Code: [spulse/demo.py](https://github.com/rtajan/spulse/blob/main/spulse/demo.py), same signals as `examples/signals.py`.

## `spulse run`

Runs a script that uses SPUlse, as `python script.py` would, in the same process: `__main__`, its arguments, its folder first on `sys.path`. What an editor needs: no browser, and the port on the command line. The script's own options go after the script.

```
spulse run examples/signals.py                    # no browser opened: open the URL it prints
spulse run --port 8123 seq.py --my-option 3       # --port is spulse's, --my-option the script's
spulse run seq.py                                 # a script with no SPUlse line is debugged like spulse.debug(), paused
spulse run --no-auto seq.py                       # only runs it, as python would
spulse run --port 0 seq.py                        # any free port (8050 taken by another program)
```

Environment read by `SPUlse` (below the code, above the [settings](settings.md)): `SPULSE_PORT`, `SPULSE_PAUSED=0|1` (start paused: no frame runs before the debugger or the page presses play), `SPULSE_PROBES=all`, `SPULSE_NO_BROWSER`. `SPULSE_SESSION_FILE` moves the session file `.spulse/session.json`, or disables it (`off`): see [VS Code](vscode.md).

## `spulse widgets`

Lists the built-in widgets, and describes one: the sources it takes, its properties (type, range, default) and its usual size. It is the catalogue to read before writing a [layout](layout.md) by hand, or to give to an [AI agent](ai-agents.md) that composes a page. It is generated from the widgets' manifests ([widgets.md](widgets.md)), so it is never out of date.

```
$ spulse widgets kpi
kpi: KPI tile
  Value of a quantity and its recent history.
  source: scalar  ("source": id; omitted: the only declared one of that type)
  size: w 3 h 2 (minimum 2 x 2)
  props:
    label: string  Label (defaults to the source's).
    digits: integer [0..6] = 1  Decimals.
    ...
```
`spulse widgets` alone gives one line per widget; `--json` prints the catalogue as JSON.

## `spulse check`

Checks layout files: valid JSON, structure, grid (overflows, overlaps), unique identifiers, then each widget against its manifest: a property it does not have, of the wrong type or out of range, a source role it does not have, a source of a type it does not accept. A widget type that is not built into SPUlse is reported as a warning (it may be a plugin).

```
$ spulse check spulse/layouts/default.json my_layout.json trial.json
spulse/layouts/default.json: ok
my_layout.json: ok
  warning: typo_type: widget type 'nope' is not a built-in one (a plugin?)
trial.json: 2 problem(s)
  error: widgets[1] (b): overlaps widgets[0]
  error: k: property "digits" must be <= 6
```
Exit code 1 if a file has an error, 0 otherwise. Without a session the type of a source is read from its identifier (`control:`, `scalar:`, `tap:`...), which cannot tell whether it exists. With **`--live`** the sources are those the running session declares (start it with `spulse ctl start SCRIPT`; `--session FILE` chooses one): an unknown source, a widget with several candidate sources and no choice, or a default source the script does not declare are then reported too, as the page would show them in the widget's frame.

## `spulse ctl`

Drives a debug session from a shell, one command at a time: what a script, a CI job or an [AI agent](ai-agents.md) with a shell uses. Each command is a new process; the session started by `start` lives on between them and is found by the next command (the newest alive one, or `--session FILE`).

```
spulse ctl start examples/basics/02_chain.py     # paused, in debug mode; prints the tasks
spulse ctl break add mul --if "max(abs(x)) == 0" # a breakpoint after the task, with a condition on its data
spulse ctl continue --timeout 20                 # waits for the breakpoint
spulse ctl inspect sub                           # dtype, min, max, mean, NaN count and first values of each socket
spulse ctl step                                  # one task (or: step frame, step 5 for five frames)
spulse ctl stop
```

| Command | Does |
| --- | --- |
| `start SCRIPT [ARGS...]` | starts the script paused, with a probe on every socket (`--no-probes` to skip them); prints the tasks, their links and the [control flow blocks](control-flow.md) |
| `sources` | the sources the script declares (controls with their bounds and unit, quantities, taps with dtype and size), and the automatic ones apart: what a widget of a [layout](layout.md) can be bound to |
| `status` | `running`, `paused` or `stopped`, the frame, the task that ran last and the next one, the breakpoint that stopped it |
| `graph` | the tasks, their links and the blocks, without the tasks SPUlse inserts to observe sockets |
| `continue [--timeout S]` | runs and **waits** for a breakpoint, the end of the script or the timeout (30 s by default; the sequence then keeps running) |
| `pause` | pauses a running sequence |
| `step [task\|frame\|N]` | one task (default), the rest of the frame, or `N` frames |
| `break add TASK [--before] [--socket S] [--if EXPR]`, `break list`, `break rm ID`, `break clear` | [breakpoints](debug.md#breakpoints); `TASK` is a name (`mul`, `Binaryop<mul>.perform`) or an id (`4`, `#4`) |
| `inspect TASK [SOCKET] [-n N]` | the sockets of a task: dtype, size, min, max, mean, NaN count, first `N` values (at most 64) |
| `eval EXPR` | one line of Python on the loop thread, as the page's debug console (same machine only) |
| `profile [--top N]` | the tasks that take the most time, and what the observation costs; needs some frames to have run |
| `output [--lines N]` | the last lines the script printed (a session started by `start`) |
| `sessions` | the alive sessions |
| `stop [--all]` | stops the newest session (`--all`: every one): `SIGINT`, then `SIGKILL` after 1.5 s |

Text by default, `--json` (before the command) for scripts. Every output is bounded in size. A problem is one line on the standard error and exit code 1. The private session files and logs of the sessions `start` creates are in `$SPULSE_AGENT_DIR` (by default a `spulse-agent-<user>` folder in the temporary directory); `stop` removes the session file.

## `spulse mcp`

An [MCP](https://modelcontextprotocol.io) server on the standard input and output, with the same operations as `spulse ctl` as tools. It needs the optional extra: `pip install "spulse[mcp]"` (Python 3.10 or later). Configuration for each client, and what the tools do: [AI agents](ai-agents.md).

## `spulse --version`
