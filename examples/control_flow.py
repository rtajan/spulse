"""Control flow blocks (for, while, if, switch) drawn by the graph widget.

    PYTHONPATH=<dir with a streampu that has spu.For> .venv314/bin/python examples/control_flow.py --kind for

`--kind` picks the structure, described with the `with` statements of StreamPU (docs: rtajan.github.io/pystreampu/guides/control_flow/):
    for     `spu.For(5, x)`: a body repeated 5 times
    while   `spu.While(lambda v: v[0] < 100, x)`
    if      `spu.If` / `spu.Elif` / `spu.Else` on a counter that changes at every frame
    switch  `spu.Switch` with `Case` and `Default`, driven by a cycling control
    nested  an `If` inside a `For`, a `For` inside a `While`
Conditions on sockets use Python operators on arrays: `==` compares, `&` and `|` are the bitwise operators (StreamPU has
no `&&` / `||`; `x[0] & 1` keeps the low bit, `(x[0] & 1) == 0` tests it, with the parentheses `==` needs).
Needs the `with` blocks of pystreampu, which the installed StreamPU packages do not have yet (see docs/guide/control-flow.md).
"""
import argparse

import streampu as spu
import spulse

parser = argparse.ArgumentParser()
parser.add_argument("--kind", choices=["for", "while", "if", "switch", "nested"], default="nested")
parser.add_argument("--port", type=int, default=8050)
parser.add_argument("--layout", default=None, help="a layout file (default: the automatic page)")
parser.add_argument("--debug", action="store_true", help="start paused, to step through the blocks")
args = parser.parse_args()

N = 4
DT = spu.int32

ini = spu.initializer(N, dtype=DT)
fin = spu.finalizer(N, dtype=DT)
inc = [spu.incrementer(N, dtype=DT) for _ in range(3)]
for i, m in enumerate(inc):
    m.name = f"inc{i}"

with spu.sequence() as seq:
    x = ini.initialize()
    if args.kind == "for":
        with spu.For(5, x) as loop:
            loop.next = inc[0].increment(x)
    elif args.kind == "while":
        with spu.While(lambda v: v[0] < 100, x, max_iter=1000) as loop:
            loop.next = inc[0].increment(inc[1].increment(x)) * 2
    elif args.kind == "if":
        with spu.If(x[0] > 10, x) as b:
            b.value = inc[0].increment(x)
        with spu.Elif(x[0] > 5) as b:
            b.value = inc[1].increment(x)
        with spu.Else() as b:
            b.value = inc[2].increment(x)
    elif args.kind == "switch":
        with spu.Switch(x[0] & 3, x) as sw:
            with sw.Case(0):
                sw.value = inc[0].increment(x)
            with sw.Case(1):
                sw.value = inc[1].increment(x)
            with sw.Default():
                sw.value = inc[2].increment(x)
    else:  # nested
        with spu.While(lambda v: v[0] < 50, x, max_iter=1000) as outer:
            with spu.For(3, x) as inner:
                with spu.If((x[0] & 1) == 0, x) as b:
                    b.value = inc[0].increment(x)
                with spu.Else() as b:
                    b.value = inc[1].increment(x) * 2
                inner.next = x
            outer.next = x
    fin.finalize(x)

# One batch = one frame. The initializer keeps its data between frames, so for `if` and `switch` the value is changed
# after every batch to make the paths alternate.
state = {"n": 0}


def next_value():
    state["n"] += 1
    ini.data_init[0][:] = state["n"] % 16


pulse = spulse.SPUlse(seq, port=args.port, layout=args.layout, paused=True if args.debug else None)
pulse.run(n=1, sleep=0.05, each=next_value if args.kind in ("if", "switch") else None)
