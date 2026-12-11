# Debug mode: step-by-step execution

## Debugging in a few lines

```python
import spulse
...              # the script's StreamPU modules, linked as usual
spulse.debug()
```

That is all: SPUlse builds the sequence, places **a probe on every socket**, opens the debug page and **starts paused** (▶ to launch). The generated page has the play and step bar, the graph, the socket explorer (tables, plots, shape and complex interpretation to describe), the top and the breakpoints; "Save layout" turns it into a `<script>.layout.json` that the next launch picks up. Example: [examples/basics/01_add.py](https://github.com/rtajan/spulse/blob/main/examples/basics/01_add.py) (nine lines, no line about SPUlse).

- **Not made for real time**: the probes, stepping and breakpoints slow the sequence down (see the costs below). To measure, or for a source that cannot wait, use `SPUlse(...).run()` without probes.
- **The probes** are included by default. The graph's gear has a **probes** option: `all` (all of them), `declared` (only the taps the script declared) or `none`: it *hides* them in the graph, but they still run (their cost stays displayed in the "N probes · +x / frame" badge). To not place them at all: `spulse.debug(probes=False)`.
- **Probe tasks are not steps**: when stepping, a probe's task runs with the task it observes; the position names the observed task, never "Tap …".
- **Settings**: `spulse.debug(paused=False)` (start running), `n=` and `sleep=` (frames per batch, 1 and 5 ms by default), and the `SPUlse` options (`port=`, `layout=`, `firsts=`, `n_threads=`). The port can also be set with the `SPULSE_PORT` environment variable. With an already built sequence (`spulse.debug(seq)`), SPUlse puts the probes on its sockets and builds a second sequence from the same tasks (the one you gave is not executed: use `pulse.sequence` if you need the running one).


Debug mode advances the sequence **one task, one frame or N frames at a time**, shows where you are in the graph and displays the data of the task that has just run.

## In your script

**With `SPUlse`** (`pulse.run(...)`, see the [Python API](getting-started.md)): nothing to do, SPUlse owns the loop.

**With your own loop**, it calls `run.exec(seq, n)` instead of `seq.exec_n_times(n)`:

```python
run = monitor.add_run_control()      # before monitor.start()
while run.gate():                    # pause, stop, reset, and the step requests
    run.exec(seq, 1000)              # running: exec_n_times(1000); paused: the step requested by the page
```
`add_run_control(debug=False)` disables stepping. Without `run.exec` in the loop, pause and stop work as before, but stepping is refused with a message ("the loop does not call run.exec").

## In the page

The **Debugger** tab of the page of the package ([default.json](https://github.com/rtajan/spulse/blob/main/spulse/layouts/default.json)) has all of it, for any chain: the step bar, the controls the script declared, the graph, the socket explorer and the breakpoints. Trial: `.venv/bin/python examples/signals.py`, then `http://127.0.0.1:8050/`.

1. **Pause** (⏸). The step buttons are only enabled while paused.
2. **Advance** with the buttons to the right of the play bar (`sequence-control` widget):

   | Button | Effect |
   | --- | --- |
   | ⏭ **next task** | runs a single task, in the sequence's order; at the end of a frame, the next step goes to the next frame |
   | ⏩ **rest of the frame** | runs the tasks until the end of the frame (from a boundary: a whole frame) |
   | **×N** | finishes the current frame with steps, then runs N frames at full speed (N in the field next to it), and pauses again |
   | ▶ | resumes normal running (the current frame is finished first) |

   With the keyboard: **Space** pauses or resumes, **→** runs the next task, **Shift+→** the rest of the frame, **N** launches N frames; **?** shows the help (also the "?" button of the bar). Shortcuts are ignored while typing in a field.
3. **Read the position**: the bar's text gives "frame n · next *task* · ran *task*", and the graph marks the task that ran last (solid outline, "ran") and the one that will run at the next step (dashed, "next"). A tap is not a box of the graph: its mark goes on the task it observes. The same goes for the `Switcher` and `Iterator` tasks of a loop or a condition while the graph draws it as a [block](control-flow.md) (the **Structures** button, on by default): a step runs them on the way and stops on the next task you can see, and the bar never names them. With the button off they are steps like the others. Inside a `for` block, one step after another walks the body, then starts it again at the next iteration (the "next" shown at the end of the body is a guess: the exit test is only known when it runs).
4. **See the data** with the `debug-inspector` widget: **clicking a task in the graph** (while paused) shows it in the inspector; or choose the task in its list (by default the one that has just run) and one of its sockets (inputs and outputs), read them as values or as interleaved I/Q pairs, and choose the display (table, time signal, spectrum, waterfall, constellation). During normal running the marks disappear and the step buttons are greyed out.

## Starting paused

To lose no frame while the page opens, `SPUlse` **starts the sequence paused** when the page opens by itself (a person in front of a terminal): the terminal prints "paused at start, press play on the page", and the sequence only runs after ▶. Under a test, SSH or a service (no page opened automatically), it runs from the start. Force the choice with `SPUlse(..., paused=True)` or `paused=False`; with `SequenceMonitor`, `add_run_control(paused=True)`.

## Exploring data like in MATLAB or Spyder: `socket-explorer`

A socket has no description: StreamPU only knows its size and type. The `socket-explorer` widget lists **all the sockets of the sequence** (like MATLAB's workspace: task, socket, direction, type, size, how they are read, min and max of the outputs at each step) and shows the values of the chosen one in a **scrolling table** (fixed row and column indices, at most 65,536 values, only the visible cells are drawn). By default the list only shows the **outputs and the "forward" sockets**, without the `status` sockets (each task's return code) nor those of the tap and probe tasks added by SPUlse. The widget's `showInputs`, `showStatus` and `showTaps` properties (gear, or in the layout) add them; they are false by default. The table is **at the top** and the list of sockets **below**; without a description, the values are **in a row** (one row, N columns, like a MATLAB row vector). **The list and the values are two widgets** on the page: `socket-list` (the list, a click chooses the socket) and `socket-explorer` with `"props": {"list": false}` (the values, the shape and the plot). Each can be moved and resized on its own; they talk through the same debug controls. Without `list: false` the explorer keeps its own list under the table, as before. Trial: `spulse run examples/basics/02_chain.py`, one step, click a socket in the list.

The user says how to read the socket, in the bar above the table (what depends on the socket you look at: **Complex**, **Shape**, **Fill**, and **Show** for a complex one; the settings that do not, **plot** and **copyAs**, are in the gear of the widget):
- **Complex** (I, Q interleaved): the values are I, Q pairs one after the other; 2N values make N complex numbers (an odd count ignores the last value, with a note). **Show** chooses the display: `re + im·j`, magnitude, phase (rad), real or imaginary part.
- **Shape**: `32x32`, `4x256`, `4,256`...; `?x8` deduces one of the two numbers; empty: one row; a single number (`16`): one row of 16. A shape that does not fit is not applied: a message says "shape 30x30 needs 900 complex values, the socket has 1024" and the data stays visible in a row.
- **Fill**: fill row by row (C, the default) or column by column like MATLAB's `reshape`.
- **plot** (gear): a plot (time, spectrum, waterfall, constellation, histogram) under the table, on the values or, if the socket is complex, on the I/Q pairs.

**Selecting and copying**: dragging over the table selects a rectangle of cells; a click on a row or column number selects the row or column, on the top-left corner the whole table; Shift + click or Shift + arrows extends the selection; Esc clears it. **Ctrl or Cmd + C**, or the "Copy selection" button ("Copy all" when nothing is selected), copies the values with their `float32` precision (0.1 stays `0.1`) in the format chosen by `copyAs` (gear): Python list (`[1, 2, 3]`, list of lists for a rectangle; `1+2j` for a complex; `float('nan')`), NumPy array (`np.array([...])`), MATLAB (`[1 2 3; 4 5 6]`, `1+2i`) or tab-separated text that pastes into a spreadsheet. A single row or column gives a flat list. The info line says what is selected and copied. With "Show" on magnitude, phase, real or imaginary part, it is those real values that are copied.

**Histogram**: the `histogram` widget ([widgets.md](widgets.md)) is among the explorer's `plot` choices (gear), in the probe panels' menu and in the socket inspector; it shows the distribution of the socket's values (the magnitude for a complex socket, or the part of your choice with `of`).

The info line gives the shape, type, frame, min, max, mean and standard deviation (of the magnitude for a complex), and the number of NaN or Inf. Hovering a cell gives its exact value. The description is kept **per socket** in the widget's `describe` property (key "task number:socket name"); the page's status line flags the change and **Save layout** writes it to the layout.

**Limits**: values go through `float32` (an integer beyond 2²⁴ loses digits); only the chosen socket is copied, not all at once; the socket must have a buffer (inputs read the linked output's); at most 65,536 values (the following ones are flagged "first N of M").

## Breakpoints

Stop the running sequence **right after** or **right before** a task, always or **when a condition on its data is true**. This needs `add_run_control()` and a loop that goes through `run.gate()` and `run.exec`, as for stepping.

- **Setting**: **right-click on a task of the graph**: a menu offers "Break before" and "Break after", with a field for a condition (empty: every time; Enter: after), and lists the task's breakpoints, each with its cross; Esc closes it. Shortcuts: **Alt + click** to stop after it, **Alt + Shift + click** to stop before it (a red dot appears on the box's right corner for "after", left for "before"; the same gesture removes it), or "+ Add" in the `breakpoints` widget, which lists the breakpoints: enable checkbox, task, socket read as `x` (by default the first output), condition, hit counter and average duration of the condition, cross to delete. Filled dot: active; hollow: disabled; bigger: with a condition.
- **When it stops**: "after": the sequence pauses right after the task (the graph marks it "ran" and circles it in red, the explorer and the inspector show its data). "Before": the task has not run, it is marked "next", and the explorer and the inspector show its input data. The widget gives the task and the condition. ▶ resumes; it stops again the next time. A task that stops in the middle of a frame leaves the frame half done: stepping continues from there. Resuming after a "before" runs the task, then stops again at the next frame.
- **"Before" condition**: `x` is by default the task's first *input* (what the upstream tasks computed, what it is going to read); the outputs still contain the previous frame. **Limit**: the order of a frame's tasks is learned at the end of the first frame stepped task by task; during that first frame, "before" breakpoints do not trigger.
- **Condition**: a short Python expression, checked before being accepted. Names: `x` (the chosen socket, flattened), `z` (the same values as I/Q pairs: complex), `s[i]` (the task's socket i, for a condition on an input), `frame` (finished frames), `n` (number of values of `x`). Functions: `abs max min sum mean std median any all isnan isinf isfinite sqrt argmax argmin len real imag angle`. Examples: `max(abs(x)) > 0.8`, `x[0] == 0`, `any(isnan(x))`, `mean(abs(z)) < 0.1 and frame > 100`, `s[0][0] != s[1][0]`. Refused with a message: attributes (`x.max()`), calls other than these functions, `**`, lists, strings, `lambda`, unknown names. A condition that fails at run time (`x[10]` on 4 values) stops the sequence, **disables** itself and shows its error.
- **Cost** (measured with [scripts/measure_breakpoints.py](https://github.com/rtajan/spulse/blob/main/scripts/measure_breakpoints.py), 3 tasks, frames of 2048 integers): with no active breakpoint, no cost (9.5 µs per frame); with an active breakpoint, the sequence goes task by task (12.5 µs); a condition adds 7 µs (`max(abs(x)) > 1e9`, 19 µs per frame) or 4 µs (`x[0] > 1e9`, 16.6 µs). Only the sockets named by the condition are read. The widget shows the average duration of each condition; the cost grows with the socket size.
- **In the layout**: the `breakpoints` widget keeps the list in its `breakpoints` property (task, socket, condition, enabled): "Save layout" writes it, and a server that restarts without breakpoints receives those of the layout. Task numbers follow the graph: if the sequence changes, the list should be reviewed.
- **In Python**: `run.add_breakpoint("Tone source", "max(abs(z)) > 0.8")` (the task by its index, its `Task` or its name; `when="before"` to stop before it; returns the identifier); `monitor.set_breakpoints([...])` replaces the whole list. HTTP: `GET` and `POST /api/breakpoints` ([api-http.md](api-http.md)).

## How it works (and what it guarantees)

- StreamPU runs one task per call of `Sequence.exec_step()` and returns the task, then `None` at the end of the frame. Everything happens on **the loop thread**: the socket copy is done by the thread that has just run the task, never by another one, and nothing runs while the sequence waits in `gate()`.
- The page receives the position in the `state:debug` source (type `state`) and the data in `debug:socket` (values) and `debug:socket_iq` (same data read as I/Q pairs). The commands are the controls `control:debug_step` (1 task, 2 frame, 3 N frames), `control:debug_count`, `control:debug_task` (−1: the last one run) and `control:debug_socket`.
- Changing the inspected task or socket while paused makes the loop read the socket again, at its next wake-up, and not the thread that received the request.
- Time spent paused is not counted in the task durations; rates fall to zero.

## Together with a Python debugger

A breakpoint of a Python debugger (VS Code's Python debugger, `debugpy`, PyCharm) in the code of a task, for instance in a `create_codelet` function, stops the thread of the loop at that line; you read the variables and step through the code as usual. See [Open the code of a task](vscode.md#the-spulse-view) to reach the line.

- **SPUlse keeps answering.** A Python debugger stops every thread of the process by default; SPUlse flags its own threads (the servers, the sampler, the taps) as ones the debugger leaves alone, so the page, `spulse ctl` and the status bar of the editor keep working while the loop is held. This relies on an attribute that `pydevd` (the engine of `debugpy` and PyCharm) reads, checked with `debugpy` 1.8.20.
- **It says where the loop is.** While the loop waits in the debugger, the state shows `debugger: true`: the page shows *In the debugger* instead of *Running*, `spulse ctl status` says so, and the status bar of the editor reads *SPUlse in the Python debugger*. It is read from the stack of the loop thread every sampling period (a second), so it appears with that delay.
- **The durations include the wait.** StreamPU measures the time of a task in C++: the time spent at the breakpoint is counted in the maximum and the total of that task, and cannot be taken out. Reset the statistics after a stop in the debugger (the *reset* button of the page).
- Pause, step and the breakpoints of SPUlse act on the loop thread: they take effect when the debugger lets it go.

## Limits

- **Single-thread sequence**: a [pipeline](pipelines.md) (stages on their own threads) cannot be stepped; SPUlse shows its graph by stages, its profile, and runs, pauses and stops it.
- **Overhead**: when stepping, each task costs a Python call (about 0.4 µs); normal running is not slowed down.
- **Real-time source** (one that cannot wait, such as a device that streams samples): stopping loses samples.
- **Not yet**: actions other than stopping (capture, count, log) and conditions on duration or counters; any connected client can drive (the server listens on 127.0.0.1 by default).
