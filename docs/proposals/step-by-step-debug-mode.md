# Proposal: a Debug mode with step-by-step execution

*Proposal of 15 November 2026. **User decision: size B, loop left to the user with `run.exec`**; delivered, see [debug.md](../guide/debug.md). Still to do: the breakpoints (size C). It details phase 3 of the [plan](../plan-spulse.md) ("Debug mode and observation points").*

## What StreamPU allows (verified)

On StreamPU 1.0.3.post14, with a sequence of 5 tasks:

| Call | Observed effect |
| --- | --- |
| `seq.exec_step()` | runs **a single task**, in the sequence's order, and returns that `Task`; the call following the last task of a frame does nothing and returns `None` (frame boundary), then the next frame starts |
| `seq.exec_seq()` | runs **a whole frame** |
| `seq.exec_n_times(n)` | runs `n` frames at once (what the current loop does) |

So we can stop between two tasks, which is impossible with `exec_n_times`. As long as the sequence is stopped between two steps, no task runs: the sockets are stable.

**Cost of a loop driven step by step from Python** (measured): 12.3 µs per frame with `exec_step` against 9.8 with `exec_n_times`, i.e. about 0.4 µs per Python call and +26 % on this very light chain. Acceptable for a tuning mode; that is why stepping is a **mode** and not normal operation.

## Principle

Two modes, on the same graph:

- **Run** (today): the loop calls `run.gate()` then `seq.exec_n_times(n)`. The pause falls on a batch boundary.
- **Debug**: SPUlse runs the sequence **task by task** (`exec_step`): it can stop anywhere, advance one step and look at the data.

For this the user's loop calls `run.exec(seq, n)` instead of `seq.exec_n_times(n)`:

```python
run = monitor.add_run_control()
while run.gate():
    run.exec(seq, 1000)     # Run: exec_n_times(1000); Debug: one step at a time, on request
```
`gate()` stays what it is (pause, stop, reset). `run.exec` chooses the StreamPU call according to the mode, which keeps all the execution on the loop thread.

## Proposed commands (the player-style bar)

| Button | Action | Call |
| --- | --- | --- |
| ⏯ | switch to Debug / back to Run | changes mode at the next boundary |
| ⏭ **Task** | run the next task | `exec_step()` |
| ⏩ **Frame** | run until the end of the frame | `exec_seq()` (or `exec_step` until `None`) |
| ×N | run N frames then stop | `exec_n_times(N)` |
| ▶ | continue | back to Run |

The graph shows **where we are**: the task about to run is circled, the last one run is marked, with the counter "frame no., task k of m".

## Seeing the data when stopped

At each step, the loop thread copies the input and output sockets of the task that has just run (the same principle as the taps: the copy is made on the thread that executes, never from another thread). They are published as `vector` / `complex_vector` sources that the signal widgets and the socket table already display. The cost is only paid in Debug.

## Breakpoints

Then, in the same framework: stopping **before** or **after** a task chosen in the graph, then conditions (`max(abs(x)) > 0.8`, `n_calls == 1000`, duration above 50 µs), evaluated by the loop on its own thread. Python conditions are flagged as costly.

## Limits to know

- **Single-thread sequence only**: a multi-stage pipeline goes through Fast mode (phase 4).
- **Real-time sources (USRP)**: stopping loses samples; the mode flags it, and capturing rather than stopping remains the default choice.
- **Stop time is not counted** in the task durations; rates fall to zero during the pause.
- **The loop must go through `run.exec`**: a loop that directly calls `seq.exec_n_times` can only stop between two batches, and cannot be stepped.
- **Rights**: stepping and stopping are reserved for local connections or a "pilot" role (see the plan).
- The taps are tasks like the others: they are also traversed step by step.

## Three possible sizes

| | Content | Effort |
| --- | --- | --- |
| **A** | `run.exec`, Debug mode, ⏭ task, ⏩ frame, ×N, position shown in the graph | small |
| **B** | A + copy of the current task's sockets displayed by the existing widgets | medium |
| **C** | B + breakpoints before/after a task, then conditional | the biggest |

Recommendation: **B**, then C in steps. A alone already shows the execution advancing, but without the data stepping stays of little use.

## Open questions

1. Do we keep `gate()` + `run.exec(seq, n)` in the user's loop, or does SPUlse own the loop (`pulse.run(mode="debug")`, foreseen in the plan)? The first option works right away with your scripts; the second requires SPUlse to build the sequence.
2. Does stepping need to work for ADSB (whose `SequenceRunner` calls `sequence.exec()` until the end and therefore cannot stop)? That requires modifying `SequenceRunner` in the ADSB repository.
