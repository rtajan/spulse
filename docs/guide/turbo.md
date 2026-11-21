# Turbo demodulation (a sequence with a loop)

[examples/turbo.py](https://github.com/rtajan/spulse/blob/main/examples/turbo.py) observes an iterative receiver: an LDPC (4224, 2112) code over a GMSK modulation, where the demodulator and the decoder exchange soft information several times on the same frame (the `BFERI` simulation of AFF3CT). The loop is a `Switcher` plus an `Iterator` of StreamPU. The modules come from pyaff3ct, whose example `examples/turbo_demodulation.py` is the model.

## Environment

pyaff3ct is built for Python 3.14, so this example runs in a second environment, `.venv314`:

```sh
python3.14 -m venv .venv314 && .venv314/bin/pip install -e ".[dev]"
echo <pyaff3ct>/.venv/lib/python3.14/site-packages > .venv314/lib/python3.14/site-packages/pyaff3ct-env.pth
```

The code (4224, 2112) needs the files of `<pyaff3ct>/lib/aff3ct/conf` (`scripts/fetch_aff3ct_data.sh` in pyaff3ct).

## How the script is written

[examples/turbo.py](https://github.com/rtajan/spulse/blob/main/examples/turbo.py) has two parts. **1. The sequence**, in StreamPU only: the modules, their tasks bound one after the other, and the sequence itself, `spu.Sequence(src.generate, mnt.check_errors)`, defined by its first task (the random source) and its last (the error counter); StreamPU finds the tasks in between, the loop included. With `--debug` or `--probes`, `spulse.probe_all()` comes just before: the probes are tasks added to the graph, so they must exist before the sequence is built. **2. Giving it to SPUlse**: `spulse.SPUlse(sequence, ...)` then `pulse.run()`.

## Run

```sh
.venv314/bin/python examples/turbo.py [--ebn0 1.75] [--ite 10] [--debug]
```

Open `http://127.0.0.1:8050/dashboard`. Taps:

| Tap | Content |
| --- | --- |
| `rx` | received signal after the matched filter (complex, first 4,096 values of each frame) |
| `llr_channel` | LLRs of the first demodulation |
| `llr_extrinsic` | extrinsic information, captured at each global iteration (the loop runs the tap `--ite - 1` times per frame) |

## Control flow blocks

The graph draws loops and conditions the way the code writes them, instead of as `Switcher` and `Iterator` tasks:

- `↻ for ×10`: a counted loop (an `Iterator` drives the exit test); the dashed arc under the block is the way back;
- `↻ while`: a loop whose exit depends on a condition;
- `◇ if` and `◇ switch`: one wire arrives at the block, a **demultiplexer** (the `commute` of the `Switcher`, a trapezoid narrow on its input side) fans out to the branches (`then` / `elif` / `else`, or `case 0`, `case 1`... and `default`, the last path as built by `spu.Switch`), a **multiplexer** (`select`) brings them back to one wire out; the condition arrives at the demultiplexer as a dashed link. An `if` has two ways (`then`, `else`); an `Elif` is a block of its own, labelled `elif`, in the `else` of the first, with its own 1-to-2 demultiplexer and 2-to-1 multiplexer.
- `↻ while`: the test is shown. The tasks that compute the condition (and the counter of `max_iter`) are inside the block, the condition arrives as a dashed link at a **diamond** (the `commute` of the `Switcher`, marked `?`), which sends the value to the body (and the dotted arc brings it back) or out of the block. A `for` has no test to show: its counter stays hidden.
- Blocks nest: an `if` in a `for` in a `while` is drawn as three nested blocks. Try them with `examples/control_flow.py --kind for|while|if|switch|nested` (needs the `with` blocks of pystreampu).

The `Switcher` (`select`, `commute`) and the `Iterator` of a `for` are hidden, and the links go round them: into the body, out of the body. Blocks nest. What is fed by the exit of a loop stays outside it, even when it shares a module with a task of the body: the decoder's `decode_siho` (final decision) is drawn after the block, not in it. They are recognised from the graph, so they appear for the `with` blocks of `streampu` (`If`, `Switch`, `For`, `While`) as well as for a loop wired by hand, as here.

**Structures** is a setting of the graph widget, in its gear (on by default): off, the graph shows every task, the `Switcher` and `Iterator` included. In a layout: `{"type": "graph", "props": {"structures": false}}`. It is nowhere else: no button on the graph, no slider, no card in the generated page.

## Debug mode

`.venv314/bin/python examples/turbo.py --debug` opens the debug page (graph, socket explorer, breakpoints) with a probe on every output socket, starting paused (`--probes` adds the probes to any layout). Not probed: the `status` sockets (the return code of each task) and the forward sockets, which only point to another task's buffer.
