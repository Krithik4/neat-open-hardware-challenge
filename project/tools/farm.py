#!/usr/bin/env python3
"""Seed farm: train one recipe with many seed pairs in parallel, cache their hidden spikes, score the read-out.

Usage: farm.py <tag> [--pairs 5] [--first 1] [--jobs 4] [--fit train] [--members 2] [-- <extra snn_train.py options>]
With --members 1 each job trains one member, with the first seed of its pair (directory p<seed>).
Pair i uses the seeds (first + 2i, first + 2i + 1), as the baseline's search did (1,2  3,4 ... 99,100). Each job runs
project/sub/pipeline/snn_train.py on one thread with the pipeline's deterministic settings, then raster.py.
Results go to work/farm/<tag>/p<a>_<b>/ (model.pt, result.json, raster.npz, log.txt); a finished pair is skipped.
At the end readout_lab.py scores every pair (validation R² in mode train) and writes work/farm/<tag>/summary.json.
The baseline recipe's options are the defaults of run_pipeline.sh: --H 128 --k1 4,5,6 --k2 4,6,8 --steps 1500.
"""
import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import DATA, PIPE, WORK, det_env, python

TOOLS = Path(__file__).resolve().parent
BASE = ["--H", "128", "--k1", "4,5,6", "--k2", "4,6,8", "--steps", "1500"]


def run_pair(out, seeds, fit, extra, data):
    out.mkdir(parents=True, exist_ok=True)
    if (out / "raster.npz").is_file():
        return out, 0.0, "cached"
    t0 = time.time()
    with open(out / "log.txt", "w") as log:
        cmd = [python(), str(PIPE / "snn_train.py"), "--data", str(data), "--out", str(out), "--seeds", seeds,
               "--fit", fit] + BASE + extra
        log.write(" ".join(cmd) + "\n")
        log.flush()
        r = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, env=det_env())
        if r.returncode:
            return out, time.time() - t0, f"training failed ({r.returncode})"
        r = subprocess.run([python(), str(TOOLS / "raster.py"), str(out / "model.pt"), str(out / "raster.npz"),
                            "--data", str(data)], stdout=log, stderr=subprocess.STDOUT, env=det_env())
        if r.returncode:
            return out, time.time() - t0, f"raster failed ({r.returncode})"
    return out, time.time() - t0, "done"


def main():
    argv = sys.argv[1:]
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tag")
    ap.add_argument("--pairs", type=int, default=5)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--fit", choices=("train", "trainval"), default="train")
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--members", type=int, default=2, choices=(1, 2), help="members per network")
    a = ap.parse_args(argv)
    root = WORK / "farm" / a.tag
    root.mkdir(parents=True, exist_ok=True)
    json.dump({"fit": a.fit, "base": BASE, "extra": extra, "first": a.first, "pairs": a.pairs, "members": a.members},
              open(root / "recipe.json", "w"), indent=1)
    pairs = [f"{a.first + 2 * i},{a.first + 2 * i + 1}" if a.members == 2 else f"{a.first + 2 * i}"
             for i in range(a.pairs)]
    t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(run_pair, root / f"p{p.replace(',', '_')}", p, a.fit, extra, a.data) for p in pairs]
        for f in futs:
            out, dt, status = f.result()
            print(f"{out.name}: {status} in {dt / 60:.1f} min (total {(time.time() - t0) / 60:.1f} min)", flush=True)
    caches = [str(root / f"p{p.replace(',', '_')}" / "raster.npz") for p in pairs]
    caches = [c for c in caches if Path(c).is_file()]
    subprocess.run([python(), str(TOOLS / "readout_lab.py"), *caches, "--mode", a.fit,
                    "--json", str(root / "summary.json")], check=True)


if __name__ == "__main__":
    main()
