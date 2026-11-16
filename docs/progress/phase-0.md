# Progress — Phase 0: extraction and foundation

**Phase finished on 15 November 2026.** Exit criterion: the ADSB Monitor runs on the new foundation without regression (reached, validated by the user).

Each step has its deliverables and a way to check it. This file is updated at the end of each step.

| Step | Status | Summary |
| --- | --- | --- |
| 1 · Monitor port | Finished (15 Nov. 2026) | Code copied into `spulse`, identical behavior |
| 2 · Foundation: typed sources + WebSocket | Finished except browser rendering (15 Nov. 2026) | Source registry, WebSocket server, subscribed pages with HTTP fallback |
| 3 · Validation on ADSB | Finished, validated by the user (15 Nov. 2026) | Exit criterion reached |

## Step 1 · Monitor port

**Deliverables**
- Package [spulse/](../../spulse/): `monitor.py` (`SequenceMonitor`), `dot_parser.py`, `static/` (pages, `spulse.js`, `vendor/dagre.min.js`).
- [pyproject.toml](../../pyproject.toml): installable package, no dependency.
- [examples/monitor_toy.py](../../examples/monitor_toy.py): ADSB toy sequence to try the Monitor.
- [examples/monitor_streampu.py](../../examples/monitor_streampu.py): StreamPU-only toy sequence (without ADSB).
- [scripts/setup-env.sh](../../scripts/setup-env.sh): creates `.venv`.
- Guide: [docs/guide/](../guide/README.md).

**Changes from the original** (`adsb/monitor`): renames only.

| Before | After |
| --- | --- |
| `adsb-monitor.js` | `spulse.js` |
| `AdsbMonitor` (JS global) | `SPUlse` |
| CSS class `.adsbm`, prefix `adsbm` | `.spulse`, `spulse` |
| `localStorage` key `adsbm-agg` (and mode keys) | `spulse-agg` (and mode keys): display preferences are reset once |

**Verification done**: the toy runs, the 9 URLs answer 200 (`/`, `/graph`, `/top`, `/spulse.js`, `/vendor/dagre.min.js`, `/api/graph`, `/api/stats`, `/api/controls`, `/api/history`), `/api/stats` JSON has the same structure as the original.

**Not verified**: visual rendering of the pages in a browser.

**To replay**:
```
PYTHONPATH=. /Users/rtajan/workspace/adsb/env/bin/python examples/monitor_toy.py
# then http://127.0.0.1:8050/graph and /top
```

**Decision made**: WebSocket with `websockets` (see the plan).

## Step 2 · Typed sources and WebSocket

**Deliverables**
- [spulse/sources.py](../../spulse/sources.py): `SourceRegistry`, types `graph`, `task_stats`, `scalar`, `control`.
- [spulse/ws.py](../../spulse/ws.py): `WebSocketHub` (asyncio in a thread, values coalesced per client).
- [spulse/monitor.py](../../spulse/monitor.py): declares and publishes the sources; new parameter `ws_port`, endpoints `/api/info` and `/api/sources`.
- [spulse/static/spulse.js](../../spulse/static/spulse.js): `watchStats` (WebSocket, HTTP fallback, reconnection).
- Tests: [tests/](../../tests/) (6 tests: registry, hub protocol).
- Guide: [protocol.md](../guide/protocol.md) (the plan's "define the protocol" next action), [sources.md](../guide/sources.md), updated pages.

**Behavior changes**: none on the Python side for an existing script, except the opening of a second port (`port + 1`). The pages receive the stats pushed instead of polling. Controls are still sent as HTTP POST; the WebSocket `set` message also exists.

**Verified**
- 6 unit tests pass (`python3 -m pytest`, with `websockets` installed).
- On the toy launched with a control and a rate: `hello`, subscriptions, 4 sources received, `set` applied (then visible through `/api/controls`), errors for unknown source and invalid request.
- `spulse.js` parses without syntax error.

**Not verified**
- Page rendering in a browser with the WebSocket (no browser used), including the HTTP fallback and reconnection.
- Behavior when the WebSocket port is busy (code planned, not tested).
- A second WebSocket client in parallel, and load with many clients.

**To replay**
```
STREAMPU_SITE=/Users/rtajan/workspace/adsb/env/lib/python3.13/site-packages scripts/setup-env.sh
.venv/bin/python -m pytest
.venv/bin/python examples/monitor_streampu.py
# pages: http://127.0.0.1:8050/graph and /top; WebSocket: ws://127.0.0.1:8051
```

## Step 3 · Validation on ADSB

Phase exit criterion: the ADSB Monitor runs on the new foundation without regression.

**Deliverables**
- [scripts/regression_adsb.py](../../scripts/regression_adsb.py): runs `example/monitor_synchro.py` of the ADSB repository twice (the frame synchronization chain, without hardware, ~40 tasks), once with the original `adsb.SequenceMonitor`, once with `spulse.SequenceMonitor` (substituted before execution, without touching the ADSB repository), and compares the two.

**Result**: 11 checks out of 11 OK.
- identical graph (tasks, links, subsequences, socket memory), same JSON structure;
- `/api/stats`, `/api/history`: same structure and same fields; same tasks and same parts; identical `/api/controls`;
- `dagre.min.js` identical byte for byte;
- HTML pages identical up to renames;
- `spulse.js` identical to `adsb-monitor.js` up to renames, with one intended exception: the stats arrive through `watchStats` (WebSocket, falling back to the same polling).
- `dot_parser.py` identical to the original; `monitor.py` only differs by the sources, the WebSocket and the `/api/info` and `/api/sources` endpoints.

**Not verified**
- **Rendering in a browser** (caught up on 15 Nov. 2026, phase 1 step 2: `/graph` and `/top` rendered by Chrome with stats pushed over WebSocket, no console error): it was what remained to close the phase (see below). The checks above prove the served code is the same, not that the display is.
- `add_control` and `add_rate` with the full ADSB (`app/adsb_radio.py`, which needs a USRP radio): only covered by the toys.

## How to check progress (state at the end of step 3)

Everything goes through `.venv`. Creation, once: `STREAMPU_SITE=/Users/rtajan/workspace/adsb/env/lib/python3.13/site-packages scripts/setup-env.sh` (must print `streampu: ok`). For ADSB, the Python of the ADSB environment is needed.

1. **Automatic regression**: `/Users/rtajan/workspace/adsb/env/bin/python scripts/regression_adsb.py` (about 30 s). Expected: 11 `OK` lines, exit code 0.
2. **Tests**: `.venv/bin/python -m pytest`: 6 OK.
3. **See ADSB on the new foundation**: launch the ADSB chain with the port, without modifying the ADSB repository:
   `cd /Users/rtajan/workspace/adsb && PYTHONPATH=/Users/rtajan/workspace/spulse env/bin/python -c "import adsb, spulse, runpy; adsb.SequenceMonitor = spulse.SequenceMonitor; runpy.run_path('example/monitor_synchro.py', run_name='__main__')"`
4. **Compare by eye**: open `http://127.0.0.1:8050/graph` and `/top`. Then stop, relaunch the original (`env/bin/python example/monitor_synchro.py`) and compare: same nodes, same colors, same columns, same compact / detail modes. Check in the Network tab (WS filter) that the stats arrive pushed.
5. **Decision**: if the two pages are equivalent by eye, phase 0 is finished and we move to phase 1. Otherwise, describe the difference to me.
