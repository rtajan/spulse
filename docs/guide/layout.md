# Layout format

A layout is a JSON file that describes a page: a grid and the widgets placed on it. It is written by hand; a future editor will produce the same format. Schema: [spulse/schemas/layout.schema.json](https://github.com/rtajan/spulse/blob/main/spulse/schemas/layout.schema.json). The page you get without writing anything is [spulse/layouts/default.json](https://github.com/rtajan/spulse/blob/main/spulse/layouts/default.json): two tabs, *Debugger* and *Profiler*, whose widgets name no chain (they bind by themselves to what the script declares). Write a layout only to change it: give `layout="mine.json"`, or save from the page (the gear of a widget, *Save layout*) to create `<script>.layout.json`.

```json
{
  "version": 1,
  "title": "My page",
  "grid": {"cols": 12, "rowHeight": 40, "gap": 8},
  "widgets": [
    {"id": "k_ok", "type": "kpi", "x": 3, "y": 0, "w": 3, "h": 2,
     "title": "Frames OK", "source": "scalar:frames_ok", "props": {"unit": "/s"}},
    {"id": "graph", "type": "graph", "x": 0, "y": 2, "w": 8, "h": 12}
  ]
}
```

Here is a page made of six signal widgets and a row of figures, written as [examples/layouts/signal.json](https://github.com/rtajan/spulse/blob/main/examples/layouts/signal.json) and shown by `examples/signals.py`:

```
.venv/bin/python examples/signals.py --layout signal
```

![A layout of signal widgets: sequence summary, spectrum, waterfall, constellation, samples and histogram](img/layout-signals.png)

## Page

| Field | Required | Role |
| --- | --- | --- |
| `version` | yes | `1` |
| `title` | no | page title |
| `grid.cols` | no (12) | number of columns, from 1 to 48 |
| `grid.fit` | no (true) | the page **fits the window**: it does not scroll, the rows stretch to fill the height of each region (the grid and each side column), and the widgets that hold a table (the task top, the socket list, the explorer...) scroll inside their frame. `false`: rows of `rowHeight` pixels and a page that scrolls |
| `grid.rowHeight` | no (40) | height of a row in pixels, when `fit` is `false` (otherwise the rows take what the window gives) |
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

Source identifiers are those of [sources.md](sources.md): `task_stats`, `control:gain`, `scalar:frames_ok`...

### Placing a widget

`x` and `y` count grid cells from the top left, `w` and `h` are the width and the height in cells. The drawing shows four widgets on the 12 columns: a widget that spans the whole width (`w: 12`), and three that share the rows below it. Widgets may touch but not overlap.

![Four widgets on the grid, with their x, y, w and h](img/layout-grid.svg)

## Rules

- Widgets do not overlap (touching is allowed) and stay within the grid.
- **Omitted source**: if the widget's manifest accepts a type for which the page has only one source (`graph`, `task_stats`), it is used. If there are several (several `scalar`), omitting it is an error. Two kinds of sources are not counted: the internal ones of the debugger (`debug:*`), and the taps SPUlse puts on every socket in debug mode (`auto`) as soon as the script declares a tap of its own, so a signal widget without `source` takes `tap:wave` rather than failing on a list of every socket. A source you name is always taken.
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

**Finding the file.** A name (`.json` optional) or a relative path is searched, in order: next to the launched script, in its `layouts/` folder, in the current folder, in its `layouts/`, then among the package's layouts ([`default`](https://github.com/rtajan/spulse/blob/main/spulse/layouts/default.json): graph and top). A file that is not found is not an error: the page uses the automatic layout and **Save layout** creates the file (next to the script).

**Without `layout`**, the Monitor takes `<script>.layout.json` next to the script if it exists (`signals.py` → `signals.layout.json`). Otherwise it **generates** the page from the declared sources: a row of cards (sequence control, one `kpi` tile per rate or quantity, a `gauge` when it has bounds, one `slider` per control, a `toggle` for a 0/1 control, a `button` for an action), then the sequence summary (`sequence-summary`), the graph and the top side by side, one `periodogram` per complex tap or one `iq-time` per real tap, and the debug inspector. It is a starting point: adjust it from the page, then save it.

## Saving from the page

The **Save layout** button of the gear panel writes the page as it is (all the adjusted widgets) to the layout file. The previous file is kept as `<file>.bak`. The written file has one widget per line, like the examples, to stay readable and comparable. An invalid layout is refused with the list of problems, nothing is written.

Saving is only possible from a page opened on the same machine (`127.0.0.1`) and when the layout comes from a file (not from a dict). API: `POST /api/layout`, see [HTTP API](api-http.md).

## The status line

At the bottom of the page, a line shows: the link with the server ("live" over WebSocket, or in red "polling" when the WebSocket is unreachable: the page then polls once a second and signals are not smooth), the sequence state, the layout file, followed by a dot when the page has unsaved changes, and "? keyboard" when the page has a sequence control.

## Editing the file while the page runs

The server watches the file at each sampling period. When it changes, it reads it again, and the page rebuilds its widgets by itself ("Layout reloaded", at the bottom of the page): no need to relaunch the script. An invalid file (broken JSON, overlap...) is not taken: the page keeps the previous layout and shows the error in red until the file is fixed. `?theme=light` or `?theme=dark` forces the theme. For a faulty widget, the error is shown in its frame in red; if the server restarts, the page reloads by itself.

## Moving and resizing widgets

Hover a widget: a grip (⠿) appears at its top left and a corner mark at its bottom right. Drag the grip to move the widget, the corner to resize it. The widget snaps to the grid cells and stays inside the columns. A widget it lands on is pushed down, just enough not to overlap, and so are the ones below it; going back with the pointer puts them back. **Escape** cancels the gesture.

**Borders.** Between two widgets, in the gap, a strip lights up under the pointer:
- a **horizontal** strip (between widgets stacked in a column): drag it up or down, the widget above and the one below share the rows, each keeps at least one;
- a **vertical** strip (between two columns): drag it left or right, **every widget of the column** on each side follows, so the whole column is resized at its border. A full-width bar above is left alone.

Resizing with the **corner** works the same way for the height: the widget right below gives or takes the rows instead of being pushed away; with nothing below, the widget just grows.

The status line shows the dot of unsaved changes: **Save layout** (the gear) writes the new `x, y, w, h` to the layout file, the way it does for any other change. Each tab keeps its own edits while you switch.

## Side columns

Like the side bars of VS Code, a page (or a tab) can have a column on the **left** (`side`) and one on the **right** (`right`) that fold. Declare them and put widgets in them with `"region": "side"` or `"region": "right"`:

```json
"side": {"title": "Breakpoints", "width": 340},
"right": {"title": "Data", "width": 420},
"widgets": [
  {"id": "graph", "type": "graph", "x": 0, "y": 2, "w": 12, "h": 24},
  {"id": "breakpoints", "type": "breakpoints", "region": "side", "x": 0, "y": 0, "w": 1, "h": 14},
  {"id": "sockets", "type": "socket-list", "region": "right", "x": 0, "y": 0, "w": 1, "h": 8},
  {"id": "explorer", "type": "socket-explorer", "region": "right", "x": 0, "y": 8, "w": 1, "h": 12}
]
```

| Key | Default | Meaning |
| --- | --- | --- |
| `side.title`, `right.title` | `Side`, `Right` | name at the top of the column (and along the rail when it is folded) |
| `side.width`, `right.width` | 380 | width in pixels, from 160 to 900 |
| `side.collapsed`, `right.collapsed` | false | starts folded |
| `region` (a widget) | `main` | `side` or `right`: in that column, a grid of **one column** (`x = 0`, `w = 1`, rows and gaps like the grid of the page); `main`: in the grid |

![The Debugger tab: Breakpoints in the left column, Sockets and Variables in the right column, the graph in the middle](img/debugger-step.png)

The widgets of a column are stacked: the border between two of them moves like in the grid, the corner changes the height. They do not count for the overlaps of the grid (each column has its own). The package page's Debugger tab has Breakpoints on the left and the socket list and the variables on the right; the graph takes the rest.

In the page: **‹** (or **›** on the right) at the top of a column folds it into a narrow rail that shows it again. **To hide a column, drag its edge to the edge of the window** (width nothing), or double-click the edge: it folds, and the rail brings it back. The choice is remembered by this browser, for each tab. Drag the edge to change the width; **Save** writes it to `width`. Widgets cannot be dragged from one region to another yet: change `region` in the file.

## Composing your own page

You do not need to write JSON: build the page on the page. There is no toolbar; **right-click the background** of the page (the space between widgets, or the tab bar) for a menu:

- **Save the page**: writes the page to the layout file (`<script>.layout.json` next to the script, created on the first save). It is greyed out until something changed. The file is then the page you get at the next start. The gear of a widget also has *Save layout*.
- **Reset to the saved page**: throws away what is not saved (the package page when there is no file yet); delete the file to go back to it for good.
- **Add a widget**: the list of widgets that can start on their own; the choice is added under everything at its usual size, bound to what the script declares. Place it by dragging.

**✕** (top right of a widget, on hover) removes it from the page; it is not final until you save (Reset puts it back). Move, resize and borders: see above. The gear of a widget changes its properties and its sources.

## Adjusting a widget without editing the file

Each widget's gear panel ([widgets.md](widgets.md#adjusting-a-widget-from-the-interface)) lets you try values live, then save them (see above).

## Checking a layout

```python
import spulse
spulse.load_layout("my_layout.json")   # raises ValueError with the list of problems
spulse.check_layout(layout_dict)       # returns the list of problems
```
The JSON schema also allows validation and autocompletion in an editor (`"$schema"` at the top of the file).

From a shell, [`spulse check`](command.md#spulse-check) also checks each widget's properties and sources against its manifest, and [`spulse widgets`](command.md#spulse-widgets) lists what every widget takes.
