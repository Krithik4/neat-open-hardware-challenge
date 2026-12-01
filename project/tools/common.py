"""Shared paths and helpers of our tools. Imports the pipeline of project/sub/ (snn_m2.py, export.py)."""
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]            # the challenge repository
SUB = ROOT / "project" / "sub"
PIPE = SUB / "pipeline"
DATA = ROOT / "data" / "prepared"
WORK = ROOT / "work"
SESSIONS = ["indy_20160622_01", "indy_20160630_01", "indy_20170131_02"]
SHORT = {"indy_20160622_01": "I1", "indy_20160630_01": "I2", "indy_20170131_02": "I3"}

sys.path.insert(0, str(PIPE))

# the pipeline's deterministic settings (run_pipeline.sh): one thread, AVX2 instructions
DET_ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
           "ATEN_CPU_CAPABILITY": "avx2", "MKL_CBWR": "AVX2", "MKL_ENABLE_INSTRUCTIONS": "AVX2",
           "ONEDNN_MAX_CPU_ISA": "AVX2", "OPENBLAS_CORETYPE": "Haswell", "PYTHONDONTWRITEBYTECODE": "1"}


def det_env():
    env = dict(os.environ)
    env.update(DET_ENV)
    return env


def python():
    return os.environ.get("NEAT_PYTHON", sys.executable)


def blocks(d):
    """(train start, train end, val end) of a prepared session; the blocks are contiguous and in this order."""
    tr, va = d["ind_train"], d["ind_val"]
    assert int(va[0]) == int(tr[-1]) + 1
    return int(tr[0]), int(tr[-1]) + 1, int(va[-1]) + 1


def fmt_r2(per_session):
    """'I1 0.7636  I2 0.6387  I3 0.7754 | mean 0.7259' from {session: r2}."""
    vals = [per_session[s] for s in SESSIONS]
    return "  ".join(f"{SHORT[s]} {v:.4f}" for s, v in zip(SESSIONS, vals)) + f" | mean {np.mean(vals):.4f}"
