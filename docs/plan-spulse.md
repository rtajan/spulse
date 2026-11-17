# Plan — SPUlse: web observation and control of StreamPU sequences

Version of 15 November 2026. Living document, with its diagrams: https://claude.ai/artifact/G5MY49KaMNRQSirmYzCUB1

## Vision and positioning

SPUlse is the web tool for observing and driving StreamPU sequences; the WYSIWYG editor is a convenience built on top of it, not the heart of the project.

- **The need**: StreamPU has no equivalent of GNU Radio's "QT GUI sinks". Each project redoes its plots or its server, like the Monitor written for ADSB (`adsb/monitor`).
- **The originality**: bring together on one page performance observability (latency per task, share of time, rates, FIFO), signal visualization (IQ, spectrum) and control (live parameters).
- **The intended use**: developer's tuning workstation, remote display of a receiver without a screen, demos and labs.
- **The starting point**: the ADSB Monitor's introspection (dot export, tasks, socket types and sizes, controls, rates) is already generic; `mountGraph` and `mountTop` are already embeddable components.

**The neighbor.** [AFF3CT-Analyzers](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/) (Visio for the signal, Debug for parallelism) is a Qt desktop application, linked in C++ to the program, with no remote access or Python. SPUlse is complementary: web, Python, parameter control and a composable page.

Guiding principle: a solid widget library and a declarative layout bring most of the value. The visual editor comes after, on the same layout format.

## Architecture principles

A single rendering engine serves both the operating page and the editor: editing is done on the running page, with the real data.

Architecture (diagram in the living document):

- **Python process**
  - StreamPU sequence: tasks and sockets, `stats = True`.
  - Taps (C++ hooks): `post` hook on the task, copy to a ring buffer.
  - SPUlse (Python): stats, sources, controls; REST + WebSocket server. Reads the sequence's stats counters and the taps.
- **Browser** (linked to SPUlse by REST + WebSocket: stats, binary frames, layout)
  - Rendering engine: reads the JSON layout, places the widgets.
  - Widgets: Web Components subscribed to a source.
  - Edit mode: palette, inspector, layout saving.

SPUlse reads the task counters and the taps, then serves the graph, the layout and the streams to the browser; the edit mode sends the modified layout back to SPUlse, which writes it to the JSON file.

- **Declarative layout**: a JSON file (grid, widgets, sources, properties) saved next to the script; editable by hand as well as in the editor. *Decision of 17 November 2026*: a single page ships with the package (Debugger and Profiler tabs, bound to whatever the script declares); a layout file is only written to change it. The chains live in `examples/`, not their pages.
- **Settings**: every option (server, launch, the properties of every widget) is listed in a JSON schema and set in dotted-key files, VS Code style: defaults, user, project, then the arguments of the code (`docs/guide/settings.md`).
- **No build**: ES modules and libraries in `vendor/`, served by the Python package; `pip install` is enough, no Node.js.
- **One Web Component per widget**: each widget is isolated, and a plugin is a simple `.js` file dropped in.
- **Transport**: REST for the metadata (graph, layout, controls), WebSocket for the streams, as binary `Float32Array` frames for vectors. The current `ThreadingHTTPServer` does not handle WebSockets.
- **Libraries**: gridstack.js (placement), uPlot (real-time curves), raw canvas (constellation, waterfall), dagre or elkjs (graph).
- **Server-side decimation**; FFT in the browser, or numpy on the server for heavy averaging.

## Source model and Python API

A widget does not know StreamPU: it subscribes to a typed source, and the editor only offers the sources compatible with the widget.

| Source type | Examples | Transport | Compatible widgets |
| --- | --- | --- | --- |
| `graph` | sequence / pipeline topology | REST, on connection | graph |
| `task_stats` | n_calls, avg/min/max durations, share of time | JSON WebSocket, every period | top, latency histogram, timeline |
| `scalar` (+ history) | rates, FIFO level, probed value | JSON WebSocket | KPI tile, gauge, curve, alarm |
| `control` | gain, threshold, F | REST GET/POST + WebSocket broadcast | slider, field, toggle, select, button |
| `vector` / `complex_vector` | a socket frame through a tap | binary WebSocket (Float32Array) | temporal IQ, constellation, periodogram, waterfall, eye, table |
| `records` | records with named fields: decoded frames, positions, logs | JSON WebSocket | console, event table, map |

