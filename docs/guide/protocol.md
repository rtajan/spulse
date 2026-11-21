# WebSocket protocol (version 1)

The WebSocket shares the HTTP port (8050 by default): the page opens it on `ws://<its address>/ws`; `ws_port=<port>` puts it on a port of its own (see [remote access](remote-access.md)). `GET /api/info` gives `{"protocol": 1, "ws_port": ..., "ws_same_port": ...}` (`ws_port` is `null` if the WebSocket is unavailable: the pages then poll the HTTP API).

Text messages are JSON, one object per frame, with an `op` field.

## Server to client

| `op` | Fields | When |
| --- | --- | --- |
| `hello` | `protocol`, `sources` (list of descriptions), `graph_id` | on connection |
| `data` | `source`, `seq`, `data` | value of a subscribed source |
| `ack` | `id`, `ok`, `value`?, `error`? | reply to `subscribe`, `unsubscribe`, `set` |
| `error` | `id`?, `error` | invalid request or unknown source |

- `seq` counts the values published by the source since startup.
- On subscription, the last known value is sent right away (if there is one).
- **Coalesced values**: a slow client only receives the last value of each source, never a growing backlog. The current sources are states, and a `records` source (the log) publishes its whole list each time, so coalescing loses nothing.

## Client to server

| `op` | Fields | Effect |
| --- | --- | --- |
| `subscribe` | `sources: [id...]`, `id`? | subscription; error if a source is unknown |
| `unsubscribe` | `sources: [id...]`, `id`? | end of subscription |
| `rate` | `source`, `period` (seconds, from 0 to 3600), `id`? | do not send this client more than one value of the source per period; the last value waits its turn, a more recent one replaces it (never a stale value); `0` removes the limit; cleared by `unsubscribe` |
| `set` | `source: "control:<name>"`, `value`, `id`? | changes a control; `ack.value` is the value actually applied (clamped and aligned on `step`) |

`id` is optional and returned as is in the reply, to match request and reply. A boolean value is refused for a control.

## Binary frames

Sources of type `vector` and `complex_vector` (the [taps](taps.md)) send each frame in **one binary WebSocket message**. There is no JSON envelope: the frame header carries the source identifier. Little-endian:

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 4 | `SPV1` (magic) |
| 4 | 1 | type: 1 `vector`, 2 `complex_vector` |
| 5 | 1 | flags (0) |
| 6 | 2 | length of the source identifier, in bytes |
| 8 | 4 | `seq`: frames published by the tap |
| 12 | 4 | `n`: elements (vector) or complex samples (complex_vector) |
| 16 | 8 | `frame`: index of the frame in the socket's stream |
| 24 | 8 | `time`: capture time, Unix seconds, 64-bit float |
| 32 | L | source identifier, UTF-8, padded with zeros to a multiple of 8 |
| 32+L (aligned) | 4 m | `float32` payload: m = n (vector) or 2 n (complex_vector, I then Q interleaved) |

The header is a multiple of 8 bytes: the payload is aligned for a `Float32Array`. Values are always `float32` (integers are converted). The format is defined in [spulse/frames.py](https://github.com/rtajan/spulse/blob/main/spulse/frames.py) (Python) and [spulse/static/sdk/frames.js](https://github.com/rtajan/spulse/blob/main/spulse/static/sdk/frames.js) (`decodeFrame`); a test sends a frame from one to the other.

As for the other sources, a slow client only receives the last frame. On subscription, the last known frame is sent. The client never sends a binary frame (they are ignored).

**On demand**: the server knows how many clients are subscribed to each source; a tap only copies when there is at least one.

**HTTP fallback**: `GET /api/source?id=tap:<name>` returns the last frame as `application/octet-stream`, with the same format, and the `X-Spulse-Seq` header.

## Example

```
← {"op":"hello","protocol":1,"graph_id":"…","sources":[{"id":"task_stats","type":"task_stats","period":1.0}, …]}
→ {"op":"subscribe","sources":["task_stats","control:gain"],"id":1}
← {"op":"ack","id":1,"ok":true}
← {"op":"data","source":"control:gain","seq":1,"data":5}
← {"op":"data","source":"task_stats","seq":7,"data":{…}}
→ {"op":"set","source":"control:gain","value":7,"id":2}
← {"op":"ack","id":2,"ok":true,"value":7}
```
