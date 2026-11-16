# Progress — Phase 1: rendering engine and P1 widgets

**Phase finished on 15 November 2026.** Exit criterion: the ADSB dashboard is described as a JSON layout (reached on the ADSB chain without a radio, validated by the user; the trial with the real USRP radio remains to be done).

| Step | Status | Summary |
| --- | --- | --- |
| 1 · Layout format and widget manifest | Finished (15 Nov. 2026) | JSON schemas, Python validation, examples, guide |
| 2 · `Widget` base class and rendering engine | Finished (15 Nov. 2026) | reads a layout, places the widgets, subscribes to the sources |
| 3 · Graph and top as widgets | Finished (15 Nov. 2026) | ports of `mountGraph` / `mountTop` on the public API |
| 4 · Controls, KPI, gauge | Finished (15 Nov. 2026) | slider, field, toggle, select, button; tile + sparkline; gauge |
| 5 · Sequence control | Finished (15 Nov. 2026) | start/stop/pause, stats reset |
| 6 · ADSB dashboard as a JSON layout | Finished, validated by the user (15 Nov. 2026) | exit criterion reached |

The split will be confirmed at the start of each step.

## Step 1 · Layout format and widget manifest

**Deliverables**
- [spulse/schemas/layout.schema.json](../../spulse/schemas/layout.schema.json) and [manifest.schema.json](../../spulse/schemas/manifest.schema.json): JSON Schema of the layout and of the manifest.
- [spulse/layout.py](../../spulse/layout.py): `load_layout(path)` and `check_layout(dict)`, which check what a schema cannot express (grid, overlaps, unique identifiers). No dependency.
- [examples/layouts/monitor.json](../../examples/layouts/monitor.json) (graph + top, like the current pages) and [adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json) (target of the exit criterion: selection of widgets that do not exist yet).
- [tests/test_layout.py](../../tests/test_layout.py): 9 tests.
- Guide: [layout.md](../guide/layout.md), [widgets.md](../guide/widgets.md).

**Decisions**
- A layout keeps the plan's format, with `version`, `title`, `grid.gap`, and widget `id` and `title` in addition.
- The manifest gains `sources` (named roles) next to `accepts`, for multi-source widgets like the graph. The plan is to be adjusted accordingly.
- Omitted source: used if it is unique for the accepted type, error otherwise (applied in step 2).

**Verified**: 15 tests pass (6 from phase 0 and 9 new); the two example layouts validate against the schema and the Python checks; the schema refuses wrong layouts (version, zero size, malformed source, unknown field); the Python checks detect overflow, overlap, duplicate identifier and `source` together with `sources`.

**Not verified**: nothing displays a layout yet. The "incompatible source" and "unknown property" rules will be applied by the engine (step 2). `adsb_dashboard.json` is only a sketch of the target as long as the widgets do not exist.

## How to check progress (state at the end of step 1)

No visuals at this step: these are formats and their validation.
1. **Tests**: `.venv/bin/python -m pytest`: 15 OK. (`jsonschema` must be in the venv: `.venv/bin/pip install -e ".[dev]"`.)
2. **Read**: [docs/guide/layout.md](../guide/layout.md) then [docs/guide/widgets.md](../guide/widgets.md), and open [examples/layouts/adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json). In VS Code, the `$schema` autocompletion should offer the fields.
3. **Validate by hand**: `.venv/bin/python -c "import spulse; print(len(spulse.load_layout('examples/layouts/adsb_dashboard.json')['widgets']), 'widgets')"` prints `8 widgets`.
4. **Break a layout**: in a copy, put two widgets at the same place; `load_layout` must raise a `ValueError` saying which one overlaps which.

## Step 2 · `Widget` base class and rendering engine

