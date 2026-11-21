# Install the debugger in your editor

SPUlse has one user interface, a web page, and one editor integration: the **VS Code extension**. It turns the editor's debug toolbar into a step-by-step debugger of the StreamPU sequence. Every other editor works with the same page, started from a terminal.

| Editor | Integration | What you get |
| --- | --- | --- |
| [VS Code](#vs-code) | extension (`.vsix`) | F5, toolbar, breakpoints on tasks, sockets in *Variables*, Python *Debug Console*, the page in a tab, JSON completion |
| [Cursor, VSCodium, Windsurf, other forks; Remote, Codespaces, code-server](#vs-code-forks-and-remote-setups) | the same `.vsix` | same as VS Code |
| [PyCharm and the other JetBrains IDEs](#jetbrains-ides) | none: run configuration + browser | `spulse run` from the IDE, the page in a browser, JSON Schema completion |
| [Neovim, Vim, Emacs, Sublime, Helix](#terminal-editors) | none: terminal + browser | the same, from a terminal |
| [Spyder, Jupyter](#spyder-and-jupyter) | none | run from a terminal next to them |
| [AI coding agents](ai-agents.md) | `spulse mcp` (MCP server) or `spulse ctl` (shell) | the agent starts the script paused, sets breakpoints, steps and reads the sockets itself |

There is no standalone debug adapter (DAP server) yet: the adapter lives inside the VS Code extension. An editor that only speaks DAP therefore cannot drive the sequence from its own debug UI; it uses the page instead. Everything the extension does goes through the [HTTP API](api-http.md), which any client can call. To write an integration for another editor, see [Write an editor integration](editor-contract.md).

Whatever the editor, [install the package](installation.md) first: the interpreter that runs your script needs `spulse` and `streampu`.

---

## VS Code

Needs VS Code 1.85 or later. The Python extension is optional (SPUlse uses it to find the interpreter).

### Option A: the release package

Download `spulse-<version>.vsix` from the [releases of the repository](https://github.com/rtajan/spulse/releases), then:

```
code --install-extension spulse-0.1.0.vsix
```

Or in VS Code: *Extensions* view, the `…` menu, **Install from VSIX…**, pick the file. No restart is needed.

### Option B: build the package from a clone of the repository

Use this when there is no release yet, or to install the version you are working on. It needs `git` and Node.js (18 or later, for `npx`); nothing else, because the extension is plain JavaScript and has no build step or dependencies to install.

```
git clone https://github.com/rtajan/spulse.git
cd spulse/vscode
npx @vscode/vsce package
```

`npx` downloads `vsce` (the official packaging tool) the first time and asks to confirm. The command writes `spulse-<version>.vsix` in `vscode/`, the version being the one in `vscode/package.json` (`0.1.0` below). The file is not tracked by git; rebuild it after each `git pull`.

Install it:

```
code --install-extension spulse-0.1.0.vsix
```

Or, from VS Code: *Extensions* view, the `…` menu, **Install from VSIX…**, pick the file. No restart is needed. To check that it is there:

```
code --list-extensions --show-versions | grep spulse       # spulse.spulse@0.1.0
```

**Update.** Pull, rebuild, and install the new file over the old one (`--force` reinstalls the same version number, useful while developing):

```
git pull && cd vscode && npx @vscode/vsce package && code --install-extension spulse-0.1.0.vsix --force
```

Then run *Developer: Reload Window* in the windows that were open. **Remove:** `code --uninstall-extension spulse.spulse`.

If the `code` command is missing: Command Palette, **Shell Command: Install 'code' command in PATH** (macOS), or use *Install from VSIX…*. The same file installs in the [forks](#vs-code-forks-and-remote-setups) and on a [remote machine](#vs-code-forks-and-remote-setups); build it once and copy it.

The package contains only the extension. The Python side (`spulse` and `streampu`) is installed separately, see [Installation](installation.md): the extension runs the interpreter you point it to below.

### Option C: try it without installing

Open the `spulse` repository in VS Code and press **F5** with *Run the SPUlse extension*: a second window opens (the Extension Development Host) on the repository, with the extension loaded. For your own project:

```
code --extensionDevelopmentPath=/path/to/spulse/vscode /path/to/your/project
```

### Point it at the right Python

The script runs with, in this order: the `spulse.python` setting, the interpreter selected with the Python extension, `.venv/bin/python` of the folder, `python3`. That interpreter must have `spulse` and `streampu`.

```json
// .vscode/settings.json
{ "spulse.python": "${workspaceFolder}/.venv/bin/python" }
```

### Check the installation

1. Open `examples/basics/01_add.py` (or any script that builds StreamPU modules).
2. Press **F5**, or Command Palette, **SPUlse: Debug the current script**.
3. A tab opens with the SPUlse page, the sequence is **paused**, and the debug toolbar appears. **Step Over** (F10) moves the "next" mark in the graph; the *Variables* view shows the sockets of the task that ran.
4. Type `x.shape` in the *Debug Console*: it answers with the shape of the selected socket.

The reference (launch properties, breakpoints, Debug Console, settings) is [VS Code](vscode.md). A launch configuration for `.vscode/launch.json`:

```json
{ "type": "spulse", "request": "launch", "name": "SPUlse: current file", "script": "${file}", "probes": true, "stopOnEntry": true }
```

---

## VS Code forks and remote setups

The extension only uses the public extension API, so the same `.vsix` installs in forks. Only the command changes:

| Editor | Install |
| --- | --- |
| Cursor | `cursor --install-extension spulse-0.1.0.vsix` |
| VSCodium | `codium --install-extension spulse-0.1.0.vsix` |
| Windsurf | `windsurf --install-extension spulse-0.1.0.vsix` |
| Antigravity | *Extensions* view, `…` menu, **Install from VSIX…** (its gallery is Open VSX, the file works the same) |
| any of them | *Extensions* view, `…` menu, **Install from VSIX…** |

The package installs without error in Cursor 3.31 and Antigravity IDE 1.107. The project's automated tests do not run inside these editors, and a debug session there is not confirmed yet. If something differs, the page in a browser always works.

**Remote development.** The extension runs next to your code (`extensionKind: workspace`), and the page goes through the editor's port forwarding:

- *Remote - SSH*, *WSL*, *Dev Containers*: open the remote folder, then run `code --install-extension spulse-0.1.0.vsix` in the remote terminal, or click **Install in SSH: host** (WSL, container) on SPUlse in the *Extensions* view.
- *GitHub Codespaces*: the same; to have it every time, add the extension to `.devcontainer/devcontainer.json` (`customizations.vscode.extensions`) once it is published, or install the `.vsix` in `postCreateCommand`.
- *code-server* (VS Code in a browser): upload the `.vsix` and use *Install from VSIX…*.

The Python environment (`spulse`, `streampu`) must be on the remote machine, not on your laptop.

---

## JetBrains IDEs

PyCharm, IntelliJ with the Python plugin, and CLion with Python have no SPUlse plugin. The workflow is a run configuration and a browser. The IDE's own toolbar does not step through the tasks; the page has the same buttons.

1. **Interpreter**: *Settings, Project, Python Interpreter*: the `.venv` where `spulse` and `streampu` are installed.
2. **Run configuration**: *Run, Edit Configurations, +, Python*:
   - choose **module name** instead of script path, and write `spulse`;
   - *Parameters*: `run $FilePath$` (add `--port 8051` to change the port);
   - *Working directory*: the project folder.

   Save it as "SPUlse: current file".
3. **Run it**. The console prints `SPUlse: http://127.0.0.1:8050/`. Click the link, or open it in a browser. The sequence starts paused: ▶ on the page.
4. **Completion in the settings and layout files** (optional): *Settings, Languages & Frameworks, Schemas and DNS, JSON Schema Mappings*, add:
   - `spulse/schemas/settings.schema.json` for the file `.spulse/settings.json`;
   - `spulse/schemas/layout.schema.json` for the pattern `*.layout.json`.

   The schemas are in the installed package: `python -c "import spulse, pathlib; print(pathlib.Path(spulse.__file__).parent / 'schemas')"`.

PyCharm's own debugger still works for what it is made for (a codelet written in Python), but it knows nothing about tasks and sockets.

---

## Terminal editors

For Neovim, Vim, Emacs, Sublime Text, Helix, or any editor with a terminal:

```
spulse run script.py                        # prints the URL; open it in a browser
spulse run --port 8051 script.py --my-option 3
```

- **Neovim**: `:terminal spulse run %` runs the current file; with `toggleterm` or `overseer` you can keep it as a task.
- **Emacs**: `M-x compile`, then `spulse run script.py`; or `M-x shell-command`.
- **Completion in the settings and layout files**: point your JSON language server at the two schemas of the package. For Neovim's `jsonls`:

```lua
require("lspconfig").jsonls.setup({
  settings = { json = { schemas = {
    { fileMatch = { ".spulse/settings.json" }, url = "file:///path/to/spulse/spulse/schemas/settings.schema.json" },
    { fileMatch = { "*.layout.json" },         url = "file:///path/to/spulse/spulse/schemas/layout.schema.json" },
  } } },
})
```

These snippets are a starting point, not tested by the project. `spulse check my.layout.json` validates a layout from the command line, in any editor or in CI.

If the editor runs on a remote machine over SSH, forward the port: `ssh -L 8050:127.0.0.1:8050 machine`.

---

## Spyder and Jupyter

`spulse run` and `spulse.debug()` serve the page and keep the process alive until `Ctrl-C`, which does not fit a notebook cell or an IPython console. Run the script from a terminal and keep the editor for editing: the page stays the place where you step and look at the data.

---

## What each editor can do

| | VS Code and forks | any other editor |
| --- | --- | --- |
| Start a session | F5 / command | `spulse run` in a terminal |
| Pause, continue, step task, step frame | editor toolbar (and the page) | the page; keyboard Space and → |
| Breakpoint on a task, with a condition | *Breakpoints* view, function breakpoints | right-click a task in the page |
| Sockets as variables | *Variables* view | the page's *Variables* and *Sockets* |
| Python on the sockets | *Debug Console* and *Watch* | `POST /api/eval` ([API](api-http.md)) |
| The page | in a tab | in a browser |
| Completion in settings and layouts | built in | JSON Schema mapping |
