#!/usr/bin/env python3
"""Cache the hidden-layer spikes of a trained network, so that read-out experiments take seconds.

Usage: raster.py <model.pt of snn_train.py> <out.npz> [--v_bits 14]
For every session, the exact integer hidden layer (snn_m2.M2, the circuit's arithmetic) runs from reset over the
training and validation blocks, and over 5000 silent bins (the null raster of export.py). The test block is never
touched. Writes one .npz with, per session s: s/raster (packed bits, T x H), s/null (packed), s/n_train, s/H, plus
the shared network (W1, Wr, k1) and each session's bias row, so that a read-out can be exported from the cache alone.
"""
import argparse
import time
from pathlib import Path

import numpy as np
import torch

from common import DATA, SESSIONS, SHORT, blocks
from export import joint_network
from snn_m2 import M2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--v_bits", type=int, default=14)
    ap.add_argument("--null_bins", type=int, default=5000)
    a = ap.parse_args()
    ck = torch.load(a.model, map_location="cpu", weights_only=True)
    W1, Wr, k1, Bs = joint_network(ck["params"], ck["k1"])
    H = W1.shape[1]
    out = {"W1": W1.astype(np.int8), "Wr": Wr.astype(np.int8), "k1": k1, "B": Bs.astype(np.int8)}
    t0 = time.time()
    for i, s in enumerate(SESSIONS):
        d = np.load(a.data / f"{s}.npz")
        lo, mid, hi = blocks(d)
        net = M2(W1, Wr, Bs[i], np.zeros((1, H, 2)), k1, [4], [0], 256, a.v_bits, 0)
        _, n_spk, raster = net.run(d["spikes"][lo:hi] > 0, return_spikes=True)
        _, _, null = net.run(np.zeros((a.null_bins, 96), dtype=bool), return_spikes=True)
        out[f"{s}/raster"] = np.packbits(raster, axis=1)
        out[f"{s}/null"] = np.packbits(null, axis=1)
        out[f"{s}/n_train"] = mid - lo
        print(f"{SHORT[s]}: {hi - lo} bins, {n_spk.mean():.2f} spikes/bin ({time.time() - t0:.0f}s)", flush=True)
    out["H"] = H
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, **out)


if __name__ == "__main__":
    main()
