---
name: spulse-debug
description: Debug, step through and profile a StreamPU sequence (a Python script that imports `streampu` and builds tasks such as source, add, sub, mul, sink) with SPUlse, as a real debugger would — pause, breakpoints on tasks with a condition on the data, one task at a time, read every socket, find the slow task. Use this whenever a StreamPU or `streampu` script gives wrong values, zeros, NaN, a result that does not match what the tasks should compute, a slow or unbalanced sequence, a loop / if / switch / while block that may not run as intended, or whenever the user says debug, breakpoint, step, "what does this socket contain", "which task is slow", "why is the output wrong" about such a script — even if they never name SPUlse. Also covers adding sliders (`add_control`), taps and a saved layout to a script, and `spulse ctl` / `spulse mcp`.
---

# Debugging a StreamPU sequence with SPUlse

A StreamPU script describes a chain of tasks and the sockets between them. When its output is wrong, the question is always *which task first produces something unexpected, and from what inputs*. SPUlse answers it the way a debugger does: it runs the script **paused**, stops **before or after any task** (always, or when a condition on the data is true), and lets you read every socket. You do not edit the script, and it needs no SPUlse line in it.

Guessing from the source is slow and often wrong here, because the values are produced at run time (random sources, filters, loops). Looking at the real data after a few tasks usually settles it in two or three calls.

## Which interface you have

- **MCP tools** (`start`, `status`, `graph`, `continue`, `pause`, `step`, `breakpoints`, `inspect`, `eval`, `profile`, `output`, `stop`, possibly prefixed with the server name): use them.
- **Otherwise the shell**: `spulse ctl <command>` does the same, one command per call, and the session lives on between calls. Use the `spulse` of the environment that has StreamPU (usually `.venv/bin/spulse` of the project; ask the user if unsure). Add `--json` before the command only if you need to parse.

| Do | Tool | Shell |
| --- | --- | --- |
| start paused | `start(script)` | `spulse ctl start SCRIPT [ARGS]` |
| position, tasks, links | `status`, `graph` | `ctl status`, `ctl graph` |
| run to a breakpoint (waits) | `continue(timeout)` | `ctl continue --timeout S` |
| pause | `pause` | `ctl pause` |
| one task / frame / N frames | `step(kind, count)` | `ctl step [task\|frame\|N]` |
| breakpoints | `breakpoints(action, ...)` | `ctl break add TASK [--before] [--socket S] [--if EXPR]`, `list`, `rm ID`, `clear` |
| read sockets | `inspect(task, socket, n)` | `ctl inspect TASK [SOCKET] -n N` |
| one line of Python | `eval(expr)` | `ctl eval EXPR` |
| slowest tasks | `profile(top)` | `ctl profile --top N` |
| what the script printed | `output(lines)` | `ctl output --lines N` |
| end | `stop` | `ctl stop` (`ctl sessions` lists what is alive) |

## The loop

1. **`start` the script.** It comes back paused with the tasks. If it fails, the error carries the last lines the script printed: that is a bug before the sequence runs, an ordinary Python problem, not a SPUlse one.
2. **Read the `graph`.** Tasks are numbered (`#4`) and named (`Binaryop<mul>.perform`); give either, a unique part of the name is enough (`mul`). The ids can skip numbers: the tasks SPUlse inserts to observe sockets are hidden. The links show which output feeds which input, which is often where a wiring mistake is visible already (`sub` fed twice by the same socket).
3. **Make a guess, then stop where it can be checked.** Add a breakpoint *after* the first task whose output you doubt, with a condition that is true when the data is wrong (`any(isnan(x))`, `max(abs(x)) == 0`, `max(abs(x)) > 1000`). Without a condition it stops every frame, which is fine for a first look.
4. **`continue`.** It waits until the breakpoint hits, the timeout passes, or the script ends. If it says it is *still running*, nothing matched: widen the condition, call `continue` again to wait longer, or `pause` and look. When it stops, it names the breakpoint and the position.
5. **`inspect` the task** that stopped, and the one before it. Compare the inputs of a task with its output: the first task whose output cannot be explained by its inputs is the culprit. `inspect` gives dtype, size, min, max, mean, NaN count and the first values per socket (`n` up to 64).
6. **`step` to move one task at a time** when you need to watch a value change along the chain, or `step frame` / `step 5` to look at later frames.
7. **`stop`.** Always, when you are done or give up. The script keeps running until then; over MCP the server also stops it on exit, but do not rely on that.