**Deliverables**
- SDK in [spulse/static/sdk/](../../spulse/static/sdk/): `logic.js` (manifests, source binding, properties; no DOM), `connection.js` (one shared WebSocket connection, HTTP fallback, cached values, `set`), `widget.js` (`Widget` class, `registerWidget`), `engine.js` (`mount`: reads the layout, places the widgets on the CSS grid, binds the sources, isolates the errors).
- First built-in widget: [source-view](../../spulse/static/widgets/source-view.js) (raw value of a source), written with the public API.
- Page [/dashboard](../../spulse/static/dashboard.html), default layout [spulse/layouts/default.json](../../spulse/layouts/default.json).
- Server: `layout=` parameter of `SequenceMonitor` (path or dict, validated), `GET /api/layout`, `GET /api/source?id=`, `/spulse/` prefix for the modules.
- Fix: the WebSocket server logged an exception when a client left without a close frame (closed tab); now ignored cleanly.
- Tools: [scripts/browser_check.py](../../scripts/browser_check.py) (opens a page in headless Chrome, prints the text, the console errors, a screenshot); `--layout`, `--port`, `--no-ws` options of [examples/monitor_streampu.py](../../examples/monitor_streampu.py).
- Tests: [tests/js/logic_test.mjs](../../tests/js/logic_test.mjs) through [tests/test_js.py](../../tests/test_js.py) (25 checks of the JS logic, run by JavaScriptCore), [tests/test_browser.py](../../tests/test_browser.py) (real sequence + Chrome: WebSocket then HTTP fallback).
- Guide: [widgets.md](../guide/widgets.md) (writing a widget), [layout.md](../guide/layout.md) (displaying a layout), [api-http.md](../guide/api-http.md).

**Verified**
- 18 tests pass, including the two end-to-end ones in Chrome: page displayed, values received, no console error, status `ws` then `http` when the WebSocket is disabled.
- Deliberately wrong layout (unknown type, unknown source, unknown or out-of-bounds property, ambiguous omitted source): each error is shown in the widget's frame, the valid widget stays displayed (screenshot examined).
- ADSB regression: 11 checks out of 11 still OK; `/graph` and `/top` display in Chrome with the stats over WebSocket (catches up the "browser rendering" point of phase 0).

**Not verified**
- Dark theme of the dashboard (variables defined, no screenshot examined).
- Reconnection after a server restart (code written: page reload if the graph identifier changes; not tested).
- A widget that throws an exception in `render` (the code catches it; no test).
- Safari and Firefox (only Chrome is used).

## How to check progress (state at the end of step 2)

1. **Tests**: `.venv/bin/python -m pytest`: 18 OK (the 2 browser tests need Chrome in `/Applications`, otherwise they are skipped).
2. **See the page**: `.venv/bin/python examples/monitor_streampu.py`, then open `http://127.0.0.1:8050/dashboard`. Two frames, `task_stats` and `graph`, with the JSON updating every second.
3. **See the errors**: write a layout with an unknown type (`"type": "nope"`), a nonexistent source, a wrong property (`"props": {"maxChars": 5}`); `.venv/bin/python examples/monitor_streampu.py --layout my_layout.json`. Each faulty frame shows its message in red, the others stay displayed.
4. **See the fallback**: `.venv/bin/python examples/monitor_streampu.py --no-ws`; the page works the same. In the browser console: `__spulse.conn.status` is `"http"` (or `"ws"` with the WebSocket).
5. **Automatic check without opening a browser**: `.venv/bin/python scripts/browser_check.py http://127.0.0.1:8050/dashboard --screenshot /tmp/page.png` (server running): prints the page's text and the screenshot.
6. **ADSB regression**: `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py`: 11 OK.

## Step 3 · Graph and top as widgets

