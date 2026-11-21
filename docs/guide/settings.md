# Settings

Every option of SPUlse, in the manner of VS Code: a flat JSON file of dotted keys. *Generated* from [settings.schema.json](https://github.com/rtajan/spulse/blob/main/spulse/schemas/settings.schema.json) by `scripts/gen_settings_schema.py`: do not edit this page.

## Where the settings live

From the weakest to the strongest layer:

1. the **defaults**, the ones listed below;
2. the **user** file, `~/.config/spulse/settings.json` (`$XDG_CONFIG_HOME/spulse/settings.json`, or the file named by `$SPULSE_USER_SETTINGS`);
3. the **project** file, `.spulse/settings.json` **next to the script** that is run (the current directory in an interactive session, or the file named by `$SPULSE_PROJECT_SETTINGS`): it belongs to the project being analysed, not to SPUlse;
4. the **arguments** of the code (`SPUlse(port=8051)`) or of the command, which win over everything.

```json
{
  "$schema": "../path/to/spulse/schemas/settings.schema.json",
  "server.port": 8051,
  "launch.probes": "all",
  "graph.structures": false,
  "periodogram.nfft": 2048
}
```

With `$schema` an editor completes the keys and checks the values. The server and launch options apply at start; the properties of the widgets apply under what a layout says (`props`) and what the gear of a widget changes. The gear of a widget has a **Save as default** button that writes the properties you changed to the project file. `GET /api/settings` shows what is in force and which layer each value comes from.

## Server

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `server.host` | string | `"127.0.0.1"` | Address the pages and the API are served on. 0.0.0.0 opens them to the network (see docs/guide/remote-access.md). |
| `server.port` | integer | `8050` | Port of the pages, the API and the WebSocket. |
| `server.wsPort` | integer or boolean or null | `null` | Port of the WebSocket when it is not the one of the pages; false turns it off (the pages then poll over HTTP); null: the port of the pages. |
| `server.period` | number | `1.0` | Seconds between two samples of the statistics of the tasks. |
| `server.window` | number or null | `null` | Seconds over which durations, shares of time and rates are measured; null: one period. |
| `server.history` | integer | `120` | Samples of statistics kept for the curves. |
| `server.isolate` | array | `[]` | Names of the modules whose share of time is computed apart from the rest (a module that runs in its own thread is isolated by itself). |
| `server.stats` | boolean | `true` | Turn the statistics of the tasks on when the monitor starts, so that durations are measured without a line in the script. |

## Launch

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `launch.browser` | boolean or null | `null` | Open the page when SPUlse starts; null: only when the script runs in a terminal of this machine. |
| `launch.paused` | boolean or null | `null` | Start the sequence paused, so that no frame runs before a page is open; null: paused when the page opens by itself, running otherwise (a test, a service, SSH). |
| `launch.probes` | `off` / `all` | `"off"` | all: an idle probe on every output socket, observable with a click in the graph (about 0.2 us per probe and per frame). |
| `launch.threads` | integer | `1` | Threads of the sequence SPUlse builds. The step by step needs one. |

## Page

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `page.theme` | `auto` / `light` / `dark` | `"auto"` | Colors of the pages: follow the system, or force light or dark. |

## Widget `breakpoints`

*Breakpoints (debug).* Stops the sequence when a task has just run, or when a condition on its data is true (e.g. max(abs(x)) > 0.8).

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `breakpoints.breakpoints` | array | `[]` | The breakpoints: [{ task, socket, condition, enabled }]. Set from the widget. |

## Widget `button`

*Button.* Sends a fixed value to a control.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `button.label` | string | the widget's own | Button text (defaults to the control's label). |
| `button.value` | number | the widget's own | Value sent (default: the control's maximum). |

## Widget `constellation`

*Constellation.* The frame's complex samples, I on the x axis and Q on the y axis.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `constellation.range` | number | the widget's own | Half-extent of the axes (0 or absent: automatic). |
| `constellation.trail` | integer | `3` | Previous frames kept, fainter and fainter. |
| `constellation.pointSize` | number | `2` | Point size, in pixels. |
| `constellation.ideal` | array | the widget's own | Ideal points [[i, q], …], drawn as circles. |
| `constellation.refresh` | integer | `0` | Refresh period in ms: at most one redraw per period (0: on every received frame). The server does not send more often. |

