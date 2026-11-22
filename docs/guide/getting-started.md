# Python API

What to write in a script when you want more than `spulse run`: sliders, rates, signal views, or a loop of your own. Install the package first: [Installation](installation.md).

## The simplest way: `SPUlse`

`SPUlse` builds the sequence from the script's tasks, serves the pages and runs the loop:

```python
import streampu as spu
import spulse

# ... create the modules and link them as usual (without building the Sequence) ...
pulse = spulse.SPUlse(layout="my_layout")             # optional layout: generated page otherwise
pulse.tap(y, "iq", complex=True)                      # observe a socket (before run)
pulse.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)
pulse.run(n=100, sleep=0.01)                          # 100 frames per batch; Ctrl-C to quit
```

The page (`http://127.0.0.1:8050/`, opened by itself from a terminal on the machine) pauses, stops, resets and runs **step by step**: SPUlse owns the loop, so stepping works without writing anything. The page stays online after the sequence ends or is stopped, until you quit.

**Stopping and quitting.** The square of the bar stops the sequence; the page then says *Stopped* and ▶ starts it again. Press the square once more (it has become a power button, *Quit SPUlse*) and the program ends: the process exits and its port is freed, the page says *Ended*. Ctrl-C does the same from the terminal. Only a page on the same machine can quit the program. To stop a forgotten script by itself, set `launch.exitWhenStopped` ([settings](settings.md)): a script that has been stopped for that many seconds with no page open ends on its own. Under the [VS Code debugger](vscode.md) the square ends the debug session.

| Parameter | Role |
| --- | --- |
| `SPUlse(sequence)` | an already built `spu.Sequence`: define the sequence first, then give it (otherwise SPUlse builds it). With `probes="all"`, SPUlse adds the probes and rebuilds the sequence from the same tasks (use `pulse.sequence` for the running one) |
| `firsts=[...]`, `n_threads=1` | starting tasks (default: those of the script) and number of threads; stepping needs a single thread |
| `probes="all"` | an inactive probe on every output socket: the whole graph can be observed with a click (see [taps](taps.md#probes-everywhere-probesall)) |
| `browser` | open the page at startup (default: from a terminal on this machine, not under SSH) |
| `port` | the port; without it, the `SPULSE_PORT` environment variable, otherwise 8050 |
| `paused` | start the sequence paused, until ▶ on the page (default: paused when the page opens by itself, otherwise it runs) |
| others | those of `SequenceMonitor`: `layout`, `port`, `period`, `host`, `ws_port`... |

| Method | Role |
| --- | --- |
| `run(n=1, sleep=0, each=None, keep_serving=True, show_stats=False)` | all in one: start, wait for Ctrl-C (or for the square pressed twice on the page), stop. `each()` is called after each batch, on the loop thread |
| `start(...)` / `wait()` / `stop()` | the same steps separately; `start(loop=False)` leaves the loop to the script: `while pulse.run_control.gate(): pulse.run_control.exec(pulse.sequence, n)` |
| `add_control`, `add_rate`, `add_scalar`, `tap` | as below, declarable before or after `start` (except `tap`: before) |

Once started, `pulse.monitor` is the `SequenceMonitor`, and its methods can also be called on `pulse` (`pulse.set_control(...)`, `pulse.layout_info()`).

## Running the Monitor (sequence and loop of your own)

For a sequence built elsewhere and a hand-written loop (for instance a runner class of your own):

```python
import spulse

# seq: a spu.Sequence; the Monitor enables the task stats (stats=True)
monitor = spulse.SequenceMonitor(seq, period=1.0, port=8050)
monitor.start()
# ... run the sequence ...
monitor.stop()
```
`SequenceMonitor` can also be used as a context manager (`with`). Complete example: [examples/monitor_streampu.py](https://github.com/rtajan/spulse/blob/main/examples/monitor_streampu.py) (StreamPU only); `.venv/bin/python examples/monitor_streampu.py`.

Then open `http://127.0.0.1:8050/`: without a layout, the page is generated from what the script declares (sequence control, one tile per rate or quantity, one slider per control, graph, top, one view per tap). Adjust it with the widgets' gear, then **Save layout** saves it to `<script>.layout.json`, picked up at the next launch (see [layout](layout.md)). The original pages remain: `/graph`, `/top`, and `/embed` to embed them elsewhere.

## `SequenceMonitor` parameters

The defaults below are the **settings** (`server.period`, `server.port`...): a user file, a project file `.spulse/settings.json`, and the arguments you give win in that order; see [settings](settings.md).

| Parameter | Default | Role |
| --- | --- | --- |
| `period` | 1.0 | seconds between two samples |
| `window` | `period` | window (s) of the averages, time shares and rates |
| `host`, `port` | 127.0.0.1, 8050 | address of the HTTP server |
| `ws_port` | the HTTP port | WebSocket on the HTTP port; a number: a port of its own; `False` disables it (see [remote access](remote-access.md)) |
| `history` | 120 | number of samples kept |
| `isolate` | auto | modules counted separately (by default those with `fifo_level`) |
| `layout` | `<script>.layout.json`, else the page of the package | dict, path or name (`"mine"` finds `layouts/mine.json` next to the script); see [layout](layout.md) |
| `stats` | `True` | enables `stats` (and resets) on tasks that were not measuring; `False` leaves them alone |

## Controls and rates

```python
monitor.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)   # slider in the graph page
monitor.add_rate("frames_ok", sink.send, label="Frames OK")                    # events per second
```
For an action rather than a setting (a button), use `momentary=True`: `on_change` is called on every request, even with the same value, and the control rests at `min`. Any quantity is published with `add_scalar` (see [sources](sources.md)). The widgets that display them are described in [widgets.md](widgets.md).

Rates are declared before `start()`. `on_change(value)` is called from the HTTP thread; the value is clamped to `[min, max]` and aligned on `step`.

## Driving the sequence (pause, stop, reset)

```python
run = monitor.add_run_control()   # before start()
while run.gate():                 # in the loop that runs the sequence
    run.exec(seq, 1000)           # instead of seq.exec_n_times(1000): also allows stepping
```
See [widgets.md](widgets.md#sequence-control) and [debug.md](debug.md): the loop must call `gate()` between two batches, and `run.exec` for stepping.

## Transport
The graph and top pages receive the statistics over WebSocket. The WebSocket goes through the HTTP port: a single port to open, or a single SSH tunnel (see [remote access](remote-access.md)). If it is unavailable (`websockets` missing, a proxy that refuses it), they poll `/api/stats` every period, as before, and reconnect every 3 s. See the [protocol](protocol.md).

## Notes
- Mean durations, time shares and rates are measured over the window; `min`/`max` are since startup.
- The task counters are never reset by the Monitor.
