# Layout format

A layout is a JSON file that describes a page: a grid and the widgets placed on it. It is written by hand; the editor (phase 5) will produce the same format. Schema: [spulse/schemas/layout.schema.json](../../spulse/schemas/layout.schema.json). The page you get without writing anything is [spulse/layouts/default.json](../../spulse/layouts/default.json): two tabs, *Debugger* and *Profiler*, whose widgets name no chain (they bind by themselves to what the script declares). Write a layout only to change it: give `layout="mine.json"`, or save from the page (the gear of a widget, *Save layout*) to create `<script>.layout.json`.

```json
{
  "version": 1,
  "title": "ADSB",
  "grid": {"cols": 12, "rowHeight": 40, "gap": 8},
  "widgets": [
    {"id": "k_crc", "type": "kpi", "x": 3, "y": 0, "w": 3, "h": 2,
     "title": "CRC OK", "source": "scalar:crc_ok", "props": {"unit": "/s"}},
    {"id": "graph", "type": "graph", "x": 0, "y": 2, "w": 8, "h": 12}
  ]
}
```

## Page

| Field | Required | Role |
| --- | --- | --- |
| `version` | yes | `1` |
| `title` | no | page title |
| `grid.cols` | no (12) | number of columns, from 1 to 48 |
| `grid.rowHeight` | no (40) | height of a row in pixels |
| `grid.gap` | no (8) | space between widgets in pixels |
| `widgets` | one of the two | list of widgets (a single page) |
| `tabs` | one of the two | list of tabs, each `{"id", "title", "widgets"}` (see below) |

## Tabs

`tabs` replaces `widgets`: each tab has a `title`, an optional `id` (the address of the page becomes `#id`, so a link opens that tab) and its own grid of widgets. Widget ids are unique across all the tabs. Only the tab on show is built: the widgets of the others do not observe anything, so a tap behind a tab you are not looking at copies nothing. Save from the page keeps the other tabs as they are.

```json
{"version": 1, "tabs": [
  {"id": "debugger", "title": "Debugger", "widgets": [{"id": "graph", "type": "graph", "x": 0, "y": 0, "w": 12, "h": 12}]},
  {"id": "profiler", "title": "Profiler", "widgets": [{"id": "top", "type": "top", "x": 0, "y": 0, "w": 12, "h": 12}]}
]}
```

## Widget

| Field | Required | Role |
| --- | --- | --- |
| `type` | yes | widget type (name of its [manifest](widgets.md)) |
| `x`, `y`, `w`, `h` | yes | position and size in grid cells; `x + w` does not exceed `grid.cols` |
| `id` | no | unique identifier in the page; generated if missing. Give one so that a widget stays addressable (editing, links) |
| `title` | no | title shown in the widget's frame |
| `source` | no | source identifier, for a single-source widget |
| `sources` | no | `{role: identifier}`, for a multi-source widget; exclusive with `source` |
| `props` | no | widget properties, validated by its manifest schema |

Source identifiers are those of [sources.md](sources.md): `task_stats`, `control:gain`, `scalar:crc_ok`...

## Rules

- Widgets do not overlap (touching is allowed) and stay within the grid.
- **Omitted source**: if the widget's manifest accepts a type for which the page has only one source (`graph`, `task_stats`), it is used. If there are several (several `scalar`), omitting it is an error.
- **Incompatible source**: a source whose type is not in the manifest's `accepts` is refused at display time, in the widget's frame, without breaking the page.
- A `props` entry unknown to the widget's schema is reported, not ignored.

These rules are applied by the rendering engine: the error message is shown in the faulty widget's frame, the other widgets stay displayed. The structure, the grid, overlaps and identifiers are also checked on the Python side at startup (`SequenceMonitor` refuses an invalid layout).

If the WebSocket is unavailable (port taken, firewall), the page runs by polling the server once a second and shows a red badge "WebSocket unavailable: polling once a second" at the bottom right: live signals are then not smooth.

## Displaying a layout

```python
monitor = spulse.SequenceMonitor(seq, layout="signal")   # name, path or dict
monitor.start()
```
then open `http://127.0.0.1:8050/` (or `/dashboard`). The layout is served by `GET /api/layout`.

**Finding the file.** A name (`.json` optional) or a relative path is searched, in order: next to the launched script, in its `layouts/` folder, in the current folder, in its `layouts/`, then among the package's layouts ([`default`](../../spulse/layouts/default.json): graph and top). A file that is not found is not an error: the page uses the automatic layout and **Save layout** creates the file (next to the script).

**Without `layout`**, the Monitor takes `<script>.layout.json` next to the script if it exists (`signals.py` → `signals.layout.json`). Otherwise it **generates** the page from the declared sources: a row of cards (sequence control, one `kpi` tile per rate or quantity, a `gauge` when it has bounds, one `slider` per control, a `toggle` for a 0/1 control, a `button` for an action), then the sequence summary (`sequence-summary`), the graph and the top side by side, one `periodogram` per complex tap or one `iq-time` per real tap, and the debug inspector. It is a starting point: adjust it from the page, then save it.

## Saving from the page

The **Save layout** button of the gear panel writes the page as it is (all the adjusted widgets) to the layout file. The previous file is kept as `<file>.bak`. The written file has one widget per line, like the examples, to stay readable and comparable. An invalid layout is refused with the list of problems, nothing is written.

Saving is only possible from a page opened on the same machine (`127.0.0.1`) and when the layout comes from a file (not from a dict). API: `POST /api/layout`, see [HTTP API](api-http.md).

## The status line

At the bottom of the page, a line shows: the link with the server ("live" over WebSocket, or in red "polling" when the WebSocket is unreachable: the page then polls once a second and signals are not smooth), the sequence state, the layout file, followed by a dot when the page has unsaved changes, and "? keyboard" when the page has a sequence control.

## Editing the file while the page runs

The server watches the file at each sampling period. When it changes, it reads it again, and the page rebuilds its widgets by itself ("Layout reloaded", at the bottom of the page): no need to relaunch the script. An invalid file (broken JSON, overlap...) is not taken: the page keeps the previous layout and shows the error in red until the file is fixed. `?theme=light` or `?theme=dark` forces the theme. For a faulty widget, the error is shown in its frame in red; if the server restarts, the page reloads by itself.

## Adjusting a widget without editing the file

Each widget's gear panel ([widgets.md](widgets.md#adjusting-a-widget-from-the-interface)) lets you try values live, then save them (see above).

## Checking a layout

```python
import spulse
spulse.load_layout("my_layout.json")   # raises ValueError with the list of problems
spulse.check_layout(layout_dict)       # returns the list of problems
```
The JSON schema also allows validation and autocompletion in an editor (`"$schema"` at the top of the file).
