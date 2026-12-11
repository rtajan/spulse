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
| [basics/10_pipeline.py](basics/10_pipeline.py) | a pipeline of three stages: a block per stage, links through a buffer, profile by stage | `spulse run examples/basics/10_pipeline.py` |

## Widgets: one small script each

Each script is a source of its own, one layout written inline, and a few lines of SPUlse. Run them from the repository root; `--port` changes the port.

| Script | Shows | Try |
| --- | --- | --- |
| [widgets/text_led.py](widgets/text_led.py) | `text` and `status-led`: a title, and pastilles that turn green, orange or red | move the level slider across 20 and 10 |
| [widgets/trend.py](widgets/trend.py) | `trend`: a quantity over 30 s with a warning and an alarm line | wheel on the plot zooms the time axis |
| [widgets/eye.py](widgets/eye.py) | `eye-diagram`: the symbols laid over each other | raise the noise until the eye closes |
| [widgets/diff.py](widgets/diff.py) | `socket-diff`: two frames compared | switch *Inject errors* on |
| [widgets/ber_curve.py](widgets/ber_curve.py) | `ber-curve`: an error rate against a swept parameter, with the theory | step the Eb/N0 slider, a few seconds on each value |
| [widgets/alerts_log.py](widgets/alerts_log.py) | `alerts` and `log`: conditions on a quantity, and the script's messages | raise the temperature past 70, then 85 |
| [widgets/peaks.py](widgets/peaks.py) | `periodogram` with `peaks` and `readout` | move the pointer over the spectrum |

`python examples/widgets/<script>.py`, then <http://127.0.0.1:8050/>. A larger page that uses most of them together: [analysis.py](analysis.py) with [layouts/analysis.json](layouts/analysis.json).

## Larger examples

| Script | Shows |
| --- | --- |
| [signals.py](signals.py) | two signal sources (tone, noisy QPSK) with taps; options for probes, double tap, full speed |
| [control_flow.py](control_flow.py) | `for`, `while`, `if`, `switch` and nesting (`--kind`) |
| [bpsk_ber.py](bpsk_ber.py) | uncoded BPSK over AWGN measured by the sequence: Eb/N0 slider, BER curve against the theory, constellation, histogram of I |
| [analysis.py](analysis.py) | a link to analyse: eye, spectrum with peaks, difference to a reference, trend, error rate against SNR, alerts, log |
| [monitor_streampu.py](monitor_streampu.py) | a sequence and a loop of your own, watched by `SequenceMonitor` |

`spulse demo` runs the same two signals as `signals.py` without any script.
