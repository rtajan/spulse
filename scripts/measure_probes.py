"""Cost of probes="all": frames per second of a chain without probes, then with an idle probe on every output socket.

    .venv/bin/python scripts/measure_probes.py [--frames 20000] [--rounds 5]

Each measure runs in its own process (a tap cannot be removed from a graph), alternating without and with probes.
Nobody observes the probes: this is the cost of having them (they only count frames). `--observe` makes them copy
too, as if every probe had a page open on it (an upper bound: a page observes a few, not all).
"""
import argparse
import json
import statistics
import subprocess
import sys
import time


def build_toy(n=2048):
    import streampu as spu

    src = spu.source_random(n, dtype=spu.int32)
    x = src.generate()[0]
    y = spu.add(x, x)
    z = spu.cast(y, spu.float32)
    w = spu.mul(z, z)
    spu.sink_no(n, spu.int32).send(spu.cast(w, spu.int32), auto_exec=False)



def child(args):
    import streampu as spu
    from spulse.pulse import script_firsts
    from spulse.tap import probe_all

    build_toy()
    firsts = script_firsts()
    taps = probe_all(firsts) if args.probes == "all" else []
    for t in taps:
        t.enabled = args.observe
    seq = spu.Sequence(firsts, 1)
    seq.exec_n_times(min(1000, args.frames))  # warm up
    t0 = time.perf_counter()
    seq.exec_n_times(args.frames)
    dt = time.perf_counter() - t0
    n_tasks = len(seq.get_tasks_per_threads()[0])
    print(json.dumps({"probes": len(taps), "tasks": n_tasks, "us_per_frame": 1e6 * dt / args.frames}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--frames", type=int, default=20000)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--observe", action="store_true", help="the probes copy, as if each one had a page open on it")
    p.add_argument("--child", choices=["none", "all"], help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.child:
        args.probes = args.child
        return child(args)

    results = {"none": [], "all": []}
    info = {}
    for _ in range(args.rounds):
        for probes in ("none", "all"):
            cmd = [sys.executable, __file__, "--frames", str(args.frames), "--child", probes]
            if args.observe:
                cmd.append("--observe")
            out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
            r = json.loads(out)
            results[probes].append(r["us_per_frame"])
            info[probes] = r
    base, probed = statistics.median(results["none"]), statistics.median(results["all"])
    n = info["all"]["probes"]
    print(f"toy chain: {info['none']['tasks']} tasks, {n} probes ({'observed' if args.observe else 'idle'})")
    print(f"  without probes: {base:8.2f} us/frame  (rounds: {', '.join(f'{v:.2f}' for v in results['none'])})")
    print(f"  with probes:    {probed:8.2f} us/frame  (rounds: {', '.join(f'{v:.2f}' for v in results['all'])})")
    print(f"  cost: {probed - base:+.2f} us/frame ({100 * (probed - base) / base:+.1f} %), "
          f"{(probed - base) / max(1, n):.2f} us per probe and per frame")


if __name__ == "__main__":
    main()
