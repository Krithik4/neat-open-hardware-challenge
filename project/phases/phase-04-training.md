# Phase 04: hidden-layer training (Track B) and research (Track C)

**Status:** in progress   **Dates:** 2026-12-01 →

## Goal
A training recipe whose validation mean beats the E-009 read-out on the E-001 networks (0.7402) by ≥ +0.01, with
no more spikes per bin; and the time-boxed Track C checks. Plan: `plans/master-plan.md`, Tracks B and C.

## What we did
- B0 (E-016): the 5 E-001 networks rerun with 24-bit membranes (no saturation), best read-out: 0.7392 vs 0.7402
  with the circuit's 14 bits. The integer hidden layer loses nothing (the training models the leak floor already).
- `farm.py --members 1` (one member per network, seed = the first of each pair), for C2.
- C2 farm `C2_one` (one 128-neuron member, seeds 1,3,5,7,9), scored with the best read-out, with and without the input skip path (E-017).
- B1 farm (L = 1 024, warm 256, 6 chunks per session: about the baseline's bins per step) started, then stopped:
  10 training jobs + the gate-level simulation filled 12 GB. Restarts when the power measurement ends.

## Problems → fixes
| Problem | Cause | Fix |
|---|---|---|
| RAM full, 2 GB swap, power measurement at risk | 10 training jobs (~0.7 GB each) next to the GLS | stopped B1; rule: ≤ 5 jobs while a P&R / measurement runs (CLAUDE.md) |
| `pkill -f "farm.py B1…"` killed our own shell (exit 144) | the pattern matched the shell's own command line | use `pgrep -f "[f]arm.py …"` |

## Results
| Exp | What | Val R² (I1 / I2 / I3 → mean) | Verdict |
|---|---|---|---|
| E-016 | B0: no membrane saturation | 0.7779 / 0.6980 / 0.7417 → 0.7392 (vs 0.7402) | no-go, nothing to fix |
| E-017 | C2: one member, best read-out / + skip path | 0.7250 / 0.7263 (two members: 0.7402) | no-go for main line; power-record option |

## Decisions
- B0: no hidden-layer precision fix needed; go straight to training fidelity (B1).
- C2: the second member is worth +0.014; the skip path recovers only +0.001 of it. But one member with the new
  read-out (0.7250) is about where the baseline recipe was (0.7268): a design with half the hidden layer at the
  baseline's accuracy is a possible power record. Not pursued now; rerun with the B1 recipe.

## Next
C2 verdict; B1 farm after the power measurement.
