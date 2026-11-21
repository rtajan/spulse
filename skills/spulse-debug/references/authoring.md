# Writing the script for SPUlse: sliders, taps, a saved page

Read this when the user wants more than debugging: a slider that changes a parameter while the sequence runs, a signal shown next to a task, a page layout saved with the script, or the script run on its own with SPUlse's loop. For debugging alone, none of it is needed: `spulse run --auto script.py` (what `start` does) debugs a script with **no SPUlse line in it**.

Pages of the guide, each with the full options: [Python API](https://github.com/rtajan/spulse/blob/main/docs/guide/getting-started.md), [debug mode](https://github.com/rtajan/spulse/blob/main/docs/guide/debug.md), [taps](https://github.com/rtajan/spulse/blob/main/docs/guide/taps.md), [layout](https://github.com/rtajan/spulse/blob/main/docs/guide/layout.md), [settings](https://github.com/rtajan/spulse/blob/main/docs/guide/settings.md). Read the one you need rather than guessing an option.

## The shape of a script

```python
import streampu as spu
import spulse

# ... create the modules and link them as usual, without building the Sequence ...

pulse = spulse.SPUlse()                                    # builds the sequence from the tasks, owns the loop
pulse.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)   # a slider; on_change(value) runs on the HTTP thread
spulse.tap(y, "iq", complex=True)                          # a signal observed on an output socket (before the sequence is built)
pulse.run(n=100)                                           # 100 frames per batch; Ctrl-C to quit
```

- `SPUlse` builds the sequence itself unless one is given; declare taps **before** it is built (StreamPU has no hook on tasks: a tap is a small task inserted in the sequence).
- `n` is the number of frames per batch, not the number of frames to run: `run` goes on until Ctrl-C.
- `pulse.run(...)` opens the page by itself from a terminal; `spulse run` (and the `start` tool) never opens a browser.
- For a throw-away debug session of a script written without SPUlse: `spulse.debug()` as the last line, or no line at all with `spulse run --auto`.

## Sliders and buttons

`add_control(name, value, min, max, step=1, label=None, unit="", on_change=None, live=True, hint="", momentary=False)`. `on_change(value)` is called from the HTTP thread, with the value clamped to `[min, max]` and aligned on `step`. `live=False` sends the value only when the slider is released (for a change that is costly to apply). For an action rather than a setting, `momentary=True`: `on_change` is called on every request, even with the same value, and the control rests at `min`.

## Taps and probes

A tap copies one output socket so that a widget can display it (`vector` or `complex_vector`). `spulse.tap(socket, name, every=1, max_elmts=4096, complex=False, fps=20)`; `complex=True` reads interleaved I, Q, I, Q. A tap only copies while a page watches it and costs about 2 µs per copied frame, so it is cheap to leave in.

To observe any socket without planning: `SPUlse(probes="all")` places an inactive probe on every output socket (`spulse run --auto` and `start` do it). That is what lets `inspect` read any socket.

## A saved page

Run the script, adjust the widgets with their gear, press **Save layout** in the page: it writes `<script>.layout.json` next to the script, picked up at the next launch (hot reload while it runs). Options of the whole tool go in `.spulse/settings.json`. Check a layout file without running anything:

```
spulse check my_layout.json        # exit code 1 if it has an error; unknown widget types are warnings (a plugin?)
```

## Composing a page by hand

Write `<script>.layout.json` next to the script (the page reloads it when it is saved). Do not guess the widgets: ask.

```
spulse ctl start script.py          # the sources the script declares exist once it runs
spulse ctl sources                  # control:gain, scalar:snr, tap:tone... with bounds, unit, dtype
spulse widgets                      # one line per widget
spulse widgets kpi                  # its sources ("source" or "sources": {role: id}), its props with type and range, its size
spulse check script.layout.json --live
```

With the MCP tools: `sources`, `widgets` (with `type`), `check_layout`.

The grid has 12 columns by default; `x + w` must not pass it and widgets must not overlap. Leave `source` out when the script declares a single source of the type the widget takes (the automatic taps and the `debug:*` sources do not count once the script declares a tap of its own). `check --live` reports an unknown source, a choice left open between several, a property the widget does not have: fix what it names and run it again until it says `ok`. `pulse.log("text", "warn")` adds a line to the `log` widget. Read the guide page on [layouts](https://github.com/rtajan/spulse/blob/main/docs/guide/layout.md) for tabs and side columns.

## Gotchas

- Stepping and breakpoints need a single thread (`n_threads=1`, the default).
- A script that builds its sequence inside `with spu.sequence() as seq:` is handled by `spulse run --auto` too.
- The control flow blocks (`spu.For`, `While`, `If`/`Elif`/`Else`, `Switch`) need a StreamPU that has them: see [control flow](https://github.com/rtajan/spulse/blob/main/docs/guide/control-flow.md).
