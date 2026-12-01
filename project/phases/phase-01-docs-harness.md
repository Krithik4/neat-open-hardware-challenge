# Phase 01: docs and harness

**Status:** in progress   **Dates:** 2026-12-01 →

## Goal
The docs folder exists, and we can measure ideas quickly and honestly: validation R² over many seeds in one run,
read-out experiments in seconds, and the baseline's P&R and power reproduced on this machine as the power
reference.

## What we did
- Created `project/` with the agent guide (`CLAUDE.md`, imported by the root `CLAUDE.md`), research notes
  (`research/`), plans (`plans/model-plan.md`, `plans/arch-plan.md`, `plans/eval-protocol.md`), phase logs and the
  experiment log.
- Copied `submissions/baseline/` to `project/sub/` (without `models_amd_cpu/` and the evaluation reports) as the
  base of our submission.
- Started P&R of the baseline on I2 (`work/base_h630`).

- Reviewed an external strategy document. Most of its claims conflict with the rules or the data (summary in
  `research/literature.md`). Adopted four cheap ideas into the model plan: output smoother, input skip path,
  auxiliary kinematic losses, 6-bit weights.
- Added M6 to the model plan: a time-boxed DWN feasibility test (the user has DWN experience).
- `project/sub/pipeline/snn_train.py`: new option `--fit train|trainval` (default trainval = unchanged pipeline).
- Tools in `project/tools/` (see its README): `farm.py` (parallel seed pairs), `raster.py` (hidden-spike cache),
  `readout_lab.py` (read-out fit and validation score in seconds), `power_by_function.py` (power by hierarchy).
- Checked `readout_lab.py` against `export.py`: identical W2, a, b on the shipped network.
- Started: farm determinism check (seeds 29,30, train+val, sandbox data) and E-001 (baseline recipe, 5 pairs,
  training block only).

## Problems → fixes
| Problem | Cause | Fix |
|---|---|---|
| | | |

## Results
- Farm determinism: seeds 29,30, train+val, sandbox data → network **identical** to the shipped `model.pt`; fit R²
  0.8125 / 0.7460 / 0.8260 as shipped. 6.8 min for one pair alongside P&R.
- (pending: E-001 validation reference; baseline P&R time and peak memory; baseline I2 power)

## Decisions
- Our work lives in `project/`; the challenge files stay untouched.

## Next
- `project/tools/`: seed farm, `--fit train` switch, raster cache, read-out lab, power-by-function.
- Reference row E-001: baseline recipe, 5 seed pairs, validation R².
