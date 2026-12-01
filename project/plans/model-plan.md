# Model plan: higher R², and a network that is cheaper to run

Starting point: the baseline network (`research/baseline-model.md`): recurrent integer SNN, 2 × 128 LIF neurons,
3 read-out integrators per axis, output high-pass, test R² 0.7259 (seed-pair mean 0.705 ± 0.011).
Target: a **recipe** whose seed mean beats the baseline recipe's by ≥ 0.02 on validation, so that the best seed
clears 0.736 on test, while making the circuit cheaper (fewer spikes, sparser weights).

Each item: hypothesis → change → expected effect → circuit impact. Status lives in the phase docs and
`experiments/log.md`.

## M0. Harness (phase 1)
- `--fit train` switch in `snn_train.py` / `export.py` for honest validation.
- Seed farm: N single-thread trainings in parallel (20 threads; ~10 min per pair).
- Hidden-raster cache (`M2.run(..., return_spikes=True)` → `.npz`) so read-out work takes seconds.
- Reference: the baseline recipe, 5–10 seed pairs, validation R² per session.

## M1. Read-out only (phase 2), circuit unchanged, power unchanged
| Idea | Why | Expected |
|---|---|---|
| **High-pass-aware ridge**: high-pass the features (same filter as the circuit) before the ridge, or fit end to end on `readout_only` outputs | the circuit subtracts the running mean but the fit does not know it | +0.005–0.02 |
| **λ per session and axis**, chosen on validation | λ = 1·n everywhere; I2 over-fits most (fit 0.746 → test 0.639) | +0.003–0.01, mostly I2 |
| **Integer-aware rounding**: coordinate descent on int8 W2 against the exact integer read-out | `np.rint` ignores interaction with the floors and the gain | +0.001–0.005 |
| **Use the int8 range**: non-zero S2, per-integrator gains | integrator 3 uses |W2| ≤ 46 | small, free |
| **Smoothed fit target** (low-passed velocity for the ridge only; score stays raw) | less label noise in the fit | ±, test |
| **Null-weight / null-bins** tune | 10 was not searched; costs −0.002 | small |
| **K2 / HP grid** (e.g. K2 = 3,5,7,9; HP = 10–12): constants change, so a small RTL change | time constants were chosen once | ±0.01 |

## M2. Training fidelity (phase 4)
| Idea | Why | Expected |
|---|---|---|
| Longer chunks (L = 1024, warm 256) or a curriculum | integrators span 256 bins, high-pass ~2 048; L = 256 cannot learn them | +0.005–0.02 |
| Membrane saturation in the forward pass | the circuit saturates, training does not | small, removes a mismatch |
| High-pass + exact integrator floor in the training read-out | train what the circuit computes | +0.005 |
| More steps (2 000–3 000) / lr schedule search | loss still falling at 1 500 | small |
| Surrogate slope, dropout, init, EMA search (on validation) | never searched | small each |

## M3. Generalisation, aimed at I2 (phase 4)
| Idea | Why | Expected |
|---|---|---|
| **Auxiliary rate-reconstruction head** (Poisson NLL of next-bin input from hidden state; training only) | +0.03 in AEGRU; free in hardware | +0.005–0.02 |
| Input channel dropout / spike jitter augmentation | firing drifts within and across sessions | +0.005 |
| Distillation from a float GRU teacher trained by the pipeline (train only) | smoother, denoised targets | ±, test |

## M4. Power-aware training (phase 4), also changes the circuit
| Idea | Why | Expected |
|---|---|---|
| **Spike-rate penalty** (target ~8–10 spikes/bin per network vs 10–14 now) | 0.73 nJ per spike + a cycle each | −0.2 to −0.6 µW, R² ±0 if tuned |
| **Gradual magnitude pruning** of W1/Wr to 30–50 % zeros | zero weights delete ROM gates (137k cells), less switching and leakage; literature: ~free | −0.3 to −0.8 µW, frees cells |
| Small-magnitude weight preference (L1) | fewer ones in each ROM column | small |
| **Third ensemble member** funded by pruning | +0.022 vs +0.014 on validation (authors) | +0.008 R², costs power back |

## M5. Outside-the-box (explore only after M1–M4 are measured)
| Idea | Why | Hardware cost |
|---|---|---|
| **Per-session channel remap** (96 × 7-bit table in config FFs, applied to `ev_ch` before the ROM) | sessions differ mainly in what the channels mean; a shared W1 plus a per-session permutation/merge may fit I2 better. It is a parameter, not a choice of fixed networks | ~700 FFs + a 96:1 mux per event |
| **Linear input skip path**: per-session weights from each input channel straight into the read-out integrators | adds a direct linear decoder (starter: 0.41 alone) to the SNN read-out; ridge-fitted per session | 96 × 2 × 3 B config FFs; 6 adds per event |
| **Learned K1 per neuron** (from {3..7}) | heterogeneous time constants help in the literature | constant per neuron: free |
| **Output IIR smoother** before the high-pass | literature +5–8 % on unsmoothed SNNs; ours already has slow integrators, so maybe less | a 2-tap shift-add per axis |

## Decision order
M0 → M1 (cheap, certain) → M2/M3 on validation → M4 (accuracy-neutral power) → M5 only if the target is not met.
Every accepted change keeps `snn_m2.py` bit-exact with the RTL.
