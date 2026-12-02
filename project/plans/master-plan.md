# Master plan: three tracks, one submission

**Updated 2026-12-01** after phase 2 and the external review (`research/strategy-review.md`). Detailed idea lists
stay in `model-plan.md` (M) and `arch-plan.md` (A); this file sets the order, the gates and the compute.

## Where we stand
| | R² (test) | µW (mean) | Cells | Note |
|---|---|---|---|---|
| Record (baseline) | 0.7259 | 5.99 | 260 250 | best of 50 seed pairs |
| `sub/` now (E-015) | 0.7276 | not measured yet (+24 FFs, ≈ same) | ≈ 260 300 | 4 fraction bits + GPTQ read-out, bit-exact RTL |
| Accuracy record line | ≥ 0.7359 | ≤ 10 | ≤ 300k | |
| Power record line | ≥ 0.72590313 | ≤ 5.38 | | |
| **Our target** | **≥ 0.745** | **≤ 5.0** | | strongest entry, not the minimum |

Validation reference (E-001, 5 pairs, train-only fit): 0.7268 ± 0.0065; with the new read-out 0.7402.

## Limits that shape the schedule
| Job | Time | RAM | Parallel |
|---|---|---|---|
| Train one seed pair (1 thread) | 7–10 min | 0.6–0.8 GB | ≤ 5 while a measurement runs, ~12 otherwise |
| Export + raster of one network | ~5 min | ~2 GB | with the farm |
| Read-out experiment on cached rasters | seconds–minutes | small | yes |
| RTL sim, full test block | 35 min–2 h | small | 3 at once |
| Synthesis view, 5 000 bins | 21 min | ~3 GB | 1 |
| `SYNTH_ONLY` harden (cell count) | minutes | ? | 1 |
| P&R (`harden.sh`) | **4 h 8 min** | **8.8 GB** | **1, alone** |
| Power, 5 000 bins (`measure.sh`) | 4–5 h (measuring now) | ~7 GB | 1, alone |

The physical flow is the bottleneck: **one P&R or measurement at a time, about 2 routed A/Bs per day**, run
overnight. So every track screens cheaply first (validation in Python, synthesis-level power) and sends only
finalists to P&R.

## Track A: RTL and power (network frozen, bit-exact)
Goal: ≤ 5.2 µW on the current network, then ≤ 5.0 µW with Track B's sparser network.

| ID | Experiment | Depends on | Accept (go) | No-go | Compute |
|---|---|---|---|---|---|
| A0.1 | Baseline I2 power, 5 000 bins, by class and function | running | within 1 % of 5.345 µW | > 3 % off: find why before any A/B | running |
| A0.2 | **Synthesis-level power proxy** (Yosys netlist + OpenSTA, no parasitics, 1 000-bin VCD) | A0.1 | ranks baseline classes like the routed run; repeat noise < 1 % | does not rank: fall back to routed 1 000-bin runs | ~1 day to build |
| A0.3 | `check_all.sh`: bit-exact ×3 full test, synth view, SAT | — | runs unattended | — | hours |
| A0.4 | Measure E-015 (`sub/` now) on I2 | A0.1 | ≤ 5.35 µW + 0.5 % | | 1 night |
| **A1** | Operand isolation: (a) weight operand gated by add enable, (b) row-code lines gated | A0.2 | proxy −0.2 µW or more; then routed I2 −3 % or more | < 1 % on the proxy | 2 days + 1 night |
| A2 | Grant tree or registered grant; y-sum / high-pass isolated | A1 | routed −1 % or more | below noise | 1 day + 1 night |
| A2b | One spike per group per cycle | model check: no read-out saturation on all streams | bit-exact on all streams and −2 % or more | any mismatch | 1 day |
| A3 | Local code-line inverters; utilisation 22 / 25 % | A1 | routed −2 % or more, timing at 9 corners | does not route / below noise | 2–3 nights |
| A4 | ROM encoding for the pruned network (sign-magnitude, sparse rows) | B4 | cells and routed µW down | | with B4 |
| A5 | Hold-cell reduction; idle values | A1–A3 | −0.05 µW, timing at 9 corners | | low priority |

## Track B: accuracy and hardware-aware training
Goal: a **recipe** whose validation mean beats E-009 (0.7402) by ≥ +0.01, so that the best of 50 pairs clears
0.745 on test, with spikes per bin ≤ the baseline's.