## Widget `debug-inspector`

*Socket inspector (debug).* The sockets of the task run by the stepper, shown by a signal widget.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `debug-inspector.viewer` | `socket-table` / `iq-time` / `periodogram` / `waterfall` / `constellation` / `histogram` | `"socket-table"` | Widget that displays the data. |
| `debug-inspector.as` | `values` / `iq` | `"values"` | Read the socket as values, or as interleaved I/Q pairs. |

## Widget `field`

*Number field.* Type a control value with the keyboard.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `field.label` | string | the widget's own | Label (defaults to the control's). |

## Widget `gauge`

*Gauge.* Level of a quantity between two bounds, with alert thresholds.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `gauge.label` | string | the widget's own | Label (defaults to the source's). |
| `gauge.unit` | string | the widget's own | Unit (defaults to the source's). |
| `gauge.min` | number | the widget's own | Lower bound (otherwise the source's, otherwise 0). |
| `gauge.max` | number | the widget's own | Upper bound (otherwise the source's, otherwise 100). |
| `gauge.warn` | number | the widget's own | Above: orange. |
| `gauge.alarm` | number | the widget's own | Above: red. |
| `gauge.digits` | integer | `0` | Decimals. |

## Widget `graph`

*Sequence graph.* Tasks and data flows, colored by share of compute time.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `graph.mode` | `compact` / `detail` | `"compact"` | Compact: identical tasks of parallel branches are grouped. Detailed: every task. |
| `graph.aggregate` | `sum` / `mean` | `"sum"` | Duration of a group of tasks: the sum or the mean of its members (compact mode). |
| `graph.direction` | `LR` / `TB` | `"LR"` | Graph direction: left to right or top to bottom. |
| `graph.sockets` | boolean | `true` | Write the socket names on each link and, when the sequence is paused in the debugger, the first 4 values of the socket. |
| `graph.structures` | boolean | `true` | Draw loops (for, while) and conditions (if, switch) as blocks, without their Switcher and Iterator tasks. The step by step then skips those tasks too. |
| `graph.operators` | boolean | `true` | Draw the operators (Binaryop<add>, Unaryop<neg>...) as a circle holding their symbol (+, −, ×...) instead of a task card. |
| `graph.constants` | boolean | `true` | Draw a constant (an array built with streampu.array) as a pill holding its value. |
| `graph.slicers` | boolean | `true` | Draw a Slicer as a box holding its slice: x[a:b:c] (an omitted bound stays empty), x[i] for one index. |
| `graph.incrementers` | boolean | `true` | Draw an Incrementer as a pill holding += 1 instead of a task card. |
| `graph.tapProbes` | boolean | `true` | Draw each tap as a probe on the socket it observes, without its task. Off, the tasks that taps add to the sequence (the copy of a socket) are boxes of the graph. |
| `graph.linkColors` | boolean | `true` | Color the links by the type of the data they carry (float32, int16, complex64...); a link that bundles several types stays grey. |
| `graph.panels` | `tabs` / `stack` | `"tabs"` | Observed probes: one tab per probe (only one shown at a time, the others do not copy), or all panels stacked in the column. |
| `graph.probes` | `all` / `declared` / `none` | `"all"` | Probes drawn: all (those of probes="all" and the declared taps), only the declared taps, or none. Hides the probes, does not remove them from the sequence (probes=False at startup). |

## Widget `histogram`

*Histogram.* Distribution of the last frame's values in equal bins (magnitude, real part, imaginary part or phase for a complex).

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `histogram.bins` | integer | `64` | Number of bins. |
| `histogram.min` | number | the widget's own | Lower bound (with max; otherwise the minimum of the values). |
| `histogram.max` | number | the widget's own | Upper bound. |
| `histogram.of` | `abs` / `re` / `im` / `phase` | `"abs"` | For a complex_vector: the magnitude, the real part, the imaginary part or the phase (rad). |
| `histogram.log` | boolean | `false` | Logarithmic scale for the counts. |
| `histogram.refresh` | integer | `0` | Refresh period in ms: at most one redraw per period (0: on every received frame). The server does not send more often. |

## Widget `iq-time`

