# Breakpoint conditions

Read this when a condition is refused, or when you need to choose where to stop and what to test. Full reference: <https://github.com/rtajan/spulse/blob/main/docs/guide/debug.md#breakpoints>.

## Where it stops

| `when` | Stops | `x` is by default |
| --- | --- | --- |
| `after` (default) | right after the task ran | its first **output** socket |
| `before` | before the task runs; it is marked *next* | its first **input** socket (what the upstream tasks computed) |

Give `socket` (a name such as `out` or an index) to read another one as `x`. For a condition on an input while stopping after the task, use `s[i]`.

The condition is checked after the task runs (or before, for `before`), on the loop thread, only on the sockets it names. With no active breakpoint the sequence runs at full speed; with one, it goes task by task and the condition adds a few microseconds per frame.

## The language

A short expression, checked before it is accepted.

| Name | Is |
| --- | --- |
| `x` | the chosen socket, flattened |
| `z` | the same values read as I/Q pairs: complex |
| `s[i]` | socket `i` of the task (for a condition on an input, or to compare two sockets) |
| `frame` | the number of finished frames |
| `n` | the number of values of `x` |

Functions: `abs all angle any argmax argmin imag isfinite isinf isnan len max mean median min real sqrt std sum`.

Accepted: `max(abs(x)) > 0.8`, `x[0] == 0`, `any(isnan(x))`, `all(x == 0)`, `sum(abs(x)) == 0`, `mean(abs(z)) < 0.1 and frame > 100`, `s[0][0] != s[1][0]`, `argmax(abs(x)) > 100`.

Refused, with a message that lists the allowed functions: attributes (`x.max()`), `np.` anything, calls to other functions, `**`, lists, strings, `lambda`, unknown names. If one is refused, rewrite it with the functions above (`x.max()` → `max(x)`, `np.isnan(x).any()` → `any(isnan(x))`, `np.all(x == 0)` → `all(x == 0)`).

A condition that fails when it runs (`x[10]` on 4 values) stops the sequence, **disables itself** and reports its error: `status` shows it on the breakpoint. Fix the condition and add the breakpoint again.

## Conditions by symptom

| Symptom | Condition | Where |
| --- | --- | --- |
| all zeros | `max(abs(x)) == 0` | after the suspected task |
| NaN or infinity | `any(isnan(x))`, `any(isinf(x))`, or `not all(isfinite(x))` | after, then walk upstream |
| clipping or overflow | `max(abs(x)) > 32000` (use the dtype's range) | after |
| a value that must stay below a bound | `max(x) > 100` | after |
| two sockets of a task disagree (their first values differ) | `s[0][0] != s[1][0]` | after |
| it only goes wrong later | add `and frame > 100` | any |
| a peak where there should not be one (here in the second half) | `argmax(abs(x)) > n // 2` | after |

When a condition is hard to write, set the breakpoint without one, `continue`, and look with `inspect` or `eval`. `eval` is the escape hatch: arbitrary Python (`np` available) on a copy of any socket, `sock(task, socket)`.

## Practicalities

- Breakpoints are a list: adding or removing one posts the whole list again, so **ids change**. Use the ids the last call returned.
- `hits` counts how often a breakpoint stopped the sequence; a breakpoint that never hits after many frames means the condition is never true (or the task is on a path that does not run).
- Breakpoints disappear with the session; they are not saved unless they are in a page layout.
- Which task is which: ids and names come from `graph`. If the script changes, the ids may change; refer to tasks by name when you can.
