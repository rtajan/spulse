<h1 align="center">SPUlse</h1>

<p align="center">
  <b>A debugger for <a href="https://github.com/rtajan/pystreampu">StreamPU</a> sequences.</b><br>
  Pause, step one task at a time, stop on a condition on the data, and see every socket as a signal,<br>
  in your browser, in VS Code, or driven by an AI agent.
</p>

<p align="center">
  <a href="https://rtajan.pages.bordeaux-inp.fr/spulse/"><img src="https://img.shields.io/badge/docs-online-3f51b5" alt="Documentation"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
</p>

<p align="center">
  <img src="docs/guide/img/breakpoint.png" alt="The Debugger page, stopped by a breakpoint on a task" width="900">
</p>

<p align="center">
  <a href="docs/guide/installation.md"><b>Install</b></a> ·
  <a href="docs/guide/tutorial.md"><b>Tutorial</b></a> ·
  <a href="docs/guide/ides.md">Your editor</a> ·
  <a href="docs/guide/ai-agents.md">AI agents</a> ·
  <a href="https://rtajan.pages.bordeaux-inp.fr/spulse/">Documentation</a> ·
  <a href="examples/README.md">Examples</a>
</p>

---

A StreamPU sequence is a graph of tasks that runs frame after frame, in C++. When a result is wrong, a print or a breakpoint in Python does not tell you **which task** broke the signal, or **on which frame**. SPUlse runs the sequence for you and gives it the tools of a source-level debugger, with **tasks instead of lines** and **sockets instead of variables**:

```bash
spulse run my_sequence.py        # your script, unchanged; it prints the address of the page, paused
```

## What you get

| | |
| --- | --- |
| 🐞 **Step through tasks** | Run **one task**, the rest of the frame, or N frames. Breakpoints before or after a task, with a condition on its data: `max(abs(x)) > 0.8`, `any(isnan(x))`. |
| 🔬 **Every socket, readable** | A probe on every wire. Tables, time plots, spectrum, waterfall, constellation, histogram; copy the values as Python, NumPy or MATLAB. |
| ⏱️ **Find where the time goes** | Share of time per task, rates, statistics over a window, and the cost of observing shown next to them. |
| 🧩 **Nothing to change in your script** | `spulse run script.py`, or **F5** in VS Code. Loops and conditions (`For`, `While`, `If`, `Switch`) are drawn as blocks. |
| 🎛️ **A control panel when you want one** | Sliders, buttons and signal views declared in Python (`add_control`, `tap`); arrange the page and save it next to the script. |
| 🤖 **Debuggable by an AI agent** | The same operations as MCP tools (`spulse mcp`) or shell commands (`spulse ctl`), plus a skill that teaches an agent the method. |
| 🔌 **One port** | Page, API and WebSocket share one port: an SSH tunnel is enough to debug on a remote machine. |

<p align="center">
  <img src="docs/guide/img/debugger-step.png" alt="Stepping: the task that ran and the next one are marked in the graph" width="49%">
  <img src="docs/guide/img/profiler.png" alt="The Profiler tab: time share of each task" width="49%">
</p>
<p align="center">
  <img src="docs/guide/img/sine-tap.png" alt="A tap observed in the graph: a signal next to its task" width="49%">
  <img src="docs/guide/img/for-loop.png" alt="A for loop of the sequence drawn as a block" width="49%">
</p>

## Quick start

**1. Install** (Python 3.10+, in a virtual environment):

```bash
python3 -m venv .venv
.venv/bin/pip install "git+https://github.com/rtajan/spulse.git"
.venv/bin/spulse demo            # two live signals; the page opens by itself
```

