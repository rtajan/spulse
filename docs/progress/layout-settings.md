# Progress — one page, tabs and a settings file

Requested on 17 November 2026: clean up the layouts (a single debugger / profiler page on two tabs, independent of the chain; the chains live in `examples/`), and list every option in a JSON file, VS Code style.

Decisions (with the user): all the example layouts go, including the ADSB dashboard (the ADSB demo uses the single page); the settings file has three layers with dotted keys (built-in defaults, user `~/.config/spulse/settings.json`, project `.spulse/settings.json` next to the script that is run (decision of 17 November 2026; it belongs to the analysed project, so `.spulse/` is in `.gitignore`), then the arguments of the code or of the command) and covers the server and launch options, the default properties of every widget, and what is changed in a widget's gear (which can be saved to the project file).

| Step | Status | Summary |
| --- | --- | --- |
| 1 · Tabs in the layout format and the engine | Finished (17 Nov. 2026) | `tabs`, tab bar, only the tab on show is built, `#id` in the address |
| 2 · The single page, cleanup | Finished (17 Nov. 2026) | `spulse/layouts/default.json` (Debugger, Profiler), `controls` widget, example layouts removed, tests moved to `tests/layouts/` |
| 3 · The settings file | Finished (17 Nov. 2026) | dotted keys, three layers, schema listing every option, gear saved |

## Step 1 · Tabs

