# Concepts

What SPUlse is made of, in the order you meet it.

![how the pieces fit](img/architecture.svg)

## The process

A script builds a StreamPU **sequence**: modules, with tasks, whose sockets are linked. SPUlse runs that sequence itself (it owns the loop: that is what makes pausing and stepping possible) and serves a web page about it. Everything is in **one Python process and one port** (8050 by default): the page, the HTTP API and the WebSocket.

There are four ways to start it, from the most to the least automatic:

| You write | Start with | Use when |
| --- | --- | --- |
| nothing about SPUlse | `spulse run script.py` or F5 in VS Code | you want to look at a sequence, as a debugger would |
| `spulse.debug()` at the end of the script | `python script.py` | same, but the script starts the session itself |
| `spulse.SPUlse(...)` with controls, taps, rates | `python script.py` | the script declares what the page shows |
| your own loop and `SequenceMonitor` | `python script.py` | the sequence is built and run by code that is not yours to change |

## Sources

The server publishes what it knows as **typed sources**, and a widget subscribes to a source; it never reads StreamPU directly.

| Source | Content |
| --- | --- |
| `graph` | the tasks, sockets and links of the sequence |
| `task_stats` | calls, durations and shares of time of each task |
| `scalar` | a number over time (a rate, a counter, a quantity you publish) |
| `control` | a value you can change (slider, toggle, button) |
| `state` | the current structured value, for instance the step position |
| `vector`, `complex_vector` | the frames of a [tap](taps.md) |
| `records` | rows of a table |

Details: [sources](sources.md), [protocol](protocol.md).

## The page and its widgets

The page is a **layout**: a JSON file that places **widgets** on a grid, in tabs. Without a file, SPUlse generates a page from what the script declares: the **Debugger** and **Profiler** tabs. A widget is a Web Component with a manifest (which sources it accepts and which properties it has); the built-in ones (graph, top, sliders, KPI, gauge, sequence control, periodogram, waterfall, constellation, temporal IQ, eye diagram, trend, BER curve, difference of two signals, alerts, log, socket explorer, breakpoints…) use the same API as a plugin. See [layout](layout.md) and [widgets](widgets.md). There is no build step: the widgets are ES modules served as they are.

## Reading data: taps and probes

A socket's buffer is only safe to read from the thread that runs the sequence. A **tap** is a small task inserted after the task that produces the socket; it copies the frame into a ring buffer for the sender thread. It copies only while a page is subscribed. A **probe** is the graph's name for a tap: the small circle on the wire. With `probes="all"` (the default in a debug session), every output socket has one. Cost: about 0.1 µs per probe and per frame while idle, shown in the graph. See [taps](taps.md).

## Running, pausing, stepping

The loop calls `gate()` between two batches of frames. Paused, the loop waits there; stepping runs the sequence **one task at a time** (StreamPU's `exec_step`), so a step is always a whole task and all the sockets are consistent. Breakpoints are checked after (or before) a task. Because everything is on the loop thread, the debug state, the socket copies and the Python console never race with the sequence. See [debug](debug.md).

What it cannot do: a **single-thread** sequence only (a pipelined multi-stage sequence is not steppable), a real-time source (a device that streams samples) loses samples while paused, and the probes and breakpoints slow the sequence, which is why the debug session is not meant for measuring throughput. Use `SPUlse(...).run()` without probes for that.

## Settings

Every option has a dotted key (`server.port`, `periodogram.nfft`…), in a user file, a project file `.spulse/settings.json`, or an argument. The project file is next to the script. See [settings](settings.md).

## Next

[Tutorial](tutorial.md) · [Debug mode](debug.md) · [IDEs](ides.md)
