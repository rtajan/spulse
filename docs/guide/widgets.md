# Widgets and manifest

A widget is a Web Component that inherits from the SDK base class ([spulse/static/sdk/widget.js](https://github.com/rtajan/spulse/blob/main/spulse/static/sdk/widget.js)) and declares a **manifest**: the sources it accepts and the schema of its properties. Built-in widgets use the same API as plugins. Manifest schema: [spulse/schemas/manifest.schema.json](https://github.com/rtajan/spulse/blob/main/spulse/schemas/manifest.schema.json).

```js
static manifest = {
  type: "kpi", label: "KPI tile", apiVersion: 1,
  accepts: ["scalar"],                 // a single source, role "source"
  props: { type: "object", properties: {
    unit:   { type: "string", default: "" },
    digits: { type: "integer", minimum: 0, maximum: 6, default: 1 } } },
  size: { w: 3, h: 2, minW: 2, minH: 2 }
};
```

## Fields

| Field | Required | Role |
| --- | --- | --- |
| `type` | yes | unique lowercase, hyphenated name; the Web Component is called `spulse-<type>` |
| `label` | yes | name shown in the editor palette |
| `description` | no | help text |
| `apiVersion` | no (1) | targeted widget API version; a widget of an unsupported version is refused with a message, it does not crash |
| `accepts` | no | accepted source types, for a single-source widget (role `source` in the layout) |
| `sources` | no | source roles, for several sources; exclusive with `accepts` |
| `props` | no | JSON Schema (`type: object`) of the properties; the editor inspector is generated from it |
| `size` | no | default and minimum size, in grid cells |

Source types: `graph`, `task_stats`, `scalar`, `control`, `vector`, `complex_vector`, `records`.

## Several sources

```js
static manifest = {
  type: "graph", label: "Sequence graph",
  sources: {
    graph: { accepts: ["graph"] },
    stats: { accepts: ["task_stats"], required: false, label: "Statistics" }
  }
};
```
In the layout: `"sources": {"graph": "graph", "stats": "task_stats"}`, or nothing if the page has only one source of each type (see [layout](layout.md)).

## `sources` and `accepts`

`accepts` lists the source types a widget takes. `sources` (named roles) completes it for widgets with several inputs, like the graph, which reads the topology and the statistics. `accepts` remains valid as a shortcut.

## Writing a widget

```js
import { Widget, registerWidget } from "/spulse/sdk/widget.js";

class MyGauge extends Widget {
  static manifest = { type: "my-gauge", label: "My gauge", accepts: ["scalar"],
    props: { type: "object", properties: { max: { type: "number", default: 100 } } } };

  onMount() { /* create the DOM in this.body */ }
  onData(value, role, sourceId) { this.value = value; this.requestRender(); }
  render() { this.body.textContent = `${this.value} / ${this.props.max}`; }
}
registerWidget(MyGauge);
```
Complete, real example: [spulse/static/widgets/source-view.js](https://github.com/rtajan/spulse/blob/main/spulse/static/widgets/source-view.js).

**What the base class does**: frame (title, body, error area), subscription to the bound sources, light/dark theme through CSS variables (`--sp-bg`, `--sp-panel`, `--sp-line`, `--sp-text`, `--sp-muted`, `--sp-accent`, `--sp-bad`), rendering at the next `requestAnimationFrame` (several `requestRender` calls make only one), resizing, isolated errors.

| To implement (all optional) | Called |
| --- | --- |
| `onMount()` | once, the frame built; the DOM goes in `this.body` |
| `onData(value, role, sourceId)` | on each new value of a bound source; `this.values[role]` keeps the last one |
| `render()` | after `requestRender()` |
| `onResize(width, height)` | when the body changes size |

Available in the widget: `this.props` (validated properties, defaults filled in), `this.bindings` (`{role: source identifier}`), `this.title`, `this.showError(message)`, `this.setControl(role, value)` (changes a control; promise of the applied value).

**Errors**: an exception in `onData`, `render`, `onMount` or `onResize` is shown in the widget's frame, and the page continues. A widget of an unsupported `apiVersion` is refused at registration.

## Adjusting a widget from the interface

Each widget has a **gear icon** at the top right of its frame (visible on hover or with the keyboard). It opens a panel on the right of the page, **generated from the widget's manifest**:

- **Display** (first, only for widgets that declare it, like the graph): one toggle switch per display option (`sockets`, `structures`, `adaptors`, `tapProbes`, `operators`, `constants`, `slicers`, `incrementers`, `linkColors`), with its description beside it, on = shown, plus **All on** / **All off** (they leave out `linkColors`, which is a colour choice, not a show/hide). A manifest puts a boolean property there with `"x-section": "display"`; `"x-label"` gives it a title other than its name (`tapProbes` reads "Taps as probes"), `"x-bulk": false` keeps it out of the two buttons.
- **Sources**: one list per source role, which only offers sources of a compatible type (`default` or `automatic` when the layout names none). Changing source rebinds the widget immediately.
- **Properties**: one field per property of the JSON schema: a list for an enumeration (`nfft`, `window`), a number field with its bounds, a checkbox, a text field, and a JSON area for an array or an object (`ideal`, `options`). Emptying a field restores the default value. A refused value (out of bounds, invalid JSON) shows its message under the field and the widget keeps its previous value.

Changes **apply immediately**: the widget is rebuilt with the new settings (its history, for example that of the waterfall or the KPI, starts again from zero). At the bottom of the panel:

- **Save layout** writes **the whole page** (all the adjusted widgets) to the layout file, keeping the old one as `.bak`; the file is created if it did not exist. Greyed out when there is no file (layout given as a dict) or the page is not open on the same machine; its tooltip says why. See [layout](layout.md#saving-from-the-page).
- **Copy JSON** copies the widget's entry, to paste into a layout file.
- **Reset this widget** goes back to what the layout says (the last saved one).

Without saving, reloading the page restores the layout. Esc or × closes the panel.

A widget you write benefits from it without code: its manifest only needs to describe its properties (`props`). To have no gear, `static settings = false`.

## Built-in widgets

| Type | Sources (role: type) | Properties | Role |
| --- | --- | --- | --- |
| `graph` | `graph`: graph, `stats`: task_stats | `mode` (`compact` / `detail`), `aggregate` (`sum` / `mean`), `sockets` (names on the links and, paused in the debugger, the first 4 values of each socket; true), `direction` (`LR` / `TB`, default `LR`), `structures` (boolean, default: on, in the gear), `adaptors` (a pipeline: the push and pull tasks between two stages; off, the link goes straight across the stages, dashed: see [Pipelines](pipelines.md)), `operators` (operators as symbols in a circle, `Binaryop<add>` → +; on), `constants` (value of a constant written in its block; on), `incrementers` (an Incrementer drawn as `+= 1`; on), `slicers` (`x[a:b:c]` / `x[i]` written in the Slicer block; on), `tapProbes` (default on: a tap is only its probe; off: the tasks that taps add are boxes of the graph), `linkColors` (links colored by data type: float32 teal, int orange, uint green, complex purple; on) | task graph, colored by share of time; search, zoom, groups; loops and conditions as blocks (see [Control flow](control-flow.md)); a block per stage of a pipeline |
| `controls` | none (reads every declared source) | none | every control and quantity the script declared (`add_control`, `add_scalar`, `add_rate`), each in the widget that suits it: slider, toggle, button, gauge or tile; what makes the page independent of the chain |
| `top` | `graph`: graph, `stats`: task_stats | `mode`, `aggregate` | htop-style task table, with counters (frames, rate, load, memory)  · `hiddenTasks` (false: the table only lists the tasks the graph draws, so the shares may not add up to 100 %; true: the tasks of the taps and the Switcher and Iterator of loops and conditions get their rows too; in the gear, with the display switches) · `columns`, `widths`: columns shown and their widths (right click on a header, drag the edge of a header); a name that does not fit ends with "…" |
| `slider` | `source`: control | `label` | slider between `min` and `max`; a `live` control is sent while dragging, the others on release |
| `field` | `source`: control | `label` | number field, sent on Enter or on loss of focus |
| `toggle` | `source`: control | `label`, `on`, `off` | switch between two values (by default the control's `max` and `min`) |
| `select` | `source`: control | `label`, `options` | list; `options` = `[{value, label}]`, otherwise one entry per step between `min` and `max` (50 at most) |
| `button` | `source`: control | `label`, `value` | action: sends `value` (default `max`); to pair with a `momentary` control |
| `kpi` | `source`: scalar | `label`, `unit`, `digits` (1), `history` (60) | big number and curve of the last values received |
| `gauge` | `source`: scalar | `label`, `unit`, `min`, `max`, `warn`, `alarm`, `digits` (0) | level between two bounds; orange above `warn`, red above `alarm` |
| `sequence-control` | `state`: control (default `control:sequence`), `reset`: control (default `control:sequence_reset`, optional); for stepping, optional: `debug`: state, `step` and `count`: control (defaults `state:debug`, `control:debug_step`, `control:debug_count`) | `confirmStop` (false) | player-style bar: play/pause, stop (confirmation optional; on a stopped sequence the same square is the power button that ends the program), stats reset, the state, and when paused stepping (task, rest of the frame, N frames) with the position; needs `monitor.add_run_control()` |
| `iq-time` | `source`: vector or complex_vector, `threshold`: control or scalar (optional) | `samples`, `ymin`, `ymax`, `showQ` (true), `threshold`, `mirror` (false), `thresholdLabel` (`threshold`) | samples of the frame: I and Q (complex) or one curve; beyond one sample per two pixels, the min and max of each pixel column (indicated); a [threshold line](#threshold-line), that you drag when it is a control |
| `constellation` | `source`: complex_vector | `range` (auto), `trail` (3), `pointSize` (2), `ideal` | I against Q, with the previous frames fainter and fainter and optional ideal points `[[i, q], …]` |
| `periodogram` | `source`: vector or complex_vector | `nfft` (1024), `window` (`hann`), `fs` (1), `unit` (`Hz`), `ymin` (−100), `ymax` (10), `avg` (200), `peaks` (0), `readout` (true) | power spectrum in dB, FFT in the browser, exponential average with time constant `avg` ms (0: none), independent of `refresh`: slowing the refresh does not change the smoothing; shows the strongest line; `peaks` marks that many of the strongest lines with their frequency and level; `readout` gives the frequency and level under the pointer |
| `waterfall` | `source`: vector or complex_vector | `nfft`, `window`, `fs`, `unit`, `ymin` (−100), `ymax` (10), `history` (200) | one spectrum per frame, the most recent at the top, with a color scale (viridis) |
| `histogram` | `source`: vector or complex_vector | `bins` (64), `min` / `max` (the extremes), `of` (`abs`, `re`, `im`, `phase`: for a complex), `log` (false), `refresh` | distribution of the last frame's values in equal bins, with the mean (dashed line) and one standard deviation on each side, and under the title n, mean, standard deviation, min, max, out-of-range values and NaN; horizontal zoom like the other plots |
| `eye-diagram` | `source`: vector or complex_vector | `sps` (8), `span` (2), `offset` (0), `of` (`re`, `im`, `abs`: for a complex), `trail` (4), `refresh` | the frame cut into symbols of `sps` samples and laid over each other, `span` symbols wide, the last frames fainter: an open eye is a clean signal; `offset` moves the eye to centre it |
| `trend` | `source`: scalar | `window` (60 s), `ymin` / `ymax` (auto), `log` (false), `warn`, `alarm`, `label`, `unit` | a quantity over the last seconds or minutes as a curve, with dashed orange and red lines at `warn` and `alarm`; zooms like the other plots |
| `ber-curve` | `x`: control or scalar, `y`: scalar | `log` (true), `floor` (1e-6), `digits` (2), `settle` (2), `ref`, `xlabel` | a measure against a parameter you sweep (an error rate against Eb/N0 or the gain): one point per value of `x`, the mean of what was measured there; `ref` draws the theory as `[[x, y], …]`; the *Clear* button or Del starts again |
| `socket-diff` | `a`: vector or complex_vector, `b`: vector or complex_vector | `tol` (0), `refresh` | two frames compared element by element (a tap and its reference, an input and an output): the difference along the frame, where it first exceeds `tol`, how many elements differ, the largest difference and the rms; it says when the two frames are not the same frame |
| `status-led` | `source`: scalar or control | `label`, `good`, `warn`, `direction` (`above`), `digits` (1), `showValue` (true) | a green, orange or red pastille against two thresholds (`direction: below` for an error rate); a control defaults to `good` 0.5, so that on is green; the state is also written, not only coloured |
| `alerts` | none: each rule names its source | `rules` `[{source, op, value, label?}]`, `history` (20) | conditions on quantities (`scalar:snr < 6`): the ones that hold now, and when each started or stopped holding; `op` is one of `<`, `<=`, `>`, `>=`, `==`, `!=`; `spulse check` verifies the sources of the rules |
| `log` | `source`: records (default `records:log`) | `lines` (200), `minLevel` (`info`), `filter`, `follow` (true) | what the script logs with `pulse.log("text", "warn")` and the events of SPUlse (layout reloaded or refused, sequence started, paused, stopped) |
| `text` | none | `text` (Markdown), `align`, `size` | a title or a note on the page: `#` headings, `-` lists, `**bold**`, `*italic*`, `` `code` ``, `[links](https://…)`; never HTML |
| `socket-table` | `source`: vector or complex_vector | `rows` (32), `offset` (0), `digits` (5) | values of the frame: index and value, or index, I, Q and magnitude |
| `debug-inspector` | `debug`: state (default `state:debug`), `task` and `socket`: control (defaults `control:debug_task` and `control:debug_socket`) | `viewer` (`socket-table`), `as` (`values` or `iq`) | the sockets of the task that has just run in step-by-step mode, shown by a signal widget; see [debug.md](debug.md) |
| `socket-list` | `debug`: state, `task` and `socket`: control | `showInputs` / `showStatus` / `showTaps` (false) | the sockets of the sequence (task, socket, direction, type, size, min, max); a click chooses the one a `socket-explorer` shows. A widget of its own, so the list and the values are placed and resized apart |
| `socket-explorer` | `debug`: state, `data`: vector (default `debug:socket`), `task` and `socket`: control | `list` (true: the list of sockets inside the widget; false: use a `socket-list` widget), `describe` (how to read each socket), `digits` (5), `plot`, `refresh`, `copyAs` (`python`), `showInputs` / `showStatus` / `showTaps` (false: the list only shows outputs and forwards, without `status` nor taps) | all the sockets of the sequence and, for the chosen one, a scrolling table with shape and complex interpretation given by the user; see [debug.md](debug.md#exploring-data-like-in-matlab-or-spyder-socket-explorer) |
| `breakpoints` | `debug`: state (default `state:debug`) | `breakpoints` | the debug mode's breakpoints: task, condition on the data, counters; see [debug.md](debug.md#breakpoints) |
| `source-view` | `source`: any type | `maxChars` | raw value of a source as JSON |
| `recorder` | `source`: vector or complex_vector (a tap) | `seconds` (5), `format` (`sigmf` or `raw`), `fs` (0), `history` (5) | writes N seconds of the tap, every frame whole, to a file beside the script; see [Recording a tap](#recording-a-tap) |
| `bit-viewer` | `source`: vector | `threshold` (0.5), `invert` (false), `bitsPerRow` (64), `group` (8), `offset` (0), `length` (0: to the end), `hex` (true), `fields`, `refresh` | the bits of a frame in rows, with named fields colored and decoded; see [Bits of a frame](#bits-of-a-frame) |
| `object-table` | `source`: records (a `spulse.Table`) | `sort` (`age`), `descending` (false), `digits` (6), `stale` (30 s), `count` (true), `maxRows` (200) | one row per object of the table, sortable by a click on a column; see [Objects updated by key](#objects-updated-by-key-table-and-map) |
| `map` | `source`: records (a `spulse.Table`) | `lat` (`lat`), `lon` (`lon`), `label`, `heading`, `receiver`, `rings` (50 km), `range` (0: fit), `track` (60), `tiles` (none), `attribution`, `opacity` (0.85) | the objects that have a position, with their track, on a local map in km, over a web map if `tiles` is given; see [Objects updated by key](#objects-updated-by-key-table-and-map) |
| `flow-trend` | `stats`: task_stats (default `task_stats`), `graph`: graph (default `graph`, optional) | `show` (`buffers`, `stopped` or `ratio`), `window` (60 s), `log` (false) | the fill of each buffer of a pipeline, or the frames each task stops, over time; see [Flow of a pipeline](#flow-of-a-pipeline) |

Each of these widgets has a small script of its own in [examples/widgets](https://github.com/rtajan/spulse/tree/main/examples/widgets) (a source, one layout written inline, a few lines of SPUlse): `python examples/widgets/eye.py`, `diff.py`, `trend.py`, `ber_curve.py`, `alerts_log.py`, `text_led.py`, `peaks.py`, `tracks.py`, `bits.py`, `flow.py`.

The analysis widgets together read a link that [examples/analysis.py](https://github.com/rtajan/spulse/blob/main/examples/analysis.py) simulates ([examples/layouts/analysis.json](https://github.com/rtajan/spulse/blob/main/examples/layouts/analysis.json), `.venv/bin/python examples/analysis.py --layout analysis`): the eye diagram of a shaped signal, the spectrum with its two strongest lines marked, a noisy QPSK against its reference (`socket-diff`), the measured SNR over time with its limits (`trend`), the error rate against the SNR the slider sweeps (`ber-curve`), the two conditions of `alerts` and the lines of `log`. A `text` widget titles the page and a `status-led` says whether the link is good.

![The analysis widgets: eye diagram, spectrum with peaks, difference to a reference, trend, BER curve, alerts and log](img/widgets-analysis.png)

The control and quantity widgets side by side, bound to a script that declares a rate, a scalar and four controls ([examples/layouts/controls.json](https://github.com/rtajan/spulse/blob/main/examples/layouts/controls.json), shown by `.venv/bin/python examples/monitor_streampu.py --layout controls`): `kpi` and `gauge` read a quantity; `slider`, `select`, `field`, `toggle` and `button` drive a control, and `source-view` prints a raw source. The bar at the top is `sequence-control`.

![kpi, gauge, slider, select, field, toggle, button and source-view](img/widgets-controls.png)

Without `mode` or `aggregate`, the user's choice is remembered by the browser, as on `/graph` and `/top`. In a layout, `{"type": "graph"}` is enough: the two sources are unique, they are bound by themselves.

The `graph` widget also marks, in [step-by-step mode](debug.md), the task that has just run and the next one. It draws the [taps](taps.md#taps-in-the-graph-probes) as clickable probes.

The `graph` and `top` widgets use the drawing code of the `/graph` and `/top` pages (`SPUlse.mountGraph`, `SPUlse.mountTop` in [spulse.js](https://github.com/rtajan/spulse/blob/main/spulse/static/spulse.js)), which read their data through a `feed` supplied by the widget. The graph's control sliders are disabled in the widget: the controls have their own widgets. The controls remain available on the `/graph` page.

**Controls**: the label, unit, bounds, step and help come from the control declared in Python (`add_control`). The five control widgets share the same behavior ([sdk/control.js](https://github.com/rtajan/spulse/blob/main/spulse/static/sdk/control.js)): a single request at a time (only the last value is kept if the user goes faster), values pushed by the server are ignored while the user acts and for 2.5 s afterwards, the value aligned by the server (bounds, step) is shown once the widget is at rest, and a refusal is shown in red ("not applied: ...") before the widget goes back to the value actually applied.

**Quantities**: `kpi` and `gauge` read a `scalar` source. The `kpi` history is kept by the browser: it starts when the page opens.

## Signal widgets

They bind to a `vector` or `complex_vector` source, that is to a [tap](taps.md). A complex is an array of interleaved floats (I, Q, I, Q…): a tap on a `float32` socket of `2 N` elements declared with `complex=True` gives `N` samples.

![Periodogram and waterfall of a tone, constellation and histogram of a QPSK source, samples in time](img/layout-signals.png)

The page above is [examples/layouts/signal.json](https://github.com/rtajan/spulse/blob/main/examples/layouts/signal.json) (`.venv/bin/python examples/signals.py --layout signal`): the periodogram, the waterfall, the samples in time (`iq-time`) read the `tone` tap; the constellation, with its four ideal points as small circles, and the histogram of the magnitude read the `qpsk` tap. The two lines of the spectrum are the two sinusoids of the tone, at +0.125 and −0.3 cycle per sample.

- **Spectra**: the periodogram and the waterfall compute the FFT in the browser ([sdk/dsp.js](https://github.com/rtajan/spulse/blob/main/spulse/static/sdk/dsp.js), no library; checked against numpy). The power is `|X[k]|² / (Σ window)²`: a complex sinusoid of amplitude A displays A² (0 dB for A = 1). A complex gives `nfft` points from −fs/2 to +fs/2; a real, `nfft/2 + 1` points from 0 to fs/2. Only the first `nfft` samples of the frame are used (padded with zeros if the frame is shorter). With `fs: 1` the frequencies are normalized (cycles per sample); otherwise the axis is in `unit` with a prefix (kHz, MHz).
- **Frame size**: a tap keeps `max_elmts` elements (two per complex sample). For an FFT of `nfft` points, declare at least `2 * nfft` elements.
- **Decimation**: a tap only copies one frame out of `every` and only sends `fps` per second; the widgets show the last frame received, not the whole stream. `iq-time` indicates when it displays the min and max of each pixel column.
- **Theme**: the colors come from the page's CSS variables (light and dark).

### Refresh period

Each signal widget has a `refresh` property (milliseconds; 0: on every received frame). One value for the whole page is `page.refresh` in the [settings](settings.md) (0 by default): every widget that does not set its own `refresh` follows it. The order, from the strongest: what the gear or the layout says (`props.refresh`, an explicit 0 included: that widget redraws on every frame whatever the page says), then `<type>.refresh` (the default of one type of widget, for instance `periodogram.refresh`), then `page.refresh`, then 0. `page.refresh` is read when the page loads. In the gear panel it is set with a **logarithmic-scale slider** (from 20 ms to 5 s, 0 at the far left) tied to a number field. The widget then only displays one frame per period, the most recent. The page also asks the server not to send more often (`rate` operation of the [protocol](protocol.md)): a slow or remote display uses less network. If several widgets read the same source, the server sends at the pace of the fastest, and each widget keeps its own period.

**The period does not influence the sequence's throughput**: the sequence thread copies one frame out of `every` when the tap is observed, whatever the period; only the sending and the drawing depend on it. Measurement: [taps.md](taps.md#cost-for-the-sequence).

### Zoom and pan

The plots (`iq-time`, `periodogram`, `waterfall`, `constellation`) zoom and pan with the mouse, the keyboard and touch:

| Gesture | Effect |
| --- | --- |
| wheel | zoom on the horizontal axis, around the pointer (the value under the pointer does not move); the constellation zooms both axes |
| Shift + wheel | zoom on the vertical axis (for the waterfall: the history rows) |
| Ctrl + wheel (or pinch on a trackpad) | both axes |
| drag | pans the view; a horizontal drag does not freeze the automatic vertical scale |
| double-click or `0` key | back to the automatic view |
| arrows, `+` and `-` (plot selected with the keyboard) | pan, zoom |
| two fingers | pinch: horizontal zoom |

Outside the plot frame (tick marks), the wheel scrolls the page normally. A "zoomed · double-click to reset" marker appears as long as the view is not automatic. In `iq-time`, zooming on time refits the vertical scale to the visible samples (unless you moved or fixed it). The view is not remembered: it returns to automatic if the widget is rebuilt (settings change).
- Try it: `.venv/bin/python examples/signals.py` (click a probe of the graph to open the widget that suits it) ([signals.py](https://github.com/rtajan/spulse/blob/main/examples/signals.py)).

## Sequence summary

The `sequence-summary` widget displays the figures of the whole sequence as tiles: uptime (`uptime`), processed frames (`frames`), frames per second (`fps`), one rate per `add_rate` (`rates`), sequence time per frame (`perframe`), compute load with its gauge (`load`), radio FIFO level (`fifo`, only if there is one) and socket memory (`mem`). The figures at the top of the [signal page](#signal-widgets) are this widget. These are the tiles the `top` displayed above its table, computed the same way; in a dashboard, the `top` no longer shows them (`"props": {"summary": true}` brings them back).

| Property | Default | Role |
| --- | --- | --- |
| `items` | all | tiles displayed, in the list's order; `"rates"` gives one rate per tile, `"rate:<name>"` a single rate. In the gear: one checkbox per tile |
| `labels` | – | labels to change, per tile: `{"fps": "Frames / s", "rate:frames_ok": "Frames OK"}` |
| `columns` | 0 | tiles per row (0: depends on the width) |

```json
{"id": "summary", "type": "sequence-summary", "x": 0, "y": 4, "w": 12, "h": 2,
 "props": {"items": ["fps", "rate:frames_ok", "load"], "labels": {"fps": "Frames / s"}}}
```
Sources: `task_stats` (role `stats`) and `graph` (role `graph`, for the socket memory), found by themselves.

## Sequence control

The widget is a bar of round buttons like in a player: ⏸ / ▶ (pause and resume), ■ (stop: **two clicks** — the first turns the button into a red "✓ Confirm" pill for 3 s, even under the mouse; the second stops), ↺ (statistics reset), then the state (Running, Paused, Stopped). The state pills of the `graph` and `top` widgets follow too: "paused" or "stopped" instead of "running" (StreamPU does not know that the loop has stopped calling the sequence: the state comes from the sequence control). Each button has a tooltip and an `aria-label`; all are greyed out once the sequence is stopped.

![The bar while the sequence is paused: resume, step a task, step the rest of the frame, step N frames, reset, stop](img/widgets-sequence-control.png)

StreamPU can neither pause nor stop a sequence from the outside: `exec_n_times` goes to the end of its batch. The script's loop therefore queries SPUlse before each batch:

```python
run = monitor.add_run_control()      # before monitor.start()
while run.gate():                    # False once the sequence is stopped
    run.exec(seq, 1000)              # exec_n_times(1000) while running; the step requested by the page when paused
```
`gate()` blocks during the pause, returns `False` after the stop, and resets the statistics between two batches, on the thread that runs the sequence (a task's counters must not be reset while it runs). A request is therefore taken into account at the next batch boundary: the smaller the batch, the faster the reaction. Time spent paused is not counted in the task durations; rates fall to 0.

- **Final stop**: after "Stop", the loop ends and the sequence does not restart from the page. `run.stop()` does the same from the script.
- **Without `gate()`** in the loop, the page's requests have no effect: the loop must call it.
- **Sources**: `control:sequence` (0 stopped, 1 running, 2 paused) and `control:sequence_reset` (action). Without `add_run_control()`, the widget shows "source not declared".
- **Rights**: any connected client can drive. The server listens on 127.0.0.1 by default.
- **Limit**: the reset only covers the tasks of thread 0 (like the current introspection).

## Recording a tap

The `recorder` widget writes what a [tap](taps.md) sees to a file, to replay it offline: press **Record**, it records
the number of seconds of its field, and lists the files written under its button. Unlike the copy for the pages, a
recording takes **every frame, whole**, whatever the `every` and `max_elmts` of the tap and whether a page watches it.
The file goes to `recordings/` beside the script, named `<tap>_<date>-<time>`:

- `format: "sigmf"` (default): `<name>.sigmf-data` (the bytes of the frames, one after the other) and `<name>.sigmf-meta`
  ([SigMF](https://sigmf.org) 1.0: the type, such as `cf32_le` for a complex tap on `float32`, the date of the first
  frame, and `fs` as `core:sample_rate` when you give it).
- `format: "raw"`: the bytes alone, `.cf32`, `.rf32`, `.ri16`… after the type of the socket.

```python
tap = spulse.tap(x, "rx", every=200, max_elmts=8192, complex=True)    # the copy for the pages: 1 frame in 200
...
info = monitor.record("rx", seconds=10, fmt="sigmf", fs=4e6)            # the recording: every frame
```

`monitor.record(tap, seconds, fmt, fs, directory)` (or `tap.record(seconds, directory, fmt, fs)`) is the same from the
script; it returns the description of the recording (`path`, `frames`, `bytes`, `done`, `error`), updated while it
goes on, and `monitor.recordings()` lists them. Over HTTP: `POST /api/record` and `GET /api/record` (see the
[HTTP API](api-http.md)); only a page on the same machine can record (the file is written on its disk).

- **Cost**: the frame is written by the thread of the sequence, after the task that produces the socket: about a
  microsecond per frame plus the write of its bytes (buffered, 1 MiB). When nothing is recorded, the tap tests one
  attribute per frame: no measurable change (412 ns per frame against 410 before).
- **A full disk** ends the recording, never the sequence: `error` says why.
- **A task that stops frames** (a detector that finds nothing) skips the tasks after it in its stage, taps included.
  To record everything a radio receives, declare the tap on the radio's output **before** the tasks that read it:
  StreamPU runs the consumers of a socket in the order they were bound.

## Bits of a frame

The `bit-viewer` widget shows the bits of the last frame of a tap, in rows of `bitsPerRow` with a gap every `group`
bits, the frame in hexadecimal under them, and a table of named fields:

```json
{"type": "bit-viewer", "source": "tap:bits", "props": {"bitsPerRow": 40, "group": 4, "fields": [
  {"name": "sync", "start": 0, "len": 8, "format": "hex"},
  {"name": "counter", "start": 28, "len": 12, "format": "dec"},
  {"name": "text", "start": 40, "len": 32, "format": "ascii"}]}}
```

- **Bits**: a value above `threshold` is a 1. Hard bits (0 and 1) need the default 0.5; soft values whose sign is the
  bit, `threshold: 0`, and `invert: true` if a positive value means 0. `offset` and `length` pick a part of the frame.
- **Fields**: `start` counts from `offset`, the most significant bit first. `format` is `hex` (default), `dec`, `bin`,
  `ascii` (8-bit characters, an unprintable one as `·`) or `char6` (6-bit characters, the alphabet of ADS-B callsigns).
  Each field takes a color in a fixed order, eight at most (then gray), on its bits and in the table; hovering a bit
  says which field it is in.

![The bit viewer decodes the fields of a small protocol; the recorder and the decision threshold, below on the soft values](img/widgets-bits.png)

`examples/widgets/bits.py` sends the frames of a small protocol as soft values with noise: the bit viewer decodes the
decided bits, the slider (or the line of the plot) moves the decision threshold, and the recorder writes the frames.

## Threshold line

`iq-time` draws a dashed horizontal line at a threshold, labelled with its value:

- `"props": {"threshold": 0.5}`: a fixed line;
- `"sources": {"source": "tap:x", "threshold": "control:threshold"}`: the line follows a control, and **can be dragged**
  (the pointer becomes ↕ over it): on release the value is sent to the control, within its bounds and step, as from a
  slider. A refusal shows in the widget;
- a `scalar` source: the line follows a value measured by the script (an adaptive threshold), and does not move by hand.

`mirror: true` also draws the line at minus the value (a threshold on a magnitude). The vertical axis widens to keep
the line in view, unless `ymin` and `ymax` are set.

## Objects updated by key: table and map

Some receivers follow objects rather than frames: aircraft, stations, users of a cell. A `spulse.Table` holds them,
one row per key; the script updates a row from any thread, and the page shows the table and, for the rows that have a
position, a map:

```python
objects = pulse.table("objects", key="Id", expire=60, columns=[
    ("name", "Name"), ("alt", "Altitude", "m"), ("heading", "Heading", "°"), "lat", "lon"])   # or spulse.Table(...) and monitor.add_table(t)
objects.update("A3", name="obj-3", alt=750, lat=44.85, lon=0.84, heading=126)          # the other fields of the row are kept
```

| Parameter | Default | Role |
| --- | --- | --- |
| `name` | – | the source is `records:<name>` |
| `columns` | `[]` | the fields shown first, each a name, `(name, label)` or `(name, label, unit)`; the other fields come after |
| `key` | `"key"` | title of the key column (keys are text) |
| `expire` | `None` | seconds after which a row not updated leaves (never by default) |
| `max_rows` | 500 | past it, the row updated longest ago leaves |

`update(key, **fields)` takes a lock and updates a dict: it can be called from a reader thread or a codelet, but a
codelet that runs on every frame should only call it when something changed. `remove(key)` and `clear()` too. The
table is published at most once a sampling period, and only when it changed.

- **`object-table`**: one row per object, the most recently updated first; a click on a column sorts on it (again: the
  other way). A row just updated is highlighted for a moment, a row not updated for `stale` seconds is dimmed. The
  `age` column counts the seconds since the last update and `updates` how many there were.
- **`map`**: the rows whose `lat` and `lon` fields are numbers (other names with the `lat` and `lon` properties), as
  points, or arrows when `heading` names a field (degrees, 0 is north), with the key and the `label` field beside them,
  and the last `track` positions as a line. The map is local, in km east and north of a center: the `receiver`
  (`[lat, lon]`, drawn as a square with a ring every `rings` km), else the first positions received. By default it has
  **no background map**: no tile is fetched, nothing leaves the machine. `tiles` gives the address of the tiles of a
  web map, such as `https://tile.openstreetmap.org/{z}/{x}/{y}.png`: the page then fetches them (it needs the
  internet), at the zoom level of the view, draws them under the objects at `opacity`, darkened in a dark theme, and
  writes `attribution` (OpenStreetMap's by default) at the bottom right, as the tile servers require. The wheel
  zooms, a drag pans, a double click fits.

![Six objects in a table, five of them on the map with their tracks and headings](img/widgets-tracks.png)

`examples/widgets/tracks.py` flies six objects around a base; the last one has no position, so it is only in the table.

## Flow of a pipeline

The graph of a [pipeline](pipelines.md) writes the level of each buffer under the link between two stages, and above a
task that stops frames the share it stops and their rate. `flow-trend` keeps them over time:

- `show: "buffers"`: one curve per buffer, its fill in % of its size. A buffer that stays full is a stage that does not
  keep up with the one before it; one that stays empty, a stage that waits;
- `show: "stopped"`: the frames each task stops per second; `show: "ratio"`: the share of the frames reaching a task
  that it stopped, in %. Only the tasks that stop frames have a curve.

The colors follow the order in which the curves appear and never change while they are shown; a legend names each one
with its last value. The history is kept by the page: it starts when the page opens.

![A stage slowed down from 1 to 2.6 ms per frame for 14 s: its buffer fills, then empties](img/widgets-flow.png)

`examples/widgets/flow.py` paces a first stage at about 2.5 ms per frame; move the slider of the second stage above
that and its buffer fills.

**How they are counted**: StreamPU counts the frames a task completed (`n_calls`). The level of a buffer is the frames
pushed by its stage minus those pulled by the next one; the frames a task stopped are the frames all its producers
completed minus the ones it completed. A task after a `Switcher` is not counted as stopping the frames of the path not
taken, nor a pull for the frames still in its buffer. The counters are read while the sequence runs, so they may
differ by a few frames: the graph and the curves only show a task that stops at least 0.1 % of its frames.
