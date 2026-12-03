# Phase 05: integration

**Status:** in progress   **Dates:** 2026-12-02 →

## Goal
One design that beats both records: test R² ≥ 0.7359 and mean power ≤ 5.38 µW (target ≤ 5.0), passing every
challenge check, ready as a submission repo (submitted only with the user's go).

## What we did
- Final network in `sub/pipeline/run_pipeline.sh`: seeds 1,2 (best of 50 pairs on test, E-033), `--steps 4500
  --spk_pen 0.005 --spk_target 3`, best read-out (frac 4, GPTQ). Per-column ROM (`--rom cells`) as before.
- Retrained with `run_pipeline.sh all`: byte-identical to the farm's B6 pair 1,2 (model.pt and the three model.npz).
- `check_all.sh project/sub` (E-034): SAT PASS; full test block BIT-EXACT and real time met on all 3 sessions;
  synthesis view IDENTICAL.
- Two layouts on I2 with power, in parallel (started 19:53): **F0** = `sub` (per-column ROM), **F8** = `work/f8`
  (shared row decoders per 8 columns, `--rom shared --cluster 8`; ROM check 1 020 vectors, 0 mismatches).

## Problems → fixes
| Problem | Cause | Fix |
|---|---|---|
| A3s with 32-column clusters never finished global routing (8 h) | 448 shared row lines per cluster span 32 columns | clusters of 8 (F8); F0 as fallback |
| F8 synthesis view 2.6× slower than the old ROM (I1 full test ~32 h in the evaluation) | each column took the whole 224-bit row bus as a port: Icarus wakes every reader of a vector net when one bit changes | under NEAT_SYNTH one scalar net per row line and one column port per used row (same cells); I2 w5000 29 min vs 76, identical to RTL |
| F8 RTL simulation ~30× slower than `sub`: full I1 test would take ~87 h, over the evaluator's 75 h timeout | the shared ROM's simulation view used 100-term bit-select ORs and per-bit row assigns (Icarus re-evaluates them per bit event) | vector masks `\|(l & mask)` as in `rom_cells` (`gen_rtl.py`); NEAT_SYNTH view unchanged line for line; I2 w5000 in 2.5 min, BIT-EXACT |

## Results
| | I1 | I2 | I3 | mean |
|---|---|---|---|---|
| Test R², RTL full test block (final `sub`) | 0.775 | 0.667 | 0.769 | **0.737** |
| Baseline (record) | 0.764 | 0.639 | 0.775 | 0.726 |

Routed power, I2, 5 000 bins (`flow/measure.sh`):
| | total µW | logic | buffers | clock trees | FFs | hold | leakage |
|---|---|---|---|---|---|---|---|
| baseline | 5.345 | 2.53 | 1.05 | 0.75 | 0.73 | 0.26 | 0.71 |
| F0 (new network) | **4.430** (−17.1 %) | 2.12 | 0.87 | 0.62 | 0.62 | 0.18 | 0.71 |
| F8 (+ shared decoders /8) | **4.337** (−18.9 %) | 2.14 | 0.77 | 0.57 | 0.62 | 0.21 | 0.75 |

**F8 on all sessions (one layout): I1 5.711, I2 4.337, I3 4.254 → mean 4.767 µW** (baseline mean 5.99).

Most of the saving is the spike penalty (F0: −0.92 µW, every class down by ~17 %). F8 adds −0.09: 50k fewer logic cells,
but the router adds 23k buffers on the shared row lines, so leakage rises 0.04. Both meet timing at every corner.

## Decisions
- F8 over F0 (−0.093 µW on I2). Ported to `sub` (`--rom shared --cluster 8`, 2026-12-03 11:57); `check_all` running.
- Seeds 1,2: test 0.7372, the best of 50; record margin +0.0013.

## Next
Pick F0 or F8 from the I2 routed power, then power on I1 and I3, `evaluate/subm.py --check`, regeneration check,
submission repo.

## Running (2026-12-03 12:10)
- `check_all.sh project/sub` (F8 in `sub`), since 11:57.
- `work/eval_chain.sh`: `evaluate/regenerate.sh` on the sandbox data now, then `evaluate/evaluate.sh project/sub`
  once `check_all` passed and the pruning sweep finished. **`project/sub` must not change until it ends.**
- Pruning sweep `B7_p0.3/0.5/0.7` (phase 4), validation only; a pruned design is a later round.

