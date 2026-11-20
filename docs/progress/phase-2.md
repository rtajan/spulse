# Progress — Phase 2: taps and signal widgets (P2)

Exit criterion: validated on 2 non-ADSB sequences, negligible tap overhead.

| Step | Status | Summary |
| --- | --- | --- |
| 1 · StreamPU hook API from Python | Finished (15 Nov. 2026) | no hook; collector declared in advance chosen |
| 2 · Taps and `vector` / `complex_vector` source | Finished (15 Nov. 2026) | `spulse.tap(...)` before construction, lock-free ring, decimation in the codelet, binary frame protocol |
| 3 · Signal widgets | Finished (15 Nov. 2026) | temporal IQ, socket table, constellation, periodogram, waterfall |
| 4 · Enable a tap from the graph | Accepted by the user (17 Nov. 2026) | taps are probes of the graph; clicking opens a panel, to the right of the graph, that observes them |
| 5 · Validation on 2 non-ADSB sequences, overhead measurement | In progress (17 Nov. 2026) | exit criterion; first sequence: turbo demodulation |

**Decision (with the user, 15 November 2026)**: collector Python declared in advance. `spulse.tap(socket, ...)` is called before the sequence is built; the tap is enabled and disabled live from the page; decimation is done in the codelet. Rejected: decimation by C++ Switcher (more fragile wiring, to revisit if the GIL gets in the way in practice) and a C++ hook in StreamPU (would block the phase, to propose to the maintainers in phase 6). The plan's "click on a socket of the graph, then observe" becomes: enable a tap declared in advance.

The split will be confirmed at the start of each step.

## Step 1 · StreamPU hook API from Python

StreamPU version examined: `1.0.3.post14+g408afb689` (the one of the ADSB environment), Python 3.13, macOS.

**Result: StreamPU has no pre/post hook on a task.**
- The `Task` class (C++ and Python) exposes `stats`, `fast`, `debug` (console display), `exec`, `reset`, `interrupt_processing` / `abort_processing`... but no hook point called before or after execution. The `codelet` (the function the task runs) exists in C++ (`std::function`) but cannot be modified from Python for an existing task.
- The `Probe_*` modules are not suitable: they feed a `Reporter_probe` (console columns), without giving access to the frames.
- The headers contain no `hook`, `callback` or `observer`.

