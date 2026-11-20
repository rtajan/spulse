# SPUlse guide

User documentation, fed at each step of the project. For the architecture and the roadmap, see the [plan](../plan-spulse.md); for progress, [docs/progress/](../progress/phase-0.md).

| Page | Content |
| --- | --- |
| [Getting started](getting-started.md) | install, run the Monitor on a sequence |
| [The ADSB dashboard](adsb.md) | the complete example: layout, sources, trial without a radio, use with the radio |
| [Settings](settings.md) | every option of SPUlse in a VS Code style JSON file (generated list) |
| [Layout format](layout.md) | describe a page in JSON, with tabs |
| [Widgets and manifest](widgets.md) | what a widget declares |
| [Debug mode](debug.md) | step-by-step execution, position in the graph, sockets of the current task |
| [Taps](taps.md) | copy a socket to display it |
| [Turbo demodulation](turbo.md) | a sequence with a loop (pyaff3ct), second environment `.venv314` |
| [Typed sources](sources.md) | the data model: graph, task_stats, control, scalar |
| [WebSocket protocol](protocol.md) | messages and frames |
| [HTTP API](api-http.md) | server endpoints |
| [Embed the views](integration.md) | `SPUlse.mountGraph` / `mountTop` in another page |
| [Remote access](remote-access.md) | a single port for pages and WebSocket, SSH tunnel |
| [The `spulse` command](command.md) | `spulse demo`, `spulse run`, `spulse check` |
| [VS Code](vscode.md) | debug a sequence from the editor: breakpoints on tasks, sockets as variables, a Python debug console |

Status: phase 2, step 4, and [smooth usage](../progress/smooth-usage.md): `SPUlse` (sequence, page and loop in a few lines), page generated without a layout, saving from the page, hot reload, keyboard stepping, probes everywhere (`probes="all"`) and pinning. The rendering engine reads a layout and displays widgets on `/`; the built-in widgets are `graph`, `top`, the controls (`slider`, `field`, `toggle`, `select`, `button`), the quantities (`kpi`, `gauge`), the sequence control (`sequence-control`), the signal widgets (`iq-time`, `constellation`, `periodogram`, `waterfall`, `socket-table`) and `source-view`. The Monitor publishes its data as typed sources, served over WebSocket.
