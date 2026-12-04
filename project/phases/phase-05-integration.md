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

## Official evaluation (2026-12-04, `work/eval_final2/eval/report.md`, copy: `phase-05-evaluation-report.md`)
**Eligible: yes. Score 0.7372 at 4.740 µW** (record 0.7259 at 5.985 µW): both records.

| | I1 | I2 | I3 | mean |
|---|---|---|---|---|
| test R² | 0.7752 | 0.6674 | 0.7690 | **0.7372** |
| power µW | 5.672 | 4.314 | 4.234 | **4.740** |
| baseline power µW | 7.146 | 5.345 | 5.465 | 5.985 |

Regeneration identical on all 3; synthesis view = RTL on the whole test blocks; empty-stream R² −0.001 to −0.003;
layout 232 978 cells, timing met at all 9 corners. Committee notes: one slew violation on the `clk` port at the slow
corner (the baseline has the same); a `__pycache__` file that only exists in the working copy.

To do before sending: team, design name and notes in `submission.json`; own README; separate public repo
(the template forbids a fork); `evaluate/submit.sh --check-only` on the pushed commit.

## Submission (2026-12-04)
- Repository: https://github.com/Krithik4/neat-ks2-decoder, commit `9b16fb1eb4f802260700c0cca34384cbcdf0acfa`.
- `evaluate/submit.sh --check-only`: the files pass; team "KS^2". The pushed rtl/, pipeline/, models/ and read-out
  constants are byte-identical to the evaluated `project/sub` (only README, team, design name and notes differ).
- Next: the team e-mails info@neat-symposium.org with the address, the hash and the members' names.
- E-mail sent 2026-12-04. Upstream checked the same day (`git fetch upstream`): flow/, scoring, data and interface
  unchanged; `tb/tb_neat.v` only flushes its progress lines; `evaluate/` changes are queue bookkeeping. Rules 1.1:
  network and training settings may also be chosen on the test score.
- **Standing:** J.d'Arc set a record before us, **0.7447 at 6.37 µW** (received 2026-12-03). The next record needs
  R² ≥ 0.755, or R² ≥ 0.7447 at ≤ 5.73 µW. Ours (0.7372 at 4.740 µW) is eligible but no record; every team in either
  table is invited as co-author of the summary paper. Three submissions are queued ahead of ours (smallwave ×2,
  MASIHA). A newer submission replaces ours only while ours waits.
- Decision (user): wait for the organisers' evaluation; no replacement for now. If revisited, the target is
  +0.0075 R² within ~1 µW of headroom (ideas: per-session input layer, weaker spike penalty, larger or third member
  with pruning).