**What works: a Python module inserted in the flow** (the plan's "collector"). A `spu.Stateless()` can create a task, an input socket and a Python codelet (`create_task`, `create_socket_in`, `create_codelet`); the task plugs onto any output socket (one output can feed several tasks), appears in the graph and its durations are measured by the stats. The codelet runs on the sequence thread, right after the upstream task: reading the socket is consistent and does not violate the "never read from another thread" rule. Trial script: [scripts/tap_prototype.py](../../scripts/tap_prototype.py) (`.venv/bin/python scripts/tap_prototype.py base|tap_noop|tap_copy`).

**Measurements** (sequence of 3 tasks, frame of 2048 32-bit integers = 8 KiB, one execution = one frame):

| Case | µs per frame | Difference |
| --- | --- | --- |
| Without tap | 9.44 | – |
| Python tap that does nothing | 9.68 | +0.24 |
| Python tap that copies the frame (8 KiB) | 11.41 | +1.97 |
| With the Monitor and a dashboard open in Chrome, without tap | median 105.4 kframes/s | – |
| Same, with a tap that does nothing | median 102.2 kframes/s (-3 %), worst batch 58 against 82 kframes/s | |

**Major limit: the GIL.** The Python codelet needs the interpreter lock on every frame, while the rest of the sequence (C++) does not take it. If another Python thread works continuously, the sequence waits up to the switch interval (5 ms by default) on every frame: with a thread computing in a loop, the sequence with a tap had not finished its 100,000 frames in three minutes, against a few seconds without a tap. In real use (Monitor, WebSocket, an open dashboard), the other threads sleep most of the time: -3 % in median, but longer hiccups. Consequences:
1. the tap's cost depends on the other Python threads of the process; the "negligible overhead" criterion must be measured in real conditions, including the worst batches;
2. the tap cannot be decimated without paying the GIL: the codelet is called on every frame even if it only copies one frame in ten;
3. in Fast mode (several threads, replicated tasks), Python codelets would serialize on the GIL: the Python tap would be a bottleneck there.

**Design limit: no hot add.** A `Sequence` is built from the starting tasks; a task cannot be inserted into it afterwards. The tap must therefore be declared before the sequence is built (or the sequence rebuilt, which phase 3 foresees). The plan's "click on a socket of the graph, then observe" cannot add a tap to an already built sequence: it could only enable or disable a tap declared in advance.

**Not verified**
- Frames with several frames per socket (`n_frames > 1`): the codelet receives a `frame_id`, not tried.
- Complex sockets (ADSB: interleaved floats): the tap sees `float32`; the I/Q interpretation remains to be configured.
- A tap in a multi-stage pipeline (Fast).
- The effect of a tap on a real-time USRP radio.
- Substituting a C++ hook: no StreamPU code modified here.


## Step 2 · Taps and `vector` / `complex_vector` sources

**Deliverables**
- [spulse/tap.py](../../spulse/tap.py): `spulse.tap(socket, name, every, max_elmts, complex, fps)` (Python module inserted in the flow), `TapBuffer` (lock-free ring of 4 frames, a torn frame is discarded), `TapPump` (publishes at most `fps` frames per second).
- [spulse/frames.py](../../spulse/frames.py) and [sdk/frames.js](../../spulse/static/sdk/frames.js): binary frame format (32-byte header, identifier, aligned `float32` payload), encoder and decoder.
- Transport: binary WebSocket messages; HTTP fallback as `application/octet-stream`; the source registry knows how many clients watch each source (`on_demand`): a tap only copies if there is at least one subscriber (or a page polling over HTTP for less than 5 s).
- Monitor: `monitor.add_tap(tap)`, `GET /api/taps`.
- `source-view` displays a frame (size, extremes, first values).
- Example: taps `z` (vector) and `z_iq` (complex_vector) in [monitor_streampu.py](../../examples/monitor_streampu.py); layout [taps.json](../../examples/layouts/taps.json).
- Tests: [test_tap.py](../../tests/test_tap.py) (6: frame format, ring, including a trial where a writer fills each frame with a unique value and the reader must never see two values), [test_tap_sequence.py](../../tests/test_tap_sequence.py) (tap in a real sequence: decimation, even frames, I/Q), 2 more in [test_ws.py](../../tests/test_ws.py) (binary, demand), 1 Python to JavaScript JS test, 2 browser tests (WebSocket and HTTP).
- Guide: [taps.md](../guide/taps.md), [protocol.md](../guide/protocol.md) (binary frames), [sources.md](../guide/sources.md), [api-http.md](../guide/api-http.md).

**Verified**
- In Chrome with the StreamPU sequence: before the page opens, the taps count the frames but copy nothing (`captured` = 0); page open, they copy and publish (67 frames in a few seconds, at 20 per second at most); page closed, they stop and `captured` no longer moves. Same behavior in HTTP fallback, with a stop 5 s after the last request (tests).
- The widget displays "512 elements" for the vector and "256 complex samples" for the complex_vector, without console error.
- A frame encoded in Python is decoded identically in JavaScript.
- The tap appears in the graph ("Tap z", task `observe`); its average duration displayed was about 0.7 µs with one copy every 10 frames.
- Data: on `y = x + x`, all the values received are even; decimation `every=4` copies 10 frames out of 40.

**Not verified**
- The overhead on a real sequence against a specification: it is the criterion of step 5.
- Sockets with several frames (refused with a message), multi-threaded pipelines, tap on the USRP radio.
- Many clients subscribed to the same tap, or large `max_elmts` (the network throughput was not measured).
- The signal widgets: they arrive in step 3.

**Known limits**: the tap must exist before the sequence is built (no hot add); it takes the GIL on every frame (see step 1).

## Step 3 · Signal widgets

**Deliverables**
- Widgets: [iq-time](../../spulse/static/widgets/iq-time.js), [constellation](../../spulse/static/widgets/constellation.js), [periodogram](../../spulse/static/widgets/periodogram.js), [waterfall](../../spulse/static/widgets/waterfall.js), [socket-table](../../spulse/static/widgets/socket-table.js); bases [canvas-base.js](../../spulse/static/widgets/canvas-base.js) and [spectrum-base.js](../../spulse/static/widgets/spectrum-base.js).
- SDK: [sdk/dsp.js](../../spulse/static/sdk/dsp.js) (radix-2 FFT, windows, power spectrum, averaging), [sdk/plot.js](../../spulse/static/sdk/plot.js) (ticks, axes, SI, viridis palette, high-density canvas).
- Example: [examples/signals.py](../../examples/signals.py) (two synthetic sources, a double sinusoid in noise and a noisy QPSK, two taps) and layout [signal.json](../../examples/layouts/signal.json).
- Page: red "WebSocket unavailable" badge when the page is in HTTP fallback.
- Tests: [tests/js/dsp_test.mjs](../../tests/js/dsp_test.mjs) through `test_dsp_against_numpy` (FFT from 2 to 1024 points, four windows, four spectra against numpy; ticks, SI, palette), [tests/test_signal_widgets.py](../../tests/test_signal_widgets.py) (Chrome, from the signal to the pixels).
- Guide: [widgets.md](../guide/widgets.md#signal-widgets).

**Verified**
- The FFT, windows and power spectrum of `dsp.js` agree with numpy (dB difference below 1e-4).
- In Chrome (screenshot examined): all the widgets display on the synthetic signals. The periodogram shows the line at 125 kHz at 0 dB and the second one at −300 kHz at about −10.5 dB (amplitude 0.3: 20·log10 0.3 = −10.46 dB); the waterfall fills its 120 rows; the constellation shows the four QPSK clusters around the ideal points (rotated by 0.15 rad like the signal); the table lists the first 20 samples.
- The end-to-end test reads the data back in the page: main line at 125 kHz ± 1 bin and 0 dB, second line between −12.5 and −8.5 dB, mean QPSK radius between 0.9 and 1.15 with the four quadrants, at least 8 frames per second received (15 measured by hand).

**A useful incident**: my first trial showed 1 frame per second. The cause was not the tap but a port conflict: the WebSocket port (`port + 1`) was taken by another process, the page had stayed in HTTP fallback without it being visible. Hence the red badge, and the Monitor's startup messages are now flushed immediately. I had first attributed the defect to the 4-frame buffer and raised it to 32; it was not the cause (a burst test shows 4 frames lost little), the increase is kept as a precaution.

**Not verified**
- The widgets with real radio data (no hardware) and with the dark theme (no screenshot).
- Frames of several tens of thousands of samples; the smoothness of the waterfall with `history` 1000 and `nfft` 8192.
- The periodogram on a real `vector` (the computation is tested against numpy, but not displayed in the browser).
- Visio's zoom, measurement cursors and peak hold functions: not written.
- The FFT computation runs on the UI thread; not measured for very long FFTs.

## Requested addition: adjusting widgets from the interface

User request after step 3. Choice (15 November 2026): **live and memory-less** settings, covering **properties, title and source**. It is the inspector the plan foresaw in phase 5, delivered here without saving; the editor (placement, palette, layout saving) remains in phase 5.

**Deliverables**
- [sdk/inspector-logic.js](../../spulse/static/sdk/inspector-logic.js) (fields generated from the schema, reading and checking of values, modification of the layout entry; no DOM) and [sdk/inspector.js](../../spulse/static/sdk/inspector.js) (the panel).
- A gear icon on each widget ([widget.js](../../spulse/static/sdk/widget.js)); the engine ([engine.js](../../spulse/static/sdk/engine.js)) rebuilds the widget at each change and highlights the widget being adjusted.
- Tests: [tests/js/inspector_test.mjs](../../tests/js/inspector_test.mjs) (26 checks: fields, values, entry modification, source choices); `test_widget_settings_from_the_interface` in Chrome.
- Guide: [widgets.md](../guide/widgets.md#adjusting-a-widget-from-the-interface), [layout.md](../guide/layout.md).

**Verified** (screenshot examined and test in Chrome): the periodogram's panel lists title, source and the properties generated from the manifest; `nfft` at 256 does recompute the spectrum on 256 points; the ymin range changes and goes back to the default value when the field is emptied; the title changes; the source rebinds live (only compatible sources are offered); "Reset" restores the layout; a refused value (`rows` at 0, invalid JSON) shows its message without touching the widget; an array property (`ideal`) is set as JSON; Esc closes.

**Not verified**
- Real keyboard and mouse input (the `input` and `change` events are simulated); touch; screen reader.
- The control widgets (slider, switch...) and `graph` / `top`: the panel is the same, but only the periodogram, the table and the constellation were manipulated.
- A panel open while a server restarts.

**Known limits**: the panel covers the right part of the page; the widget restarts from zero at each change (history lost); no adjustment of position and size (phase 5).

## Trial: taps as "probes" in the graph

User idea, as a trial, to replace the planned step 4 ("enable a tap from the graph"): the taps are represented in the graph by probes. The trial is delivered to be judged; the next choice is yours (see the questions below).

**Deliverables**
- Server: the tap remembers the task and socket it observes; `monitor.add_tap` publishes in the graph (`probes`: observed task and socket, tap task) and republishes the `graph` source.
- [spulse.js](../../spulse/static/spulse.js): the graph hides the tap's task and draws a probe on the observed task; options `onProbe` (click) and `isObserving` (state); only if the caller provides them, so `/graph` and `/top` are unchanged. The additions are marked (`probes: begin` / `end`) so that the ADSB regression ignores them.
- [widgets/probe-panel.js](../../spulse/static/widgets/probe-panel.js): the panel anchored to the right of the graph (view choice, closing) and its anchoring; [sdk/build.js](../../spulse/static/sdk/build.js): `buildWidget` moved out of the engine so that the graph widget can open other widgets.
- Example: [probes.json](../../examples/layouts/probes.json); the tasks of `signals.py` have distinct names (the graph groups identical branches into a "×2" box, which hid one of the two probes).
- Test: `test_taps_are_probes_on_the_graph` (Chrome).
- Guide: [taps.md](../guide/taps.md#taps-in-the-graph-probes).

**Verified** (screenshot examined and test in Chrome): two probes on the graph, no box for the taps (4 boxes: 2 sources and 2 sinks); before any click, no tap copies; a click opens the panel on the right tap's time signal, the probe lights up and only that tap copies; the menu offers the five views and the spectrum view fills; a second click closes the panel and turns the probe off; Enter on the keyboard opens the other probe's panel; page closed, both taps stop. ADSB regression: 11 out of 11.

**Not verified**
- The feel of the interface: width of the panel column (42 % of the widget, between 300 and 560 px), readability of the probes on a large graph; no handle to resize the column.
- Touch (no hover for the tooltip) and the screen reader.
- Several probes on the same task (tested with two on two different tasks, not on the same one); a probe on a task of a "×N" group in compact mode (it is placed on the group); vertical mode.
- The widgets of a panel have no gear; their settings (fs, nfft...) are therefore not editable in the panel.

**User feedback and follow-up**: the probe is placed at the output point of the observed socket (and no longer on the top edge), attached to the link by a wire; verified horizontally and vertically, with one or two probes on the same socket (screenshot examined, test `test_two_probes_on_one_socket_do_not_overlap`). User's next decision: **panels** rather than floating windows. The panels are anchored in a column to the right of the graph, stacked, covering nothing (screenshot examined, test on position, stacking and disappearance of the column). Still open: should a panel be "pinnable" like a real page widget (taken out of the graph)?

**Follow-up of the trial (16 November 2026), user feedback**: the column width suits them; three gaps closed.
- **Settings in the panel**: the gear of a panel's widget is visible and opens the page's settings panel (event `spulse-panel-settings`, handled by [engine.js](../../spulse/static/sdk/engine.js)): `nfft`, `fs`, `window`, `avg` (the periodogram's exponential sliding average), `ymin`/`ymax`, `refresh`, title, source. Changing view keeps the settings known by the new view.
- **Width handle** between the graph and the column: mouse, keyboard (← →, Shift), double-click to go back to the default, width kept in the browser.
- **Pin**: the pinned widget carries the panel's settings (`pinnedEntry` copies `props`).
- **Periodogram average tied to time** (user feedback): `avg` is no longer a number of frames but a **time constant in ms** (default 200, 0 = no averaging, logarithmic slider). Each spectrum's weight comes from the time elapsed since the previous one (`averagePowerTime`, [dsp.js](../../spulse/static/sdk/dsp.js)): changing `refresh` (hence receiving fewer frames) no longer changes the smoothing. The old `avg: 8` (frames) becomes `avg: 400` (ms) in `signal.json` and the plan.
- The probe tests read [tests/data/probes.json](../../tests/data/probes.json) (copy of the committed layout): `examples/layouts/probes.json` had been modified from the page (a pinned widget) and skewed the test.
- Tests: `test_probe_panel_settings_resize_and_pin` (Chrome), one more check in `usage_test.mjs`.
- **Not verified**: the feel of the handle with the mouse (the test simulates the events); the inspector stays open if the panel is closed while it is adjusting it.
- **Failures already present before this change** (observed on the code without my modifications): `test_adsb_dashboard_runs_on_the_adsb_chain` and two checks of `scripts/regression_adsb.py` ("spulse.js = adsb-monitor.js" and "page / identical"). To be examined separately.

## Socket explorer and breakpoints (16 November 2026)

User requests: see the data "like with MATLAB or Spyder", by saying oneself how to read a socket, then breakpoints on tasks and conditional on the data. Choices (questions asked): description **in the page, kept in the layout**; presentation **workspace + viewer**; transformations **shape (rows × columns) and interleaved complex** (separate complex and type reinterpretation set aside for now). The plan foresaw the breakpoints in phase 3; they are delivered early, as a condition evaluated after the task, on the sequence thread.

**Deliverables**
- Explorer: [widgets/socket-explorer.js](../../spulse/static/widgets/socket-explorer.js) (list of all the sockets with min and max of the outputs, scrolling table drawn on canvas, complex / shape / order / display / plot bar), DOM-free logic in [sdk/explorer-logic.js](../../spulse/static/sdk/explorer-logic.js) (shape `32x32`, `?x8`, fill by rows or columns, complex, statistics). Server side, `Stepper.workspace()` and `refresh_workspace()` ([stepper.py](../../spulse/stepper.py)); `state:debug` carries `workspace`. The page engine keeps the properties a widget changes itself (`spulse-props` event, [engine.js](../../spulse/static/sdk/engine.js)) for "Save layout".
- Breakpoints: [spulse/breakpoints.py](../../spulse/breakpoints.py) (condition parsed once and limited to an allow-list: no attribute, no call outside the listed numpy functions, no `**`, no list or string; counters and duration of each condition), integrated into the `Stepper` (a sequence with an active breakpoint goes task by task), `RunControl.add_breakpoint` / `set_breakpoints` and the automatic pause, `GET` and `POST /api/breakpoints`, widget [breakpoints.js](../../spulse/static/widgets/breakpoints.js), red dots in the graph and **Alt + click** on a task (`debug` blocks of [spulse.js](../../spulse/static/spulse.js)).
- Examples: layouts [explorer.json](../../examples/layouts/explorer.json) and [breakpoints.json](../../examples/layouts/breakpoints.json); measurement: [scripts/measure_breakpoints.py](../../scripts/measure_breakpoints.py).
- Tests: `explorer_test.mjs` (JS: 26 checks on shapes, complex, cell text, statistics); `test_debug.py` (13 more: workspace, stop after the task, condition on the data, names `x z s frame n`, 14 refused conditions, failing condition, counters, N frames, loop that pauses); `test_debug_sequence.py` (real sequence and HTTP: false condition without stop, 400 refusal without changing anything, stop with the data satisfying the condition, measured cost, resume then new stop); `test_explorer_ui.py` and `test_breakpoints_ui.py` (Chrome).
- Guide: [debug.md](../guide/debug.md) (two sections), [widgets.md](../guide/widgets.md), [api-http.md](../guide/api-http.md).

**Measured** (3 tasks, 2048 integers per frame): without an active breakpoint 9.5 µs per frame (unchanged); with an active breakpoint 12.5 µs; with a condition `max(abs(x)) > 1e9` 19.2 µs, with `x[0] > 1e9` 16.6 µs. A first trial read all the sockets at each evaluation (31.7 µs): only those the condition names are read now.

**Not verified**
- The explorer and the breakpoints on the ADSB chain and with the USRP radio (a stop loses samples); a condition on a large socket (more than 10⁵ values); the feel of the table (scrolling, column width): tested by script, not by hand.
- Integers beyond 2²⁴ (copy as `float32`); sockets with several frames.
- Several pages modifying the breakpoints at the same time (the last list sent wins).

**Breakpoint before a task** (requested afterwards): `when: "before" | "after"`. Before, the `Stepper` looks at the next task (`next`) before running it; the stop leaves the task unrun and the pages read its inputs; resuming runs it (no second stop right away). Alt + Shift + click in the graph, "stop" column of the widget. Tests: 4 in `test_debug.py`, 1 in `test_breakpoints_ui.py`. **Limit**: the order of a frame's tasks is only known after a first frame stepped task by task, "before" points are ignored during it.

**Following feedback (16 November 2026)**: explorer data **in a row** by default and **above** the socket list; **right-click** on a graph task to set a breakpoint (menu [task-menu.js](../../spulse/static/widgets/task-menu.js): before / after, condition, list and removal; test `test_right_click_on_a_task_adds_a_breakpoint`); **starting paused**: `SPUlse(paused=...)` and `add_run_control(paused=...)`, paused by default when the page opens by itself (tests `test_starting_paused_runs_no_frame_until_play`).

**Filtered socket list** (requested afterwards): only `out` and `fwd` sockets, without `status` nor the tap and probe tasks; `showInputs`, `showStatus`, `showTaps` (false by default, in the widget's settings) show them. The server flags each socket (`status`, `tap`); the min and max of `fwd` are read too. Tests: `test_workspace_flags_status_sockets_taps_and_reads_forward_sockets`, `test_explorer_ui.py`.

**Trial on ADSB** (16 November 2026, without a radio): layout [adsb_explorer.json](../../examples/layouts/adsb_explorer.json), 44 tasks; filtered list (53 sockets out of 162), breakpoint before the synchronizer with a condition, conditions accepted and refused as expected (through the API, then screenshot of the page in Chrome examined). Not done: the USRP radio, a condition that really triggers on a detected ADSB frame (the demonstration only receives noise).

**Debug in a few lines** (requested afterwards): `spulse.debug()` ([pulse.py](../../spulse/pulse.py)) builds the sequence with a probe on each socket, starts paused and serves the **generated** debug page (graph, explorer, top, breakpoints: `auto_layout` replaces the inspector with the explorer and the breakpoints when debug mode is there). Interface option: `probes` property of the graph (`all`, `declared`, `none`) that hides the probes; removing them from the sequence needs `probes=False` at startup (a built sequence receives no task). Module `spulse/debug.py` renamed `spulse/stepper.py` (the name is taken by the function `spulse.debug`). `SPULSE_PORT` sets the port. Example [debug_quickstart.py](../../examples/debug_quickstart.py), tests `test_debug_quickstart.py`, 2 in `test_debug.py`. **Not verified**: a multi-thread sequence (debug mode is not available there), `spulse.debug()` with the USRP radio.

**Tabs for open probes** (requested afterwards): several probes open in the graph's column get one tab each (click, arrows, Home, End, cross), a single panel displayed at a time; a hidden tab is not subscribed, its tap stops copying. `panels: "stack"` (graph property) gives the previous stacking back. Code: `DockTabs` in [probe-panel.js](../../spulse/static/widgets/probe-panel.js); test `test_taps_are_probes_on_the_graph` (tabs, click and keyboard navigation, taps). **Not verified**: many tabs (scrolling the bar with the mouse), the screen reader. **Limit**: the "N observed" badge counts the open tabs, not only the one that copies.

**Histogram, selection and copy** (requested afterwards): widget [histogram.js](../../spulse/static/widgets/histogram.js) (equal bins, automatic or data bounds, magnitude / real part / imaginary part / phase of a complex, logarithmic scale, mean and standard deviation, out-of-range values and NaN counted separately), logic in [stats-logic.js](../../spulse/static/sdk/stats-logic.js), added to the views of the probes, of the inspector and the explorer's "Plot". Explorer: cell selection (drag, row and column headers, corner, Shift, Ctrl+A, Esc) and copy as a Python list, NumPy, MATLAB or tab-separated text, in the shortest text that reads back the same `float32` ([explorer-logic.js](../../spulse/static/sdk/explorer-logic.js)). Tests: `stats_test.mjs` (9 checks), 9 more in `explorer_test.mjs`, `test_select_cells_copy_them_as_a_list_and_plot_a_histogram` (Chrome: drag over 3 cells, copy, MATLAB, corner, Esc, histogram). **Not verified**: the browser's real clipboard (the test reads the text kept by the widget, `lastCopy`, not the system clipboard) and a paste into a spreadsheet; selection on a touch screen; a very large table (65,536 values) copied entirely.

**Limits**: no condition on duration or counters, no "capture / count / log" action (plan triggers); the layout's task numbers follow the graph.

## Fix: the Stop button seemed to do nothing

Reported by the user. Two causes, reproduced with **real mouse clicks** (DevTools protocol) whereas my earlier tests simulated clicks by script:
1. The first click only asks for confirmation, but the red pill was hidden by the hover style: under the mouse (hence right after the click) it showed in pale grey, almost invisible. It now stays red with the text "✓ Confirm".
2. After the actual stop, the graph and top pills still said "running": StreamPU does not know that the loop no longer calls it. The Monitor now publishes `state` (`running`, `paused`, `stopped`) when the sequence control is declared, and the pills display it ("paused", "stopped").

Tool: [browser_check.py](../../scripts/browser_check.py) accepts `--actions` (real clicks, waits, evaluations, screenshots). Test: `test_stop_shows_its_confirmation_and_the_stopped_state_with_real_clicks`. The ADSB regression (11 out of 11) ignores the `run-state` marked block of `spulse.js`.

**Lesson**: UI tests must also go through real mouse events, not only `dispatchEvent`.

## Requested additions: refresh period, zoom and pan, debug mode

**Refresh period (slider)** — requested by the user.
- `refresh` property (ms) on `iq-time`, `constellation`, `periodogram`, `waterfall` and `socket-table`. The widget only displays one frame per period (the most recent); the connection also asks the server not to send more often: `rate` operation of the protocol (limit **per client and per source**, the last value waits its turn, never a stale value); with several widgets on the same source, the server follows the fastest.
- Gear panel: every bounded number gets a slider next to its field; `refresh` has a **logarithmic** slider from 20 ms to 5 s, 0 at the far left (`x-scale` and `x-logMin` in the manifest schema).
- Tests: `rate` (2 server tests: about 5 values received out of 100 published with a 0.2 s period, and the last is the most recent), slider and value mapping (8 JS checks), browser: a periodogram at 1000 ms draws about once per second and the server is asked for 1 frame per second; a slow widget does not slow a fast one on the same source; the slider and the field stay in sync and move the period requested from the server.

**The period does not influence throughput** — requested by the user; interpreted as the sequence's throughput. Measured ([scripts/measure_refresh.py](../../scripts/measure_refresh.py)): without observer 8,263 frames/s; observed without limit 8,061 (−2.4 %); observed with a 5 s period 8,087 (−2.1 %): **0.3 % difference between fast and slow, within noise**; the cost of about 2 % is that of observing. To note: dips of 15 to 18 % on about one round in five, only during an observation (see [taps.md](../guide/taps.md#cost-for-the-sequence)). Cause not established.

**Zoom and pan in the plots** — requested by the user. Wheel (horizontal zoom around the pointer), Shift + wheel (vertical), Ctrl + wheel (both), drag, double-click or `0` (automatic view), arrows and `+` `-`, pinch. Arithmetic in [sdk/view.js](../../spulse/static/sdk/view.js) (tested: 17 JS checks, including "the value under the pointer does not move" and "zooming in then out gives back the original range"), gestures in [canvas-base.js](../../spulse/static/widgets/canvas-base.js). With real mouse events (DevTools): spectrum zoom from −500…500 kHz to about −180…369 kHz, pan, return to automatic; the four plots (the waterfall also zooms its rows); a wheel outside the frame does nothing; two `+` keys in a row do make 0.8 × 0.8. **Defect found and fixed along the way**: close-together events computed their zoom on the range displayed at the last frame, so part of the zoom was lost; the plot is now redrawn right after each gesture.

**Debug mode with stepping** — requested by the user as a proposal ([docs/proposals/step-by-step-debug-mode.md](../proposals/step-by-step-debug-mode.md)), then **size B chosen and delivered**: see the next section and [debug.md](../guide/debug.md).

**Not verified**
- Zoom: touch (pinch) was not tried on a real touch screen; a plot with frames of several tens of thousands of samples; the view in a probe panel (same widgets, not manipulated).
- Period: a slow period on `socket-table`, and the behavior of the period when the page is in HTTP fallback (the widget's refresh applies, but the server is not asked).

## Debug mode (size B): stepping, position in the graph, sockets of the current task

User's choice (15 November 2026): size B, the loop stays with the user with `run.exec(seq, n)`.

**Deliverables**
- [spulse/stepper.py](../../spulse/stepper.py): `Stepper` (position, one-task step, rest of the frame, N frames, task order learned at the first frame, copy of the inspected socket); [runcontrol.py](../../spulse/runcontrol.py): `RunControl.exec`, `request_step`, `set_selection`, detection of a loop that does not call `exec`.
- Monitor: `add_run_control(debug=True)` declares `state:debug`, `debug:socket`, `debug:socket_iq` and the controls `debug_step`, `debug_count`, `debug_task`, `debug_socket`. New **`state` source type** (current structured value): decision to note, added to CLAUDE.md's list and to the plan.
- Widgets: `sequence-control` (step buttons, N, position); new `debug-inspector`; the `graph` marks the task that ran and the next one (`debug` blocks of [spulse.js](../../spulse/static/spulse.js), ignored by the ADSB regression).
- Example: the loop of [signals.py](../../examples/signals.py) goes through `run.exec`; layout [debug.json](../../examples/layouts/debug.json).
- Tests: [test_debug.py](../../tests/test_debug.py) (11, fake sequence: order, frame boundary, rest of the frame, N frames, copy on the loop thread, refusal outside pause, loop without `exec`); [test_debug_sequence.py](../../tests/test_debug_sequence.py) (real sequence and HTTP API: the six tasks in order, frame crossing in one step, exactly 25 frames, the sinusoid found at 0.125 by FFT in the copied socket); [test_debug_ui.py](../../tests/test_debug_ui.py) (Chrome, real clicks).
- Guide: [debug.md](../guide/debug.md).
- **Trial on the ADSB chain**: [adsb_dashboard_demo.py](../../examples/adsb_dashboard_demo.py) goes through `run.gate()` and `run.exec`; layout [adsb_debug.json](../../examples/layouts/adsb_debug.json); test `test_adsb_chain_steps_task_by_task_in_order` (44 steps: the task announced "next" is each time the one that runs, order 0 to 43, two whole frames checked by hand: 91 predictions out of 91). Screenshot examined: position, "ran" and "next" marks on the ×4 groups of the graph, spectrum of the input filter in the inspector.

**Defect found along the way**: the step command read "frames per run" through the controls, whose lock is already held during `on_change`: blocking, and through the WebSocket the request was silently lost (the buttons did nothing). The value is now kept separately.

**Verified** (screenshots examined and real clicks): when paused the step buttons enable and grey out while running; three successive steps advance the position; the graph marks "ran" (solid outline) and "next" (dashed); the pills say "paused"; the inspector shows a sink's input as a table, the sinusoid generator's output as a spectrum (lines at 0.125 and −0.3) and as an I/Q constellation; resuming clears the marks.

**Not verified**
- The task order on sequences with subsequences or `Switcher`: verified on the ADSB chain (44 tasks, no conditional subsequence) and on two simple branches; a `Switcher` changes the number of tasks run per frame and was not tried.
- Non-numeric sockets or sockets with several frames (`n_frames > 1`), the effect on a USRP radio, very large sockets (copy limited to 65,536 values).
- Stepping on **the real radio**: `app/adsb_radio.py` uses `SequenceRunner` (ADSB repository), which does not go through `run.exec`; only the demonstration without a radio is tried.
- The breakpoints: not written.

## How to check progress (state at the end of step 3)

1. **Tests**: `.venv/bin/python -m pytest`: everything passes (about 2 minutes).
2. **Probes**: `.venv/bin/python examples/signals.py --layout examples/layouts/probes.json`, page `/dashboard`: two circles on the "Tone source" and "QPSK source" boxes. Hover: tooltip. Click: a panel opens to the right of the graph with the time signal, the circle lights up; change the view in its menu; click the other probe to stack a second panel; × to close. `curl localhost:8050/api/taps` shows `enabled` true only while observing.
3. **Debug mode**: `.venv/bin/python examples/signals.py --layout examples/layouts/debug.json`, page `/dashboard`: click ⏸, then ⏭ several times (the graph marks "ran" and "next", the bar gives the position), ⏩ (rest of the frame), `×N` (N frames then pause); in the inspector choose a task, a socket and a display; ▶ resumes.
4. **Period and zoom**: on `signals.py`, open a plot's gear, move the "refresh" slider (the spectrum refreshes less and less often, the sequence's throughput does not change); wheel on a plot to zoom, drag to pan, double-click to go back to the automatic view; Shift + wheel for the vertical axis.
5. **Adjusting a widget**: hover a widget, click the gear at the top right, change the periodogram's `nfft` (list), `ymin` (field), the title, the source (list); the widget follows each change; "Reset this widget" goes back to the layout; reloading the page clears the settings.
6. **See**: `.venv/bin/python examples/signals.py --layout examples/layouts/signal.json`, then `http://127.0.0.1:8050/dashboard` (if the port is taken: `--port 8070`). You should see: at the top left the control bar, below it the I/Q signal; on the right the spectrum with a line at 125 kHz (0 dB) and a weaker one at −300 kHz (−10 dB); at the bottom the waterfall with two vertical lines, the constellation with four clusters and the table of values.
7. **Try**: the ⏸ button freezes the data (the sequence is paused); ↺ resets the counters. In a layout, change the periodogram's `nfft` (64 to 8192), `window` (`rect`, `hann`, `hamming`, `blackman`) or `avg`, relaunch, and observe the effect on resolution and noise.
8. **Fallback**: relaunch with `--no-ws`: a red badge appears at the bottom right and the widgets update once a second.
9. **ADSB regression**: `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py`: 11 OK.


## Step 5 · Validation on non-ADSB sequences (in progress)

**Decision (with the user, 17 November 2026)**: the "complicated" sequence is a turbo demodulation (LDPC (4224, 2112) over GMSK, iterative receiver with `Switcher` and `Iterator`), taken from pyaff3ct (`examples/turbo_demodulation.py`) instead of being rewritten. pyaff3ct is built for Python 3.14, so SPUlse gets a second environment, `.venv314` (spulse editable + websockets, `.pth` to the site-packages of pyaff3ct's own `.venv`). `.venv` (3.13, ADSB StreamPU) is unchanged.

**Delivered so far**
- [examples/turbo.py](../../examples/turbo.py) and layout [turbo.json](../../examples/layouts/turbo.json): taps `rx` (complex received signal, 33,816 samples per frame, truncated to 4,096), `llr_channel` and `llr_extrinsic` (4,224 LLRs; this one is tapped inside the loop, so once per global iteration). Guide: [turbo.md](../guide/turbo.md).

**Verified** (the sequence runs under SPUlse with 3 taps and the layout)
- About 290 frames per second at Eb/N0 = 1.75 dB with 10 iterations, one thread, a page not open.
- Tap counters: `llr_extrinsic` is called 9 times per frame (the loop), `rx` and `llr_channel` once; with no page open `captured` stays 0 (no copy); polling `llr_extrinsic` over HTTP gives binary frames of 16,952 bytes and the tap starts capturing.

- Test suite under `.venv314`: 161 passed, 6 skipped (6 minutes).

**Defect found on this sequence (17 Nov. 2026, reported by the user)**: the graph showed `Switcher commute` but not `select`, nor the first `iterate`. The `id = N` printed in the dot follow the sub-sequences (a loop creates some), whereas the monitor indexes its tasks with `get_tasks_per_threads()[0]`: the two numberings differ as soon as there is a `Switcher` or an `Iterator`. Everything keyed by id was wrong on such a sequence: the probes hid tasks 9 and 10 (`select`, `iterate`) instead of the taps, and the stats, sockets and stepping pointed at other tasks. Fixed by `align_to_tasks` ([dot_parser.py](../../spulse/dot_parser.py)): tasks are paired by module and task name, identical ones told apart by what feeds their input sockets; the graph is renumbered to the task list. Tests: [test_align_tasks.py](../../tests/test_align_tasks.py). Now 22 tasks, 19 boxes (3 taps drawn as probes), `select` #11 and `iterate` #12 visible, durations consistent. The ADSB chain (no sub-sequence) is unaffected: its ids were already the list indices (regression to run).

**Requested addition (17 Nov. 2026): control flow blocks in the graph**, optional and on by default. Loops and conditions are drawn as blocks (`↻ for ×10`, `↻ while`, `◇ if` with `then` / `else`, `◇ switch` with `case k`), the `Switcher` and the `Iterator` of a `for` hidden, the links rerouted into and out of the body, a dashed arc for the way back. Recognised from the graph (`select` and `commute` of one `Switcher`, which side comes first, whether an `Iterator` drives `commute`), so it covers the `with` blocks of pystreampu (`If`, `Switch`, `For`, `While`, in its source tree, not in the installed StreamPU) and a hand-wired loop alike. Code: [structures.py](../../spulse/structures.py) (published in the `structures` field of the graph), [spulse.js](../../spulse/static/spulse.js) (blocks as nested clusters, **Structures** button, `structures` property of the `graph` widget). Tests: [test_structures.py](../../tests/test_structures.py) (for, while, if / else, none). Guide: [turbo.md](../guide/turbo.md#control-flow-blocks).
- **Exit task of a loop (reported by the user)**: `decode_siho` was drawn outside the `for` block although it belongs to it (same decoder module as `decode_siso`, final decision of the iterations). Rule: a task fed by the exit of the loop whose module also has a task in the body is part of the block. The tap rule (sinks fed only from the block) is now limited to taps. Test: `test_a_task_of_the_exit_that_shares_a_module_with_the_body_is_in_the_loop`. Verified on the turbo graph: block = `decode_siso`, `interleave`, `tdemodulate`, `deinterleave`, the tap and `decode_siho`; `check_errors` stays outside.
- **Exit task of a loop, reversed (17 November 2026)**: the rule above is removed on the user's request: `decode_siho` is drawn **outside** the `for` block, like any task fed by the exit. The tap rule is unchanged. Test: `test_a_task_of_the_exit_stays_outside_the_loop_even_with_a_module_shared_with_the_body`.
- **A probe on every output socket in debug mode (reported by the user)**: `turbo.py` had no debug mode (without `--probes` only its 3 declared taps existed). Added `--debug` (as in `adsb_dashboard_demo.py`): a probe on every output socket, the generated debug page, paused at start. Two gaps remained even with probes everywhere: `probe_all` skipped the `Switcher` sockets (the loop variable), and the probe of a task hidden by a block (the `Iterator` counter) was not drawn. Now the `Switcher`s are probed (the loop still runs 10 iterations per frame: `select` 10 calls per frame, the body 9, the exit 1, as before) and the probes on hidden tasks are drawn on the header of their block (`owners` in `structures`). Verified on the turbo debug page: 20 probes drawn (17 + 3 `Switcher` sockets), 4 of them on the header of the `for` block. Still not probed, by design: the `status` sockets and the forward sockets (they point to another task's buffer). Guide: [turbo.md](../guide/turbo.md#debug-mode), [taps.md](../guide/taps.md).
- **Structures only in the gear of the graph (requested by the user)**: no more button in the graph bar, no `structures` slider on `/graph.html`, no card in the generated page (the control stays, internal: the gear's choice is sent to the server so that the step by step follows it). The `structures` property of the `graph` widget now defaults to true and is the only way to change it; `/graph.html`, which has no gear, always shows the blocks.
- **Step by step (requested the same day)**: hidden modules are not steps. The graph publishes its choice through the control `structures` (1 by default; the page sends it at each load and on a click on the button); the `Stepper` then adds the `Switcher` and `Iterator` tasks of the blocks to the tap tasks it already skips (`hidden()`): a step stops on the next visible task and the position never names a hidden one. Tests: two in [test_debug.py](../../tests/test_debug.py). Verified by hand on the turbo sequence (paused, 14 steps through the control API): with blocks the steps go `8 → 14`, then one by one through the body `14, 15, 16, 17`, then `14` again (next iteration), never on 9 to 13 nor 21; with `structures` = 0 the steps stop on 11, 12 and 13. Limit: the "next" shown at the end of the body is the guess `19` (the task after the loop) even when iterations remain, because the order of a frame is learned from the first frame; it is corrected as soon as the step runs.
- Verified on the turbo sequence in Chrome: 22 boxes become 18 (plain page) with the `for ×10` block around `decode_siso`, `interleave`, `tdemodulate`, `deinterleave` and the tap inside; the button gives the 22 boxes back.
- Not verified: `if` / `switch` and nested blocks in the browser (unit tests only: no sequence with a condition is installed, the `with` blocks being in the source tree of pystreampu); `while` and `do-while` wiring of pystreampu (assumed the same `select` / `commute` layout as `For`); a probe on a hidden `Switcher` socket is not drawn.
- **Control flow examples (17 Nov. 2026)**: [examples/control_flow.py](../../examples/control_flow.py) `--kind for|while|if|switch|nested`, written with the `with` blocks of pystreampu (`spu.For`, `While`, `If`/`Elif`/`Else`, `Switch`). The installed StreamPU packages do not have them yet, so run under `.venv314` with the python files of the pystreampu source tree and its built `_ext` (cp314) on `PYTHONPATH`. Blocks found by the graph: `for ×5` (1 task), `while` (3), `if` ×2 with then/else (an `Elif` is a second `if`), `switch` with `case 0`, `case 1` and the `Default` shown as `case 2`, `nested` gives a single `while` block. Gaps seen, then fixed the same day in [structures.py](../../spulse/structures.py): (1) a loop is recognised by `select` before `commute` in execution order, not by a cycle (an `if` or an inner loop inside a loop is on a cycle too), and the body of a loop is path 0 when the exit path also leads back to the select through an outer loop; the `Iterator` of an inner `for` counts as part of the outer body, so the blocks nest (`while` > `for ×3` > `if`); (2) the last path of a `switch` is labelled `default`; (3) an `Elif` chain is one `if` block with `then`, `elif`, `else`, the relayer between the tests hidden and bypassed. Tests: three more in [test_structures.py](../../tests/test_structures.py). Not yet looked at in a browser.
- **Blocks clear of other tasks (reported by the user, 17 Nov. 2026)**: tasks sat across the border of a block. Two causes, two fixes. (1) A constant (`Array read`) used only inside a block was drawn next to its consumer, outside the block's own box: it now belongs to the block and to the branch that uses it ([structures.py](../../spulse/structures.py), test `test_a_constant_used_only_inside_a_block_is_in_the_block_and_in_its_branch`). (2) dagre does not keep foreign tasks away from a block border: each task is now laid out as a bigger box that already holds the margins of the blocks around it, and the links end on the card again ([spulse.js](../../spulse/static/spulse.js), `room` and `padsOf`). The way-back arc of a loop is drawn inside its border, in a margin kept for it. Looked at in Chrome on `control_flow.py --kind nested`: no task across a border.
- **Where the condition comes from (reported by the user, 17 Nov. 2026)**: the `Switcher` that receives the condition is hidden, so the link from the condition was lost. The last task of the condition is now linked by **one** dashed control link to the border of the `if` / `switch` block, not to each branch (requested by the user): the server publishes `controls` (`source`, `block`) in `structures` ([structures.py](../../spulse/structures.py), test `test_the_condition_of_an_if_is_one_control_link_to_its_block`), the graph draws the link ([spulse.js](../../spulse/static/spulse.js)). The tests of an `elif` chain each have their own link, to the same block. Looked at in Chrome on `control_flow.py --kind if` and `--kind switch`. Not done for `while` (in a do-while the condition comes after the body: the link would make a cycle).
- **Values on the links (requested by the user, 17 Nov. 2026)**: with `sockets` on in the graph widget, each link also writes the first 4 values of its output socket under the socket names (`out = [0, 0, 0, 0, …]`, `…` when the socket is longer; at most 2 sockets per bundled link, then `(+N more)`). The values are those of the debug state, read by the loop thread at the pause or at the last step (a page cannot read a socket while the sequence runs, project rule): `head` in each line of the `workspace` ([stepper.py](../../spulse/stepper.py), test `test_workspace_gives_the_first_values_of_each_output_for_the_links_of_the_graph`), also for sockets too big for min and max. The links get more room (`ranksep`) when `sockets` is on, and the label is centred on two lines. Without the debugger state (`/graph.html`), only the names are written. Looked at in Chrome with `examples/control_flow.py --debug --layout <layout with "sockets": true on the graph>`; the values shown were the zeros of the paused start: not yet looked at after steps.
- **`if` / `switch` as a demultiplexer and a multiplexer (requested by the user, 17 Nov. 2026)**: replaces the dashed link to the block. The `Switcher` tasks of an `if` / `switch` are no longer hidden: `commute` is drawn as a small demultiplexer and `select` as a multiplexer, both inside the block around the branches, so one wire arrives at the block, fans out to the branches and comes back to one wire out; the condition is the original dashed link to the demultiplexer. The server publishes `glyphs` (task id to `demux` / `mux`) in `structures`; an `elif` is no longer folded into the `if`: it is a block labelled `elif` inside the `else` of the first, with its own 1-to-2 demultiplexer and 2-to-1 multiplexer (an `if` always has two ways; only a `switch` has more) ([structures.py](../../spulse/structures.py), [spulse.js](../../spulse/static/spulse.js): per-node sizes, `polygon` cards). Tests updated in [test_structures.py](../../tests/test_structures.py). Looked at in Chrome on `control_flow.py --kind if` and `--kind nested`. Loops (`for` / `while`) are unchanged: their `Switcher` stays hidden. The `controls` field of the previous step is gone.
- **Tighter blocks (requested by the user, 17 Nov. 2026)**: each task reserved the full margins of the blocks around it on both sides, so two neighbours of the same block were two margins apart. It now reserves half (the `nodesep` makes up the rest against what is outside), the margins are smaller (10 px, a branch 8 px with a 16 px label band) and `nodesep` is 30 with blocks. On `control_flow.py --kind if` the `if` block went from about 450 to 290 px high ([spulse.js](../../spulse/static/spulse.js), `padsOf` and `room`).
- **The test of a `while` made explicit (requested by the user, 17 Nov. 2026)**: the `commute` of a `while` stays visible as a diamond (`decision` in `glyphs`), the tasks that compute the condition and the `max_iter` counter are inside the block, the condition arrives at the diamond as the original dashed link, the body leaves on one side and the exit link leaves the block on the other; only the `select` that closes the loop is hidden ([structures.py](../../spulse/structures.py), [spulse.js](../../spulse/static/spulse.js)). The `for` is unchanged. Test `test_a_task_of_the_exit_stays_outside_the_loop...` updated. Looked at in Chrome on `control_flow.py --kind while`; not on a do-while (the test after the body) nor on `--kind nested` since this change.
- **Operator symbols and link colors by type (requested by the user, 17 Nov. 2026)**: two options of the `graph` widget, both on by default. `graph.operators`: a `Binaryop<add>` / `Unaryop<neg>` task is drawn as a circle holding its symbol (+, −, ×, ÷, ⊕, √...; unknown operators show their first 4 letters), a group of identical operators in compact mode too. `graph.typeColors`: a link takes the color of the dtype of its sockets (float32 teal, float64 dark teal, int orange, uint green, complex purple); a bundle that mixes types and the control links keep the neutral color, the arrow heads follow ([spulse.js](../../spulse/static/spulse.js): `operatorSymbol`, `dtypeColor`, `arrowOf`). Settings schema and guide regenerated. Not looked at in a browser on a sequence that has operators yet.
- **Constants and slicers written in their block (requested by the user, 17 Nov. 2026)**: options `graph.constants` and `graph.slicers`, on by default. An `Array` (`streampu.array`) is a pill holding its value (`5`, `[1, 2, 3]`, cut at 26 characters, the full value as a tooltip); a `Slicer` is a box holding `x[a:b:c]` (omitted bounds stay empty, step 1 left out), `x[i]` for one index, a trailing `←` when it writes. StreamPU does not keep the slice, so `import spulse` wraps `Socket.__getitem__` / `__setitem__` to remember the key on the Slicer module ([annotations.py](../../spulse/annotations.py)); a Slicer built before `import spulse`, or directly, is read back from its index array (`x[…]` if it is not a progression). The monitor sends it as `note` on the task of the graph. Looked at in Chrome on a classic-API sequence (array + add, slices `[1:5:2]` and `[3]`); a group of identical blocks with different values falls back to cards. Test: `tests/test_annotations.py`.
- **Incrementers as `+= 1` (requested by the user, 17 Nov. 2026)**: option `graph.incrementers`, on by default; an `Incrementer` task is a pill holding `+= 1` (same mechanism as constants and slicers: a `note` of kind `incr`, [annotations.py](../../spulse/annotations.py)). The step is not read from the module (the StreamPU Incrementer always adds 1).
- **Layout follows the size of the notations (requested by the user, 17 Nov. 2026)**: the gaps between ranks (`ranksep`) and between neighbours (`nodesep`) were chosen for full cards; they now shrink with the mean size of the nodes drawn (operators, constants, slicers, incrementers are small), with a floor, so the graph and the blocks around them take less room ([spulse.js](../../spulse/static/spulse.js), `draw`). The block margins themselves are unchanged (they already wrap the real size of each node). Looked at in Chrome on a chain with operators, constants and slicers (about 30 % narrower); not on a loop or a condition (no `spu.For` in the installed StreamPU).
- **Way back of a loop between the right sockets (requested by the user, 17 Nov. 2026)**: the arc under a `for` / `while` block was only a decoration from the right border to the left border. `find_structures` now gives each loop `back` = the output socket that ends the body and the input socket that starts it, and the graph draws the arc from the output port of that socket to the start of the first task of the body (under the block in LR, on its right side in TB); for a `while` the end is where the loop value enters the test (the first consumer of the `select`: the condition is computed from it before the decision), not the first task after the decision (fixed the same day on `--kind while`); without both ends drawn it falls back to the old arc ([structures.py](../../spulse/structures.py), [spulse.js](../../spulse/static/spulse.js)). Looked at in Chrome on `control_flow.py --kind for` (one task: the arc leaves its output and re-enters its input) and `--kind while`; not on `nested` nor in TB.

**Not verified yet**
- The widgets in a browser on this sequence (screenshots), the graph of a sequence with a `Switcher` loop, step by step on it (`Switcher` already listed as not tried).
- Overhead of the taps against the specification (with and without taps, worst batches), multi-thread (`n_threads=2`).
- The second non-ADSB sequence.

**How to check**: `.venv314/bin/python examples/turbo.py --layout turbo`, page `/dashboard`: the graph with the loop, the spectrum and the constellation of the received signal, the extrinsic LLRs.

## Stop, then start again (18 November 2026)

- A sequence run by `SPUlse` (its own loop) can be started again after Stop: the loop waits in `RunControl.wait_restart()`, and play (or `control:sequence` = 1 or 2) resets every task (statistics) and every module that inherits from `Interface_reset`, plus the step-by-step position, before the first frame (`SequenceMonitor.reset_sequence`). Scripts that run their own `while run.gate()` loop keep a final stop (`add_run_control(restartable=False)`).
- The operator `Binaryop<eq>` is drawn as `==` (was `=`).
- Check: `PYTHONPATH=. .venv314/bin/python examples/control_flow.py --kind for`, open http://localhost:8050, press Stop (confirm), the pill says Stopped and the play button reads "Start again"; press it: the frame counter restarts from 0. Tests: `.venv314/bin/python -m pytest tests/test_pulse.py tests/test_runcontrol.py`.
