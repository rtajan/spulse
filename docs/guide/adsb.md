# The ADSB dashboard

The ADSB receiver has no page of its own: it uses the page of the package ([default.json](../../spulse/layouts/default.json), a Debugger tab and a Profiler tab), which names no chain. The *Controls* widget lists what the script declares (the detection threshold, the gain, the quantities); nothing ADSB is in the widgets' code. The domain lives only in the source identifiers and the labels declared on the Python side.

| Widget | Source | Declared by (`app/adsb_radio.py`) |
| --- | --- | --- |
| `kpi` "Detected frames" | `scalar:detected` | `monitor.add_rate("detected", crc.check, ...)` |
| `kpi` "CRC OK frames" | `scalar:crc_ok` | `monitor.add_rate("crc_ok", sink.send, ...)` |
| `gauge` radio FIFO | `scalar:fifo.radio_usrp` | automatic: isolated module that has a `fifo_level` |
| `slider` "RX gain" | `control:gain` | `monitor.add_control("gain", ...)` |
| `slider` "Detection threshold" | `control:threshold` | `monitor.add_control("threshold", ...)` |
| `slider` "F" | `control:F` | `monitor.add_control("F", ..., live=False)` |
| `graph`, `top` | `graph`, `task_stats` | automatic |

The gauge thresholds (`warn` 40, `alarm` 56) assume a 64-frame FIFO: adapt them to your radio's `fifo_capacity`. The name `radio_usrp` is that of the `Radio_USRP` module (seen in `adsb_radio.dot`); if the module name changes, the identifier changes with it (`scalar:fifo.<module name>`).

## Trying it without a radio

```
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/adsb_dashboard_demo.py
```
then `http://127.0.0.1:8050/dashboard`. The script ([adsb_dashboard_demo.py](../../examples/adsb_dashboard_demo.py)) uses the real frame synchronization chain (that of `example/monitor_synchro.py`) and the same declarations as `adsb_radio.py`.

- **Real**: the graph (17 boxes, 44 tasks), the top, the durations, the "Detection threshold" slider (which sets `frame_sync.threshold`).
- **Simulated**, for lack of a USRP radio: the gain, the FIFO, the detected frames and those with a correct CRC, the effect of "F". The labels add "(simulated)".

## Using it with the real radio

In `app/adsb_radio.py`, two changes (the ADSB repository is not modified by SPUlse):

```python
import spulse
...
monitor = spulse.SequenceMonitor(seq, period=1.0, port=8050)
```
instead of `adsb.SequenceMonitor(...)`, and SPUlse installed in the same environment (`pip install -e /Users/rtajan/workspace/spulse`). The rest (`add_rate`, `add_control`, `start`) does not change. The page is then at `http://127.0.0.1:8050/dashboard`; `/graph` and `/top` remain available.

## Limit: no sequence control in this dashboard

`app/adsb_radio.py` runs the sequence through `adsb.SequenceRunner`, which calls `sequence.exec()` until the end: the loop does not go through `run.gate()`, so the `sequence-control` widget would have no effect and is not in the layout. To have it, `SequenceRunner` (in the ADSB repository) would have to run the sequence in batches with `gate()`; or wait for the mode where SPUlse owns the loop (phase 3).
