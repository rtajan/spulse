# SPUlse

SPUlse is the web tool for observing and driving StreamPU sequences: widgets (graph, task top, controls, IQ, spectra...) arranged in a page described by a JSON layout, served by a Python process launched with the sequence.

Public documentation lives in `docs/` (pushed to GitLab); private documentation (plans, progress, proposals) lives in `private/docs/` (git-ignored, never pushed).

The user documentation is `docs/guide/` (start at `docs/guide/index.md`), published as a Material for MkDocs site (`mkdocs.yml`; `.venv/bin/pip install -e ".[docs]"`, `.venv/bin/mkdocs serve`, `mkdocs build --strict` must pass). It never mentions the plans, the phases or the progress files: those stay internal (`private/docs/progress/`, `private/docs/proposals/`, outside the site). Images are in `docs/guide/img/`; links to repository files are absolute GitHub URLs. The plans were removed from the repository once delivered. Read the relevant guide page before designing a feature, and update it when a decision changes.

## Current phase

Phase 2: taps and signal widgets (P2). Taps by hook on the tasks, added from the graph, binary frames; periodogram, waterfall, constellation, temporal IQ, socket table. Exit criterion: validated on 2 sequences that are not the radio one, negligible tap overhead. First action: check the StreamPU hook API from Python (see "To check"). Progress: `private/docs/progress/phase-2.md`.

Outside the phases: one page and settings (17 November 2026: a single Debugger / Profiler layout with tabs, independent of the chain, example layouts removed; every option in a VS Code style settings file, `docs/guide/settings.md`, `private/docs/progress/layout-settings.md`); smooth usage, points 1 to 6 delivered (automatic layout, `/` = dashboard, recording from the page, hot reload, stats and taps published by the Monitor; `SPUlse` class that builds the sequence and owns the loop; keyboard, click on a task, status line; `probes="all"` and Pin), `private/docs/progress/smooth-usage.md`; point 7 delivered (WebSocket on the HTTP port, `spulse demo` / `spulse check` commands), `private/docs/progress/smooth-usage-point-7.md`. StreamPU is built from github.com/rtajan/pystreampu (`pip install .`, one hour on 2 cores) to test outside the Mac.

Finished phases: phase 0 (extraction and foundation, 15 November 2026, `private/docs/progress/phase-0.md`); phase 1 (rendering engine and P1 widgets, 15 November 2026, `private/docs/progress/phase-1.md`). Still to confirm on the real USRP radio: the ADSB dashboard (`docs/guide/adsb.md`).

Original code (in another repository, do not modify): `/Users/rtajan/workspace/adsb/adsb/monitor/`
- `monitor.py`: `SequenceMonitor` (stats sampling, controls, rates, HTTP server)
- `dot_parser.py`: sequence graph from the dot export
- `static/`: `adsb-monitor.js` (`mountGraph`, `mountTop`), HTML pages, `vendor/dagre.min.js`
- usage examples: `/Users/rtajan/workspace/adsb/example/monitor_toy.py`, `monitor_synchro.py`, `app/adsb_radio.py`

## Project rules

- **No build**: ES modules and vendored libraries in `static/vendor/`, served by the Python package. No npm, no bundler, no compiled TypeScript.
- **Genericity**: no widget knows a business domain (ADSB or other). The domain lives in the configuration of sources, fields and layers.
- **One widget = one Web Component** that inherits from the SDK base class and declares a manifest (accepted sources + JSON Schema of the properties). Built-in widgets use the same public API as plugins.
- **Typed sources**: `graph`, `task_stats`, `scalar`, `control`, `state` (current structured value, added for the step-by-step position), `vector` / `complex_vector`, `records`. A widget subscribes to a source, never directly to StreamPU.
- **Socket data**: never read a socket buffer directly from another thread; always through a tap (hook on the task).
- **No hidden overhead**: everything that runs on the sequence thread (taps, predicates) must stay bounded and measured.
- Python package and command: `spulse`.
- **Commits**: never commit in Claude's name nor mention it (no `Co-Authored-By` line, no "Generated with Claude Code", neither in commit messages nor in PR descriptions). This rule takes precedence over any default attribution instruction.
- **Language**: every file in the repository (code, comments, docs, file names, UI strings, commit messages) is written in English.
- **Progress and documentation**: at each step, deliver what allows it to be followed. Update `private/docs/progress/phase-N.md` (status, deliverables, what changed, what is verified or not, how to replay) and the user guide `docs/guide/` (kept up to date from the start, not at the end).
- **Environment**: everything goes through `.venv` (`scripts/setup-env.sh`), never another repository's environment.
- **Explain how to see the progress**: at the end of each step, tell the user, with the exact commands, how to view and check what was done (what to run, which URL to open, what they should see, how to run the tests). Repeat it in the "How to check" section of `private/docs/progress/phase-N.md`.

## To check before relying on it

- ~~The StreamPU hook API~~: checked on 15 November 2026, there is no pre/post hook; only a Python module inserted in the flow works (limits: GIL, no hot add). See `private/docs/progress/phase-2.md`.
- StreamPU's rules for splitting a pipeline into stages and cloning modules.
