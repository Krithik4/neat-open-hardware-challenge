#!/usr/bin/env python3
"""Read-out lab: fit and score the circuit's read-out on cached hidden spikes (raster.py), in seconds.

Usage: readout_lab.py <cache.npz>... [--lam 1.0] [--null_weight 10] [--hp 11] [--k2 4,6,8] [--mode train]
                      [--json out.json]
mode train (development): the read-out (ridge, export.py's fit_readout) and the affine constants are fitted on the
  training block; the circuit's exact integer read-out then runs from reset over the validation block, which gives
  the validation R² of each session. Several caches (one per seed pair) give mean ± sd.
mode trainval (check): exactly export.py: fit on training + validation, affine on the read-out run over both. With
  --check <models dir> the int8 weights and a, b are compared with export.py's model.npz files.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

from common import DATA, SESSIONS, SHORT, blocks, fmt_r2
from snn_m2 import fit_readout, output_shifts, quantise_readout, r2_neurobench, readout_only


def load_cache(path):
    z = np.load(path)
    H = int(z["H"])
    c = {"H": H, "path": str(path), "sessions": {}}
    for s in SESSIONS:
        c["sessions"][s] = {"raster": np.unpackbits(z[f"{s}/raster"], axis=1, count=H).astype(bool),
                            "null": np.unpackbits(z[f"{s}/null"], axis=1, count=H).astype(bool),
                            "n_train": int(z[f"{s}/n_train"])}
    return c


def load_labels(data=DATA):
    out = {}
    for s in SESSIONS:
        d = np.load(data / f"{s}.npz")
        lo, _, hi = blocks(d)
        out[s] = d["vel"][lo:hi].astype(np.float64)
    return out


def fast_readout(raster, W2, k2, s2, hp=0):
    """Same outputs as snn_m2.readout_only, bit for bit: the spikes of a bin are summed with one matrix product, and
    the exact one-spike-at-a-time path runs only in the bins where an integrator could saturate."""
    W2 = np.asarray(W2, dtype=np.int64)
    R = W2.shape[0]
    k2 = np.asarray(k2, dtype=np.int64).reshape(R, 1)
    s2 = np.asarray(s2, dtype=np.int64).reshape(R, 1)
    o_max = 2 ** (11 + k2) - 1
    flat = W2.reshape(R, -1, 2).transpose(1, 0, 2).reshape(W2.shape[1], R * 2)
    D = (raster.astype(np.int64) @ flat).reshape(-1, R, 2)
    A = (raster.astype(np.int64) @ np.abs(flat)).reshape(-1, R, 2)
    o = np.zeros((R, 2), dtype=np.int64)
    lp = np.zeros(2, dtype=np.int64)
    Y = np.zeros((len(raster), 2), dtype=np.int64)
    for t in range(len(raster)):
        o = o - (o >> k2)
        if np.all(np.abs(o) + A[t] <= o_max):
            o = o + D[t]
        else:
            for k in np.flatnonzero(raster[t]):
                o = np.clip(o + W2[:, k, :], -o_max - 1, o_max)
        y = (o >> s2).sum(0)
        if hp > 0:
            y = y - (lp >> hp)
            lp = lp + y
        Y[t] = y
    return Y


def affine(Y, lab):
    aa, bb = np.zeros(2), np.zeros(2)
    for c in range(2):
        A = np.stack([Y[:, c].astype(np.float64), np.ones(len(Y))], 1)
        aa[c], bb[c] = np.linalg.lstsq(A, lab[:, c], rcond=None)[0]
    return np.round(aa, 12), np.round(bb, 12)


def evaluate(cache, labels, k2=(4, 6, 8), lam=1.0, null_weight=10.0, hp=11, mode="train"):
    """The read-out of export.py fitted to one cached network. Returns {session: {...}} with r2 (validation in mode
    train, fit in mode trainval), W2, s2, a, b."""
    ws, parts = [], {}
    for s in SESSIONS:
        c = cache["sessions"][s]
        n = c["n_train"] if mode == "train" else len(c["raster"])
        lam_s = lam[s] if isinstance(lam, dict) else lam
        ws.append(fit_readout(c["raster"][:n], labels[s][:n], list(k2), lam_s, c["null"], null_weight))
        parts[s] = n
    s2 = output_shifts(ws, list(k2))
    res = {}
    for i, s in enumerate(SESSIONS):
        c, n = cache["sessions"][s], parts[s]
        W2 = quantise_readout(ws[i], s2)
        Yf = fast_readout(c["raster"][:n], W2, k2, s2, hp)
        aa, bb = affine(Yf, labels[s][:n])
        if mode == "train":
            Yv = fast_readout(c["raster"][n:], W2, k2, s2, hp)
            r2 = r2_neurobench(aa * Yv + bb, labels[s][n:])
        else:
            r2 = r2_neurobench(aa * Yf + bb, labels[s][:n])
        res[s] = {"r2": r2, "W2": W2, "s2": s2, "a": aa, "b": bb}
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("caches", type=Path, nargs="+")
    ap.add_argument("--k2", default="4,6,8")
    ap.add_argument("--lam", type=float, default=1.0)
    ap.add_argument("--null_weight", type=float, default=10.0)
    ap.add_argument("--hp", type=int, default=11)
    ap.add_argument("--mode", choices=("train", "trainval"), default="train")
    ap.add_argument("--check", type=Path, default=None, help="models dir of export.py to compare with (trainval)")
    ap.add_argument("--json", type=Path, default=None)
    a = ap.parse_args()
    k2 = tuple(int(x) for x in a.k2.split(","))
    labels = load_labels()
    rows = []
    for path in a.caches:
        res = evaluate(load_cache(path), labels, k2, a.lam, a.null_weight, a.hp, a.mode)
        r2 = {s: res[s]["r2"] for s in SESSIONS}
        rows.append(r2)
        print(f"{path.parent.name:>14s}  {fmt_r2(r2)}", flush=True)
        if a.check:
            ok = True
            for s in SESSIONS:
                m = np.load(a.check / s / "model.npz")
                same = (np.array_equal(m["W2"], res[s]["W2"]) and np.allclose(m["a"], res[s]["a"], rtol=1e-9)
                        and np.allclose(m["b"], res[s]["b"], rtol=1e-9, atol=1e-15))
                ok &= same
                print(f"  {SHORT[s]}: {'same W2, a, b as export.py' if same else 'DIFFERS from export.py'}")
            if not ok:
                sys.exit(1)
    if len(rows) > 1:
        per = {s: np.array([r[s] for r in rows]) for s in SESSIONS}
        mean = np.array([np.mean([r[s] for s in SESSIONS]) for r in rows])
        print(f"{'mean ± sd':>14s}  " + "  ".join(f"{SHORT[s]} {per[s].mean():.4f}±{per[s].std(ddof=1):.4f}"
                                                   for s in SESSIONS)
              + f" | mean {mean.mean():.4f}±{mean.std(ddof=1):.4f} (n={len(rows)})")
    if a.json:
        json.dump({"args": {k: str(v) for k, v in vars(a).items()}, "rows": rows}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
