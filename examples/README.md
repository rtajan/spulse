# Examples

Run them from the repository root with the environment where `spulse` and `streampu` are installed. The page opens at <http://127.0.0.1:8050/>. Walkthrough with screenshots: [docs/guide/tutorial.md](../docs/guide/tutorial.md).

## Basics: scripts of a few lines

`spulse run` needs no line about SPUlse in the script; in VS Code, open the file and press F5.

| Script | Shows | Run |
| --- | --- | --- |
| [basics/01_add.py](basics/01_add.py) | the smallest sequence: source, add, sink | `spulse run examples/basics/01_add.py` |
| [basics/02_chain.py](basics/02_chain.py) | a branch, four tasks: stepping, breakpoints | `spulse run examples/basics/02_chain.py` |
| [basics/03_for_loop.py](basics/03_for_loop.py) | a `for` block drawn as one box | `spulse run examples/basics/03_for_loop.py` |
| [basics/04_while.py](basics/04_while.py) | a `while` block: condition tested before the body | `spulse run examples/basics/04_while.py` |
| [basics/05_do_while.py](basics/05_do_while.py) | a `do ... while` block: the body runs at least once | `spulse run examples/basics/05_do_while.py` |
| [basics/06_if.py](basics/06_if.py) | an `if` / `else` block | `spulse run examples/basics/06_if.py` |
| [basics/07_switch.py](basics/07_switch.py) | a `switch` block with two cases and a default | `spulse run examples/basics/07_switch.py` |
| [basics/08_slider.py](basics/08_slider.py) | a slider that changes the sequence while it runs | `python examples/basics/08_slider.py` |
| [basics/09_sine.py](basics/09_sine.py) | a tap on a signal: time, spectrum, waterfall | `python examples/basics/09_sine.py` |

## Larger examples

| Script | Shows |
| --- | --- |
| [signals.py](signals.py) | two signal sources (tone, noisy QPSK) with taps; options for probes, double tap, full speed |
| [control_flow.py](control_flow.py) | `for`, `while`, `if`, `switch` and nesting (`--kind`) |
| [monitor_streampu.py](monitor_streampu.py) | a sequence and a loop of your own, watched by `SequenceMonitor` |

`spulse demo` runs the same two signals as `signals.py` without any script.