A frame is one pass through the whole sequence, and the sequence repeats frames until stopped: a breakpoint will hit again at the next frame after you `continue`. Random sources give different data each frame, so compare values within a frame.

## Starting from the symptom

- **Output is all zeros, constant, or NaN.** Breakpoint after the *last* task with the matching condition (`max(abs(x)) == 0`, `any(isnan(x))`), `continue`, then walk upstream with `inspect`: the first task with a bad output but good inputs is the one. Check the `graph` links too: a task wired to the wrong socket produces plausible but wrong data.
- **Values are wrong but not obviously bad.** `eval` can compute the expected value from the inputs of a task and compare: `sock(4, 'out')` is a copy of any socket (task id, socket name or index); `np` is available. Reach for `eval` when `inspect` is not enough, because it runs arbitrary Python in the script's process.
- **Which task is slow.** `continue` for a second or two, `pause`, then `profile`. Statistics need frames to have run. While the sequence runs the shares are those of the last second; once paused they cover the whole run (the report says which). It also says what the observation itself costs (the probes), so subtract that before blaming a task.
- **A `for` / `while` / `if` / `switch` block.** `graph` lists the blocks and their tasks. Break inside the block, then `step` to see which branch runs and how many times; the position (`last`, `next`) tells you the path taken.
- **"Did my change fix it?"** `stop`, edit the script, `start` again with the same breakpoints. Breakpoints are lost with the session.

## Pitfalls

- **Breakpoint conditions are not general Python.** Plain functions only (`max`, `abs`, `any`, `isnan`, `mean`...), no attributes and no `np.`: `x.max() > 1` and `np.isnan(x).any()` are refused. The refusal message lists what is allowed. Details and more examples: `references/breakpoints.md`.
- **`before` breakpoints** read the task's *inputs* as `x`; `after` (the default) reads its first output. A `before` breakpoint may not trigger during the very first frame (the order of the tasks is learned from it).
- **`[mid-frame]`** after a stop (a breakpoint, a `pause`) means the frame is only partly done and the next `continue` resumes from there. That matters when you hunt for the *first* task that goes wrong: after resuming mid-frame, the first breakpoint to hit may be a later task, because the earlier ones had already run in that frame. Set your breakpoints while the sequence is still paused at the start (right after `start`), then `continue`; if you had to `pause` a running sequence, `step frame` first. A hit is only the first bad task if the tasks upstream of it are fine: `inspect` the one before.
- **`continue` waits a bounded time**: over MCP at most 30 s per call, in the shell `--timeout` (30 s by default). When it says the sequence is still running, wait with another call rather than assuming it hung.
- **Several sessions** can be alive (an earlier run, a terminal). The tools use the newest; `ctl sessions` shows them all, `ctl stop --all` ends them.
- **A pipeline** (`with spu.pipeline()`, stages on their own threads) has no step by step: `step`, `break add`, `inspect` and `eval` are refused with that reason. `graph` shows a `stage` block per stage and marks the `push` / `pull` tasks of the adaptors between them; `status`, `continue`, `pause`, `profile` (each share is within the stage of the task) and `stop` work. To step through the tasks of a stage, debug it as a sequence of its own.
- **Do not leave breakpoints with a slow condition** in a script you are profiling: stepping task by task changes the timings.

## Worked example

A script where `b = spu.sub(a, a)` should have been `sub(a, x)` and the sink always gets zeros:

```
start chain_bug.py        -> 5 tasks; the graph shows  #1 -> #2  out->in0, out->in1   (sub fed twice by add)
breakpoints add mul --condition "max(abs(x)) == 0"
continue                  -> stopped by breakpoint [1] after Binaryop<mul>.perform (#4)
inspect sub               -> in0 = in1 = [2, 2, 2, 0, 0, 2, 0, 0],  out = [0, 0, 0, 0, 0, 0, 0, 0]
stop
```

`sub` subtracts a value from itself: its two inputs are the same socket. The graph already hinted at it; `inspect` confirmed it with data.

## Other things people ask

- **Add a slider, a tap on a socket, a saved page layout, or run the script without the debugger** (`spulse.SPUlse`, `add_control`, `spulse.tap`, `spulse check`): read `references/authoring.md`.
- **Look at it in a browser or VS Code**: the same session has a page (the URL `start` prints); the VS Code extension is a front for it. You do not need either to debug.
