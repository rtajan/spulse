<h1 align="center">SPUlse</h1>

<p align="center">
  <b>See inside a <a href="https://github.com/rtajan/pystreampu">StreamPU</a> sequence, and step through it.</b><br>
  Task graph · profiler · live signals · breakpoints on tasks, in your browser or in VS Code.
</p>

<p align="center">
  <img src="docs/guide/img/breakpoint.png" alt="The Debugger page, stopped by a breakpoint on a task" width="900">
</p>

<p align="center">
  <a href="docs/guide/installation.md">Install</a> ·
  <a href="docs/guide/tutorial.md">Tutorial</a> ·
  <a href="docs/guide/ides.md">Your editor</a> ·
  <a href="docs/guide/index.md">Documentation</a> ·
  <a href="examples/README.md">Examples</a>
</p>

---

## Why SPUlse

| | |
| --- | --- |
| 🐞 **A real debugger** | Pause, run **one task**, the rest of the frame or N frames. Breakpoints before or after a task, with a condition on its data: `max(abs(x)) > 0.8`. |
| 🔬 **Every socket, readable** | A probe on every output socket. Tables, time plots, spectrum, waterfall, constellation, histogram; copy as Python, NumPy or MATLAB. |
| ⏱️ **A profiler** | Share of time per task, rates, statistics over a window, with the cost of the observation shown. |
| 🧩 **No line to add** | A script that builds a sequence is debugged as it is: `spulse run script.py`. |
| 🎛️ **Sliders and signals when you want them** | `add_control`, `tap`: declare what the page shows, in Python. |
| 🔌 **One port** | Page, API and WebSocket on a single port: an SSH tunnel is enough for a remote machine. |

<p align="center">
  <img src="docs/guide/img/debugger-step.png" alt="Stepping: the task that ran and the next one are marked in the graph" width="49%">
  <img src="docs/guide/img/profiler.png" alt="The Profiler tab: time share of each task" width="49%">
</p>
<p align="center">
  <img src="docs/guide/img/sine-tap.png" alt="A tap observed in the graph: a signal next to its task" width="49%">
  <img src="docs/guide/img/for-loop.png" alt="A for loop of the sequence drawn as a block" width="49%">
</p>

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install git+https://github.com/rtajan/pystreampu.git     # StreamPU, built from source (about an hour)
.venv/bin/pip install "git+https://github.com/rtajan/spulse.git"
.venv/bin/spulse demo                                                  # two signals; the page opens by itself
```

Debug your own sequence. This script has **no line about SPUlse**:

```python
import streampu as spu

N = 256
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
spu.sink_no(N, spu.int32).send(y, auto_exec=False)
```

```bash
spulse run script.py          # or F5 in VS Code
```

The page opens on <http://127.0.0.1:8050/> with the sequence **paused**. <kbd>Space</kbd> runs or pauses, <kbd>→</kbd> runs one task, <kbd>Shift</kbd>+<kbd>→</kbd> the rest of the frame. Click a task to read its sockets; right-click it to set a breakpoint.

To show more, declare it:

```python
import spulse

