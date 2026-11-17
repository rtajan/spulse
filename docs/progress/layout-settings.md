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