Each widget declares a manifest: accepted source types and JSON Schema of its properties. The editor's inspector is generated from this schema.

Targeted Python API, compatible with the existing one:

```python
pulse = spulse.SPUlse(seq, layout="adsb_dashboard.json", port=8050)
pulse.add_control("gain", radio.rx_gain, gmin, gmax, unit="dB", on_change=set_gain)
pulse.add_rate("crc_ok", sink.send, label="CRC OK frames")
pulse.tap(radio["receive::Y_N"], name="iq_raw", every=10, max_elmts=4096)
pulse.start()
```

Layout produced by the editor (or written by hand):

```json
{"grid": {"cols": 12, "rowHeight": 40},
 "widgets": [
  {"type": "graph", "x": 0, "y": 0, "w": 8, "h": 10},
  {"type": "slider", "x": 0, "y": 10, "w": 3, "h": 2, "source": "control:gain"},
  {"type": "periodogram", "x": 3, "y": 10, "w": 9, "h": 6, "source": "tap:iq_raw", "props": {"nfft": 1024, "avg": 400}}]}
```

**The taps.** A tap observes a socket through a `post` hook of the task, as in AFF3CT-Visio: the copy is made on the thread that has just run the task, without modifying the graph. It is installed after the execution is built, hence on the fly from the interface (click on a socket of the graph, then "observe"). Order of magnitude measured by AFF3CT-Analyzers: about 0.2 µs per execution for a 4 KiB copy. A "collector" (module inserted in the flow) remains possible when the observation must appear in the graph.

**Check made on 15 November 2026 (StreamPU 1.0.3.post14, [phase 2 progress](progress/phase-2.md)): StreamPU exposes no pre/post hook on a task, neither in Python nor in the C++ headers.** Only the collector works today, in pure Python: a `Stateless` with a Python codelet, plugged on a socket. It costs about 0.2 µs per frame if it does nothing and 2 µs if it copies 8 KiB, but it takes the GIL on every frame, which makes it sensitive to the other Python threads. It cannot be added to an already built sequence. A real C++ hook (proposed to the maintainers) would lift these limits.

## Execution modes and observation points

SPUlse runs the same chain in two modes: Debug, single-thread, to inspect and stop; Fast, multi-thread, for performance. Breakpoints only exist in Debug.

| | Debug | Fast |
| --- | --- | --- |
| Execution | single-thread sequence | multi-stage pipeline, replicated tasks |
| Observation point actions | stop, capture, count, log | capture, count, log |
| Stepping | next task, next frame, N executions | no |
| Useful stats | duration of each task, basis of the split | rate per stage, adaptor fill |
| Configuration | none | pipeline editor |

Switching from one mode to the other rebuilds the execution from the same graph description. SPUlse therefore builds the sequence or the pipeline itself from the starting tasks, instead of receiving an already built sequence:

```python
pulse = spulse.SPUlse(firsts=[radio.receive], layout="adsb_dashboard.json")
pulse.run(mode="debug")   # or mode="fast": split read from the layout
```

**Observation points.** Breakpoint and trigger are a single object: a condition evaluated by a hook when a task executes, then an action.

