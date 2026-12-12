# Taps: observing a socket

A tap copies a socket of the sequence so that widgets can display it. It appears as a `tap:<name>` source of type `vector` or `complex_vector`. Implementation: [spulse/tap.py](https://github.com/rtajan/spulse/blob/main/spulse/tap.py).

## Declaring a tap

```python
import spulse

y = receiver.receive()[4]                   # an output socket
tap = spulse.tap(y, "iq_raw", every=10, max_elmts=4096, complex=True, fps=20)   # BEFORE the sequence is built
seq = spu.Sequence(...)                     # then the sequence
monitor = spulse.SequenceMonitor(seq)       # publishes the sequence's taps: nothing else to do
```

| Parameter | Default | Role |
| --- | --- | --- |
| `socket` | – | output socket of a task (a module with `n_frames == 1`) |
| `name` | – | letters, digits, `_`, `.` and `-`; the source is called `tap:<name>` |
| `every` | 1 | one frame copied out of `every` |
| `max_elmts` | 4096 | elements kept per frame (for a complex: two per sample, I then Q) |
| `complex` | `False` | the socket is read as interleaved complex values (I, Q, I, Q…): `complex_vector` source |
| `fps` | 20 | frames sent to the pages per second, at most |

`spulse.tap` is `spulse.Tap`. The Monitor itself publishes the taps placed on its sequence's tasks; `monitor.add_tap(tap)` remains possible (no effect for a tap that is already published).

## What to know

- **Declared before the sequence.** StreamPU has no hook on tasks; the tap is a small task (`Tap <name>`, task `observe`) inserted in the sequence, which accepts no new task once built. It appears in the graph and in the top, and its durations are measured like the others.
- **It only copies if someone is watching.** As long as no client is subscribed to `tap:<name>`, the tap only counts frames (about 0.2 µs per frame). It copies as soon as a page subscribes, and stops when the last one disconnects. For a page that polls over HTTP (without WebSocket), a tap stays active for 5 s after the last request.
- **It runs on the sequence thread**, right after the task that produces the socket: the data read is consistent, and no other thread ever reads a socket's buffer. The buffer towards the sending thread is a lock-free ring of 4 frames; a torn frame is discarded, never sent.
- **Cost**: about 2 µs per copied frame for 8 KiB, plus 0.2 µs per frame seen. The Python codelet takes the GIL on every frame: another Python thread that computes continuously slows the sequence. Measure in your conditions: the top shows the average duration of the `observe` task.
- **Data**: always sent as `float32`; integers are converted (exact up to 2²⁴).
- **Limits**: `n_frames == 1`; no tap on a multi-threaded pipelined sequence.
- **Order**: StreamPU runs the consumers of a socket in the order they were bound. A task that stops a frame (a
  detector that finds nothing) skips the rest of its stage, taps included: a tap declared after it on the same
  socket only sees the frames it lets through. Declare the tap first to see them all.
- **Recording**: `tap.record(seconds, ...)` writes every frame, whole, to a file (SigMF or raw), whatever `every`
  and `max_elmts`: see [Recording a tap](widgets.md#recording-a-tap) and the `recorder` widget.

## Taps in the graph: probes

In the `graph` widget, a tap is not drawn as a box: it is a **probe**, a small circle attached by a short wire to the **output point of the socket it observes**, on the link that leaves the task (on the right in horizontal layout, below in vertical layout). If no visible link leaves that socket, the probe is in the middle of the output side; several probes on the same socket are spread along the side.

- **Observing**: clicking the probe (or Enter when it has focus) opens a **fixed panel to the right of the graph** (the column appears with the first panel and disappears with the last; the graph readjusts to the remaining space). The panel shows the signal with a signal widget; its menu changes the view: time (default), constellation, spectrum, waterfall, table (a real `vector` has no constellation). Several open probes open **one tab each** in the column: the last one opened is displayed, and you switch between them by clicking the tab or with ← → (Home, End) when a tab has focus; a tab's cross closes it. **Only one panel is displayed at a time and only its tap copies**: a probe whose tab is not displayed stays open (its dot stays lit in the graph) but no longer copies until you go back to it. The graph's `panels` property (gear) is `tabs` by default; `stack` stacks all the panels in the column, which scrolls if needed. × or Esc (in the panel) or a second click on the probe closes it.
- **Panel settings**: the gear of a panel's widget (top right of the view) opens the same settings panel as on the page: `nfft`, `fs`, `window`, `avg` (time constant, in ms, of the periodogram's sliding average; 0 = no smoothing; independent of `refresh`), dB bounds, `refresh`, title, source. Changes apply immediately; "Reset this widget" goes back to the defaults. Changing view keeps the settings that the new view knows.
- **Column width**: drag the handle between the graph and the column, or take it with the keyboard (Tab) and use ← → (Shift: bigger step); a double-click goes back to the default width. The width is kept by the browser.
- **The probe lights up** (filled circle, pulsing ring) while a panel observes it. Observing means subscribing: the tap only copies during that time (see above), and stops when closed.
- **Tooltip** on hover: name, type, observed socket, "one frame out of N", at most `fps` per second, and the measured cost of the tap per frame (or "idle: nobody observes it").
- The tap's task ("Tap <name>", `observe`) is no longer a box of the graph, but it stays in the **top**: that is where its cost can be read.
- Only the `graph` widget draws probes: the original `/graph` and `/top` pages keep their boxes.
- Example: `.venv/bin/python examples/signals.py --probes`, then click a probe of the graph.

On the Python side, nothing to do: the Monitor fills in the graph (`probes` in `/api/graph`: observed task and socket, tap task).

## Probes everywhere: `probes="all"`

```python
pulse = spulse.SPUlse(probes="all")   # before the sequence is built: SPUlse builds it
pulse.run(n=100)
```
SPUlse places an **inactive probe on every output socket** reachable from the starting tasks: there is no need to plan in advance what will be observed, every socket of the graph opens with a click. Automatic probes are more discreet in the graph (smaller, paler) until they are hovered or observed.

- **Cost**: an inactive probe only counts frames (one Python codelet per frame, with the GIL). The graph permanently shows the total, "N probes · +x / frame": the sum of the average durations of the probe tasks, i.e. what the probes cost the sequence. Measure again on your chain: `scripts/measure_probes.py` (see below).
- **No probe** on: sockets already observed by a declared tap (the tap is enough, with its possible I/Q reading), modules with `n_frames != 1`, the taps themselves, and tasks linked only by a control link (`Task.bind`), which the data traversal does not see.
- **Names**: `<module>.<task>.<socket>` (characters outside `[A-Za-z0-9_.-]` replaced by `_`), hence sources `tap:<module>.<task>.<socket>`.
- **Reading**: an automatic probe is a `vector` (real values). To read a socket as I/Q (constellation), declare a tap with `complex=True`, or use the debug-mode inspector, which can read I/Q pairs.
- `probes="all"` requires SPUlse to build the sequence (no `SPUlse(sequence)`: a built sequence cannot take tasks any more). When you define the sequence yourself, ask for the probes first: `spulse.probe_all()` (the graph bound so far, or `spulse.probe_all(firsts)`), then `sequence = spu.Sequence(...)`, then `SPUlse(sequence)`: SPUlse finds the probes and counts them.

## Pinning a probe in the page

The **Pin** button of a probe panel adds to the page a widget that shows this probe with the chosen view (time, spectrum, waterfall…) and the panel's settings (`nfft`, `fs`, `avg`…), at the bottom of the page. **Save layout** (a widget's gear) keeps it; the status line flags unsaved changes with a dot ("layout page.json •").

