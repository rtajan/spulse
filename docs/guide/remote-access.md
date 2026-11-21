# Remote access: a single port

The pages, the API and the WebSocket all go through **the same port** (8050 by default). To watch a sequence running on another machine, there is only one port to open, or a single tunnel:

```
ssh -L 9000:127.0.0.1:8050 remote-machine      # then http://127.0.0.1:9000/ on your workstation
```

The page opens its WebSocket on the address it was loaded from (`ws://<host>:<port>/ws`): it works behind a tunnel or a proxy, even on another port number. Without a tunnel, start the server with `host="0.0.0.0"` (or `spulse demo --host 0.0.0.0`) so that it listens on the network; saving the layout stays reserved for a page opened on the machine itself.

## How it works

The HTTP server reads the start of each connection without consuming it (`MSG_PEEK`). A WebSocket request (`GET` with `Upgrade: websocket`) is handed to the WebSocket server (`WebSocketHub.adopt`), which publishes no port; any other request follows the usual HTTP path. Implementation: `_Server` and `_websocket_request` in [spulse/monitor.py](https://github.com/rtajan/spulse/blob/main/spulse/monitor.py), `adopt` in [spulse/ws.py](https://github.com/rtajan/spulse/blob/main/spulse/ws.py). Verified with `websockets` 13.1, 14.2, 15.0.1, 16.0 and 17.4.

## Options

| `ws_port` | Effect |
| --- | --- |
| absent (default) | WebSocket on the HTTP port |
| a port number | WebSocket on a port of its own, as before (two ports to open) |
| `False` | no WebSocket: pages poll over HTTP once per second |

`GET /api/info` returns `{"protocol": 1, "ws_port": <port or null>, "ws_same_port": <bool>}`: with `ws_same_port`, the page uses its own address rather than `ws_port`.

If the installed version of `websockets` does not allow port sharing, the server says so at startup and the pages fall back to HTTP; `ws_port=<port>` remains possible.
