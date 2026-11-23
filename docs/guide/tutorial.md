# Tutorial

Small examples, from a sequence of nine lines to a signal observed on the page, then the same session driven from VS Code. Every script is in [examples/basics/](https://github.com/rtajan/spulse/tree/main/examples/basics). Install first ([installation](installation.md)), then from the repository root:

```
.venv/bin/spulse run examples/basics/01_add.py
```

`spulse run` runs the script, finds the sequence it built and opens a debug session on it, **paused**. The terminal prints the address (<http://127.0.0.1:8050/> by default). In VS Code, open the file and press F5 instead ([IDEs](ides.md)).

![how the pieces fit](img/architecture.svg)

## 1. The smallest sequence

[01_add.py](https://github.com/rtajan/spulse/blob/main/examples/basics/01_add.py): random integers, doubled, thrown away. There is no line about SPUlse: `spulse run` is enough.

```python
import streampu as spu

N = 256
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
y = spu.add(x, x)
spu.sink_no(N, spu.int32).send(y, auto_exec=False)
```

Open the address. The page has two tabs, **Debugger** and **Profiler**, and the Debugger shows:

![the Debugger tab at start](img/debugger-start.png)

- in the middle, the **graph** of the sequence: one box per task, one wire per link, the numbers on the wires are the first values of the socket;
- on top of the graph, the **toolbar**: ▶ run, ⏭ next task, ⏩ rest of the frame, ×N run N frames, ↻ reset the statistics, ■ stop. It shows **Paused**: nothing has run yet;
- on the right, **Variables** (the values of the socket you picked) and **Sockets** (every socket of the sequence, with min and max);
- on the left, the **Breakpoints**.

Press ▶ (or Space): the graph colours by share of time and the page shows the sequence running. Press it again to pause.

**Stop, then quit.** The square ■ stops the sequence: the page says *Stopped* and ▶ starts it again. The square has now become a power button (*Quit SPUlse*): press it once more and the program ends, its port is freed and the page says *Ended*. Ctrl-C in the terminal does the same. Only a page on the same machine can quit the program ([getting started](getting-started.md)).

## 2. Step through a few tasks

[02_chain.py](https://github.com/rtajan/spulse/blob/main/examples/basics/02_chain.py) has a branch and four operations:

```python
N = 8
src = spu.source_random(N, dtype=spu.int32)
x = src.generate()[0]
a = spu.add(x, x)        # 2x
b = spu.sub(a, x)        # x again
c = spu.mul(a, b)        # 2x^2
spu.sink_no(N, spu.int32).send(c, auto_exec=False)
```

```
.venv/bin/spulse run examples/basics/02_chain.py
```

Pause, then press **Next task** (→) three times. Each press runs **one task** of the frame, in the order of the sequence.

![stepping: ran, next](img/debugger-step.png)

The graph marks the task that ran last (**ran**, solid outline) and the one that comes next (**next**, dashed). Click a task: its sockets appear in **Variables**; here `in0` of the subtraction holds `0 1 0 1 …`. The same ideas as a source-level debugger apply, with tasks instead of lines:

![the step model](img/step-model.svg)

| To do | Click | Key |
| --- | --- | --- |
| run one task | ⏭ | → |
| run until the end of the frame | ⏩ | Shift + → |
| run N frames, then pause | ×N | N |
| pause or resume | ⏸ / ▶ | Space |

## 3. Stop on a condition

Still on `02_chain.py`: **right-click** the multiplication in the graph, choose *Break after*, and type `max(x) > 1` in the condition field. Or in Python, with [`POST /api/breakpoints`](api-http.md). Press ▶: the sequence runs and stops as soon as the product holds a value above 1.

![stopped by a breakpoint](img/breakpoint.png)

The left column says what stopped it ("Stopped after #4 Binaryop<mul> … max(x) > 1"), the graph marks the task, and the sockets show the data of that frame. `x` is the first output socket of the task; `z` reads it as complex numbers; `s[i]` is the task's socket *i*. The full list of names and functions is in [Debug mode](debug.md#breakpoints). A condition costs a few microseconds per frame, and only when a breakpoint is active.

The same breakpoint can be set without the page: `spulse ctl break add mul --if "max(x) > 1"` from a terminal, or from VS Code ([section 9](#9-the-same-session-in-vs-code)). The three share one list, so a breakpoint set in one place appears in the others.

## 4. Loops and conditions

StreamPU blocks are drawn as blocks. [03_for_loop.py](https://github.com/rtajan/spulse/blob/main/examples/basics/03_for_loop.py):

```python
x = ini()
with spu.For(10, x) as loop:
    loop.next = inc(x)
fin(x)
```

![a for block](img/for-loop.png)

The body runs ten times per frame, and the wire after the block carries `10, 10, 10, …`. Stepping walks through the body, then starts it again at the next iteration. Two more loops use the same pattern: [04_while.py](https://github.com/rtajan/spulse/blob/main/examples/basics/04_while.py) (`spu.While`, the condition is tested before the body, which may not run at all) and [05_do_while.py](https://github.com/rtajan/spulse/blob/main/examples/basics/05_do_while.py) (`spu.DoWhile`, the body runs at least once):

```python
with spu.While(lambda v: v[0] < 10, x) as loop:
    loop.next = inc(x)
```

[06_if.py](https://github.com/rtajan/spulse/blob/main/examples/basics/06_if.py) uses `spu.If` and `spu.Else`:

![an if block](img/if-block.png)

The test `x[0] > 5` is computed by small tasks (slice, constant, comparison, cast) that feed the two-way switch; only one of the two branches runs. [07_switch.py](https://github.com/rtajan/spulse/blob/main/examples/basics/07_switch.py) does the same with `spu.Switch`, a `Case` per value and a `Default`. A more complete set (nesting, `elif`) is in [control_flow.py](https://github.com/rtajan/spulse/blob/main/examples/control_flow.py); see also [the structures](control-flow.md).

## 5. A slider on the page

[08_slider.py](https://github.com/rtajan/spulse/blob/main/examples/basics/08_slider.py) is the first example that talks to SPUlse. A *control* is a value you can change while the sequence runs:

```python
import spulse

def set_start(value):
    ini.data_init[0][:] = value          # what the initializer sends at every frame


pulse = spulse.SPUlse()
pulse.add_control("start", 0, 0, 100, on_change=set_start)
pulse.run(n=1, sleep=0.05)
```

```
.venv/bin/python examples/basics/08_slider.py      # then open http://127.0.0.1:8050/
```

![a slider declared by the script](img/slider.png)

`add_control(name, value, min, max, on_change=...)` adds a slider; `on_change(value)` is called when it moves (the value is clamped and aligned on `step`). `pulse.run(n=…)` owns the loop: *n* frames per batch, `sleep` seconds between two batches. See the [Python API](getting-started.md) for the other parameters and for a loop of your own.

## 6. A signal and its tap

A socket holds a buffer of numbers. To see it as a signal you **tap** it: SPUlse copies the frames you look at, and only while you look. [09_sine.py](https://github.com/rtajan/spulse/blob/main/examples/basics/09_sine.py) writes a small source module in Python (one task) and taps its output:

```python
spulse.tap(y, "sine", complex=True, max_elmts=2 * N)    # before the sequence is built
```

```
.venv/bin/python examples/basics/09_sine.py        # then open http://127.0.0.1:8050/
```

Click the small circle on the wire that leaves the source (a *probe*):

![a tap observed in the graph](img/sine-tap.png)

A panel opens beside the graph. Its menu switches between time signal, constellation, spectrum, waterfall and table. The tap costs about 0.2 µs per frame while nobody watches and a couple of microseconds per copied frame while someone does; the graph shows the cost (**1 probe · +4.14 µs / frame**). See [taps](taps.md).

If the page redraws too often for your machine or your network, set `page.refresh` in the [settings](settings.md) (for instance `200` for five redraws per second): every signal widget that does not set its own period follows it, and the page asks the server not to send more often. A widget's own `refresh` (its gear) still wins.

`spulse.debug()` or `spulse run --auto` go further: with `probes="all"` every socket gets an idle probe, so you can look at any wire with one click, without declaring anything.

## 7. Where the time goes: the Profiler

Switch to the **Profiler** tab while the sequence runs:

![the Profiler tab](img/profiler.png)

Each box of the graph carries its average duration and a share-of-time bar; the table on the right lists every task with its calls, durations (average, min, max) and percentage of the total. The probes are tasks too (**Tap … observe**): that is where their cost shows. Sort a column, filter by name, or switch between the cumulated view and the per-call view with the two buttons above the table.

## 8. Keep the page you built

Move and resize the widgets (the handle at the top left of each one), open a widget's gear for its settings, then **Save layout**: the page is written to `<script>.layout.json` next to the script. It is picked up at the next launch and reloaded as soon as you edit the file. The format is [layout](layout.md); the widgets are [widgets](widgets.md); all the options are [settings](settings.md).

## 9. The same session in VS Code

Open `examples/basics/02_chain.py` and press F5 ([IDEs](ides.md)). The page opens in a tab of the editor, paused, and a **SPUlse** view appears in *Run and Debug*, under Variables and Breakpoints:

- **Tasks**: every task with its number, its share of the time and its mean duration, heaviest first;
- **Breakpoints**: each one with its condition and the number of times it stopped;
- **Probes**: the taps, *live* while a page reads them.

**Breakpoints.** Click the dot at the right of the `Binaryop.mul` row: a breakpoint *before* the task. Right-click it for *after*. The same breakpoints appear in the editor's Breakpoints view, where you can type a condition (`max(abs(x)) > 0.8`); a bin removes one. Press ▶ on the page or the editor's continue: the sequence stops at the task, as in section 3.

**The code of a task.** Right-click a task and choose *Open the code of this task* (or select it and press **F12**, on the graph of the page too): the editor opens the Python function that runs it. That works for a module written in Python, such as the source of [09_sine.py](https://github.com/rtajan/spulse/blob/main/examples/basics/09_sine.py), as long as the script imports `spulse` before it creates its modules. A native task (`Binaryop`, in C++) has no Python code, and a message says so.

**Together with a Python debugger.** Run the same script under a `debugpy` launch and put a breakpoint inside the function of a task: the loop stops on that line and you read the variables as usual. SPUlse keeps answering meanwhile (the page, `spulse ctl` and the status bar still work) and says *In the debugger* instead of *Running*. The times of the stop are counted in the task's durations: reset the statistics afterwards. Details in [Debug mode](debug.md#together-with-a-python-debugger) and [VS Code](vscode.md#the-spulse-view).

## 10. Let an AI agent drive it

An agent can do what you did in sections 2 and 3 with `spulse ctl`, with no page:

```
.venv/bin/spulse ctl start examples/basics/02_chain.py
.venv/bin/spulse ctl break add mul --if "max(abs(x)) == 0"
.venv/bin/spulse ctl continue --timeout 20
.venv/bin/spulse ctl inspect sub
.venv/bin/spulse ctl stop
```

The same operations exist as MCP tools. See [AI agents](ai-agents.md).

## Next

| To… | Read |
| --- | --- |
| install the VS Code debugger | [IDEs](ides.md) |
| understand the data model | [Concepts](concepts.md) |
| step, break, read sockets, use the console | [Debug mode](debug.md) |
| look at a signal | [Taps](taps.md), [Widgets](widgets.md) |
| run on another machine | [Remote access](remote-access.md) |
| choose a command-line option | [The `spulse` command](command.md) |
