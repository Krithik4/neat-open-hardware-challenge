"""Read-out lab, extended read-out: the options of the model plan's M1 that change the read-out circuit a little.

The extended read-out, per bin, in this order (integer, as the circuit would compute it):
  for every input event c of the bin:  o[r] += Win[r][c]        (skip path; only with inputs=True)
  o[r] = o[r] - (o[r] >> K2[r])                                  (integrator leak, after the tick)
  for every hidden spike k, ascending: o[r] += W2[r][k]
  y = sum_r (o[r] >> S2[r]);  out = y - (lp >> HP);  lp += out   (high-pass)
  smoother (optional), two stages:  u1 += (out - u1) >> KS1;  u2 += (u1 - u2) >> KS2;  out = u2
Integrators saturate at 12 + K2[r] bits as in the circuit; the high-pass and smoother are modelled without
saturation (their widths are sized to never overflow, checked by max_abs).
Without inputs and smoother this is exactly snn_m2.readout_only (checked by self_check()).

The ridge fits float features that pass through the same linear chain: hidden features F = LI_a(s), input features
a * LI_a(x) (an event is added before the leak), then the high-pass and the smoother as linear filters.
Weights of hidden spikes and inputs share the integrators, so they are quantised together (one gain per axis).
Rounding: "rint" (export.py) or "gptq": weights rounded one at a time, each rounding error compensated on the
remaining weights through the ridge's Hessian (optimal-brain-quantisation order: as given).
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "4")

import numpy as np  # noqa: E402

from common import DATA, SESSIONS, blocks  # noqa: E402
from readout2 import Leaky  # noqa: E402
from readout_lab import affine  # noqa: E402
from snn_m2 import output_shifts, r2_neurobench, readout_only  # noqa: E402

N_IN = 96


def load_inputs(data=DATA):
    out = {}
    for s in SESSIONS:
        d = np.load(data / f"{s}.npz")
        lo, _, hi = blocks(d)
        out[s] = d["spikes"][lo:hi] > 0
    return out


# ------------------------------------------------------------------------------------------------ the integer model
def ext_readout(raster, inputs, W2, Win, k2, s2, hp, smooth=None, leak="floor", frac=0, sat=True):
    """The extended read-out, bit-exact. raster (T, H) bool, inputs (T, 96) bool or None, W2 (R, H, 2),
    Win (R, 96, 2) or None. Returns outputs (T, 2) and the largest |value| of the high-pass/smoother states.
    Circuit variants: leak "floor" (o - (o >> K2), the baseline) or "round" (o - ((o + 2^(K2-1)) >> K2));
    frac: extra fraction bits in the integrators (weights enter as w << frac, the sum leaves as >> frac, the
    integrators are frac bits wider); sat=False: integrators never saturate (diagnostic)."""
    W2 = np.asarray(W2, dtype=np.int64)
    R = W2.shape[0]
    k2 = np.asarray(k2, dtype=np.int64).reshape(R, 1)
    s2 = np.asarray(s2, dtype=np.int64).reshape(R, 1)
    o_max = 2 ** (11 + k2 + frac) - 1 if sat else np.full_like(k2, 2 ** 62)
    half = np.where(k2 > 0, 2 ** np.maximum(k2 - 1, 0), 0) if leak == "round" else np.zeros_like(k2)
    W2 = W2 << frac
    flat = lambda W: W.transpose(1, 0, 2).reshape(W.shape[1], R * 2)
    D = (raster.astype(np.int64) @ flat(W2)).reshape(-1, R, 2)
    A = (raster.astype(np.int64) @ np.abs(flat(W2))).reshape(-1, R, 2)
    use_in = inputs is not None and Win is not None
    if use_in:
        Win = np.asarray(Win, dtype=np.int64) << frac
        Di = (inputs.astype(np.int64) @ flat(Win)).reshape(-1, R, 2)
        Ai = (inputs.astype(np.int64) @ np.abs(flat(Win))).reshape(-1, R, 2)
    o = np.zeros((R, 2), dtype=np.int64)
    lp = np.zeros(2, dtype=np.int64)
    u1 = np.zeros(2, dtype=np.int64)
    u2 = np.zeros(2, dtype=np.int64)
    Y = np.zeros((len(raster), 2), dtype=np.int64)
    big = 0
    for t in range(len(raster)):
        if use_in:
            if np.all(np.abs(o) + Ai[t] <= o_max):
                o = o + Di[t]
            else:
                for c in np.flatnonzero(inputs[t]):
                    o = np.clip(o + Win[:, c, :], -o_max - 1, o_max)
        o = o - ((o + half) >> k2)
        if np.all(np.abs(o) + A[t] <= o_max):
            o = o + D[t]
        else:
            for k in np.flatnonzero(raster[t]):
                o = np.clip(o + W2[:, k, :], -o_max - 1, o_max)
        y = (o >> (s2 + frac)).sum(0)
        if hp > 0:
            y = y - (lp >> hp)
            lp = lp + y
        if smooth:
            u1 = u1 + ((y - u1) >> smooth[0])
            u2 = u2 + ((u1 - u2) >> smooth[1])
            y = u2
        Y[t] = y
        big = max(big, int(np.abs(lp).max()), int(np.abs(u2).max()))
    return Y, big


# ------------------------------------------------------------------------------------------------ the features
def features(raster, inputs, k2, hp_feat=0, smooth=None, block=16384):
    """(start, F) blocks: per integrator r the H hidden features then (with inputs) the 96 input features; then the
    high-pass and the smoother, as linear filters, on every column."""
    H = raster.shape[1]
    R = len(k2)
    a_s = [1.0 - 2.0 ** (-k) for k in k2]
    hid = [Leaky(a, H) for a in a_s]
    inp = [Leaky(a, N_IN) for a in a_s] if inputs is not None else None
    width = R * (H + (N_IN if inputs is not None else 0))
    g = 2.0 ** (-hp_feat) if hp_feat > 0 else 0.0
    hp_li = Leaky(1.0 - g, width) if hp_feat > 0 else None
    prev = np.zeros(width)
    sm = [(2.0 ** -k, Leaky(1.0 - 2.0 ** -k, width)) for k in smooth] if smooth else []
    for lo in range(0, len(raster), block):
        part = raster[lo:lo + block].astype(np.float64)
        cols = []
        for r in range(R):
            cols.append(hid[r](part))
            if inputs is not None:
                cols.append(a_s[r] * inp[r](inputs[lo:lo + block].astype(np.float64)))
        F = np.concatenate(cols, 1)
        if hp_feat > 0:
            li = hp_li(F)
            F = F - g * np.vstack([prev[None], li[:-1]])
            prev = li[-1].copy()
        for gk, li in sm:                       # u_t = (1 - g) u_(t-1) + g x_t
            F = gk * li(F)
        yield lo, F


def stats(raster, inputs, labels, k2, hp_feat, smooth):
    s1 = s2 = sy = None
    for lo, F in features(raster, inputs, k2, hp_feat, smooth):
        if s1 is None:
            P = F.shape[1]
            s1, s2, sy = np.zeros(P), np.zeros((P, P)), np.zeros((P, 2))
        s1 += F.sum(0)
        s2 += F.T @ F
        if labels is not None:
            sy += F.T @ labels[lo:lo + len(F)]
    return {"n": len(raster), "s1": s1, "s2": s2, "sy": sy,
            "ysum": labels.sum(0) if labels is not None else np.zeros(2)}


def solve(st, nst, lam, null_weight, ym):
    """The ridge (snn_m2.fit_readout) from statistics. Returns W (P, 2) and the regularised Gram matrix."""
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
    Hm = G + lam * st["n"] * np.diag(var)
    return np.linalg.solve(Hm, b), Hm


# ------------------------------------------------------------------------------------------------ quantisation
def gptq_round(w, Hm, lim=127):
    """Round w (P,) to integers in [-lim, lim] minimising (w - q)' Hm (w - q) greedily: after each weight is rounded,
    its error is spread over the not-yet-rounded weights with the inverse Hessian (OBQ / GPTQ)."""
    w = w.astype(np.float64).copy()
    P = len(w)
    Hinv = np.linalg.inv(Hm + 1e-12 * np.trace(Hm) / P * np.eye(P))
    U = np.linalg.cholesky(Hinv).T                     # upper: Hinv = U' U
    q = np.zeros(P)
    for j in range(P):
        q[j] = np.clip(np.round(w[j]), -lim, lim)
        e = (w[j] - q[j]) / U[j, j]
        w[j + 1:] -= e * U[j, j + 1:]
    return q.astype(np.int64)


def quantise(Wr, Hms, s2, rounding="rint"):
    """Wr: per session float weights (R, Hx, 2), Hms: per session (Hessians per axis are the same matrix).
    One gain per axis and session; returns int weights (R, Hx, 2)."""
    R, Hx, _ = Wr.shape
    scale = np.concatenate([np.full(Hx, 2.0 ** s2[r]) for r in range(R)])      # per feature (r-major)
    flat = Wr.reshape(R * Hx, 2) * scale[:, None]
    g = np.abs(flat).max(0) / 127.0
    out = np.zeros((R * Hx, 2), dtype=np.int64)
    for i in range(2):
        target = flat[:, i] / g[i]
        if rounding == "gptq":
            D = (g[i] / scale)                                                   # integer unit -> feature weight
            out[:, i] = gptq_round(target, Hms * np.outer(D, D))
        else:
            out[:, i] = np.rint(target).astype(np.int64)
    return out.reshape(R, Hx, 2)


# ------------------------------------------------------------------------------------------------ one network
class ExtNetwork:
    def __init__(self, cache, labels, inputs):
        self.c, self.labels, self.inputs, self._st = cache, labels, inputs, {}

    def sl(self, s, which):
        n = self.c["sessions"][s]["n_train"]
        return slice(0, n) if which == "train" else slice(n, None)

    def st(self, s, k2, hp_feat, smooth, use_in):
        key = (s, tuple(k2), hp_feat, tuple(smooth) if smooth else None, use_in)
        if key not in self._st:
            c, tr = self.c["sessions"][s], self.sl(s, "train")
            x = self.inputs[s][tr] if use_in else None
            xn = np.zeros((len(c["null"]), N_IN), dtype=bool) if use_in else None
            self._st[key] = (stats(c["raster"][tr], x, self.labels[s][tr], k2, hp_feat, smooth),
                             stats(c["null"], xn, None, k2, hp_feat, smooth))
        return self._st[key]

    def run(self, k2=(4, 6, 8), hp=11, hp_feat=0, lam=1.0, null_weight=10.0, smooth=None, inputs=False,
            rounding="rint", s2=None, leak="floor", frac=0):
        H, R = self.c["H"], len(k2)
        Hx = H + (N_IN if inputs else 0)
        ws, hms = {}, {}
        for s in SESSIONS:
            st, nst = self.st(s, k2, hp_feat, smooth, inputs)
            ym = self.labels[s][self.sl(s, "train")].mean(0)
            lam_s = lam[s] if isinstance(lam, dict) else lam
            W, Hm = solve(st, nst, lam_s, null_weight, ym)
            ws[s] = W.reshape(R, Hx, 2)
            hms[s] = Hm
        if s2 is None:
            s2 = output_shifts([ws[s] for s in SESSIONS], list(k2))
        res = {}
        for s in SESSIONS:
            Wq = quantise(ws[s], hms[s], s2, rounding)
            W2, Win = Wq[:, :H], (Wq[:, H:] if inputs else None)
            c = self.c["sessions"][s]
            tr, va = self.sl(s, "train"), self.sl(s, "val")
            xi = self.inputs[s] if inputs else None
            kw = {"leak": leak, "frac": frac}
            Yt, b1 = ext_readout(c["raster"][tr], xi[tr] if inputs else None, W2, Win, k2, s2, hp, smooth, **kw)
            aa, bb = affine(Yt, self.labels[s][tr])
            Yv, b2 = ext_readout(c["raster"][va], xi[va] if inputs else None, W2, Win, k2, s2, hp, smooth, **kw)
            xn = np.zeros((len(c["null"]), N_IN), dtype=bool) if inputs else None
            Yn, _ = ext_readout(c["null"], xn, W2, Win, k2, s2, hp, smooth, **kw)
            lab_v = self.labels[s][va]
            res[s] = {"r2": r2_neurobench(aa * Yv + bb, lab_v),
                      "r2_empty": r2_neurobench(aa * Yn + bb, lab_v[:len(Yn)]),
                      "s2": [int(x) for x in s2], "max_state": max(b1, b2)}
        return res


def self_check(cache):
    """ext_readout without inputs and smoother equals snn_m2.readout_only."""
    rng = np.random.default_rng(1)
    r = cache["sessions"][SESSIONS[1]]["raster"][:20000]
    W2 = rng.integers(-127, 128, size=(3, r.shape[1], 2))
    a, _ = ext_readout(r, None, W2, None, (4, 6, 8), (0, 0, 1), 11)
    b = readout_only(r, W2, (4, 6, 8), (0, 0, 1), 11)
    return bool(np.array_equal(a, b))
