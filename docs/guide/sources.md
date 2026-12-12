# Typed sources

A widget subscribes to a source, never directly to StreamPU. A source has an identifier, a type, metadata and a last value. Implementation: [spulse/sources.py](https://github.com/rtajan/spulse/blob/main/spulse/sources.py).

| Identifier | Type | Value | Declared by |
| --- | --- | --- | --- |
| `graph` | `graph` | task graph (same content as `/api/graph`), published once | automatic |
| `task_stats` | `task_stats` | last sample (same content as `/api/stats`, controls included); for a pipeline, `buffers` (`[{stages, size, level}]`), and for each task that has producers `stopped`, `stopped_per_sec`, `stopped_ratio` (see [Flow of a pipeline](widgets.md#flow-of-a-pipeline)) | automatic, every period |
| `control:<name>` | `control` | current value of the control; metadata: `label`, `unit`, `min`, `max`, `step`, `live`, `hint` | `add_control` |
| `control:sequence`, `control:sequence_reset` | `control` | sequence state (0 stopped, 1 running, 2 paused) and reset action | `add_run_control` |
| `tap:<name>` | `vector` or `complex_vector` | a frame copied from a socket (binary, see [protocol](protocol.md)); metadata: `name`, `every`, `fps`, `dtype`, `elmts`, `frame_elmts` | `monitor.add_tap(spulse.tap(...))`, see [taps](taps.md) |
| `state:debug` | `state` | step-by-step position: `paused`, `can_step`, `frame`, `last`, `next`, `mid_frame`, `selected`, `sockets`, `error`; metadata `tasks` (id, name, module) | `add_run_control` (debug mode) |
| `debug:socket`, `debug:socket_iq` | `vector`, `complex_vector` | the inspected socket of the task that has just run, as values and as I/Q pairs | `add_run_control` (debug mode) |
| `control:debug_step`, `debug_count`, `debug_task`, `debug_socket` | `control` | stepping commands, see [debug.md](debug.md) | `add_run_control` (debug mode) |
| `records:log` | `records` | the last lines of the log, `{lines: [{t, level, text}], total}` (`level`: `info`, `warn`, `error`); the script adds its own with `monitor.log("text", level)` (or `pulse.log(...)`), SPUlse adds the layout reloaded or refused and the sequence started, paused or stopped. Always declared | automatic |
| `records:<name>` | `records` | a table of objects updated by key, `{key, columns, rows: [{key, first, t, n, fields}], total, time}`; metadata: `label`, `kind` (`table`), `key`, `columns` | `pulse.table(...)` or `monitor.add_table(spulse.Table(...))`, see [widgets](widgets.md#objects-updated-by-key-table-and-map) |
| `scalar:<name>` | `scalar` | rate in events per second; metadata: `label`, `unit` | `add_rate` |
| `scalar:<name>` | `scalar` | a quantity read every period; metadata: `label`, `unit`, `min`, `max` | `add_scalar` |
| `scalar:fifo.<module>` | `scalar` | FIFO level of an isolated module (a threaded module with `fifo_level`); `min` 0, `max` capacity | automatic |

The `state` type is a current structured value (the last one overwrites the previous one), as opposed to `scalar`, a number. The `records` type is a list of rows that is published whole each time (the log keeps its last 500 lines), so a slow client still gets the complete list.

## Declaring a quantity

```python
monitor.add_scalar("snr", lambda: receiver.snr, label="SNR", unit="dB", min=-10, max=40)
```
`read()` runs on the sampling thread, once per period: it must be short and not block. An exception is reported on standard output and does not stop the Monitor. Declare before `start()`.

## Listing the sources

- HTTP: `GET /api/sources`.
- WebSocket: `sources` field of the `hello` message (see the [protocol](protocol.md)).

## Publishing from Python

`monitor.sources` is a `SourceRegistry`:

```python
monitor.sources.add("scalar:snr", "scalar", label="SNR", unit="dB")
monitor.sources.publish("scalar:snr", 12.3)     # from any thread
```
`publish` must stay brief: subscribers are notified from the calling thread. Do not call it from the sequence thread without having measured it ("no hidden overhead" rule).
