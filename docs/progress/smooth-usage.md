# Progress — Smooth usage (points 1 to 6)

Proposal: [docs/proposals/smooth-usage.md](../proposals/smooth-usage.md). Delivered on 15 November 2026, outside the phases: nothing changes in the layout format, the widgets or the protocol.

## Deliverables

| Point | Delivered | Files |
| --- | --- | --- |
| 1 · README | getting started in 15 lines, links to the guide | [README.md](../../README.md) |
| 1 · `/` serves the dashboard | the former home page moves to `/embed`; `/dashboard` still works | `spulse/monitor.py`, `spulse/static/index.html` |
| 1 · Automatic layout | without a layout, the page shows all the declared sources | `spulse.layout.auto_layout` |
| 2 · Stats enabled | `SequenceMonitor(..., stats=True)`: `stats = True` and `reset()` on the tasks that were not measuring | `spulse/monitor.py` |
| 2 · Tap in one call | the sequence's taps are published without `add_tap` (which remains, with no effect if duplicated) | `spulse/tap.py`, `spulse/monitor.py` |
| 2 · Layout by name | `layout="signal"` finds `layouts/signal.json` next to the script; `<script>.layout.json` is taken by default | `spulse.layout.resolve_layout` |
| 3 · Save | "Save layout" button of the gear: writes the whole page, keeps `<file>.bak`; "Copy JSON" copies the widget | `spulse/static/sdk/engine.js`, `inspector.js`, `POST /api/layout` |
| 3 · Hot reload | the server reads the file again when it changes; the page rebuilds its widgets and says so; an invalid file is refused and the page keeps the old one | `check_layout_file`, `GET /api/layout/info` |

The examples are lightened accordingly: no more `stats = True` loop, no more `add_tap`, no more rebuilt layout path (`adsb_dashboard_demo.py` gives `"adsb_dashboard"`).

## Layout search order

`layout=` accepts a dict, a path or a name (`.json` optional). A relative name is searched:
1. next to the launched script, then in its `layouts/` folder;
2. in the current folder, then in its `layouts/`;
3. among the package's layouts (`spulse/layouts/`, including `default`).

Not found: the page uses the automatic layout, and "Save layout" creates the file (next to the script). Without `layout=`: `<script>.layout.json` if it exists, otherwise the automatic layout, which can be saved to that file.

## Choices made

- **Saving writes the whole page**, not just the open widget: all the settings tried are kept at once. The previous file is copied to `.bak`.
- **Format of the written file**: one widget per line, like the example layouts, so that it stays readable by hand and in diffs.
- **Generated identifiers** (`w0`, `w1`… for a widget without an `id`): not written to the file.
- **Saving is reserved for a page opened on the same machine** (127.0.0.1 / ::1), as the plan foresees for sensitive actions. Elsewhere, the button is greyed out and says why.
- **Hot reload by polling** `/api/layout/info` every 1.5 s, not through a WebSocket source: one more `state` source could have been taken by default by a widget that names none (omitted-source rule).
- **A layout given as a dict** cannot be saved (no file): "Copy JSON" remains available.

## Verified

- Python tests without StreamPU (new fake sequence, `tests/fake_sequence.py`): `tests/test_layout_usage.py`, 15 tests (resolution by name, automatic layout valid against the schema, saving and `.bak`, refusal of an invalid layout, round trip of the format, stats enabled, `/` and `/embed`, saving from the API, reload after an on-disk change, broken file, creation at first save). Whole suite: 65 passed, the tests that need StreamPU, Chrome or `jsc` skipped on the development machine.
- In Chrome (page served by the fake sequence): automatic layout displayed (sequence control, KPI, gauge, slider, switch, graph, top, debug inspector); title changed in the gear then "Save layout": the file is created, one widget per line; file modified on disk: the page rebuilds ("Layout reloaded"); broken file: red message, the page keeps the old layout.

**Not verified**: the tests that need StreamPU (`test_browser.py`, `test_signal_widgets.py`, `test_debug_ui.py`, `test_tap_sequence.py`...) did not run. The selector of the "Reset" button changed in `test_signal_widgets.py` (`button.reset`), because the gear now has other buttons. To rerun on the Mac.

## How to check

```
.venv/bin/python -m pytest -q                         # the whole suite, with StreamPU and Chrome
.venv/bin/python examples/monitor_streampu.py         # without --layout
```
1. Open `http://127.0.0.1:8050/`: the page shows the sequence control, the "Pause" and "Batch size" sliders, the "Compute" switch, the "Burst" button, the "Frames" tile, the "Duty cycle" gauge, the graph, the top, one view per tap and the debug inspector, without any layout written.
2. Gear of a widget → change the title → **Save layout**: `examples/monitor_streampu.layout.json` is created ("Saved to …").
3. Relaunch the script: the page picks up this file. Edit it in an editor (move a widget, change a title) and save: the page updates by itself in under 2 s.
4. Slip a JSON mistake into it: red message at the bottom of the page, the display does not change.
5. `.venv/bin/python examples/signals.py --layout signal`: the layout is found by name in `examples/layouts/`.