*Time signal (I/Q).* The last frame's samples: I and Q for a complex_vector, one curve for a vector.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `iq-time.samples` | integer | the widget's own | Samples displayed (default: the whole frame). |
| `iq-time.ymin` | number | the widget's own | Lower bound of the vertical axis (with ymax; otherwise automatic). |
| `iq-time.ymax` | number | the widget's own | Upper bound of the vertical axis. |
| `iq-time.showQ` | boolean | `true` | Show Q (complex_vector). |
| `iq-time.refresh` | integer | `0` | Refresh period in ms: at most one redraw per period (0: on every received frame). The server does not send more often. |

## Widget `kpi`

*KPI tile.* Value of a quantity and its recent history.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `kpi.label` | string | the widget's own | Label (defaults to the source's). |
| `kpi.unit` | string | the widget's own | Unit (defaults to the source's). |
| `kpi.digits` | integer | `1` | Decimals. |
| `kpi.history` | integer | `60` | Values kept for the curve (0: no curve). |

## Widget `periodogram`

*Periodogram.* Power spectrum of the frame in dB (FFT in the browser), averaged over several frames.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `periodogram.nfft` | `64` / `128` / `256` / `512` / `1024` / `2048` / `4096` / `8192` | `1024` | FFT points (power of 2). |
| `periodogram.window` | `rect` / `hann` / `hamming` / `blackman` | `"hann"` | Weighting window. |
| `periodogram.fs` | number | `1` | Sampling frequency (1: normalized frequencies). |
| `periodogram.unit` | string | `"Hz"` | Frequency unit. |
| `periodogram.ymin` | number | `-100` | Minimum power displayed, in dB. |
| `periodogram.ymax` | number | `10` | Maximum power displayed, in dB. |
| `periodogram.refresh` | integer | `0` | Refresh period in ms: at most one redraw per period (0: on every received frame). The server does not send more often. |
| `periodogram.avg` | integer | `200` | Time constant of the exponential average, in ms (0: no averaging). Independent of the refresh period: a slower refresh does not change the smoothing. |

## Widget `select`

*Dropdown.* Picks a control's value from a list.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `select.label` | string | the widget's own | Label (defaults to the control's). |
| `select.options` | array | the widget's own | List of {value, label}; otherwise one entry per step between min and max (50 at most). |

## Widget `sequence-control`

*Sequence control.* Pause, resume, stop, statistics reset and, while paused, step by step (needs monitor.add_run_control()).

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `sequence-control.confirmStop` | boolean | `false` | Ask for confirmation before stopping (the sequence can be started again when SPUlse runs it; the stop is final for a script that runs its own loop). |
| `sequence-control.floating` | boolean | `false` | Float over the graph, like the debug toolbar of VS Code floats over the editor: out of the grid, at the top centre of the graph, and you can drag it by its left handle. Off: it is a widget of the grid, which you move and resize like the others. |

## Widget `sequence-summary`

*Sequence summary.* Uptime, processed frames, rates, time per frame, load, FIFO, socket memory.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `sequence-summary.items` | array | `["uptime", "frames", "fps", "rates", "perframe", "load", "fifo", "mem"]` | Tiles displayed (rates: one tile per declared rate). Free order in JSON, "rate:<name>" for a single rate. |
| `sequence-summary.labels` | object | the widget's own | Labels to change, per tile: {"fps": "Frames / s", "rate:crc_ok": "CRC OK"}. |
| `sequence-summary.columns` | integer | `0` | Tiles per row (0: depends on the width). |

## Widget `slider`

*Slider.* Sets a control between its bounds.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `slider.label` | string | the widget's own | Label (defaults to the control's). |

## Widget `socket-explorer`