**Deliverables**
- [spulse/static/widgets/graph.js](../../spulse/static/widgets/graph.js) and [top.js](../../spulse/static/widgets/top.js): `graph` and `top` widgets, written with the public API (manifest with roles `graph` and `stats`, properties `mode`, `aggregate`, `direction`). Common base: [legacy.js](../../spulse/static/widgets/legacy.js).
- [spulse/static/spulse.js](../../spulse/static/spulse.js): `mountGraph` and `mountTop` read their data through a `feed` (option `feed`). By default the feed is the server, as before: `/graph` and `/top` do not change.
- Default layout of `/dashboard`: graph and top side by side; [examples/layouts/monitor.json](../../examples/layouts/monitor.json) identical.
- End-to-end test added: [tests/test_browser.py](../../tests/test_browser.py) compares the number of graph nodes and top rows between `/graph`, `/top` and the widgets.
- [scripts/regression_adsb.py](../../scripts/regression_adsb.py): adapted to tolerate the `feed` option (the only intended difference with the original JS, along with `watchStats`).
- Guide: [widgets.md](../guide/widgets.md) (table of built-in widgets).

**Verified**
- 19 tests pass; ADSB regression: 11 checks out of 11.
- In Chrome, `/dashboard` displays the graph (6 nodes, arrows, colors by share of time, Compact/Detailed buttons, search, Fit) and the top (counters and table), with the stats updating; same numbers of nodes and rows as `/graph` and `/top`; no console error. Dark theme: screenshot examined, readable.

**Not verified**
- The full ADSB graph in the widget (the comparison is on the StreamPU toy sequence; ADSB only passes the regression of the data and of the served JS).
- Several graph widgets on the same page (the remembered mode and aggregation are shared by the browser).
- Zoom, pan, collapsible parallel groups: taken as is from the original code, not manipulated here.
- Safari, Firefox.

**Known limit**: the views' own titles ("Sequence graph", "Sequence tasks") are added to the widget's title if any; the default layout sets none. The controls' slider is absent from the graph widget until the `slider` widget.

## How to check progress (state at the end of step 3)

1. **Tests**: `.venv/bin/python -m pytest`: 19 OK.
2. **See**: `.venv/bin/python examples/monitor_streampu.py`, then `http://127.0.0.1:8050/dashboard`: the graph on the left, the top on the right, moving every second. Compare with `http://127.0.0.1:8050/graph` and `/top`: same content.
3. **Theme**: `http://127.0.0.1:8050/dashboard?theme=dark`.
4. **Interact**: in the graph widget, switch from Compact to Detailed, search "Binary", click Fit, pan and zoom; in the top, sort by clicking a column, filter.
5. **Your own layout**: copy [monitor.json](../../examples/layouts/monitor.json), change `x`, `w`, add `"props": {"direction": "TB"}` to the graph, relaunch with `--layout`.
6. **ADSB regression**: `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py`: 11 OK.

## Step 4 · Controls, KPI, gauge

**Deliverables**
- Controls: [slider](../../spulse/static/widgets/slider.js), [field](../../spulse/static/widgets/field.js), [toggle](../../spulse/static/widgets/toggle.js), [select](../../spulse/static/widgets/select.js), [button](../../spulse/static/widgets/button.js), on a common base ([control-base.js](../../spulse/static/widgets/control-base.js)) and the behavior of [sdk/control.js](../../spulse/static/sdk/control.js) (one request at a time, server values ignored during the action, aligned value, refusal shown), taken from the `/graph` page's slider panel.
- Quantities: [kpi](../../spulse/static/widgets/kpi.js) (big number and curve) and [gauge](../../spulse/static/widgets/gauge.js) (level, orange and red thresholds).
- SDK: [sdk/format.js](../../spulse/static/sdk/format.js) (formats, curve), `Widget.meta(role)`.
- Server: `add_scalar(name, read, label, unit, min, max)`; `scalar:fifo.<module>` scalar for the FIFO of an isolated module; `add_control(..., momentary=True)` for an action.
- Example: [examples/monitor_streampu.py](../../examples/monitor_streampu.py) declares a slider, a switch, a list, a button, a rate and a quantity; layout [examples/layouts/controls.json](../../examples/layouts/controls.json).
- Tests: [tests/js/control_test.mjs](../../tests/js/control_test.mjs) (24 checks: control tracking and formats), `test_control_widgets_drive_the_sequence` (browser: manipulates the five widgets and checks the effect on the sequence).
- Tool: `browser_check.py` takes a free port for DevTools (a test was unstable with a fixed port).
- Guide: [widgets.md](../guide/widgets.md), [sources.md](../guide/sources.md), [getting-started.md](../guide/getting-started.md).

