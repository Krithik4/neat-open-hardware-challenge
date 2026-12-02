# Assessment of the external strategy review (RECORD_STRATEGY_REVIEW.md, 2026-12-01)

The review is a snapshot of the repository from before phase 2 ran. Most of it restates our own plans
(`plans/model-plan.md` M1–M6, `plans/arch-plan.md` A0–A6, `plans/eval-protocol.md`), reorganised into three
tracks. What it adds: the three-track layout, a confirmation seed set, partial serialisation (C1), a hybrid
linear + smaller SNN (C2), ROM-aware co-design as its own research line (C3), and more infrastructure. Each point is
checked below against the code, RULES.md and our measured results. The resulting plan is `plans/master-plan.md`.

Labels: **done** (already implemented or measured), **rejected** (we measured it, no gain), **adopt**, **adapt**
(good idea, changed), **skip** (wrong, or not worth it here), **new** (something the review missed).

## 1. Facts in the review that are out of date or wrong
| Review says | Actually | Source |
|---|---|---|
| Baseline P&R and power on this machine still pending | P&R done: PASS in 248 min, 260 250 cells, 0 DRC, 8.8 GB peak. I2 power: running | `phases/phase-01-docs-harness.md` |
| The agent guide is missing | `project/CLAUDE.md` exists (root `CLAUDE.md` imports it) | — |
| No candidate has changed the record line yet | True. Our current `sub/` scores test 0.7276 (bit-exact RTL, all 3 sessions): not a record (needs 0.7359) | E-015 |
| B1 read-out sweeps are "first priority" | **All done** (E-002 to E-014). Only one thing worked: 4 fraction bits in the integrators + GPTQ rounding (+0.0134 ± 0.0032 val). The review missed this finding (D-001), which none of the plans had predicted | `phases/phase-02-readout.md` |
| Energy proxy P ≈ 0.71 + (4.4 + 1.29 E + 0.73 S)/4 µW | Correct, and it is ours; it is a 3-session fit, not validated out of sample | `research/baseline-circuit.md` |
| "Seed changes alone do not establish a record" | Correct (RULES §3: a record must change design or training). Also: the final seed may be chosen on test, as the baseline did from 50 pairs | RULES.md l.28–30, l.125 |

## 2. Point-by-point
### Phase 01 infrastructure (review §3)
| Item | Verdict | Why |
|---|---|---|
| Baseline P&R / power reference | done / running | see above; I1 reference later, only if a change acts mainly on events |
| Cache integrity (key rasters by weights, split, version) | **adapt** (cheap) | the raster cache already stores W1, Wr, B, k1; add a hash of the model file + `--fit` and check it on load. No database |
| Automated equivalence | **adopt** as one script | `check_all.sh`: bit-exact full test ×3, synth view on w5000, SAT proof if cells changed. Today these are separate commands |
| Candidate registry | **adapt** | one table `experiments/candidates.md` (ID, parent, change, seeds, val R², test R², µW, cells, status). Commit hashes come from the user's commits. A database is overkill for two people |
| Synthesis screening | **adopt** | `SYNTH_ONLY=1 flow/harden.sh` exists; add a parser for cell counts by hierarchy |
| Quick power harness on 1 000-bin windows, I2 + I1 | **adapt** | the real bottleneck is **P&R (4 h, 8.8 GB): one physical job at a time on 12 GB**, i.e. ~2 full A/Bs per day. We add a **synthesis-level power proxy** (new, below) and keep routed 1 000-bin runs for finalists |
| Resource scheduler | **skip** | one rule instead: at most one P&R or `measure.sh` at a time; seed farms ≤ 8 jobs while one runs |
| Worktrees / branches per track | **skip** | the user commits by hand. Tracks touch different files (A: `rtl/`, `pipeline/cells/`; B: `pipeline/*.py`; C: `project/tools/` prototypes). One branch, one candidate table |

### Track B, model (review §5)
| Item | Verdict | Why |
|---|---|---|
| B1.1 high-pass-aware ridge | **rejected** E-003 | −0.002 ± 0.001; the affine fit absorbs it |
| B1.2 λ per session / axis | **rejected** E-002, E-010 | λ = 1 is the optimum; per-session λ was inside the noise |
| B1.3 integer-aware rounding, use int8 range | **done** E-009 | GPTQ rounding + fraction bits; S2 stays 0 (output_shifts) |
| B1.4 null weight, K2 / HP, gains | **rejected** E-011, E-014 | flat |
| B1.5 two-pole smoother | **rejected** E-012 | the delay hurts, I2 down to 0.587 |
| B1.6 input skip path | **rejected** E-013 | +0.000 on top of the SNN; note for C2 below |
| B2 training fidelity (L ≥ 1 024, saturation, steps, lr, surrogate) | **adopt**, top of Track B | the biggest untested lever; check: training already models the hidden leak's floor (`snn_train.py:153`), not the membrane saturation; its read-out is linear, which the fraction bits now make closer to the circuit |
| B3 aux rate loss, kinematic losses, channel dropout | **adopt** | free in hardware |
| B3 distillation from a float GRU teacher | **adapt**, later | teacher training must fit in the 48 h sandbox run and be deterministic on CPU; only if B2/B3 leave a gap |
| B3 per-session channel remap | **adapt**, low | legal as a parameter (RULES l.239 forbids choosing between fixed per-session networks, not a remap), but ~700 FFs + a mux per event; costs power |
| B3 learned K1 3–7 | **adopt**, cheap | constants per neuron, no hardware cost |
| B4 spike penalty, gradual pruning, 6-bit QAT, ROM cost proxy | **adopt** | merge with A4/C3: the ROM-cost proxy is fitted on generated ROM cell counts (synthesis only, minutes) |
| B4 third member | **adopt**, conditional | only if pruning frees ≥ 60k cells and its µW |