If StreamPU is not in the environment yet, pip builds it from source, from the `develop` branch of [pystreampu](https://github.com/rtajan/pystreampu) (a C++ compiler and CMake are needed). See [Installation](docs/guide/installation.md).

**2. Debug a script.** This one has **no line about SPUlse**:

```python
import streampu as spu

N = 256
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
spu.sink_no(N, spu.int32).send(y, auto_exec=False)
```

```bash
.venv/bin/spulse run script.py   # or F5 in VS Code
```

The page opens on <http://127.0.0.1:8050/> with the sequence **paused**:

| To do | Key |
| --- | --- |
| run or pause | <kbd>Space</kbd> |
| run one task | <kbd>→</kbd> |
| run to the end of the frame | <kbd>Shift</kbd>+<kbd>→</kbd> |
| read the sockets of a task | click it |
| set a breakpoint | right-click it |

**3. Show more, when you want it.** Declare sliders and signals in Python:

```python
import spulse

pulse = spulse.SPUlse()
pulse.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)   # a slider
spulse.tap(y, "iq", complex=True)                                     # a signal view (before building)
pulse.run(n=100)                                                      # Ctrl-C to quit
```

Move and resize the widgets, then **Save layout**: the page is written next to the script and comes back at the next launch.

The [tutorial](docs/guide/tutorial.md) walks through all of this in eight short examples, with screenshots.

## Let an AI agent debug it

An agent can run the same loop you would: start paused, break on a condition, inspect, step, profile.

```bash
spulse ctl start examples/basics/02_chain.py
spulse ctl break add mul --if "max(abs(x)) == 0"
spulse ctl continue --timeout 20
spulse ctl inspect sub
spulse ctl stop
```

For agents that speak MCP (Claude Code, Cursor, VS Code Copilot…), install `spulse[mcp]` and register `spulse mcp`. The [`spulse-debug`](skills/spulse-debug/SKILL.md) skill tells the agent how to use the tools well. See [AI agents](docs/guide/ai-agents.md).

## In your editor

The interpreter that runs your script needs `spulse` and `streampu` (step 1 above).

| Editor | What you get |
| --- | --- |
| **VS Code**, Cursor, VSCodium, Windsurf, and their remote modes (SSH, WSL, containers, Codespaces) | a real debugger with the extension: F5, toolbar, breakpoints on tasks, sockets in *Variables*, a Python *Debug Console*, the page in a tab |
| **PyCharm** and the JetBrains IDEs | a run configuration and the page in a browser |
| **Neovim, Vim, Emacs, Sublime, Helix**, any terminal | `spulse run script.py` and the page in a browser |

<details>
<summary><b>Install the VS Code extension</b></summary>

Needs VS Code 1.85 or later, and Node.js 18+ only to package it:

```bash
git clone https://github.com/rtajan/spulse.git
cd spulse/vscode
npx @vscode/vsce package                 # writes spulse-0.1.0.vsix
code --install-extension spulse-0.1.0.vsix
```

Point it at your Python in `.vscode/settings.json`:

```jsonc
{ "spulse.python": "${workspaceFolder}/.venv/bin/python" }
```

Open a script and press **F5**. **F10** moves to the next task; a function breakpoint `before Module.task` with the condition `frame > 3` stops there.

</details>

Every editor, forks, remote setups and troubleshooting: [Your editor](docs/guide/ides.md) · [VS Code](docs/guide/vscode.md).

## How it works

<p align="center">
  <img src="docs/guide/img/architecture.svg" alt="The script, the SPUlse loop, the server and the page" width="800">
</p>

SPUlse runs the sequence itself, so it can pause it between two tasks: one Python process, one port. Socket buffers are only read from the thread that runs the sequence, so what you see is always consistent. An idle probe costs about 0.1 µs per frame, and the page shows the overhead it adds.

Stepping needs a **single-threaded** sequence, and a real-time source loses samples while paused. To measure throughput, run without probes. More in [Concepts](docs/guide/concepts.md).

## Documentation

**Read it online: <https://rtajan.pages.bordeaux-inp.fr/spulse/>**

The sources are in [docs/guide/](docs/guide/index.md); to build the site locally:

```bash
.venv/bin/pip install -e ".[docs]"
.venv/bin/mkdocs serve                   # http://127.0.0.1:8000/
```

| Start | Use | Customize | Reference |
| --- | --- | --- | --- |
| [Installation](docs/guide/installation.md) | [Debug mode](docs/guide/debug.md) | [Settings](docs/guide/settings.md) | [The `spulse` command](docs/guide/command.md) |
| [Tutorial](docs/guide/tutorial.md) | [Taps and probes](docs/guide/taps.md) | [Layout format](docs/guide/layout.md) | [HTTP API](docs/guide/api-http.md) |
| [Concepts](docs/guide/concepts.md) | [Python API](docs/guide/getting-started.md) | [Widgets](docs/guide/widgets.md) | [WebSocket protocol](docs/guide/protocol.md) |
| [Examples](examples/README.md) | [AI agents](docs/guide/ai-agents.md) | [Embed the views](docs/guide/integration.md) | [Editor integration](docs/guide/editor-contract.md) |

## Development

```bash
git clone https://github.com/rtajan/spulse.git && cd spulse
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q                      # the browser tests need Google Chrome and are skipped without it
```

No build step: the page is plain ES modules, with vendored libraries in `spulse/static/vendor/`.

## License

SPUlse is released under the [MIT License](LICENSE).
