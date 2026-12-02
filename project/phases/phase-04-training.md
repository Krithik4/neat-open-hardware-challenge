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
  10 training jobs + the gate-level simulation filled 12 GB. Rerun after the measurement: 18 min per pair (E-019).
- WSL memory raised from 12 to 24 GB (`C:\Users\krith\.wslconfig`), so training sweeps run next to the power runs.
- New training options in `snn_train.py`, all off by default (default training checked **byte-identical** to the
  committed script, 30 steps, seeds 29,30):
  - `--in_drop p`: silence each input channel for a whole chunk with probability p (B3 channel dropout)
  - `--sg s`: slope of the surrogate derivative (was fixed at 5)
  - `--spk_pen w --spk_target r`: penalty w·max(0, spikes per bin − r)² per member, gradient added to dL/dS (B4)
- Sweep started 23:25 (5 pairs each, train-only fit): `B2_steps3000`, `B2_drop02` (neuron dropout 0.2),
  `B2_sg3`, `B3_indrop01`, `B3_indrop02`, `B4_pen` (0.005, target 5 per member).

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
| E-019 | B1: chunks L 1 024, warm 256 | old read-out 0.7313 (vs 0.7268); best read-out 0.7803 / 0.7010 / 0.7418 → 0.7410 (vs 0.7402) | no-go: +0.0008 |

| E-022 | B2–B4 sweep, best read-out | steps 3000 **0.7505** (+0.0103); penalty 0.7402 (±0, −14 % spikes); drop 0.2 0.7367; sg 3 0.7241; in_drop 0.1/0.2 0.7317/0.7189 | steps 3000 go; penalty go (power); rest no-go |
| E-023 | aux input-prediction loss 0.1 / 0.3 | 0.7385 / 0.7329 | no-go |

## Decisions
- B0: no hidden-layer precision fix needed; go straight to training fidelity (B1).
- C2: the second member is worth +0.014; the skip path recovers only +0.001 of it. But one member with the new
  read-out (0.7250) is about where the baseline recipe was (0.7268): a design with half the hidden layer at the
  baseline's accuracy is a possible power record. Not pursued now; rerun with the B1 recipe.

- B1: longer chunks fix what the new read-out already fixed (+0.0045 with the old read-out, +0.0008 with the new);
  not worth 2× training time. B2/B3 run on the default chunks.

- **The recipe was under-trained**: 3 000 steps instead of 1 500 gives +0.010 on validation with the best read-out,
  every session up (I1 +0.016, I2 +0.010, I3 +0.008), and 6 % fewer spikes. First real accuracy gain of the project.
- The spike penalty keeps R² and cuts spikes 14 %: it goes into the recipe for power.
- Regularisers (more dropout, input-channel dropout, aux loss) all hurt: the network is not overfitting, it is
  under-trained. Next: longer training, penalty on top (running: `B2_s4500`, `B2_s3000_pen`).
- Problem → fix: the four synthesis proxies crawled (~165 of 1 000 bins in 2.3 h) with 12–16 training jobs next to
  them (load 41 on 20 threads). Fix: a1b and the baseline proxy stopped; CPU budget rule: simulations + P&R +
  training ≤ ~20 threads.

## Next
Score the B2/B3/B4 sweep (paired against E-009, best read-out); stack the winners; aux rate loss if none moves.
