#!/usr/bin/env python3
"""Test R² of trained networks, computed with the exact integer model (the circuit's arithmetic), for the final pick.

Usage:
  test_score.py --models <models dir>...            score exported models (models/<session>/model.npz)
  test_score.py --farm <tag> [--jobs 8]             export every pair of work/farm/<tag> (best read-out), then score

The test block runs from reset, like tb/run_rtl.sh with test_full.hex; prediction = a * out + b; R² per axis as
tb/score.py, averaged over x, y and then sessions. Only for picking the final seed (RULES.md §5), never for
deciding between ideas.
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from common import DATA, SESSIONS, WORK

PIPE = Path(__file__).resolve().parents[1] / "sub" / "pipeline"
sys.path.insert(0, str(PIPE))
from snn_m2 import M2  # noqa: E402

EXPORT = ["--k2", "4,6,8", "--lam", "1.0", "--hp", "11", "--v_bits", "14", "--null_bins", "5000",
          "--null_weight", "10", "--frac", "4", "--rounding", "gptq"]


def score_models(models, data=DATA):
    res = {}
    for s in SESSIONS:
        m = np.load(Path(models) / s / "model.npz")
        d = np.load(Path(data) / f"{s}.npz")
        it = d["ind_test"]
        lo, hi = int(it[0]), int(it[-1]) + 1
        net = M2(m["W1"], m["Wr"], m["B"], m["W2"], m["k1"], np.atleast_1d(m["k2"]), np.atleast_1d(m["s2"]), 256,
                 int(m["v_bits"]), int(m["hp"]), int(m["frac"]) if "frac" in m else 0)
        Y, S = net.run(d["spikes"][lo:hi] > 0)
        a, b = np.asarray(m["a"], float).ravel(), np.asarray(m["b"], float).ravel()
        pred = Y.astype(np.float64) * a + b
        lab = d["vel"][lo:hi].astype(np.float64)
        r2 = [1.0 - np.sum((lab[:, i] - pred[:, i]) ** 2) / (lab[:, i].var() * len(lab)) for i in range(2)]
        res[s] = {"r2": float(np.mean(r2)), "r2_x": float(r2[0]), "r2_y": float(r2[1]), "spikes": float(S.mean())}
    res["mean"] = float(np.mean([res[s]["r2"] for s in SESSIONS]))
    return res


def do_pair(pair_dir, data):
    pair_dir = Path(pair_dir)
    out = pair_dir / "test.json"
    if out.is_file():
        return pair_dir.name, json.load(open(out))
    models = pair_dir / "models"
    if not (models / SESSIONS[-1] / "model.npz").is_file():
        env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        subprocess.run([sys.executable, str(PIPE / "export.py"), str(pair_dir / "model.pt"), str(data), str(models),
                        *EXPORT], check=True, env=env, stdout=subprocess.DEVNULL)
    r = score_models(models, data)
    json.dump(r, open(out, "w"), indent=1)
    return pair_dir.name, r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", type=Path, nargs="*", default=[])
    ap.add_argument("--farm", default=None)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--data", type=Path, default=DATA)
    a = ap.parse_args()
    rows = []
    for m in a.models:
        rows.append((str(m), score_models(m, a.data)))
    if a.farm:
        pairs = sorted(p for p in (WORK / "farm" / a.farm).glob("p*") if (p / "model.pt").is_file())
        with ProcessPoolExecutor(a.jobs) as ex:
            rows += list(ex.map(do_pair, pairs, [a.data] * len(pairs)))
    rows.sort(key=lambda r: -r[1]["mean"])
    for name, r in rows:
        print(f"{name:>14}  " + "  ".join(f"{s[5:13]} {r[s]['r2']:.4f}" for s in SESSIONS)
              + f"  | mean {r['mean']:.4f}  spikes/bin " + " ".join(f"{r[s]['spikes']:.2f}" for s in SESSIONS))
    if len(rows) > 1:
        v = np.array([r["mean"] for _, r in rows])
        print(f"n={len(v)}  mean {v.mean():.4f} ± {v.std(ddof=1):.4f}  best {v.max():.4f}  worst {v.min():.4f}")


if __name__ == "__main__":
    main()