- Format: `tabs: [{id?, title, widgets}]` instead of `widgets` ([layout.md](../guide/layout.md#tabs)); each tab has its own grid, ids are unique across tabs. `check_layout`, `dump_layout` (one widget per line) and the schema know them ([layout.py](../../spulse/layout.py), [layout.schema.json](../../spulse/schemas/layout.schema.json)).
- Engine ([engine.js](../../spulse/static/sdk/engine.js)): a tab bar, only the widgets of the tab on show are built (the others observe nothing, so their taps copy nothing), the address becomes `#id`, save keeps the other tabs (`layoutToSave`, `tabFromHash` in [usage-logic.js](../../spulse/static/sdk/usage-logic.js)).

## Step 2 · The single page

- [default.json](../../spulse/layouts/default.json): *Debugger* (step bar, `controls`, graph, socket explorer, breakpoints) and *Profiler* (summary, graph, top). No widget names a source: they bind by themselves, so the page is the same for every chain. Without a layout file the pages show it (the generated layout, `auto_layout`, is gone).
- New widget `controls` ([controls.js](../../spulse/static/widgets/controls.js)): every control and quantity the script declared, each in the widget that suits it (gauge, tile, slider, toggle, button), quantities first.
- Removed: the 11 layouts of `examples/layouts/` (ADSB dashboard and debug, monitor, turbo...). The seven that tests need are now fixtures in `tests/layouts/`. Examples keep only chains: `signals.py`, `turbo.py`, `adsb_dashboard_demo.py`, `monitor_*.py`, `debug_quickstart.py`.
- Tests: [test_layout.py](../../tests/test_layout.py) (tabs, the package page names no chain), [test_layout_usage.py](../../tests/test_layout_usage.py), [test_adsb_dashboard.py](../../tests/test_adsb_dashboard.py) (the ADSB chain in the two tabs, the threshold slider found in `controls`).

**Verified**: layout, CLI and monitor tests; the two ADSB tests on the real chain; in Chrome on the turbo sequence the two tabs (graph, explorer, controls message, summary, top) and the switch with `#profiler`.

**How to check**: `.venv314/bin/python examples/turbo.py --debug`, open `http://127.0.0.1:8050/`: Debugger and Profiler tabs; `http://127.0.0.1:8050/#profiler` opens the second. With the ADSB chain (`PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py`) the *Controls* widget shows the gain, the threshold and the simulated quantities. Tests: `.venv/bin/python -m pytest`.

## Step 3 · The settings file

- [settings.py](../../spulse/settings.py): the options that are not widget properties (`server.*`, `launch.*`, `page.theme`: the list `OPTIONS`), the layers (defaults of the schema < `~/.config/spulse/settings.json` < `.spulse/settings.json` next to the script < the arguments of the code), the check (types, enums, bounds, unknown keys) and the writing of the project file (merged, atomic, with `$schema`). `SequenceMonitor` and `SPUlse` read them for every argument left out.
- [settings.schema.json](../../spulse/schemas/settings.schema.json) and [settings.md](../guide/settings.md): the list of the 95 options, **generated** by [gen_settings_schema.py](../../scripts/gen_settings_schema.py) (the properties of the widgets are read from their manifests in Chrome; `--check` fails when they are out of date, a test runs it).
- `GET /api/settings` (what is in force, the layer of each value, the problems of the files), `POST /api/settings` (`{"set": {...}, "unset": [...]}`, local pages only, writes the project file). The page reads them at load: `<widget>.<prop>` is the default of that property, under what the layout says; `page.theme` colors the page.
- The gear of a widget has a **Save as default** button: the properties set on the widget are written as the default of every widget of its type.
- `spulse check` reads the widgets of every tab.
- Tests: [test_settings.py](../../tests/test_settings.py) (9: schema, layers, bad files, check, save, monitor and `SPUlse`, API, generated list up to date), one more in `test_cli.py`.

**Verified**: in Chrome, a project file with `graph.direction: "TB"` and `page.theme: "dark"` turns the graph vertical and the page dark; **Save as default** on a graph set to `TB` without structures writes `graph.direction` and `graph.structures` to the project file; set with nothing to save, it says so.

**Not verified**: the user file on another machine (tests isolate it with `$SPULSE_USER_SETTINGS`); changing a server option live (they apply at start); settings from the `spulse demo` command (it goes through `SPUlse`, so it reads them, not tried).

**How to check**: `mkdir -p examples/.spulse && echo '{"graph.direction": "TB", "page.theme": "dark"}' > examples/.spulse/settings.json`, then `.venv/bin/python examples/signals.py` (the file sits next to the script) and open `http://127.0.0.1:8050/`: the graph is vertical and the page dark. `curl localhost:8050/api/settings` shows each value and its layer. Edit the file in an editor with `"$schema"` to see the completion. Regenerate the list: `.venv/bin/python scripts/gen_settings_schema.py`. Tests: `.venv/bin/python -m pytest`.

## Step 4 · Moving and resizing widgets (17 November 2026)

- [arrange.js](../../spulse/static/sdk/arrange.js): the logic without DOM (clamp to the grid, widgets in the way pushed down, pointer movement to cells). [engine.js](../../spulse/static/sdk/engine.js) adds a grip (move) and a corner (resize) to every widget, with pointer capture, a live preview and Escape to cancel; the change sets the unsaved-changes dot and goes to the file with *Save layout*.
- Tests: [arrange_test.mjs](../../tests/js/arrange_test.mjs), run by [test_js.py](../../tests/test_js.py).

**Verified**: the logic tests. **Not verified**: the gesture in a browser (touch screens included), a drag while the layout file is reloaded.

**How to check**: `.venv314/bin/python examples/turbo.py --debug`, open `http://127.0.0.1:8050/` and reload; hover the graph: drag the ⠿ at its top left or the corner at its bottom right; the explorer moves down out of the way. Escape during the drag cancels. The status line shows `layout ... •`; the gear → *Save layout* keeps it. Tests: `.venv314/bin/python -m pytest tests/test_js.py`.

## Step 5 · Socket list and explorer as two widgets (17 November 2026)

- New widget `socket-list` ([socket-list.js](../../spulse/static/widgets/socket-list.js)): the list of sockets. `socket-explorer` gets `list` (default true, so existing layouts do not change); the package page uses `socket-list` + `socket-explorer` with `list: false`, so the two can be resized and moved apart. The list code is shared (`renderSocketList`). The standalone list has no "read as" description (it lives in the explorer's properties).
- Tests: `test_socket_list_and_explorer_are_two_widgets` ([test_explorer_ui.py](../../tests/test_explorer_ui.py), layout [explorer-split.json](../../tests/layouts/explorer-split.json)); the quickstart and ADSB page tests follow the new widget list. The settings list is regenerated.

**Verified**: the tests above, with Chrome (37 passed). **How to check**: restart `.venv314/bin/python examples/turbo.py --debug` and open `http://127.0.0.1:8050/`: under the graph, *Socket list* and *Socket explorer* are two frames; click a row of the list, the explorer shows its values; drag or resize either one.

## Step 6 · Borders and neighbours that adapt (17 November 2026)

- [arrange.js](../../spulse/static/sdk/arrange.js): `borders` (where widgets end on one side and start on the other, grouped along the whole column), `moveBorder` (the ones before grow, the ones after shrink and follow, one cell minimum), `resizeCorner` (the height is taken from / given to the widgets right below; the width still pushes). [engine.js](../../spulse/static/sdk/engine.js) draws a strip in each gap (`drawBorders`) and runs every gesture through one function.
- Tests: [arrange_test.mjs](../../tests/js/arrange_test.mjs) and `test_borders_resize_the_widgets_on_both_sides` ([test_explorer_ui.py](../../tests/test_explorer_ui.py), synthetic pointer events in Chrome).

**Not verified**: with a real mouse, with touch, and a layout whose widgets do not touch along a common line (then there is no strip: use the corner).

**How to check**: reload `http://127.0.0.1:8050/`; move the pointer to the gap between the socket list and the explorer: a strip appears (up/down cursor); drag it, both frames follow. Drag the gap between the graph and the right column: the three right-hand widgets all change width. Drag the corner of the list: the explorer under it gives or takes rows. Tests: `.venv314/bin/python -m pytest tests/test_js.py tests/test_explorer_ui.py`.

## Step 7 · Compose your own page (17 November 2026)

- Tab bar actions in [engine.js](../../spulse/static/sdk/engine.js): **+ Widget** (menu of the widget types that start without a source of their own; `newEntry` in [usage-logic.js](../../spulse/static/sdk/usage-logic.js) places it under everything), **✕** on every widget, **Reset** (reloads the saved layout), **Save**; the last two follow the unsaved-changes state. The tab bar now shows for every layout, with or without tabs.
- Tests: three more in `usage_test.mjs`, and `test_the_user_composes_the_page_add_remove_reset` ([test_explorer_ui.py](../../tests/test_explorer_ui.py)).

**Not verified**: adding every type of the menu one by one (a widget that needs a particular source shows its error in its frame), a read-only layout file (Save reports the refusal).

**How to check**: reload `http://127.0.0.1:8050/`; **+ Widget** → *Breakpoints*: it appears under the page; ✕ on another widget; the status line shows `•`; **Reset** puts the saved page back; **Save** keeps the new one (created next to the script). Tests: `.venv314/bin/python -m pytest tests/test_js.py tests/test_explorer_ui.py`.

## Step 8 · A graph without a toolbar, a scrolling top (17 November 2026)

- The `graph` widget has no toolbar any more: **mode**, **aggregate**, **direction**, **structures** and the new **sockets** (names on the links) are in its gear. The figures it showed (state, number of boxes and tasks, probe cost, rates, the legend of the colors) stay, small, at the bottom left of the graph; search and **Fit** are two small tools at the bottom right. The classic pages (`/graph`) keep their bar ([spulse.js](../../spulse/static/spulse.js), option `toolbar: false`).
- The `top` widget scrolls when its table is taller than the frame ([top.js](../../spulse/static/widgets/top.js)).
- The ✕ of a widget is a `role="button"` element, not a `<button>`: it comes first in the page and `spulse-toggle button` selectors found it.
- Tests: `test_top_scrolls_instead_of_cutting_its_tasks` (layout [top-small.json](../../tests/layouts/top-small.json)); the settings list is regenerated.

**How to check**: reload `http://127.0.0.1:8050/`: the graph has no banner; gear → Mode, Direction, Sockets... apply at once; in the Profiler tab, shrink the top widget (corner): its body scrolls. Tests: `.venv314/bin/python -m pytest tests/test_browser.py tests/test_explorer_ui.py`.

## Step 9 · The sequence control as a debug toolbar (17 November 2026)

- [sequence-control.js](../../spulse/static/widgets/sequence-control.js): one compact toolbar in the manner of VS Code (flat blue icons for run / pause and the steps, green restart, red stop, then help), no text in the widget: the position (frame, next task, ran task) and the stepper's notes are the tooltip of the state (`data-pos`, `data-note`), a real error of the stepper shows in the frame. The help button is one of the toolbar buttons.
- New property `floating` (default false; true on the package page): the widget floats over the graph (top centre), out of the grid, dragged by its handle, place remembered in the browser. [engine.js](../../spulse/static/sdk/engine.js) leaves floating widgets out of the arranging and the borders, and pinning it again (gear) puts it in its cells, pushing the rest down. [layout.py](../../spulse/layout.py) lets a floating widget overlap.
- Tests: `test_the_sequence_control_floats_and_is_dragged_by_its_handle`, `test_a_floating_widget_is_not_a_cell_of_the_grid`; the debug and breakpoint tests read the position from `data-pos` now.

**Not verified**: the drag with a real mouse; a window resized smaller than the toolbar. The Profiler tab has no control (the toolbar belongs to the Debugger tab).

**How to check**: reload `http://127.0.0.1:8050/`: the toolbar floats at the top; drag ⠿; hover the state for the position; gear → *floating* off puts it back in the grid. Tests: `.venv314/bin/python -m pytest tests/test_layout.py tests/test_explorer_ui.py tests/test_debug_ui.py`.

## Step 10 · A foldable column on the left (17 November 2026)

- Format ([layout.md](../guide/layout.md#a-side-column)): `side` (title, width, collapsed) on the page or a tab, and `region: "side"` on the widgets that live in it. They stay in the one `widgets` list, so `spulse check`, the probes and every reader of the layout are unchanged. [layout.py](../../spulse/layout.py) and the schema check it (own grid of one column, own overlaps).
- [engine.js](../../spulse/static/sdk/engine.js): two grids (the page and the column), the fold button and the rail, the sizer; moving, resizing and borders work in the region of the widget; the state of the column is saved with the layout. The package page's Debugger tab now has the socket list, the explorer and the breakpoints in the column, the graph on the rest.
- Tests: `test_widgets_in_a_foldable_column_on_the_left` (layout [side.json](../../tests/layouts/side.json)), `test_the_side_column_has_its_own_grid`, and the save of the column state in `usage_test.mjs`.

**Not verified**: dragging a widget from the column to the grid (not offered); a very narrow window; the column with a layout of several tabs saved from both tabs.

**How to check**: restart `.venv314/bin/python examples/turbo.py --debug` and open `http://127.0.0.1:8050/`: the Debugger column is on the left; **‹** folds it, **›** shows it; drag its right edge. Tests: `.venv314/bin/python -m pytest tests/test_layout.py tests/test_js.py tests/test_explorer_ui.py`.

## Step 11 · Two columns, a toolbar-free page, a shared control (17 November 2026)

- **Two side columns** ([layout.md](../guide/layout.md#side-columns)): `side` (left) and `right`, `region: "right"`; the engine builds each column with one factory (fold, rail, sizer); dragging the edge to nothing, or a double click, folds it. The Debugger tab: Breakpoints on the left, *Sockets* and *Variables* on the right, the graph in the middle.
- **No toolbar**: the *+ Widget / Reset / Save* buttons are gone; a right click on the background of the page opens the same actions.
- **The controls widget is not built when it would be empty** (nothing declared by the script), and what is under it moves up; it comes back where it was at Save.
- **The sequence control is on every tab**, the same widget when you switch (a floating widget declared on one tab is lent to the others, saved back in its own tab); it recentres on the graph of the tab on show.
- **`top`**: `columns` (checks in the gear, or a right click on a header) and `widths` (drag the edge of a header); fixed layout, names that do not fit end with "…" and have a tooltip; by default the columns share the width of the widget.
- Tests: `test_the_sequence_control_is_the_same_widget_on_every_tab`, `test_top_columns_are_chosen_resized_and_truncated`, the composition test through the menu, and `usage_test.mjs` (columns, parked widgets, lent widgets).

**Not verified**: dragging with a real mouse; a layout with several tabs saved after editing the lent widget in each; touch.

**How to check**: restart `.venv314/bin/python examples/turbo.py --debug` (delete `examples/turbo.layout.json` if it exists): Breakpoints on the left, data on the right, drag an edge to the window's edge to hide a column; the control bar is on both tabs and stays the same when you switch; right-click the background for the menu; in Profiler, right-click a header of the table to choose its columns and drag the edge of a header to resize. Tests: `.venv314/bin/python -m pytest tests/test_layout.py tests/test_js.py tests/test_explorer_ui.py`.

## Step 12 · A page that does not scroll, lighter tables, a slimmer explorer bar (17 November 2026)

- **The page fits the window** (`grid.fit`, true by default, [layout.md](../guide/layout.md)): [engine.js](../../spulse/static/sdk/engine.js) gives the page the height of the window, the rows of each region (the grid and each side column) stretch to fill it, and a widget that holds a table scrolls inside its frame. `fit: false` brings back rows of `rowHeight` pixels and a page that scrolls. Three test layouts (borders, column, small top) use `fit: false`: they test pixel heights.
- **Socket list**: the columns share the width of the widget by default (the task column is narrower, all columns show); drag the edge of a header to resize (`widths`, kept for Save), names that do not fit end with "…" and have a tooltip. The explorer's own list has the same (`widths`).
- **Socket explorer**: the bar keeps what depends on the socket (Complex, Shape, Fill, Show for a complex socket, Copy); the **plot** and the **copy format** are in the gear.
- **turbo.py** in two parts: the sequence in StreamPU alone, then `SPUlse(sequence)`; probes with `spulse.probe_all()` before building ([smooth-usage.md](smooth-usage.md)).
- Tests: `test_the_page_fits_the_window_and_does_not_scroll`, `test_socket_list_columns_fit_and_are_resized`; the ADSB page test follows the new order of widgets and the lent sequence control.

**Not verified**: a window shorter than the rows can shrink to (14 px each: the region then scrolls); `fit: false` on the package page.

**How to check**: `.venv314/bin/python examples/turbo.py --debug`, open `http://127.0.0.1:8050/` and resize the window: no scroll bar on the page, the graph and the columns follow; the tables scroll inside their widgets. Tests: `.venv314/bin/python -m pytest tests`.