- **Delivered early (16 Nov. 2026, [progress](progress/phase-2.md))**: breakpoint on a task, with or without a condition on the data (restricted expression evaluated after the task, Alt + click in the graph, `breakpoints` widget), socket explorer (`socket-explorer`). Remaining: conditions on counters and duration, actions other than stopping, trigger options.
- **Conditions**: on a socket's data (`max(abs(x)) > 0.8`, `x[0] == 0`, `any(isnan(x))`), on the counters (`n_calls == 1000`, every N executions), on the duration ("the task exceeds 50 µs").
- **Actions**: stop (Debug only), capture the sockets and continue, count, log into a `records` source.
- **Cost**: fast predicates in C++ (reductions, comparisons, counters, duration), entered as a small expression; Python predicates possible, sampled and flagged as costly.
- **Trigger options**, taken from AFF3CT-Visio: Normal, One-shot or Auto arming, holdoff, hysteresis, pre-trigger history.
- **When paused**: the task is highlighted in the graph, the socket inspector shows its inputs and outputs, and the bound widgets display the data of the moment. Pause time is excluded from the stats.
- **Real-time sources** (USRP): a stop loses samples; "capture" is offered by default and the stop is flagged.
- **Rights**: stopping, stepping and rebuilding are reserved for local connections or a "pilot" role.

**Pipeline editor.** This widget displays the sequence and lets you place the stage boundaries, the number of threads per stage and the size of the adaptors.

- **Prediction before applying**, from the durations measured in Debug: the throughput is bounded by the slowest stage, i.e. the minimum over the stages of threads ÷ stage duration.
- **Suggested split**: proposal of balanced boundaries for a given number of cores.
- **Apply** rebuilds the pipeline in Fast; the measured throughput is shown next to the predicted one.
- **Validation**: refusal of impossible splits (replicated stateful module, non-contiguous stage). StreamPU's exact rules on stages and module cloning are to be checked.
- **Export** of the configuration as JSON (in the layout) and as Python code for production.

## Widget catalog

Six solid widgets are enough for the first useful version; the others arrive in batches, then through plugins.

| Widget | Source | Priority | Origin |
| --- | --- | --- | --- |
| Sequence / pipeline graph | `graph` + `task_stats` | P1 | port of `mountGraph` |
| Task top (htop style) | `task_stats` | P1 | port of `mountTop` |
| Controls: slider, field, toggle, select, button | `control` | P1 | existing sliders, extended |
| KPI tile + sparkline | `scalar` | P1 | existing rates |
| Gauge (FIFO, load) | `scalar` | P1 | existing FIFO level |
| Sequence control: start/stop/pause, stats reset | — | P1 | new |
| Periodogram | `complex_vector` | P2 | requested |
| Waterfall / spectrogram | `complex_vector` | P2 | proposed |
| Constellation | `complex_vector` | P2 | requested |
| Temporal IQ | `complex_vector` | P2 | requested |
| Socket table | `vector` | P2 | requested |
| Per-task latency histogram | `task_stats` (samples) | P3 | proposed: shows jitter |
| Timeline per thread / stage + adaptor fill | `task_stats`, `scalar` | P3 | proposed: pipelines |
| Eye diagram, amplitude histogram | `vector` | P3 | proposed: sync and threshold |
| Threshold alarm light | `scalar` | P3 | proposed |
| Console / event table | `records` | P3 | proposed: decoded frames |
| Text / Markdown | — | P3 | proposed: annotate an operator page |
| Map: bare background + layers | `records` | P3 | proposed: generic, the user adds their layers |
| Socket inspector | `vector` | Debug | proposed: inputs and outputs of a paused or captured task |
| Observation points: list, arming, stepping | `records` | Debug | proposed: unified breakpoints and triggers |
| Pipeline editor | `graph` + `task_stats` | P3 | proposed: stage boundaries, threads, predicted throughput |
| Time × frequency heatmap | `vector` | P3 | AFF3CT-Visio: OFDM resource grid |

P1 and P2 arrive in phases 1 and 2, Debug with phase 3, P3 in phase 4. Common options taken from AFF3CT-Visio: ideal points on the constellation, decimation indicator when a frame exceeds the width in pixels, "synoptic" (log) axis for the timeline.

**Genericity rule.** No widget knows a business domain: the domain lives in the configuration of sources, fields and layers, never in a widget's code.

**The map, an example of this rule.** The widget only displays a map background: online tiles or offline background, configurable center and zoom. The user adds layers, each bound to a `records` source:

