# Proposal: smoother usage

*Proposal of 15 November 2026. **User decisions: points 1 to 3, 4 to 6, then 7**; all delivered, see [progress](../progress/smooth-usage.md) and [point 7](../progress/smooth-usage-point-7.md).*

## The finding

The examples and guides were read as someone discovering the tool. What slows things down:

- **The script carries a lot of plumbing.** `signals.py` is about a hundred lines, half of them to make the tool run: `spu._context_manager._opened_contexts[0]._firsts` (private API), the `stats = True` / `reset()` loop, `add_tap` after `spulse.tap`, the thread, `gate()` / `run.exec`, the `try/finally`, and a layout path rebuilt with `rsplit("/spulse/")`.
- **You have to plan what you will observe.** Without a hook in StreamPU, a tap is declared before the sequence.
- **`/` showed the old home page** ("Sequence monitor", links to `graph` and `top`), with no link to `/dashboard`.
- **The gear's settings were lost on reload**: each value had to be copied by hand into the JSON, then the script relaunched.
- **Stepping depends on the user's loop** (`run.exec`): it does not yet work with the ADSB `SequenceRunner`.
- **Two ports** (HTTP and WebSocket): remotely, two ports to open or two SSH tunnels.
- **The README was empty.**

## The points

| # | What | Effort | Status |
| --- | --- | --- | --- |
| 1 | README; `/` serves the dashboard; layout generated from the declared sources | small | delivered |
| 2 | Tap in a single call; statistics enabled by SPUlse; layout given by name | small | delivered |
| 3 | Save from the gear; hot reload of the layout file | small to medium | delivered |
| 4 | `pulse.run()` handles the loop (pause, stepping, Ctrl-C, opening the browser); SPUlse builds the sequence; `SPUlse` class | medium | delivered |
| 5 | Keyboard shortcuts for stepping; click on a graph task to the inspector; status line | small | delivered |
| 6 | `probes="all"`: an inactive tap on every output socket (overhead shown); pin a probe panel in the layout | medium | delivered, optional; ADSB measurement to do |
| 7 | A single port (WebSocket on the HTTP port); `spulse demo` / `spulse check` command | medium | delivered |

### What point 4 aims for

```python
pulse = spulse.SPUlse(layout="signal")        # sequence built from the open tasks
pulse.tap(tone, "tone", complex=True)         # in any order: the sequence is built at run()
pulse.add_control("gain", 40, 0, 60, on_change=set_gain)
pulse.run(n=20, sleep=0.02)                   # loop, pause and stepping, Ctrl-C; prints the URL
```

It settles question 1 of the [debug proposal](step-by-step-debug-mode.md): SPUlse owns the loop, stepping always works; `gate()` / `run.exec` remain for whoever writes their own loop (ADSB and its `SequenceRunner`).

### What to measure before point 6

On the ADSB chain (44 tasks), one tap per output socket means a few dozen Python codelets per frame, each taking the GIL. To be measured with `scripts/measure_refresh.py` before making it a default; the option would stay explicit.

## What was done (points 1 to 3)

See the [progress](../progress/smooth-usage.md) for details, tests and verification. In short, a script can shrink to:

```python
seq = spu.Sequence(...)
monitor = spulse.SequenceMonitor(seq)       # stats enabled, taps published, automatic layout
monitor.add_control("gain", 40, 0, 60, on_change=set_gain)
monitor.start()                             # http://127.0.0.1:8050/
```

and the page is adjusted from the gear then saved to `<script>.layout.json`, reloaded at the next launch.
