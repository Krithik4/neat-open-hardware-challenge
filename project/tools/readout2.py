"""Read-out lab, phase 2: the ridge statistics of a cached network are computed once per feature set and reused for
every penalty and null weight, so a variant costs seconds. Generalises snn_m2.fit_readout (same result for
hp_feat=0, checked by check_equivalence()).

Feature set (k2, hp_feat): the leaky-integrated hidden spikes of each read-out integrator (float, no floor), and
with hp_feat > 0 each feature passed through the circuit's output high-pass of shift hp_feat (out = y - lp >> hp;
lp += out), which is linear: the ridge then fits what the circuit outputs, not what it computes before the
high-pass.
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "4")

import numpy as np  # noqa: E402

from common import SESSIONS  # noqa: E402
from readout_lab import affine, fast_readout  # noqa: E402
from snn_m2 import output_shifts, quantise_readout, r2_neurobench  # noqa: E402


class Leaky:
    """y_t = a y_(t-1) + x_t, run block by block with one matrix product per block (exact up to float rounding)."""

    def __init__(self, a, width, L=256):
        i = np.arange(L)
        d = i[:, None] - i[None, :]
        self.T = np.where(d >= 0, a ** np.clip(d, 0, None), 0.0)          # T[i, j] = a^(i-j), j <= i
        self.p = a ** (i + 1.0)                                          # decay of the state into the block
        self.L, self.state = L, np.zeros(width)

    def __call__(self, x):
        out = np.empty_like(x)
        for lo in range(0, len(x), self.L):
            xb = x[lo:lo + self.L]
            n = len(xb)
            yb = self.T[:n, :n] @ xb + np.outer(self.p[:n], self.state)
            out[lo:lo + n] = yb
            self.state = yb[-1].copy()
        return out


def features(raster, k2, hp_feat=0, block=16384):
    """Yields (start, F) blocks of the features [F(k2[0]) | F(k2[1]) | ...], each high-passed when hp_feat > 0.
    The high-pass z_t = x_t - g lp_t, lp_(t+1) = lp_t + z_t (g = 2^-hp) equals z_t = x_t - g LI(x)_(t-1), with LI a
    leaky integrator of factor 1 - g."""
    H = raster.shape[1]
    R = len(k2)
    integ = [Leaky(1.0 - 2.0 ** (-k), H) for k in k2]
    g = 2.0 ** (-hp_feat) if hp_feat > 0 else 0.0
    hp_li = Leaky(1.0 - g, H * R) if hp_feat > 0 else None
    prev = np.zeros(H * R)                                               # LI(x) of the bin before the block
    for lo in range(0, len(raster), block):
        part = raster[lo:lo + block].astype(np.float64)
        F = np.concatenate([f(part) for f in integ], 1)
        if hp_feat > 0:
            li = hp_li(F)
            shifted = np.vstack([prev[None], li[:-1]])
            prev = li[-1].copy()
            F = F - g * shifted
        yield lo, F


def stats(raster, labels, k2, hp_feat=0):
    """Sufficient statistics of the ridge: n, sum F, F'F, F'y, sum y."""
    P = raster.shape[1] * len(k2)
    s1, s2, sy = np.zeros(P), np.zeros((P, P)), np.zeros((P, 2))
    for lo, F in features(raster, k2, hp_feat):
        s1 += F.sum(0)
        s2 += F.T @ F
        if labels is not None:
            sy += F.T @ labels[lo:lo + len(F)]
    return {"n": len(raster), "s1": s1, "s2": s2, "sy": sy,
            "ysum": labels.sum(0) if labels is not None else np.zeros(2)}


def solve(st, nst, lam, null_weight, ym, H, R):
    """snn_m2.fit_readout from statistics: st of the data, nst of the null raster (target: the mean label ym)."""
    s1, s2, sy = st["s1"].copy(), st["s2"].copy(), st["sy"].copy()
    wsum, ysum = float(st["n"]), st["ysum"].copy()
    if nst is not None and null_weight > 0:
        s1 += null_weight * nst["s1"]
        s2 += null_weight * nst["s2"]
        sy += null_weight * np.outer(nst["s1"], ym)
        wsum += null_weight * nst["n"]
        ysum = ysum + null_weight * nst["n"] * ym
    mu, yw = s1 / wsum, ysum / wsum
    G = s2 - wsum * np.outer(mu, mu)
    b = sy - wsum * np.outer(mu, yw)
    var = np.clip(np.diag(G) / wsum, 1e-18, None)
    W = np.linalg.solve(G + lam * st["n"] * np.diag(var), b)
    return np.stack([W[r * H:(r + 1) * H] for r in range(R)])


class Network:
    """One cached network (raster.py output) with its labels; statistics are computed on demand and kept."""

    def __init__(self, cache, labels):
        self.c, self.labels, self._st = cache, labels, {}

    def part(self, s, which):
        c = self.c["sessions"][s]
        n = c["n_train"]
        return slice(0, n) if which == "train" else slice(n, None)

    def st(self, s, k2, hp_feat):
        key = (s, tuple(k2), hp_feat)
        if key not in self._st:
            c, sl = self.c["sessions"][s], self.part(s, "train")
            self._st[key] = (stats(c["raster"][sl], self.labels[s][sl], k2, hp_feat),
                             stats(c["null"], None, k2, hp_feat))
        return self._st[key]

    def fit(self, k2=(4, 6, 8), hp_feat=0, lam=1.0, null_weight=10.0):
        """Float read-out weights per session, fitted on the training block."""
        H = self.c["H"]
        ws = {}
        for s in SESSIONS:
            st, nst = self.st(s, k2, hp_feat)
            ym = self.labels[s][self.part(s, "train")].mean(0)
            lam_s = lam[s] if isinstance(lam, dict) else lam
            ws[s] = solve(st, nst, lam_s, null_weight, ym, H, len(k2))
        return ws

    def score(self, ws, k2=(4, 6, 8), hp=11, s2=None):
        """Quantise (shared S2), run the exact integer read-out, fit a, b on the training block, R² on validation.
        Also the empty-stream R² proxy: the outputs on the null raster against the first validation labels."""
        if s2 is None:
            s2 = output_shifts([ws[s] for s in SESSIONS], list(k2))
        res = {}
        for s in SESSIONS:
            c = self.c["sessions"][s]
            W2 = quantise_readout(ws[s], s2)
            tr, va = self.part(s, "train"), self.part(s, "val")
            Yt = fast_readout(c["raster"][tr], W2, k2, s2, hp)
            aa, bb = affine(Yt, self.labels[s][tr])
            Yv = fast_readout(c["raster"][va], W2, k2, s2, hp)
            Yn = fast_readout(c["null"], W2, k2, s2, hp)
            lab_v = self.labels[s][va]
            res[s] = {"r2": r2_neurobench(aa * Yv + bb, lab_v),
                      "r2_empty": r2_neurobench(aa * Yn + bb, lab_v[:len(Yn)]),
                      "W2": W2, "s2": s2, "a": aa, "b": bb, "max_abs_w2": int(np.abs(W2).max())}
        return res


def check_equivalence(cache, labels):
    """solve() on statistics equals snn_m2.fit_readout on the same data (hp_feat = 0)."""
    from snn_m2 import fit_readout
    net = Network(cache, labels)
    ws = net.fit()
    s = SESSIONS[2]
    c, sl = cache["sessions"][s], net.part(s, "train")
    ref = fit_readout(c["raster"][sl], labels[s][sl], [4, 6, 8], 1.0, c["null"], 10.0)
    return float(np.abs(ws[s] - ref).max() / np.abs(ref).max())
