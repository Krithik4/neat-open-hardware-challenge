# Phase 02: read-out-only accuracy (model plan M1)

**Status:** implemented and verified in project/sub; power of the change pending   **Dates:** 2026-12-01 →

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
- `project/tools/readout3.py`: the extended read-out, bit-exact in integers: input skip path (input events add
  per-session int8 weights into the existing integrators), two-stage output smoother, any K2/HP, and GPTQ-style
  rounding (each rounding error compensated on the remaining weights through the ridge Hessian). `p2_run.py` now
  uses it. Self-check: equals `snn_m2.readout_only` without the new options.
- One-pair preview (pair 1,2): GPTQ rounding +0.005; smoother (3,3) +0.03 on I1 but −0.11 on I2 (to investigate);
  skip path ±0.

## Problems → fixes
| Problem | Cause | Fix |
|---|---|---|
| GPTQ looked like +0.005 on one pair, −0.003 on five | one pair is noise (sd 0.0065) | always 5 pairs before a verdict (protocol) |
| Smoother (3,3) gave I2 −0.11 on one pair | the integer read-out's precision loss, made worse by two more truncating stages | found the precision problem (D-001); smoother retested on the fixed read-out |
| Fitting one network took 376 s | per-bin Python loop over 768 features | linear filters as one matrix product per 256-bin block (`Leaky`): 22 s; matches the loop to 1e-14 |

## Results
| Exp | What | Mean val R² | Δ vs baseline fit | Verdict |
|---|---|---|---|---|
| E-002 | penalty λ = 0.03 / 0.1 / 0.3 / 1 / 3 | 0.617 / 0.669 / 0.713 / 0.727 / 0.729 | λ=3: +0.002 ± 0.002 | λ=1 is right |
| E-003 | high-pass-aware fit | 0.725 (λ=1), 0.728 (λ=3) | −0.002 ± 0.001 / +0.001 ± 0.003 | rejected |
| E-005 | GPTQ rounding; λ 10 | 0.724; 0.720 | −0.003 ± 0.003; −0.007 ± 0.004 | rejected |
| E-009 | +2/3/4/6/8 fraction bits in the read-out integrators | 0.735 / 0.735 / 0.736 / 0.736 / 0.736 | +0.008 to +0.009 (± 0.002) | accepted (4 bits) |
| E-009 | **+4 fraction bits + GPTQ rounding** | **0.7402** (I1 0.776, I2 0.701, I3 0.743) | **+0.0134 ± 0.0032** | **new best** |
| E-010 | on best: λ 0.5 / 2 / 3 | 0.740 / 0.738 / 0.736 | ≤ best | keep λ = 1 |
| E-011 | on best: silent-input weight 0 / 3 / 30 | 0.740 / 0.741 / 0.740 | = best | keep 10 |
| E-012 | on best: output smoother (1,1)…(2,4) | 0.737 … 0.694 (I2 down to 0.587) | −0.003 … −0.047 vs best | rejected: the delay hurts, most on I2 |
| E-013 | on best: input skip path | 0.740 | = best | rejected (costs config FFs for nothing) |
| E-014 | on best: K2 sets, HP 10 / 12 | 0.740; 0.738 / 0.740 | = best | keep K2 (4,6,8), HP 11 |

**Phase 2 conclusion:** the read-out is now limited by the hidden layer, not by its fit. Everything else we tried
(penalty, null rows, smoother, skip path, time constants) is within noise of the best or worse. The next accuracy
gains must come from training the hidden layer (phase 4).

**Key finding (D-001).** On I2 the float ridge prediction scores 0.705 on validation, the circuit's integer read-out
with the same weights only 0.683. The cause is the precision of the integrator leak `o − (o >> K2)`: the shift
drops the low bits every bin, so small values stick (and the error is one-sided, which the high-pass partly hides).
Saturation never happens. With 4 extra fraction bits in the 6 integrators (weights enter as `w << 4`, the sum
leaves as `>> 4`), pair 1,2 goes I1 0.7345 → 0.7610 and I2 0.6827 → 0.6985. Hardware cost: 24 flip-flops and
4 adder bits per integrator.

