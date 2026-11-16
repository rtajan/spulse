# SPUlse

Observe and drive a StreamPU sequence from the browser: task graph, duration top, sliders on parameters, signals (IQ, spectrum, constellation) and step-by-step execution, on a page described by a JSON layout.

## Getting started

```
python3.13 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # StreamPU must be in the same environment
.venv/bin/spulse demo                                             # two demonstration signals, page opens by itself
```

Everything goes through a single port (8050): remotely, a tunnel is enough (`ssh -L 8050:127.0.0.1:8050 machine`). `spulse check my_layout.json` validates a layout.

In your script, once the modules are created and linked:

```python
import spulse
pulse = spulse.SPUlse()                                # builds the sequence from the script's tasks
pulse.add_control("gain", 40, 0, 60, unit="dB", on_change=set_gain)
pulse.run(n=100)                                       # http://127.0.0.1:8050/ ; Ctrl-C to quit
```

The page is generated from what you declare. It pauses and steps (Space, →), and, with `SPUlse(probes="all")`, every socket of the graph can be observed with a click (cost shown in the graph). Adjust the widgets with their gear, pin a probe ("Pin"), then **Save layout**: the page is saved to `<script>.layout.json`, picked up at the next launch and reloaded as soon as you edit the file.

For an already built sequence and a loop of your own: `spulse.SequenceMonitor(seq)`, see [getting started](docs/guide/getting-started.md).

## Going further

- [Getting started](docs/guide/getting-started.md): installation, parameters, controls, pause and stop
- [Taps](docs/guide/taps.md): display a socket's signal
- [Debug mode](docs/guide/debug.md): run task by task and read the sockets
- [Layout format](docs/guide/layout.md) and [widgets](docs/guide/widgets.md)
- [The complete guide](docs/guide/README.md), the [plan](docs/plan-spulse.md)
