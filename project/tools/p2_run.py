#!/usr/bin/env python3
"""Phase 2 runner: score read-out variants on every network of a farm and compare them, pair by pair, with the
baseline read-out (export.py's settings). The circuit's hidden layer is unchanged; only the read-out fit varies.

Usage: p2_run.py <farm tag> <experiment> [--jobs 3]
Experiments are defined in EXPERIMENTS below: a name -> list of variants; a variant is a dict of Network.fit and
Network.score options (k2, hp_feat, lam, null_weight, hp, s2). "base" is always scored first.
Writes work/p2/<tag>/<experiment>.json and prints, per variant: mean validation R² per session and overall, and the
paired difference to base (mean ± standard error over pairs), plus the worst empty-stream R² proxy.
"""
import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from common import SESSIONS, SHORT, WORK
from readout2 import Network
from readout_lab import load_cache, load_labels

BASE = {"k2": (4, 6, 8), "hp_feat": 0, "lam": 1.0, "null_weight": 10.0, "hp": 11}
LAMS = [0.03, 0.1, 0.3, 1.0, 3.0]

EXPERIMENTS = {
    # E-002: ridge penalty, the baseline's features
    "lam": [{"lam": x} for x in LAMS],
    # E-003: features high-passed like the circuit's output, with penalties
    "hpfeat": [{"hp_feat": 11, "lam": x} for x in LAMS],
    # E-004: weight of the silent-input rows
    "null": [{"hp_feat": 11, "null_weight": w} for w in (0.0, 1.0, 3.0, 30.0)],
}


def label(v):
    return ",".join(f"{k}={v[k]}" for k in sorted(v)) or "base"


def run_one(args):
    cache_path, variants = args
    net = Network(load_cache(cache_path), load_labels())
    out = []
    for v in [{}] + variants:
        cfg = {**BASE, **v}
        ws = net.fit(cfg["k2"], cfg["hp_feat"], cfg["lam"], cfg["null_weight"])
        res = net.score(ws, cfg["k2"], cfg["hp"], cfg.get("s2"))
        out.append({"variant": label(v), "r2": {s: res[s]["r2"] for s in SESSIONS},
                    "r2_empty": {s: res[s]["r2_empty"] for s in SESSIONS},
                    "s2": [int(x) for x in res[SESSIONS[0]]["s2"]]})
        print(f"  {Path(cache_path).parent.name} {label(v)}: "
              + " ".join(f"{res[s]['r2']:.4f}" for s in SESSIONS), flush=True)
    return Path(cache_path).parent.name, out


def summarise(results):
    pairs = sorted(results)
    variants = [r["variant"] for r in results[pairs[0]]]
    rows = []
    for i, v in enumerate(variants):
        per = {s: np.array([results[p][i]["r2"][s] for p in pairs]) for s in SESSIONS}
        mean = np.mean([per[s] for s in SESSIONS], 0)
        base = np.mean([[results[p][0]["r2"][s] for s in SESSIONS] for p in pairs], 1)
        d = mean - base
        empty = max(results[p][i]["r2_empty"][s] for p in pairs for s in SESSIONS)
        rows.append({"variant": v, "per_session": {s: float(per[s].mean()) for s in SESSIONS},
                     "mean": float(mean.mean()), "sd": float(mean.std(ddof=1)) if len(pairs) > 1 else 0.0,
                     "delta": float(d.mean()), "delta_se": float(d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 1
                     else 0.0, "worst_empty": float(empty), "s2": results[pairs[0]][i]["s2"]})
    print(f"{'variant':34s} " + " ".join(f"{SHORT[s]:>7s}" for s in SESSIONS)
          + f" {'mean':>7s} {'Δ vs base':>16s} {'empty':>6s} s2")
    for r in rows:
        print(f"{r['variant'][:34]:34s} " + " ".join(f"{r['per_session'][s]:7.4f}" for s in SESSIONS)
              + f" {r['mean']:7.4f} {r['delta']:+8.4f}±{r['delta_se']:.4f} {r['worst_empty']:6.3f} {r['s2']}")
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tag")
    ap.add_argument("experiment", choices=sorted(EXPERIMENTS))
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    caches = sorted(str(p) for p in (WORK / "farm" / a.tag).glob("p*/raster.npz"))
    if not caches:
        sys.exit(f"no caches in work/farm/{a.tag}")
    with Pool(a.jobs) as pool:
        results = dict(pool.map(run_one, [(c, EXPERIMENTS[a.experiment]) for c in caches]))
    rows = summarise(results)
    out = WORK / "p2" / a.tag
    out.mkdir(parents=True, exist_ok=True)
    json.dump({"experiment": a.experiment, "base": {k: str(v) for k, v in BASE.items()}, "rows": rows,
               "raw": results}, open(out / f"{a.experiment}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