- **Points**: one position per record, with label and color.
- **Traces**: the history of positions grouped by identifier.
- **Zones and circles**: fixed perimeters or ones coming from a source (a receiver's range, for example).

In the inspector, the user maps the source's fields to the layer's roles (lat, lon, id, label, color, persistence duration). For ADSB, the aircraft are a "traces" layer bound to the decoded frames, without any ADSB-specific code. Leaflet, distributed as a single file, fits the no-build principle.

## Creating a plugin

A plugin is a dropped-in folder, without a build or any modification of SPUlse; for a widget, a single JS file is enough.

The built-in widgets are themselves written as plugins, with the same public API. The API is therefore tested from phase 1, and each built-in widget serves as an example.

```
my_plugin/
  plugin.json     # name, version, apiVersion, widgets provided
  my_gauge.js     # one widget = one Web Component
  sources.py      # optional: sources computed on the Python side
```

**On the browser side**, a widget inherits from a base class provided by SPUlse. It handles source subscription, resizing, the light or dark theme, edit mode and error display. The author only writes the manifest and the rendering:

```js
import { Widget } from "/spulse/sdk.js";

export default class MyGauge extends Widget {
  static manifest = {
    type: "my-gauge", label: "My gauge",
    accepts: ["scalar"],                       // compatible sources (or `sources: {role: {accepts}}` for several inputs)
    props: { type: "object", properties: {     // JSON Schema → inspector
      max: { type: "number", default: 100 } } }
  };
  onData(value) { this.value = value; this.requestRender(); }
  render(ctx) { /* canvas, SVG or DOM */ }
}
```

**On the Python side**, a plugin can declare computed sources (decoding, aggregation, unit conversion) without writing C++:

```python
@pulse.source("aircraft", type="records", period=0.5)
def aircraft():
    return [{"id": a.icao, "lat": a.lat, "lon": a.lon} for a in table.values()]
```

**Making it easy to write:**

- **Template**: `spulse new-plugin my_gauge` generates the folder, the manifest and a minimal widget.
- **Sandbox**: a page that feeds the widget with simulated sources (scalar, IQ noise, records). You develop without a running sequence.
- **Hot reload** in development mode: the widget updates as soon as the file is saved.
- **SDK utilities**: unit formatting, scales, palette, high-resolution canvas, access to uPlot and Leaflet.
- **Isolated errors**: a plugin that crashes shows its error in its frame, without breaking the page.

**Loading and sharing**: `pulse.add_plugin("path/to/my_plugin")` for a project; a user folder for personal plugins; a pip package with a `spulse.plugins` entry point to distribute them. The manifest's `apiVersion` field makes it possible to flag an incompatible plugin instead of letting it crash.

## Roadmap

Seven phases, in order: the tool becomes useful from phase 2, debugging arrives in phase 3, and the editor only in phase 5.

| Phase | Deliverables | Exit criterion |
| --- | --- | --- |
| 0 · Extraction and foundation | separate package, source model, WebSocket; current graph and top pages ported to the foundation | ADSB Monitor ported without regression |
| 1 · Rendering engine and P1 widgets | hand-written JSON layout, public widget API; graph, top, controls, KPI, gauge, sequence control | ADSB dashboard described as a JSON layout |
| 2 · Taps and signal widgets (P2) | taps by hook, added from the graph, binary frames; periodogram, waterfall, constellation, IQ, table | Validated on 2 non-ADSB sequences, negligible tap |
| 3 · Debug mode and observation points | single-thread sequence, conditional breakpoints, stepping; socket inspector; capture, count, log | Conditional breakpoint set on ADSB in Debug |
| 4 · Fast mode, pipeline editor, P3 widgets | stage split, predicted then measured throughput; latency, timeline, eye, alarms, events, map, heatmap | Measured throughput close to predicted throughput |
| 5 · WYSIWYG editor | palette, drag and drop (gridstack.js); inspector generated from the JSON Schema, layout saving | Complete dashboard created without writing JSON |
| 6 · Opening up | plugin kit (template, sandbox), standalone page export; proposal of the tap and of SPUlse to the StreamPU maintainers | Third-party widget loaded from a simple .js file |

The Debug mode's stepping (task, frame, N frames), the position in the graph and the socket inspector of the current task were also delivered early, during phase 2 ([guide](guide/debug.md)): the user's loop calls `run.exec`, and SPUlse does not yet build the sequence itself. The breakpoints, the Debug/Fast rebuild and the creation of the sequence by SPUlse remain for phase 3.

A widget's inspector (generated from the JSON Schema of its manifest) was delivered early, during phase 2, at the user's request: live settings, without saving. The phase 5 editor will build on it for placement, palette and layout saving.

We only move to the next phase once the exit criterion is reached; no duration is set at this stage.

## Risks and countermeasures

The main risk is that the project becomes a UI editor project; the editor is therefore placed after the widgets and the taps.

| Risk | Consequence | Countermeasure |
| --- | --- | --- |
| The WYSIWYG editor absorbs the effort | few widgets, little-used tool | declarative layout first; editor in phase 5, on the same format |
| ADSB assumptions in the core (e.g. isolation by `fifo_level`) | non-generic tool | configurable isolation; validation on 2 non-ADSB sequences from phase 2 |
| The tap slows the sequence | skewed measurements | best effort, lock-free, server-side decimation; overhead measured in the stats |
| Concurrent reading of socket buffers | corrupted data, crash | never read directly: going through a tap is mandatory |
| Introspection limited to thread 0 (`get_tasks_per_threads()[0]`) | pipelines poorly represented | cover all threads and stages with Fast mode (phase 4) |
| Small StreamPU community | maintenance carried alone | no build, few dependencies, early contact with the maintainers |
| Competition from Panel/Bokeh, Dash, Grafana | perceived duplicate | bet on native integration (graph, stats, taps) and real-time IQ |
| Overlap with AFF3CT-Analyzers | perceived duplicate, scattered effort | contact the authors before phase 0; web, Python, control positioning; reuse their probe layer if the license allows |
| Debug ↔ Fast rebuild | stateful modules, cloning refused | SPUlse builds the execution from the starting tasks; split validated before applying |
| Stopping a real-time sequence | sample loss | stop in Debug only; capture offered by default |

## Open decisions and next actions

These decisions are to be settled before phase 0; the rest of the plan does not depend on them.

**Open decisions**

- Name and location of the package: independent repository, or module proposed to StreamPU?
- ~~WebSocket server~~: settled on 15 November 2026, `websockets` (pure Python, light), in an asyncio thread next to the HTTP server kept for REST and static files.
- Help for components: native Web Components only, or Lit / Preact without a build?
- Taps and observation points: StreamPU hooks used directly, or a probe layer shared with AFF3CT-Analyzers?
- Fast mode: which StreamPU rules constrain the split into stages and the cloning of modules?

**Next actions**

- [ ] Choose two non-ADSB validation sequences (e.g. an AFF3CT chain, a multi-stage pipeline, `example/monitor_toy.py`)
- [x] Extract `adsb/monitor` into the new package, without changing the behavior (phase 0, finished on 15 November 2026)
- [ ] Define the protocol: JSON WebSocket messages (done, [protocol](guide/protocol.md)) and binary frame format (to do with the taps, phase 2)
- [x] Write the JSON layout format and the widget manifest (JSON Schema) (phase 1 step 1, [layout](guide/layout.md), [widgets](guide/widgets.md))
- [ ] Contact the StreamPU maintainers
- [ ] Contact the AFF3CT-Analyzers authors
- [x] Check StreamPU's hook API and its access from Python (no hook; Python collector only, see above)

## Sources

- [AFF3CT-Analyzers, home](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/)
- [AFF3CT-Analyzers, 4.2 Taps and collectors](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/explanation/4-2-taps-and-collectors/)
- [AFF3CT-Analyzers, 4.9 In-process by design](https://aff3ct-resources.gitlabpages.inria.fr/aff3ct-resources/analyzers/explanation/4-9-in-process-by-design/)
- Code of the existing Monitor: `adsb/monitor/monitor.py`, `adsb/monitor/static/adsb-monitor.js`
