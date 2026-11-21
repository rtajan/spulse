---
hide:
  - navigation
  - toc
---

# SPUlse

**A debugger for [StreamPU](https://github.com/rtajan/pystreampu) sequences.** Pause, step one task at a time, stop on a condition on the data, and see every socket as a signal: in your browser, in VS Code, or driven by an AI agent.

[Install it](installation.md){ .md-button .md-button--primary }
[Follow the tutorial](tutorial.md){ .md-button }

![The Debugger page, stopped by a breakpoint](img/breakpoint.png)

A StreamPU sequence is a graph of tasks that runs frame after frame, in C++. When a result is wrong, a print or a Python breakpoint does not tell you **which task** broke the signal, or **on which frame**. SPUlse runs the sequence for you and gives it the tools of a source-level debugger, with **tasks instead of lines** and **sockets instead of variables**.

## What you get

<div class="grid cards" markdown>

-   :material-bug-play: **Step through tasks**

    Run one task, the rest of the frame or N frames. Breakpoints on a task, with a condition such as `max(abs(x)) > 0.8`. [:octicons-arrow-right-24: Debug mode](debug.md)

-   :material-database-search: **Every socket, readable**

    A probe on every wire: tables, plots, spectrum, waterfall, constellation, histogram, copy as Python, NumPy or MATLAB. [:octicons-arrow-right-24: Taps and probes](taps.md)

-   :material-chart-timeline-variant: **Find where the time goes**

    Time share per task, rates, statistics over a window, with the overhead of observing shown. [:octicons-arrow-right-24: Tutorial](tutorial.md#7-where-the-time-goes-the-profiler)

-   :material-microsoft-visual-studio-code: **In your editor**

    F5 in VS Code, Cursor or VSCodium: toolbar, *Variables*, a Python *Debug Console* on the sockets. [:octicons-arrow-right-24: Your editor](ides.md)

-   :material-robot-outline: **Debuggable by an AI agent**

    The same operations as MCP tools or `spulse ctl` commands, and a skill that teaches an agent the method. [:octicons-arrow-right-24: AI agents](ai-agents.md)

-   :material-tune: **Controls and layouts**

    Sliders and buttons declared in Python, a page you arrange and save, every option in a settings file. [:octicons-arrow-right-24: Python API](getting-started.md)

-   :material-source-branch: **Loops and conditions as blocks**

    `For`, `While`, `DoWhile`, `If`, `Switch` drawn as blocks; stepping walks through their bodies. [:octicons-arrow-right-24: Control flow](control-flow.md)

-   :material-lan-connect: **One port, anywhere**

    The page, the API and the WebSocket share one port: an SSH tunnel is enough for a remote machine. [:octicons-arrow-right-24: Remote access](remote-access.md)

</div>

## Try it in a minute

```bash
python3 -m venv .venv
.venv/bin/pip install "git+https://github.com/rtajan/spulse.git"   # builds StreamPU too if it is missing
.venv/bin/spulse demo                                              # the page opens by itself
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

The sequence starts **paused**. <kbd>Space</kbd> runs or pauses, <kbd>→</kbd> runs one task. Click a task to read its sockets, right-click it to set a breakpoint.

## Pick your entry point

| You want to | Write | Start with | Read |
| --- | --- | --- | --- |
| look at a sequence, as a debugger would | nothing | `spulse run script.py`, or F5 | [Tutorial](tutorial.md), [Debug mode](debug.md) |
| add sliders and signal views | `spulse.SPUlse(...)`, `add_control`, `tap` | `python script.py` | [Python API](getting-started.md), [Taps](taps.md) |
| watch a sequence run by code you do not own | `SequenceMonitor(seq)` | `python script.py` | [Python API](getting-started.md#running-the-monitor-sequence-and-loop-of-your-own) |
| let an AI agent find the bug | nothing | `spulse mcp` or `spulse ctl` | [AI agents](ai-agents.md) |

## Where to go

| | |
| --- | --- |
| **Get started** | [Installation](installation.md) · [Your editor](ides.md) · [Tutorial](tutorial.md) · [Concepts](concepts.md) |
| **Use it** | [Python API](getting-started.md) · [`spulse` command](command.md) · [Debug mode](debug.md) · [AI agents](ai-agents.md) · [VS Code](vscode.md) · [Taps](taps.md) · [Control flow blocks](control-flow.md) · [Remote access](remote-access.md) |
| **Customize** | [Settings](settings.md) · [Layout](layout.md) · [Widgets](widgets.md) · [Embed the views](integration.md) |
| **Reference** | [Typed sources](sources.md) · [WebSocket protocol](protocol.md) · [HTTP API](api-http.md) · [Editor integration](editor-contract.md) |

Runnable examples: [examples/](https://github.com/rtajan/spulse/blob/main/examples/README.md).