*Socket explorer (debug).* The sequence's output sockets (type, size, min, max) and the values of the chosen one, as a table, with the shape and complex interpretation given by the user.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `socket-explorer.describe` | object | `{}` | How to read each socket: { "<task>:<socket>": { complex, shape: "32x32", order: "C" or "F", show } }. Set from the widget. |
| `socket-explorer.digits` | integer | `5` | Significant digits. |
| `socket-explorer.widths` | object | `{}` | Width in pixels of each column of the list of sockets; drag the edge of a header to set it. |
| `socket-explorer.list` | boolean | `true` | Show the list of the sockets inside the widget. Off: place a `socket-list` widget on the page instead, so the two are resized apart. |
| `socket-explorer.showInputs` | boolean | `false` | Also list the input sockets (default: only outputs and "forward" sockets). |
| `socket-explorer.showStatus` | boolean | `false` | Also list the "status" sockets (each task's return code). |
| `socket-explorer.showTaps` | boolean | `false` | Also list the sockets of the tap and probe tasks added by SPUlse. |
| `socket-explorer.copyAs` | `python` / `numpy` / `matlab` / `tsv` | `"python"` | Format of the copy of a selection (the Copy button, Ctrl+C): Python list, NumPy array, MATLAB or tab-separated text (spreadsheet). |
| `socket-explorer.plot` | `iq-time` / `periodogram` / `waterfall` / `constellation` / `histogram` | the widget's own | Plot under the table (the values, or the I/Q pairs if the socket is complex). |
| `socket-explorer.refresh` | integer | `0` | Refresh period in ms: at most one redraw per period (0: on every received frame). The server does not send more often. |

## Widget `socket-list`

*Socket list (debug).* The sockets of the sequence (type, size, min, max); a click chooses the one a socket explorer shows.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `socket-list.showInputs` | boolean | `false` | Also list the input sockets (default: only outputs and "forward" sockets). |
| `socket-list.showStatus` | boolean | `false` | Also list the "status" sockets (each task's return code). |
| `socket-list.showTaps` | boolean | `false` | Also list the sockets of the tap and probe tasks added by SPUlse. |
| `socket-list.widths` | object | `{}` | Width in pixels of each column (task, socket, dir, type, size, read, min, max); drag the edge of a header to set it. |

## Widget `socket-table`

*Socket table.* The last frame's values: index and value, or index, I, Q and magnitude.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `socket-table.rows` | integer | `32` | Rows displayed. |
| `socket-table.offset` | integer | `0` | First element displayed. |
| `socket-table.digits` | integer | `5` | Significant digits. |
| `socket-table.refresh` | integer | `0` | Refresh period in ms: at most one redraw per period (0: on every received frame). The server does not send more often. |

## Widget `source-view`

*Raw value of a source.* Shows a source's last value, as JSON.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `source-view.maxChars` | integer | `4000` | Maximum length displayed. |

## Widget `toggle`

*Switch.* Toggles a control between two values.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `toggle.label` | string | the widget's own | Label (defaults to the control's). |
| `toggle.on` | number | the widget's own | "On" value (default: the control's maximum). |
| `toggle.off` | number | the widget's own | "Off" value (default: the control's minimum). |

## Widget `top`

*Task top.* Calls, mean, minimum and maximum durations, share of time of each task.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `top.mode` | `compact` / `detail` | the widget's own | Initial display (otherwise the user's last choice). |
| `top.aggregate` | `sum` / `mean` | the widget's own | Group durations: sum or mean. |
| `top.columns` | array | `["id", "module", "name", "n_calls", "calls_per_sec", "avg_duration", "min_duration", "max_duration", "share"]` | Columns of the table (a right click on a header also chooses them). Names that do not fit end with "…". |
| `top.widths` | object | `{}` | Width in pixels of each column, { "name": 220 }; drag the edge of a header to set it. |
| `top.hiddenTasks` | boolean | `false` | Also list the tasks the graph does not draw (the tasks of the taps, the Switcher and Iterator of loops and conditions). Off, the table only has the visible tasks, so the shares may not add up to 100 %. |
| `top.summary` | boolean | `false` | Show the summary tiles above the table (otherwise, use the sequence-summary widget). |

## Widget `waterfall`

*Waterfall.* Spectrogram: one spectrum per frame, from the most recent (top) to the oldest.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `waterfall.nfft` | `64` / `128` / `256` / `512` / `1024` / `2048` / `4096` / `8192` | `1024` | FFT points (power of 2). |
| `waterfall.window` | `rect` / `hann` / `hamming` / `blackman` | `"hann"` | Weighting window. |
| `waterfall.fs` | number | `1` | Sampling frequency (1: normalized frequencies). |
| `waterfall.unit` | string | `"Hz"` | Frequency unit. |
| `waterfall.ymin` | number | `-100` | Minimum power displayed, in dB. |
| `waterfall.ymax` | number | `10` | Maximum power displayed, in dB. |
| `waterfall.refresh` | integer | `0` | Refresh period in ms: at most one redraw per period (0: on every received frame). The server does not send more often. |
| `waterfall.history` | integer | `200` | Rows kept. |
