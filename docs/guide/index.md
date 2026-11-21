---
hide:
  - navigation
  - toc
---

# SPUlse

**Observe, step through and debug a [StreamPU](https://github.com/rtajan/pystreampu) sequence** from your browser or from VS Code: the task graph, durations, sliders on parameters, signals (IQ, spectrum, constellation, waterfall), and **step-by-step execution with breakpoints** on tasks.

[Install it](installation.md){ .md-button .md-button--primary }
[Follow the tutorial](tutorial.md){ .md-button }

![The Debugger page, stopped by a breakpoint](img/breakpoint.png)

## What you get

<div class="grid cards" markdown>

-   :material-bug-play: **A debugger for sequences**

    Pause, run one task, the rest of the frame or N frames. Breakpoints on a task, with a condition such as `max(abs(x)) > 0.8`. [:octicons-arrow-right-24: Debug mode](debug.md)

-   :material-database-search: **Every socket, readable**

    A probe on every output socket: tables, plots, spectrum, waterfall, constellation, histogram, copy as Python, NumPy or MATLAB. [:octicons-arrow-right-24: Taps and probes](taps.md)

-   :material-microsoft-visual-studio-code: **In your editor**

    F5 in VS Code, Cursor or VSCodium: toolbar, *Variables*, a Python *Debug Console* on the sockets. [:octicons-arrow-right-24: Your editor](ides.md)

-   :material-chart-timeline-variant: **A profiler**

    Time share per task, rates, statistics over a window, with a measured overhead. [:octicons-arrow-right-24: Tutorial](tutorial.md#7-where-the-time-goes-the-profiler)

-   :material-tune: **Controls and layouts**

    Sliders and buttons declared in Python, a page described in JSON, every option in a VS Code style settings file. [:octicons-arrow-right-24: Settings](settings.md)

-   :material-lan-connect: **One port, anywhere**

    The page, the API and the WebSocket share one port: an SSH tunnel is enough for a remote machine. [:octicons-arrow-right-24: Remote access](remote-access.md)

</div>

## Try it in a minute

```bash
python3 -m venv .venv
.venv/bin/pip install git+https://github.com/rtajan/pystreampu.git     # StreamPU, built from source
.venv/bin/pip install "git+https://github.com/rtajan/spulse.git"
.venv/bin/spulse demo                                                  # the page opens by itself
```

A script that builds a sequence needs **no line about SPUlse**:

```python
import streampu as spu

N = 256
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
spu.sink_no(N, spu.int32).send(y, auto_exec=False)
```

```bash
spulse run script.py        # or F5 in VS Code with the extension
```

The sequence starts **paused**. Click a task to read its sockets, right-click it to set a breakpoint.

## Where to go

| | |
| --- | --- |
| **Get started** | [Installation](installation.md) · [Your editor](ides.md) · [Tutorial](tutorial.md) · [Concepts](concepts.md) |
| **Use it** | [Getting started](getting-started.md) · [`spulse` command](command.md) · [Debug mode](debug.md) · [VS Code](vscode.md) · [Taps](taps.md) · [Control flow blocks](control-flow.md) · [Remote access](remote-access.md) |
| **Customize** | [Settings](settings.md) · [Layout](layout.md) · [Widgets](widgets.md) · [Embed the views](integration.md) |
| **Reference** | [Typed sources](sources.md) · [WebSocket protocol](protocol.md) · [HTTP API](api-http.md) |

Runnable examples: [examples/](https://github.com/rtajan/spulse/blob/main/examples/README.md).
