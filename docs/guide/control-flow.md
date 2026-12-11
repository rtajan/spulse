# Control flow blocks

The graph draws loops and conditions the way the code writes them, instead of as `Switcher` and `Iterator` tasks:

- `↻ for ×10`: a counted loop (an `Iterator` drives the exit test); the dashed arc under the block is the way back;
- `↻ while`: a loop whose exit depends on a condition;
- `◇ if` and `◇ switch`: one wire arrives at the block, a **demultiplexer** (the `commute` of the `Switcher`, a trapezoid narrow on its input side) fans out to the branches (`then` / `elif` / `else`, or `case 0`, `case 1`... and `default`, the last path as built by `spu.Switch`), a **multiplexer** (`select`) brings them back to one wire out; the condition arrives at the demultiplexer as a dashed link. An `if` has two ways (`then`, `else`); an `Elif` is a block of its own, labelled `elif`, in the `else` of the first, with its own 1-to-2 demultiplexer and 2-to-1 multiplexer.
- `↻ while`: the test is shown. The tasks that compute the condition (and the counter of `max_iter`) are inside the block, the condition arrives as a dashed link at a **diamond** (the `commute` of the `Switcher`, marked `?`), which sends the value to the body (and the dotted arc brings it back) or out of the block. A `for` has no test to show: its counter stays hidden.
- Blocks nest: an `if` in a `for` in a `while` is drawn as three nested blocks.

Try them with [examples/control_flow.py](https://github.com/rtajan/spulse/blob/main/examples/control_flow.py) `--kind for|while|if|switch|nested` (needs StreamPU 1.5.0rc3 or later, for its `with` blocks).

The `Switcher` (`select`, `commute`) and the `Iterator` of a `for` are hidden, and the links go round them: into the body, out of the body. What is fed by the exit of a loop stays outside it, even when it shares a module with a task of the body. They are recognised from the graph, so they appear for the `with` blocks of `streampu` (`If`, `Switch`, `For`, `While`) as well as for a loop wired by hand.

**Structures** is a setting of the graph widget, in its gear (on by default): off, the graph shows every task, the `Switcher` and `Iterator` included. In a layout: `{"type": "graph", "props": {"structures": false}}`. In the gear it is one of the display switches. It is nowhere else: no button on the graph, no slider, no card in the generated page.
