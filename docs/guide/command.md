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
spulse run examples/signals.py                    # no browser opened
spulse run --port 8123 seq.py --my-option 3       # --port is spulse's, --my-option the script's
spulse run --auto seq.py                          # a script with no SPUlse line is debugged like spulse.debug()
```

Environment read by `SPUlse` (below the code, above the [settings](settings.md)): `SPULSE_PORT`, `SPULSE_PAUSED=0|1` (start paused: no frame runs before the debugger or the page presses play), `SPULSE_PROBES=all`, `SPULSE_NO_BROWSER`. `SPULSE_SESSION_FILE` moves the session file `.spulse/session.json`, or disables it (`off`): see [VS Code](vscode.md).

## `spulse check`

Checks layout files: valid JSON, structure, grid (overflows, overlaps), unique identifiers. A widget type that is not built into SPUlse is reported as a warning (it may be a plugin).

```
$ spulse check spulse/layouts/default.json my_layout.json trial.json
spulse/layouts/default.json: ok
my_layout.json: ok
  warning: typo_type: widget type 'nope' is not a built-in one (a plugin?)
trial.json: 1 problem(s)
  error: widgets[1] (b): overlaps widgets[0]
```
Exit code 1 if a file has an error, 0 otherwise. What only the page can check is not covered: a source unknown to the server (it depends on the sequence) or a property refused by a widget's manifest are still reported in the widget's frame.

## `spulse --version`
