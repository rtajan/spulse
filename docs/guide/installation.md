# Installation

SPUlse is a Python package (`spulse`) plus, optionally, an extension for VS Code. The sources are on GitHub: <https://github.com/rtajan/spulse>.

## What you need

| Requirement | Why |
| --- | --- |
| Python 3.9 or later (3.13 and 3.14 are the ones used for development) | runs your sequence and the SPUlse server |
| [StreamPU](https://github.com/rtajan/pystreampu) in **the same environment** | SPUlse observes StreamPU sequences; installed automatically if missing |
| A web browser | the page is the user interface |
| `websockets` 13 or later | installed with SPUlse |
| Node.js 18 or later | only to build the VS Code extension yourself |

## 1. Install

One command, in a virtual environment:

```
python3 -m venv .venv
.venv/bin/pip install "git+https://github.com/rtajan/spulse.git"
```

SPUlse depends on StreamPU. If StreamPU is not in the environment, pip builds it from <https://github.com/rtajan/pystreampu> automatically (a C++ compiler and CMake are required; plan for about one hour on two cores). If it is already installed, it is left alone.

To skip the build, install StreamPU first from a prebuilt wheel, or borrow another environment: `STREAMPU_SITE=<its site-packages> scripts/setup-env.sh` creates `.venv` with a `.pth` file pointing there (then use `pip install --no-deps` for SPUlse).

## 2. From a clone (optional)

A clone also gives you the examples, the tests and the VS Code extension:

```
git clone https://github.com/rtajan/spulse.git
cd spulse
.venv/bin/pip install -e ".[dev]"          # "dev" adds pytest and jsonschema
```

Update later with `git pull` (editable install), or by running the first command again with `--upgrade`.

## 3. Check it works

```
.venv/bin/spulse --version
.venv/bin/spulse demo                       # two synthetic signals, the page opens by itself
```

The demo needs StreamPU. You should see the page of the [tutorial](tutorial.md) with two sources and their signals. `Ctrl-C` quits.

With the repository cloned, the tests check the whole tool (the browser tests need Google Chrome and are skipped without it):

```
.venv/bin/pytest -q
```

## 4. Your editor

Pick your editor in [IDEs](ides.md). VS Code (and its forks) get a real debugger; every other editor runs `spulse run script.py` in a terminal and uses the page in a browser.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `ModuleNotFoundError: streampu` | StreamPU is not in the environment that runs the script: use the interpreter of the `.venv` (`.venv/bin/python`, or the `spulse.python` setting in VS Code) |
| `Address already in use`, or a page that shows another program | the port (8050) is taken: `spulse run --port 8051 script.py`, or `SPULSE_PORT=8051`, or `"server.port": 8051` in `.spulse/settings.json` |
| the page cannot connect | the script ended or crashed: the page stays online after a sequence stops, but not after a crash; read the terminal |
| the sequence does not move | by design: a debug session **starts paused**. Press ▶ (or Space) |
| remote machine | `ssh -L 8050:127.0.0.1:8050 machine`, then <http://127.0.0.1:8050/> (see [remote access](remote-access.md)) |