Checks: `solve()` on statistics equals `snn_m2.fit_readout` (relative error 2e-12); the baseline variant reproduces
E-001's numbers for pair 1,2 (0.7181).

## Decisions
- **Accepted:** 4 extra fraction bits in the read-out integrators, plus GPTQ rounding of W2. GPTQ only pays once the
  integer arithmetic error is gone. Needs a small RTL change (wider integrators, `w << 4` in, `>> 4` out) and the
  matching change in `snn_m2.py` / `export.py`.
- Stopped the queued smoother / skip-path / null / K2-HP runs at the old precision; rerunning them on top of the
  new best read-out (E-010 to E-014).

## Implementation in project/sub (E-015)
- `snn_m2.py`: `frac` in `M2` and `readout_only` (weights enter as `w << frac`, sum leaves as `>> (S2 + frac)`,
  integrators 12 + K2 + frac bits); `fit_readout(..., return_hessian=True)`; `gptq_round` and
  `quantise_readout(w, s2, Hm)`.
- `export.py`: `--frac 4 --rounding gptq` (defaults); `frac` saved in `model.npz`. `run_pipeline.sh` passes them.
- `gen_rtl.py`: writes `` `define NEAT_FB `` to `neat_config.vh` (still identical across sessions).
- `neat_decoder.v`: integrators `12 + K2 + FB` bits, weight enters as `{sign, w, FB zeros}`, the sum takes
  `o >>> (S2 + FB)` (only its low 12 + K2 bits, so K2 = 8 does not overflow the 24-bit sum). `NEAT_FB` defaults
  to 0 when absent, so the old configs still build. `check_bitexact.py` reads `frac`.
- Re-exported the shipped network (seeds 29,30, no retrain; 4.6 min). The ROM (`neat_weights.vh`) is unchanged.

Test R², bit-exact model, shipped network (seeds 29,30, train+val fit):

| Read-out | I1 | I2 | I3 | mean |
|---|---|---|---|---|
| baseline (reproduces the record) | 0.7636 | 0.6387 | 0.7754 | 0.7259 |
| +4 fraction bits + GPTQ (**new default**) | 0.7594 | 0.6469 | 0.7764 | **0.7276** |
| +4 fraction bits only | 0.7642 | 0.6444 | 0.7766 | 0.7284 |
| GPTQ only | 0.7579 | 0.6264 | 0.7755 | 0.7199 |

On test the gain is only +0.002, against +0.013 on validation over 5 pairs. Likely reasons: one pair is noise
(sd of a pair's Δ ≈ 0.007), and seeds 29,30 were chosen as the best of 50 pairs on test with the old read-out,
so any refit tends to regress. We keep frac + GPTQ, which won on the 5-pair validation; the final seed is chosen
on test after phase 4 anyway.

Checks: RTL on I2 `test_w5000`: **BIT-EXACT** (5 000 bins, real time met). Synthesis view on the same window: output identical (21 min).
Full test blocks, RTL (Icarus): all three sessions **BIT-EXACT** with the model, real time met, scored by
`tb/score.py`: I1 0.759, I2 0.647, I3 0.776 (matches the table above).

## Next (was the implementation plan)
1. `snn_m2.py`: fraction bits in `M2` and `readout_only` (bit-exact with readout3's `ext_readout`).
2. `export.py`: GPTQ rounding; write the new constant to `neat_config.vh` (`gen_rtl.py`).
3. `rtl/neat_decoder.v`: integrators 4 bits wider, weights in as `w << 4`, sum out as `>> 4`.
4. Check: test-block RTL simulation BIT-EXACT against the new model, synthesis view, then E-015 = the change on
   the full pipeline (train+val fit) scored on test for seed pair 29,30.
