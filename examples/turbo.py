"""Turbo demodulation observed by SPUlse (needs pyaff3ct, hence Python 3.14: see docs/guide/turbo.md).

    .venv314/bin/python examples/turbo.py [--ebn0 1.75] [--ite 10] [--port 8050] [--debug]

An LDPC code (4224, 2112) over a GMSK modulation, with an iterative receiver (the BFERI simulation of AFF3CT, taken from
pyaff3ct/examples/turbo_demodulation.py): the demodulator and the LDPC decoder exchange soft information `--ite` times on
the same frame, in a loop of the sequence built with the Switcher and the Iterator of StreamPU. Taps:
- `rx`: the received signal (complex, after the matched filter);
- `llr_channel`: the LLRs of the first demodulation;
- `llr_extrinsic`: the extrinsic information after each global iteration (it grows with the iterations).
"""
import argparse
from pathlib import Path

import streampu as spu
import aff3ct as af
import spulse

parser = argparse.ArgumentParser()
parser.add_argument("--ebn0", type=float, default=1.75)
parser.add_argument("--ite", type=int, default=10, help="global iterations (demodulation + one BP iteration)")
parser.add_argument("--port", type=int, default=8050)
parser.add_argument("--layout", default=None)
parser.add_argument("--probes", action="store_true", help="an inactive probe on every output socket")
parser.add_argument("--debug", action="store_true", help="debug page (graph, socket explorer, breakpoints), a probe on every output socket, starts paused")
args = parser.parse_args()

# ======================================================================================================
# 1. The sequence: the receiver, written with StreamPU modules and tasks only (nothing here is SPUlse)
# ======================================================================================================
CONF = Path.home() / "workspace" / "pyaff3ct" / "lib" / "aff3ct" / "conf"
H_PATH, ITL_PATH = CONF / "dec/LDPC/GSM_2112_4224.alist", CONF / "itl/GSM-LDPC_4224.itl"
K, N, UPF = 2112, 4224, 5

cdc = af.codec.ldpc(K, N, enc_type="LDPC_H", dec_H_path=str(H_PATH), dec_type="BP_HORIZONTAL_LAYERED",
                    dec_implem="NMS", dec_norm_factor=0.825, dec_n_ite=1)
enc, dec = cdc.encoder, cdc.decoder_siso
core = af.tools.interleaver_core(N, type="USER", path=str(ITL_PATH))
itl_bit, itl_llr1, itl_llr2 = (af.itl.interleaver(core, D=d) for d in (spu.int32, spu.float32, spu.float32))
mdm_dem = af.mdm.modem(N, type="CPM", cpm_std="GSM", cpm_upf=UPF, max="MAX")
mdm_ite = af.mdm.modem(N, type="CPM", cpm_std="GSM", cpm_upf=UPF, max="MAX")
chn = af.chn.channel(mdm_dem.N_mod, type="AWGN", complex=True)
src = af.src.source(K, type="RAND")
mnt = af.mnt.Monitor_BFER_AR(K, 1_000_000)
swi = spu.Switcher(2, N, spu.float32)
ite = spu.Iterator(args.ite)
noise = af.tools.sigma_from_ebn0(args.ebn0, K / N, upsample_factor=UPF)
sigma = spu.array([noise.sigma], dtype=spu.float32)
cdc.set_noise(noise)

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
finally:
    spu.Task.call_auto_exec = True

# Probes (--debug, --probes): an idle tap on every output socket, so that any socket can be observed from the page.
# They are tasks added to the graph, so they come before the sequence is built.
if args.probes or args.debug:
    spulse.probe_all()

# The sequence is defined by its first and its last task: the random source and the error counter. StreamPU finds
# the tasks in between by following the bindings (the loop included).
sequence = spu.Sequence(src.generate, mnt.check_errors)

# ======================================================================================================
# 2. Give it to SPUlse
# ======================================================================================================
# SPUlse serves the pages and runs this sequence, one frame per iteration of its loop.
pulse = spulse.SPUlse(sequence, port=args.port, layout=args.layout, paused=True if args.debug else None)
pulse.run(n=1, sleep=0.0)