## Cost for the sequence

Measured with [scripts/measure_refresh.py](https://github.com/rtajan/spulse/blob/main/scripts/measure_refresh.py): `examples/signals.py --fast` (two Python sources, two taps, the loop runs at full speed), throughput read from a task's call counter, five rounds in alternation.

| Situation | Sequence frames per second |
| --- | --- |
| nobody observes | 8,263 (within about 2 %) |
| a client observes both taps, no period limit | 8,061 (−2.4 %); one round at 6,715 |
| a client observes both, with a 5 s period | 8,087 (−2.1 %) |

- **The refresh period has no measurable effect on throughput**: 8,061 against 8,087, a 0.3 % difference, within noise. The cost of about 2 % is that of *observing* (the taps copy); it is the same whatever the period.
- **Occasional dips**: about one round in five, throughput drops by 15 to 18 % during an observation, in fast as in slow; no dip when nobody observes (8 rounds). Cause not established (the GIL taken by the sending threads is the lead). To be looked at in the overhead measurement step.
- Measured on one machine, one day; redo it on yours.

## Seeing what happens

- `GET /api/taps`: for each tap, `enabled`, `calls` (frames seen), `captured` (copied), `published` (sent to the pages).
- The `source-view` widget bound to `tap:<name>` shows the size, extremes and first values of the last frame. The signal widgets (IQ, constellation, periodogram, waterfall, table) arrive in the next step.
- Example: `.venv/bin/python examples/monitor_streampu.py`, then `http://127.0.0.1:8050/` (click a probe of the graph).
