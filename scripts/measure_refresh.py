"""Measure whether a page's refresh period changes the sequence throughput.

    .venv/bin/python scripts/measure_refresh.py [--seconds 10] [--rounds 3]

Runs examples/signals.py --fast (the sequence runs at full speed, without pause) then measures its frames per
second in three situations, alternating so that the machine drift is spread out:
  idle   : nobody observes, the taps copy nothing;
  fast   : a client observes both taps without limit (at most 20 frames per second each);
  slow   : a client observes both taps with a 5 s period.
The throughput is read from a task's call counter (``/api/stats``), not from a client-side timer.
"""
import argparse
import asyncio
import json
import random
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def n_calls(url):
    return json.load(urllib.request.urlopen(url + "/api/stats", timeout=5))["tasks"][0]["n_calls"]


async def measure(url, ws_port, scenario, seconds):
    from websockets.asyncio.client import connect
    if scenario == "idle":
        c0, t0 = n_calls(url), time.time()
        await asyncio.sleep(seconds)
        return (n_calls(url) - c0) / (time.time() - t0)
    async with connect(f"ws://127.0.0.1:{ws_port}", max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"op": "subscribe", "sources": ["tap:tone", "tap:qpsk"]}))
        if scenario == "slow":
            for sid in ("tap:tone", "tap:qpsk"):
                await ws.send(json.dumps({"op": "rate", "source": sid, "period": 5}))
        received = 0

        async def reader():
            nonlocal received
            async for m in ws:
                if isinstance(m, bytes):
                    received += 1

        task = asyncio.create_task(reader())
        await asyncio.sleep(1)               # let the taps start copying
        c0, t0, r0 = n_calls(url), time.time(), received
        await asyncio.sleep(seconds)
        rate = (n_calls(url) - c0) / (time.time() - t0)
        got = (received - r0) / (time.time() - t0)
        task.cancel()
    print(f"    ({scenario}: {got:.1f} frames per second received by the client)")
    return rate


async def main(args):
    port = random.randint(20000, 40000)
    proc = subprocess.Popen([sys.executable, str(ROOT / "examples" / "signals.py"), "--fast", "--port", str(port),
                             "--layout", str(ROOT / "examples" / "layouts" / "probes.json")],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(url + "/api/info", timeout=1)
                break
            except OSError:
                assert proc.poll() is None, proc.stderr.read().decode()
                time.sleep(0.3)
        time.sleep(2)
        results = {"idle": [], "fast": [], "slow": []}
        for r in range(args.rounds):
            for scenario in results:
                rate = await measure(url, port + 1, scenario, args.seconds)
                results[scenario].append(rate)
                print(f"round {r + 1} {scenario:5s} {rate:8.0f} frames/s of the sequence")
                await asyncio.sleep(1.5)
        base = statistics.mean(results["idle"])
        print()
        for scenario, rates in results.items():
            m = statistics.mean(rates)
            spread = (max(rates) - min(rates)) / m * 100
            print(f"{scenario:5s} mean {m:8.0f} frames/s  ({(m / base - 1) * 100:+.1f} % against idle, rounds differ by {spread:.1f} %)")
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--rounds", type=int, default=3)
    asyncio.run(main(ap.parse_args()))
