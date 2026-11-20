"""Cost of taps on the turbo demodulation (the second sequence of phase 2, step 5).

    .venv314/bin/python scripts/measure_taps.py [--batches 60] [--batch 20] [--rounds 3] [--threads 1]

Variants, each in its own process (a tap cannot be removed), alternating over the rounds:
  none      the sequence alone
  idle      3 taps (rx, llr_channel, llr_extrinsic), nobody observes: they only count frames
  observed  the same 3 taps, copying at the rate of a page (20 per second at most) with a Python thread that
            publishes like the TapPump (the real situation: a page is open)
  every     the same 3 taps copying on EVERY frame (upper bound, no page is that fast)
  probes    probes="all" (a tap on every output socket), idle
Reported: median time per frame, and the worst batch (the GIL shows up there, not in the median).
"""
import argparse
import json
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

VARIANTS = ("none", "idle", "observed", "every", "probes")


def build(args):
    import streampu as spu
    import aff3ct as af
    from spulse.tap import Tap, probe_all
    from spulse.pulse import script_firsts

    conf = Path.home() / "workspace" / "pyaff3ct" / "lib" / "aff3ct" / "conf"
    K, N, UPF = 2112, 4224, 5
    cdc = af.codec.ldpc(K, N, enc_type="LDPC_H", dec_H_path=str(conf / "dec/LDPC/GSM_2112_4224.alist"),
                        dec_type="BP_HORIZONTAL_LAYERED", dec_implem="NMS", dec_norm_factor=0.825, dec_n_ite=1)
    enc, dec = cdc.encoder, cdc.decoder_siso
    core = af.tools.interleaver_core(N, type="USER", path=str(conf / "itl/GSM-LDPC_4224.itl"))
    itl_bit, itl_llr1, itl_llr2 = (af.itl.interleaver(core, D=d) for d in (spu.int32, spu.float32, spu.float32))
    mdm_dem = af.mdm.modem(N, type="CPM", cpm_std="GSM", cpm_upf=UPF, max="MAX")
    mdm_ite = af.mdm.modem(N, type="CPM", cpm_std="GSM", cpm_upf=UPF, max="MAX")
    chn = af.chn.channel(mdm_dem.N_mod, type="AWGN", complex=True)
    src = af.src.source(K, type="RAND")
    mnt = af.mnt.Monitor_BFER_AR(K, 1_000_000_000)
    swi = spu.Switcher(2, N, spu.float32)
    ite = spu.Iterator(10)
    noise = af.tools.sigma_from_ebn0(1.75, K / N, upsample_factor=UPF)
    sigma = spu.array([noise.sigma], dtype=spu.float32)
    cdc.set_noise(noise)

    taps = []
    spu.Task.call_auto_exec = False
    try:
        u = src.generate()[0]
        x = itl_bit.interleave(enc.encode(u))
        y = mdm_dem.filter(sigma, chn.add_noise(sigma, mdm_dem.modulate(x)))
        llr = itl_llr1.deinterleave(mdm_dem.demodulate(sigma, y))
        ite.iterate.bind(swi.select)
        loop, end = swi.commute(swi["select::out_data"], ite.iterate())
        ext = dec.decode_siso(loop)[1]
        ext = itl_llr2.deinterleave(mdm_ite.tdemodulate(sigma, y, itl_llr2.interleave(ext)))
        swi.select(in_data0=ext, in_data1=llr)
        v = cdc.decoder_siho.decode_siho(end)[1]
        mnt.check_errors(u, v)
        if args.variant in ("idle", "observed", "every"):
            taps = [Tap(y, "rx", max_elmts=4096, complex=True), Tap(llr, "llr_channel"), Tap(ext, "llr_extrinsic")]
    finally:
        spu.Task.call_auto_exec = True
    firsts = [src.generate]
    if args.variant == "probes":
        taps = probe_all(firsts)
    keep = (cdc, mnt)  # noqa: F841
    seq = spu.Sequence(src.generate, mnt.check_errors) if args.threads == 1 else spu.Sequence(
        src.generate, mnt.check_errors, args.threads)
    return seq, taps, keep


def child(args):
    seq, taps, _keep = build(args)
    stop = threading.Event()
    pump = None
    if args.variant in ("observed", "every"):
        for t in taps:
            t.enabled = True
            if args.variant == "observed":
                t.auto = True  # copy at most fps frames per second, like probes observed by a page
                t.fps = 20
    if args.variant == "observed":
        def publish():  # what TapPump does: wake every 20 ms, take and encode the latest frame of each tap
            while not stop.is_set():
                for t in taps:
                    t.take_encoded()
                time.sleep(0.02)
        pump = threading.Thread(target=publish, daemon=True)
        pump.start()
    seq.exec_n_times(args.batch)  # warm up
    times = []
    for _ in range(args.batches):
        t0 = time.perf_counter()
        seq.exec_n_times(args.batch)
        times.append((time.perf_counter() - t0) / args.batch * 1e6)
    stop.set()
    times.sort()
    print(json.dumps({"tasks": len(seq.get_tasks_per_threads()[0]), "taps": len(taps),
                      "median": statistics.median(times), "worst": times[-1], "best": times[0],
                      "calls": [t.calls for t in taps], "captured": [t.captured for t in taps]}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--batches", type=int, default=60)
    p.add_argument("--batch", type=int, default=20, help="frames per batch")
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--threads", type=int, default=1)
    p.add_argument("--variants", default=",".join(VARIANTS))
    p.add_argument("--child", dest="variant", help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.variant:
        return child(args)
    variants = args.variants.split(",")
    res = {v: [] for v in variants}
    for _ in range(args.rounds):
        for v in variants:
            cmd = [sys.executable, __file__, "--child", v, "--batches", str(args.batches), "--batch", str(args.batch),
                   "--threads", str(args.threads)]
            out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
            res[v].append(json.loads(out))
    base = statistics.median(r["median"] for r in res[variants[0]])
    print(f"turbo, {args.threads} thread(s), {args.rounds} rounds x {args.batches} batches of {args.batch} frames")
    print(f"{'variant':9} {'tasks':>5} {'taps':>4} {'median us':>10} {'vs none':>8} {'worst batch us':>15} {'worst/median':>12}")
    for v in variants:
        med = statistics.median(r["median"] for r in res[v])
        worst = max(r["worst"] for r in res[v])
        print(f"{v:9} {res[v][0]['tasks']:5d} {res[v][0]['taps']:4d} {med:10.1f} {100 * (med - base) / base:+7.1f}% "
              f"{worst:15.1f} {worst / med:12.2f}  captured={res[v][-1]['captured']}")


if __name__ == "__main__":
    main()