To start from scratch: delete `examples/monitor_streampu.layout.json` (and its `.bak`).


# Points 4 to 6

Delivered on 15 November 2026, following points 1 to 3.

## Deliverables

| Point | Delivered | Files |
| --- | --- | --- |
| 4 · `SPUlse` | builds the sequence from the script's tasks (or `firsts=`), replays the declarations on a `SequenceMonitor`, runs the loop in a thread (`run`, `start`/`wait`/`stop`, `each` after each batch), clean Ctrl-C, page opened from a local terminal; a loop error stops the sequence, leaves the page online and is surfaced by `run` | `spulse/pulse.py` |
| 4 · Examples | `signals.py`, `monitor_toy.py`, `adsb_dashboard_demo.py` go through `SPUlse` (no more thread or `gate()` in the scripts); `monitor_streampu.py` keeps its loop, as a `SequenceMonitor` example | `examples/` |
| 5 · Keyboard | Space (pause, resume), → (next task), Shift+→ (end of frame), N (N frames), ? (help); ignored while typing; a button clicked with the mouse does not capture Space | `sdk/usage-logic.js`, `widgets/sequence-control.js` |
| 5 · Click on a task | when paused, a click on a task of the graph shows it in the debug inspector (`control:debug_task`) | `widgets/graph.js`, `static/spulse.js` |
| 5 · Status line | at the bottom of the page: link (live / polling), sequence state, layout file and unsaved changes (•), "? keyboard"; replaces the "WebSocket unavailable" badge | `sdk/engine.js` |
| 6 · `probes="all"` | an inactive probe on every reachable output socket (except `status`, `Switcher`, `n_frames != 1`); more discreet in the graph; no view in the automatic layout; an observed probe copies at the pages' pace (`fps`), not on every frame | `spulse/tap.py` (`probe_all`, `tasks_from`), `spulse/layout.py` |
| 6 · Cost shown | graph badge "N probes · k observed · +x / frame" (sum of the average durations of the probe tasks) | `static/spulse.js` |
| 6 · Pin | "Pin" button of a probe panel: adds a widget to the page with the chosen view, to keep with Save layout | `widgets/probe-panel.js`, `sdk/engine.js` |
| 6 · Measurement | `scripts/measure_probes.py`: chain without then with probes, alternating, each measurement in its own process | `scripts/` |

## Probe cost measurement

