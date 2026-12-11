# AI agents

An AI coding agent can debug a StreamPU sequence the way you do: start the script paused, set a breakpoint with a condition on the data, run to it, read the sockets, step, profile. Two entry points do the same operations and return the same short text:

| | Use it when | How the agent calls it |
| --- | --- | --- |
| [`spulse mcp`](#mcp-server) | the agent speaks [MCP](https://modelcontextprotocol.io) (Claude Code, Cursor, VS Code Copilot, Claude Desktop...) | tools; the server stops the sessions it started when it exits |
| [`spulse ctl`](command.md#spulse-ctl) | the agent has a shell, or you want to script it (CI, SSH) | one command per call |

Both are clients of the [HTTP API](api-http.md) of a normal session: the page, the [VS Code extension](vscode.md) and an agent can look at the same sequence.

## What an agent can do

| Operation | Does |
| --- | --- |
| `start` | runs a script paused, in debug mode, with a probe on every socket; lists the tasks |
| `status`, `graph` | where the sequence is; the tasks, their links and the [control flow blocks](control-flow.md) |
| `continue`, `pause`, `step` | run until a breakpoint (it waits, up to a timeout), pause, run one task, the rest of the frame, or `N` frames |
| `breakpoints` | add (before or after a task, on a socket, with a Python condition such as `max(abs(x)) > 0.8`), list, remove, clear |
| `inspect` | dtype, size, min, max, mean, NaN count and first values of the sockets of a task |
| `eval` | one line of Python on the loop (`x`, `z`, `s`, `sock(task, socket)`, `frame`, `np`); it can read **and change** anything in the script's process |
| `sources` | the sources the script declares (controls, quantities, taps) with their bounds, unit and dtype: what a widget can be bound to |
| `widgets`, `check_layout` | the built-in widgets and what each takes; checks a layout file against them (MCP tools; from a shell: `spulse widgets`, `spulse check`) |
| `profile`, `output` | the tasks that take the most time; the last lines the script printed |
| `stop` | stops the session |

A [pipeline](pipelines.md) has no debug mode: `graph` (with a `stage` block per stage and the adaptors marked), `status`, `continue`, `pause`, `profile` (shares within each stage) and `stop` work; `step`, the breakpoints, `inspect` and `eval` answer that they are not available for a pipeline.

Tasks are given by name (`mul`, `Binaryop<mul>.perform`) or by id (`#4`); a name that matches several tasks is refused with their ids. The tasks SPUlse inserts to observe sockets never appear. Every output is bounded in size, so a long sequence or a large socket cannot flood the agent's context.

## Composing a page

An agent can also write the [layout](layout.md) of a page: it is a JSON file next to the script, reloaded by the page as soon as it is saved, so you see each change without relaunching. The agent needs to know what exists, and to be told when it is wrong:

1. `spulse ctl start SCRIPT`, then `spulse ctl sources`: what the script declares (`control:gain`, `scalar:snr`, `tap:tone`...) with bounds, unit and dtype.
2. `spulse widgets` and `spulse widgets TYPE`: the widgets, the sources each one takes, its properties and size.
3. Write `<script>.layout.json`, then `spulse check LAYOUT --live`: the layout is checked against the sources the script really declares, and every message names the widget and what to change. Fix, check again.

With MCP the same loop is the tools `sources`, `widgets(type)` and `check_layout(path)` (which checks against the session when there is one).

The same file is what you edit on the page (right click, *Add a widget*, drag, *Save the page*): an agent and a person can alternate on it.

## MCP server

Install the extra in the environment that has StreamPU, and point the client at **that** interpreter: the server starts your script with the Python it runs under.

```
.venv/bin/pip install "spulse[mcp]"        # the MCP SDK needs Python 3.10 or later
.venv/bin/spulse mcp                       # what a client launches; it waits for MCP messages on stdin
```

=== "Claude Code"

    ```
    claude mcp add spulse -- /path/to/.venv/bin/spulse mcp
    ```

    or a `.mcp.json` at the root of the opened folder (the way to go when Claude Code runs as the VS Code extension: the `claude` command is then not in your shell). Approve the server when Claude Code asks, and check it with `/mcp`:

    ```json
    {"mcpServers": {"spulse": {"command": "/path/to/.venv/bin/spulse", "args": ["mcp"]}}}
    ```

=== "Cursor"

    `.cursor/mcp.json` (or `~/.cursor/mcp.json`):

    ```json
    {"mcpServers": {"spulse": {"command": "/path/to/.venv/bin/spulse", "args": ["mcp"]}}}
    ```

=== "VS Code (Copilot)"

    `.vscode/mcp.json`:

    ```json
    {"servers": {"spulse": {"type": "stdio", "command": "/path/to/.venv/bin/spulse", "args": ["mcp"]}}}
    ```

Without the extra, `spulse mcp` says so in one line (`pip install "spulse[mcp]"`) and exits.

**Permissions.** `status`, `graph`, `sources`, `widgets`, `check_layout`, `inspect`, `profile` and `output` are marked read-only, so a client can allow them without asking. `eval` is marked destructive: keep it on confirmation.

**Lifetime.** The server owns the sessions it starts. It stops them when it exits, and `start` has a `max_time` (30 minutes by default, `0` for none) after which the session is stopped. A script that is not started by the server (one you launched with `spulse run`, or `spulse ctl start`) is found through its [session file](editor-contract.md#2-find-a-session) when no session was started.

**Waiting.** `continue` waits up to `timeout` seconds, at most 30, below the tool time-outs of the clients. If the sequence is still running, it says so: call `continue` again to wait more, or `pause`.

## The skill

The tools tell an agent *what it can do*; the **skill** tells it *when and how*: start with the graph, put a breakpoint after the first task you doubt, compare a task's inputs with its output, stop the session at the end. It also lists the symptoms (zeros, NaN, a slow task, a block that does not run as intended) with the condition that finds each, and the pitfalls (a breakpoint condition is a short expression with plain functions, not Python: `any(isnan(x))`, not `np.isnan(x).any()`). It uses the MCP tools when they are there and `spulse ctl` otherwise.

The skill is the folder [`skills/spulse-debug`](https://github.com/rtajan/spulse/tree/main/skills/spulse-debug) of the repository (a `SKILL.md` and two reference files, loaded only when needed). To use it with Claude Code, copy that folder into `.claude/skills/` of your project, or into `~/.claude/skills/` for every project:

```
cp -r skills/spulse-debug ~/.claude/skills/
```

Claude then picks it up when you ask to debug, step through or profile a StreamPU script, even without naming SPUlse.

The repository is also a Claude Code **plugin** (and a one-plugin marketplace), so the skill can be installed and updated without copying files:

```
claude plugin marketplace add rtajan/spulse
claude plugin install spulse@spulse
```

(or `/plugin marketplace add rtajan/spulse` and `/plugin install spulse@spulse` inside Claude Code).

**From a clone**, which works whether or not you can reach the repository on GitHub (a private repository, or a copy on your own server): clone it where you like and add the clone as the marketplace.

```
git clone <the address of your copy> spulse
claude plugin marketplace add ./spulse
claude plugin install spulse@spulse
```

The plugin is read from that folder, not copied: `git pull` in it updates the skill, and moving or deleting the folder breaks the installation. To try it without installing anything: `claude --plugin-dir ./spulse`. The plugin carries the skill only. It does **not** declare the MCP server: that server must run from the Python environment that has StreamPU, which a plugin cannot know (see [MCP server](#mcp-server)); without it the skill drives `spulse ctl` through the shell.

### Agents without skills or MCP

An agent that reads neither (or an editor with only a rules file) can still use `spulse ctl`. Put this in the `AGENTS.md`, `CLAUDE.md` or rules file of the project that holds your StreamPU scripts, with the path of your environment:

```markdown
## Debugging StreamPU sequences

To debug a StreamPU script, use SPUlse's `ctl` commands from the environment that has StreamPU
(`/path/to/.venv/bin/spulse ctl --help`): `start SCRIPT` runs it paused, `break add TASK --if "any(isnan(x))"`
sets a breakpoint on a task (conditions use plain functions only: no `x.max()`, no `np.`), `continue` waits for it,
`inspect TASK` shows the sockets, `step` moves one task, `profile` ranks the tasks by time. Set breakpoints while the
sequence is still paused at its start. Always finish with `ctl stop`.
```

## From a shell

```
spulse ctl start examples/basics/02_chain.py
spulse ctl break add mul --if "max(abs(x)) == 0"
spulse ctl continue --timeout 20
spulse ctl inspect sub
spulse ctl stop
```

See [`spulse ctl`](command.md#spulse-ctl) for every command. The session survives between the commands, so each one can be a separate call of the agent.

!!! warning "Stop the session"
    The script keeps running until the session is stopped. Over MCP the server does it when it exits; from a shell, call `spulse ctl stop` (`spulse ctl sessions` lists what is still alive, `stop --all` ends all of them).

## Safety

`eval` runs any Python in the process of your script, and `start` runs the script you name: give an agent only the folders and the scripts you would run yourself. Like the page's debug console, `eval` answers only on the machine that runs the session. A session started for an agent listens on `127.0.0.1` by default; see [remote access](remote-access.md) before changing that.