**Verified**
- 22 tests pass; ADSB regression: 11 out of 11.
- In Chrome (screenshot examined): all the widgets display, without errors. A test manipulates the widgets: slider, switch, list, field and button do change the values on the server side (idle 20, enabled 0, batch 3000), the button triggers a burst of more than 20,000 frames, the last modified control wins when two widgets target the same one.

**Not verified**
- Real slider dragging with the mouse (the test sends `input` and `change` events, not a drag); touch behavior.
- Display of a server refusal in a widget (covered by the tracking unit test, not in the browser).
- `scalar:fifo.<module>`: the code was not executed with any module that has a FIFO (no radio here).
- Dark theme of the new widgets (common variables, no screenshot).
- The controls with the full ADSB (gain, threshold, F sliders of the radio application).

**Known limits**
- The KPI history is the browser's: it restarts each time the page is opened.
- A `momentary` control can be triggered by any WebSocket client.

## How to check progress (state at the end of step 4)

1. **Tests**: `.venv/bin/python -m pytest`: 22 OK.
2. **See**: `.venv/bin/python examples/monitor_streampu.py --layout examples/layouts/controls.json`, then `http://127.0.0.1:8050/dashboard`.
3. **Try**:
   - move the "Pause" slider: the value follows, "Frames" and "Duty cycle" change within a few seconds;
   - set the "Running" switch to off: "Frames" falls to 0; put it back;
   - change "Batch size" in the list;
   - type a value in "Pause (field)" then Enter: the slider follows it, and conversely;
   - click "Burst": "Frames" rises markedly for a second.
4. **Two windows**: open the page in two tabs; a setting made in one appears in the other.
5. **Refusal**: in the browser console, `__spulse.conn.set("control:idle", 999)` returns the value clamped to 100 (the server aligns), `__spulse.conn.set("control:idle", "x")` is refused.
6. **ADSB regression**: `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py`: 11 OK.

## Step 5 · Sequence control

**Decision** (made with the user): cooperative gate. StreamPU has neither pause nor stop; the script's loop calls `run.gate()` between two batches. The "SPUlse owns the loop" mode (`run()`) will come with phase 3, on the same state machine.