| ID | Experiment | Depends on | Accept (go) | No-go | Compute |
|---|---|---|---|---|---|
| **B0** | Hidden layer fidelity: float vs. integer hidden layer, validation (as D-001 did for the read-out) | — | gap > 0.005: fix it first (fraction bits or training) | gap < 0.005: skip | hours |
| **B1** | Long chunks: L = 1 024 / 2 048 with warm-up 256; carried state | — | paired +2 SE, no session −0.005 | | 5 pairs × 3 variants, ~3 h |
| B2 | Membrane saturation in training; more steps (2 000–3 000); lr schedule; surrogate slope | B1 | same rule, each alone, then together | | ~3 h per sweep |
| B3 | Aux next-bin rate loss (Poisson); channel dropout; aux acceleration loss | B1 | same rule; I2 should move | | ~3 h per sweep |
| B3b | Learned K1 per neuron in {3..7} | B1 | same rule | | ~3 h |
| **B4** | Spike penalty (target 8–10 / bin) + gradual pruning to 30–50 % + ROM cell count of each net | B1–B3 best | R² within −0.003 of the best, ≥ 20 % fewer spikes or ≥ 30k fewer cells | R² loses > 0.005 | ~1 day |
| B4b | 6-bit weights (QAT) | B4 | as B4 | | ~3 h |
| B4c | Third member, funded by B4 | B4, A4 | +0.008 val, cells ≤ 300k, µW ≤ target | | ~1 day |
| B5 | **Confirm** the final recipe on 15 new pairs (seeds 101–130) | B1–B4 | gain holds (> 2 SE) | gain halves: re-check | ~2 h |
| B6 | **Final pick**: 50 pairs on train+val (seeds 1–100, as the baseline), score on test, ship the best | B5 | best ≥ 0.745 | < 0.736: no accuracy record, see Integration | ~2 h |

Every B run logs spikes per bin per session (free power estimate: 0.18 µW per spike per bin).

## Track C: higher-upside research (time-boxed, Python first)
| ID | Experiment | Depends on | Accept (go) | No-go | Compute |
|---|---|---|---|---|---|
| **C2** | One 128-neuron member + input skip path vs. two members (validation, 5 pairs) | — | within −0.005 of two members: start a 1-member design (≈ −2 µW, half the ROM) | worse by > 0.01 | 1 farm run, ~2 h |
| C4 | DWN feasibility (traces → thermometer → shared LUTs → per-session affine + high-pass); hybrid on SNN integrators | B1 first result | pure: ≥ E-001 val; hybrid: +0.01 over SNN, and a credible cost estimate | neither, after 2 days | 1–2 days |
| C1 | Serialisation: half-page energy estimate only | A0.1 breakdown | estimate > 0.5 µW saving | otherwise drop | 2 h |
| C3 | ROM-aware co-design = B4 + A4 with the generated cell count in the loss | B4 | see B4 | | — |

## How the tracks meet
1. **G0** (now): baseline reproduced here. Missing: A0.1 power.
2. **G1** per idea: its own gate in the tables above.
3. **G2 integration**: B's best recipe → regenerate the ROM → apply A1–A3 (and A4) → `check_all.sh` → P&R →
   routed I2 1 000 and 5 000 bins. Effects are not additive; the combined design is measured on its own.
4. **G3**: all three sessions, 5 000 bins each, one at a time (3 nights); 9 corners; empty stream.
5. **G4**: `evaluate/regenerate.sh` twice identical; `subm.py --check`; present to the user for approval. We
   never submit automatically.

If C2 wins, the network shape changes: Track A's changes are generic (adder isolation, grant, fanout) and carry
over; Track B reruns B4 on the one-member net.

**Fallback.** If B misses 0.736, submit the power record: B's best network at ≥ 0.7259 on test with A's circuit at
≤ 5.38 µW. One entry only (RULES §3: one record per team per month, no chains).

## Order for the next days
| When | Track A | Track B | Track C |
|---|---|---|---|
| Now | A0.1 finishes; A0.3 script | B0 fidelity check; B1 farm | C2 farm |
| Next | A0.2 proxy; A1 RTL + proof | B1 verdict → B2 / B3 | C1 estimate |
| Then | A1 routed (night); A2; A3 (nights) | B4 sparsity | C4 time-box |
| Last | integration G2–G4 | B5 confirm, B6 final pick | — |

Memory rule (measured): WSL now has 24 GB (was 12). 4 synthesis proxies + 12 training jobs fit with 4 GB left;
an Icarus compile of a flat netlist peaks at ~5 GB. A P&R (8.8 GB) or measurement (7.4 GB) leaves room for ~10 jobs.