### Track A, hardware (review §6)
| Item | Verdict | Why |
|---|---|---|
| A1 operand isolation, variants a/b/c | **adopt**, top of Track A | note (b) gating the row lines also quiets the ROM trees (137k cells); test (a) and (b) |
| A2 priority tree / registered grant; isolate y-sum and high-pass | **adopt** | bit-exact by construction |
| A2 one spike per group per cycle | **adapt** | only if the model shows no read-out add ever saturates; with 4 fraction bits saturation is still never reached (D-001), so likely bit-exact; check on all train/val/test streams |
| A3 local code-line buffering, utilisation 22–25 % | **adopt** | utilisation is a free design choice; 4–6 % effect (RULES l.117) |
| A4 ROM encoding (sparse, sign-magnitude, codebooks) | **adopt** with B4 | measure generated netlists, not sparsity |
| A5/A6 hold cells, idle values | **adopt**, low | ≤ 0.1 µW each |
| Dead-end list | **agree** | it is our list |

### Track C, research (review §7)
| Item | Verdict | Why |
|---|---|---|
| C1 partial serialisation | **skip RTL; paper estimate only** | energy per bin does not depend on the clock period (measured), so slack is worth nothing by itself. Serialising does not shrink the ROM (same weights) and adds state muxes: each event would read and write 256 × 14-bit membranes through muxes, which costs more switching than the parallel adders it replaces. Only leakage of the 256 adders (~0.1 µW) is saved. We write a half-page estimate; RTL only if it shows > 0.5 µW |
| C2 hybrid: linear branch + smaller residual SNN | **adapt**, high upside for power | E-013 shows a linear input path adds nothing to the 2 × 128 SNN. The open question is the other direction: does **one** 128 member + input path match two members? Half the neurons and ROM would save ~2 µW. One farm run answers it (Python, no RTL) |
| C3 ROM-aware co-design | **adopt**, merged with B4/A4 | one experiment line, not three |
| C4 DWN | **adopt** as time-boxed (1–2 days) | as in M6; after B2 has a first result |

### Evaluation (review §8)
| Item | Verdict | Why |
|---|---|---|
| ≥ 5 pairs, paired Δ, > 2 SE, no session drop > 0.005 | **done** | `plans/eval-protocol.md` |
| Confirmation seed set separate from sweeps | **adopt** | seeds 1–10 for screening (E-001), 101–130 for confirmation (15 pairs, ~1.5 h with 10 jobs) |
| Full-stream equivalence, synth view, SAT, routed check | **done** for E-015 | to automate (`check_all.sh`) |
| Regenerate twice, `subm.py --check` | **adopt** at the end | already in the protocol |

## 3. What the review missed
1. **The fraction-bit result (D-001, E-009, E-015).** The integer read-out lost 0.01–0.03 R² to the floor of its leak.
   Lesson: check every integer stage against its float version before tuning around it. The next place to run the
   same check is the **hidden layer** (new experiment B0: float vs integer hidden layer on validation).
2. **Selection bias and the final pick.** The record 0.7259 is the best of 50 seed pairs (recipe mean 0.705 ±
   0.011). Our E-015 refit of that one pair gained only +0.002 on test, against +0.013 on validation: the best of 50
   regresses. So: (a) judge recipes by their validation mean, never by one pair; (b) for the final pick, train **50
   pairs** like the baseline (≈ 1 h with 10 jobs), so the comparison is like for like. A recipe needs a mean gain of
   ≈ +0.01 to +0.015 to clear 0.736 with the best of 50.
3. **A synthesis-level power proxy.** With P&R at 4 h and one job at a time, Track A cannot iterate on routed
   numbers. A Yosys netlist + OpenSTA power without parasitics on a 1 000-bin VCD should rank logic changes (A1, A2)
   in under an hour. Validate it once: baseline vs. routed per class.
4. **Power and accuracy are coupled in Track B.** Spikes per bin set ~0.18 µW per spike/bin. Every B experiment
   must log spikes per bin per session, so B4 has a free power estimate from day one.
5. **The record rule decides the submission.** RULES §3: one record per team per month, and no chains of small
   records. So we submit once, with the strongest combined design, as the review also says. A power-only entry
   (Track A on the baseline network) is a fallback, not a step.

## 4. Net effect on the plan
Kept unchanged: A1–A5, M2–M4, M6, the protocol. Removed from the backlog (already measured): the read-out sweeps.
Added: B0 hidden-layer fidelity check, confirmation seed set, 50-pair final pick, synthesis-level power proxy,
C2 one-member + input path, C1 paper estimate. Organised as three tracks in `plans/master-plan.md`.