pulse = spulse.SPUlse()
pulse.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)   # a slider
spulse.tap(y, "iq", complex=True)                                     # a signal (before building)
pulse.run(n=100)                                                      # Ctrl-C to quit
```

Adjust the widgets with their gear, then **Save layout**: the page is saved next to the script and picked up at the next launch.

## Install the debugger in your editor

Install the package first (above): the interpreter that runs your script needs `spulse` and `streampu`.

| Editor | How | You get |
| --- | --- | --- |
| **VS Code** | the extension (`.vsix`), below | F5, toolbar, breakpoints on tasks, sockets in *Variables*, Python *Debug Console*, the page in a tab |
| **Cursor, VSCodium, Windsurf** | the same `.vsix` | same as VS Code |
| **Remote-SSH, WSL, Dev Containers, Codespaces, code-server** | the same `.vsix`, installed on the remote side | same, the page goes through port forwarding |
| **PyCharm, IntelliJ, CLion** | a run configuration + browser | the page, JSON Schema completion |
| **Neovim, Vim, Emacs, Sublime, Helix** | `spulse run` in a terminal + browser | the page |
| **Spyder, Jupyter** | run from a terminal next to them | the page |

<details open>
<summary><b>VS Code and its forks</b></summary>

Needs VS Code 1.85 or later. Build the extension (plain JavaScript, no build step; Node.js 18+ is only needed to package it):

```bash
git clone https://github.com/rtajan/spulse.git
cd spulse/vscode
npx @vscode/vsce package                 # writes spulse-0.1.0.vsix
code --install-extension spulse-0.1.0.vsix
```

For a fork, replace `code` with `cursor`, `codium` or `windsurf`; or use the *Extensions* view, the `…` menu, **Install from VSIX…**. If the `code` command is missing: Command Palette, **Shell Command: Install 'code' command in PATH**.

Point it at the Python that has `spulse` and `streampu`:

```jsonc
// .vscode/settings.json
{ "spulse.python": "${workspaceFolder}/.venv/bin/python" }
```

Then open a script and press **F5**, or run **SPUlse: Debug the current script**. A launch configuration:

```jsonc
{ "type": "spulse", "request": "launch", "name": "SPUlse: current file", "script": "${file}", "probes": true, "stopOnEntry": true }
```

The page opens in a tab, the sequence is paused. **F10** moves to the next task, the *Variables* view lists the sockets, and the *Debug Console* is a Python prompt on them (`max(abs(z))`). Add a function breakpoint `before Module.task` with the condition `frame > 3`.

To try it without installing, open this repository in VS Code and press **F5** (*Run the SPUlse extension*).

**Remote.** Install the `.vsix` on the remote side (`code --install-extension …` in the remote terminal, or **Install in SSH: host** in the *Extensions* view). The Python environment must be on the remote machine.

</details>

<details>
<summary><b>PyCharm and the other JetBrains IDEs</b></summary>

No plugin: a run configuration and a browser.

1. *Settings, Project, Python Interpreter*: the `.venv` with `spulse` and `streampu`.
2. *Run, Edit Configurations, +, Python*: choose **module name** `spulse`, *Parameters* `run $FilePath$`, working directory: the project.
3. Run it, then click the `http://127.0.0.1:8050/` link of the console. The sequence starts paused.
4. Optional, completion in settings and layouts: *Languages & Frameworks, Schemas and DNS, JSON Schema Mappings*: `spulse/schemas/settings.schema.json` for `.spulse/settings.json`, `spulse/schemas/layout.schema.json` for `*.layout.json`.

</details>

<details>
<summary><b>Neovim, Vim, Emacs, Sublime, Helix, any terminal</b></summary>

```bash
spulse run script.py                      # prints the URL; open it in a browser
spulse run --port 8051 script.py --my-option 3
```

Neovim: `:terminal spulse run %`. Emacs: `M-x compile`, then `spulse run script.py`. Over SSH, forward the port: `ssh -L 8050:127.0.0.1:8050 machine`. `spulse check my.layout.json` validates a layout from the command line or in CI.

</details>

All the details, including Cursor, Codespaces and troubleshooting: [Your editor](docs/guide/ides.md) and [VS Code](docs/guide/vscode.md).

## How it fits

<p align="center">
  <img src="docs/guide/img/architecture.svg" alt="The script, the SPUlse loop, the server and the page" width="800">
</p>

SPUlse runs the sequence itself, so it can pause it and step through it: one Python process, one port. Socket buffers are only read from the thread that runs the sequence, through taps, so the data you see is always consistent. Probes cost about 0.1 µs per frame while nobody looks.

## Documentation

The guide is in [docs/guide/](docs/guide/index.md), and builds as a site:

```bash
.venv/bin/pip install -e ".[docs]"
.venv/bin/mkdocs serve                   # http://127.0.0.1:8000/
```

[Tutorial](docs/guide/tutorial.md) · [Concepts](docs/guide/concepts.md) · [Debug mode](docs/guide/debug.md) · [Taps](docs/guide/taps.md) · [Settings](docs/guide/settings.md) · [Layout](docs/guide/layout.md) · [Widgets](docs/guide/widgets.md) · [Examples](examples/README.md)

## Tests

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q                      # the browser tests need Google Chrome and are skipped without it
```