`scripts/measure_probes.py --chain toy --frames 20000 --rounds 5`, StreamPU 1.3.0 built from `rtajan/pystreampu` (Linux x86, 2 cores, development machine; not the user's machine):

| Chain | Probes | Without | With | Cost |
| --- | --- | --- | --- | --- |
| toy (source, add, cast, mul, cast, sink: 6 tasks of ~1 µs) | 6 inactive | 4.97 µs/frame | 5.84 µs/frame | +0.87 µs (+17 %), **0.14 µs per probe and per frame** |
| same chain, `--observe` (all copy on every frame: upper bound, before the `fps` pacing) | 6 | 4.82 | 39.3 | 2.9 µs per probe |

The toy chain is the worst relative case (very short tasks). On ADSB (44 tasks, about as many outputs), expect a few µs per frame: **to be measured on the Mac** with `PYTHONPATH=. <ADSB python> scripts/measure_probes.py --chain adsb`. Until then, `probes="all"` remains an option, not a default.

## Choices made

- **`SPUlse` is a new class, `SequenceMonitor` stays**: the latter is the base piece (sequence and loop left to the user, needed for the ADSB `SequenceRunner`); `SPUlse` wraps it. No breaking rename.
- **The sequence is built at `start`**, hence the possibility of declaring taps and probes in any order. The starting tasks come from `spu._context_manager._opened_contexts[0]._firsts` (the only place in the code that touches this private API: `spulse.pulse.script_firsts`).
- **Stepping is on by default** when the sequence has a single thread.
- **Automatic probes as `vector`**: there is no way to know whether a socket is interleaved I/Q. I/Q reading: tap declared with `complex=True`, or the debug inspector.
- **Automatic probes paced by time** (at most `fps` copies per second): without it, an observed probe copied on every frame. Declared taps keep their `every`.
- **JS tests without `jsc`**: `tests/test_js.py` runs them with Node.js where JavaScriptCore is missing (Linux).

## Verified

On the development machine, with **StreamPU 1.3.0 built** and Chrome:
- **Whole suite: 100 passed, 7 skipped** (ADSB, `jsc`), including the existing browser tests (`test_browser.py`, `test_signal_widgets.py`, `test_debug_ui.py`). Two tests adapted: the "Resume" label keeps its name (the shortcut is in the tooltip) and the close button of a probe panel has the class `close` (the panel now has "Pin").
- New: `tests/test_pulse.py` (7, without StreamPU), `tests/test_probes.py` (4, real chain: graph traversal, inactive probes that count without copying, `SPUlse(probes="all")` served and observed over HTTP, stepping of a sequence launched by `SPUlse`), `tests/js/usage_test.mjs` (17).
- In Chrome, `examples/signals.py --probes`: status line, probes badge, Space / → / Shift+→ / ? / Esc, click on a task to the inspector, Pin (one more widget, "•" dot in the status line), Space after a click on Pin or on a probe pauses (without re-pinning or closing the panel); with the keyboard (Tab), Space still opens a probe. Browser relaunched after these fixes: `test_signal_widgets.py`, `test_debug_ui.py`, `test_browser.py`, 18 passed.

**Unstable**: `test_debug_sequence.py::test_stepping_a_real_sequence` failed 2 times out of 3 in the full suite (the order of the tasks seen when stepping), and always passes alone or with the debug and browser tests. Probably a race in the test under load; not established, to watch on the Mac.

**Fixed on 16 November**: on the Mac (StreamPU 1.0.3), `probes="all"` made Python abort at startup (`malloc: pointer being freed was not allocated`, in `_ext` during `list_dealloc`, according to the macOS crash reports). Cause: `Socket.get_bound_sockets()`, which returns sockets that Python frees a second time. `tasks_from` now walks the graph with only the calls StreamPU itself uses (`task.inputs`, `task.forwards`, `Socket.get_bound_socket()`) among the tasks StreamPU registers in its context (`_mdl_stack`). Rechecked in 1.3.0; to recheck on the Mac.

**Not verified**: StreamPU 1.0.3 of the ADSB environment after this fix; the ADSB demonstration moved to `SPUlse`; `scripts/measure_probes.py --chain adsb`.

## How to check (points 4 to 6)

```
.venv/bin/python -m pytest -q
.venv/bin/python examples/signals.py --probes
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python scripts/measure_probes.py --chain adsb
```
1. `signals.py --probes` opens the page by itself. At the bottom: "● live · sequence running · layout signals.layout.json (not saved yet) · ? keyboard". The graph carries a "4 probes · +x / frame" badge and small pale probes on each output.
2. **Space** pauses; **→** advances one task ("next" and "ran" outlines in the graph), **Shift+→** finishes the frame, **?** shows the help.
3. When paused, **click a task** of the graph: the debug inspector (at the bottom) switches to that task.
4. Resume (Space), click a pale probe: a panel opens on the right of the graph; **Pin** adds the view at the bottom of the page, the status line shows "•"; Save layout (gear) saves it.
5. Ctrl-C quits cleanly. The ADSB measurement gives the probe cost on a real chain: to report here.


# "Sequence summary" widget (16 November)

Request: the tiles at the top of the top (uptime, frames, frames per second, time per frame, load, socket memory) become a separate widget, whose tiles and labels can be chosen.

- **`sequence-summary` widget** ([widgets/sequence-summary.js](../../spulse/static/widgets/sequence-summary.js), computations in [sdk/summary.js](../../spulse/static/sdk/summary.js), DOM-free and tested): same figures as the top, plus one rate per `add_rate` and the radio FIFO when it exists. Properties `items` (tiles and order, `rate:<name>` for a rate), `labels`, `columns`.
- **The top** no longer displays its tiles in a dashboard (`summary` property, false by default); the original `/top` page keeps them.
- **The gear** can edit a list of choices: one checkbox per tile ("checks" inspector type, for an array whose items have `enum` or `x-choices`). Values outside the list (`rate:crc_ok`) and the order are kept.
- **Automatic layout**: the summary takes one row between the cards and the graph. The example ADSB dashboard has it too (graph and top moved down two rows).

**Verified**: `tests/js/summary_test.mjs` (14 checks: figures, order, labels, FIFO, first sample, checkboxes); in Chrome on `signals.py` (StreamPU 1.3.0): tiles displayed, top without tiles, two tiles unchecked and `fps` renamed from the gear; whole suite: 102 passed.

**How to check**: `.venv/bin/python examples/signals.py` then `http://127.0.0.1:8050/`; the row of tiles is above the graph; widget gear → uncheck `uptime`, write `{"fps": "Frames / s"}` in `labels` → the tile changes; Save layout to keep it.

## `SPUlse(sequence)` in turbo.py, `probe_all()` without arguments (17 November 2026)

- [turbo.py](../../examples/turbo.py) is in two parts: the sequence in StreamPU alone (`spu.Sequence(src.generate, mnt.check_errors)`), then `SPUlse(sequence)`. Probes are asked for before, with `spulse.probe_all()`.
- `probe_all()` takes no argument (the graph bound so far); `spulse.script_firsts()` is exported; `SPUlse` counts the probes whoever asked for them. `SPUlse(sequence, probes="all")` still raises, with a message that says what to do.
- Found while trying a rebuild of a built sequence with probes: **a second `spu.Sequence` on the same graph crashes (segmentation fault)**, so a sequence cannot be rebuilt: probes must be added before the first build.

**How to check**: `.venv314/bin/python examples/turbo.py --debug` prints `20 probes`; the graph has 38 tasks, the `for ×10` block holds `decode_siso`, `interleave`, `tdemodulate`, `deinterleave`.