**Deliverables**
- [spulse/runcontrol.py](../../spulse/runcontrol.py): `RunControl` (states stopped / running / paused, `gate()`, reset applied on the sequence thread).
- `SequenceMonitor.add_run_control()` and `reset_stats()`: declare `control:sequence` and `control:sequence_reset` ([monitor.py](../../spulse/monitor.py)).
- Widget [sequence-control](../../spulse/static/widgets/sequence-control.js): bar of round player-style buttons (⏸ / ▶, ■ with ✓ confirmation, ↺) and state; SVG icons, tooltips, `aria-label`.
- SDK: a manifest role can have a default source (`default`): the widget binds to `control:sequence` without the layout saying so; manifest schema, [logic.js](../../spulse/static/sdk/logic.js) and guide updated.
- Example: the loop of [monitor_streampu.py](../../examples/monitor_streampu.py) goes through `gate()`; the [controls.json](../../examples/layouts/controls.json) layout has the widget first.
- Tests: [tests/test_runcontrol.py](../../tests/test_runcontrol.py) (7: blocking while paused, final stop, reset on the loop thread, reset during pause), 4 more checks on default sources (JS), `test_sequence_control_pauses_resets_and_stops` (browser).
- Guide: [widgets.md](../guide/widgets.md#sequence-control), [getting-started.md](../guide/getting-started.md), [sources.md](../guide/sources.md).

**Verified**
- In Chrome, with a real sequence: pause (the counters stop moving for 1.5 s), resume (they restart), reset (the counters restart from zero), stop requested with confirmation, "Stopped" state, buttons disabled, counters frozen; no error.
- Unit tests of the state machine, including the thread on which the reset runs.

**Not verified**
- Responsiveness with a large batch (a pause requested during a batch of several seconds waits for its end: it is the intended behavior, not measured).
- The full ADSB with its radio loop (`gate()` was only integrated into the StreamPU example).
- A multi-threaded or pipelined sequence (the reset only covers thread 0).
- Stopping from a second tab while the first shows "Running" (the WebSocket broadcast is the same as for the other controls, not tested here).

## How to check progress (state at the end of step 5)

1. **Tests**: `.venv/bin/python -m pytest` (about 2 minutes because of the browser tests): all OK.
2. **See**: `.venv/bin/python examples/monitor_streampu.py --layout examples/layouts/controls.json`, then `http://127.0.0.1:8050/dashboard`. At the top left, the "Running" widget.
3. **Try**: ⏸ ("Frames" falls to 0, the state becomes Paused, the button becomes ▶), ▶, ↺ (the top's "Frames processed" counter restarts from zero), ■ then red ✓ (Stopped state, buttons greyed out). Ctrl+C in the terminal to quit.
4. **Two tabs**: the Pause button of one tab also updates the other.
5. **In your script**: add `run = monitor.add_run_control()` before `start()` and replace the loop with `while run.gate(): ...`.

## Step 6 · ADSB dashboard as a JSON layout (exit criterion)

Criterion: the ADSB dashboard is described as a JSON layout.

**Deliverables**
- [examples/layouts/adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json): 8 widgets (2 KPIs, 1 gauge, 3 sliders, graph, top), with no ADSB-specific code.
- [examples/adsb_dashboard_demo.py](../../examples/adsb_dashboard_demo.py): this layout on the real ADSB synchronization chain, with the same declarations as `app/adsb_radio.py`; the radio is simulated.
- [tests/test_adsb_dashboard.py](../../tests/test_adsb_dashboard.py): end-to-end test in Chrome with the Python of the ADSB environment.
- Guide: [adsb.md](../guide/adsb.md) (widget and source mapping, trial without a radio, use with the radio, limit).

**Verified**
- In Chrome (screenshot examined): the 8 widgets display, without errors; graph of 17 boxes (44 tasks) and top of 17 rows, identical to `/graph` (17) and `/top` (17) for the same chain; KPIs and gauge receive values; the "Detection threshold" slider changes the control on the server side (0.30 then 0.55).
- ADSB regression (11 checks) and 31 tests: see below.

**Not verified**
- **The real USRP radio**: no hardware here. The layout only ran with the simulated radio. To be confirmed with `app/adsb_radio.py`: the identifier `scalar:fifo.radio_usrp` (deduced from the module name seen in `adsb_radio.dot`) and the gauge thresholds (set for 64 frames).
- That `frame_sync.threshold` does change the behavior (the slider calls the same `setattr` as `adsb_radio.py`, but the effect was not measured).
- The "F" slider (receiver restart): simulated.

**Difference from the plan's map**: the sequence control is not in this dashboard (`adsb_radio.py` runs the sequence through `SequenceRunner`, without `gate()`); see [adsb.md](../guide/adsb.md#limit-no-sequence-control-in-this-dashboard).

## How to check progress (state at the end of step 6, end of phase 1)

1. **Tests**: `.venv/bin/python -m pytest`: 31 OK (about 1 minute).
2. **ADSB regression**: `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py`: 11 OK.
3. **See the dashboard**: `PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py`, then `http://127.0.0.1:8050/dashboard`. At the top: two KPIs with their curve, the FIFO gauge; in the middle: three sliders; below: the chain's graph and the top.
4. **Compare** with `http://127.0.0.1:8050/graph` and `/top`: same boxes, same rows.
5. **Read the layout**: [adsb_dashboard.json](../../examples/layouts/adsb_dashboard.json): the whole dashboard fits in this file.
6. **With the radio**: apply the two changes of [adsb.md](../guide/adsb.md#using-it-with-the-real-radio) and open `/dashboard`. It is the only check missing to close the criterion on the real hardware.
