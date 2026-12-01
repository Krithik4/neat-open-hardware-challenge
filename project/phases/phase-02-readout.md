# Phase 02: read-out-only accuracy (model plan M1)

**Status:** in progress   **Dates:** 2026-12-01 →

## Goal
Raise validation R² by changing only how the read-out is fitted (per-session weights W2, shifts, affine), with the
hidden layer and the circuit unchanged, so power stays the same. Measured on the 5 networks of E-001, paired against
the baseline read-out. Expected +0.005 to +0.02.

## What we did
- `project/tools/readout2.py`: the ridge statistics of each network are computed once per feature set and reused
  for every penalty and null weight. Features are built block by block with matrix products. The output high-pass
  can be applied to the features (`hp_feat`), so the ridge fits what the circuit outputs.
- `project/tools/p2_run.py`: runs a list of read-out variants on every network of a farm, in parallel, and prints
  mean validation R² per session with the paired Δ to the baseline read-out and the worst empty-stream proxy.
- Experiments: E-002 penalty sweep; E-003 high-pass-aware fit.

## Problems → fixes
| Problem | Cause | Fix |
|---|---|---|
| Fitting one network took 376 s | per-bin Python loop over 768 features | linear filters as one matrix product per 256-bin block (`Leaky`): 22 s; matches the loop to 1e-14 |

## Results
Checks: `solve()` on statistics equals `snn_m2.fit_readout` (relative error 2e-12); the baseline variant reproduces
E-001's numbers for pair 1,2 (0.7181).

## Decisions

## Next
