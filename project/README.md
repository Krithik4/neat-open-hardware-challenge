# Our entry to the NEAT Open Hardware Challenge

**Goal:** one design with higher R² *and* lower power than the record (R² 0.7259 at 5.99 µW).
Record lines: R² ≥ 0.736 (accuracy), or ≥ 0.7259 at ≤ 5.38 µW (power). Working target: **R² ≥ 0.74 at ≤ 5.0 µW**.

## Status
| Phase | What | Status |
|---|---|---|
| [00](phases/phase-00-setup.md) | Toolchain installed; organisers' numbers reproduced exactly | done |
| [01](phases/phase-01-docs-harness.md) | Docs, experiment harness, baseline power reference here | in progress |
| 02 | Read-out-only accuracy gains (model plan M1) | planned |
| 03 | Circuit power on the fixed network (arch plan A1–A3) | planned |
| 04 | Hidden-layer training: fidelity, generalisation, power-aware (M2–M4) | planned |
| 05 | Integrate, full evaluation, submission repo | planned |

## Documents
- [CLAUDE.md](CLAUDE.md): rules and commands for any agent working here (read first).
- Research: [literature](research/literature.md), [baseline model](research/baseline-model.md),
  [baseline circuit and power](research/baseline-circuit.md).
- Plans: [model](plans/model-plan.md), [architecture](plans/arch-plan.md),
  [evaluation protocol](plans/eval-protocol.md).
- [Experiment log](experiments/log.md), [phase template](phases/TEMPLATE.md).
- `sub/`: our submission, started from the baseline. `tools/`: our scripts.

## The key facts in five lines
1. Published decoders reach ~0.72–0.73 on these sessions; the baseline is already there. Session I2
   (indy_20160630_01, R² 0.639) is the weak spot for everyone.
2. The baseline's read-out is fitted without the output high-pass that the circuit applies, with an untuned
   ridge penalty: free accuracy, no hardware change.
3. Power ≈ 4.4 nJ fixed + 1.29 nJ per input event + 0.73 nJ per hidden spike per bin, + 0.71 µW leakage.
4. The 256 neuron adders recompute on stale ROM rows after every update: operand isolation is the top circuit fix.
5. Weights are 99 % non-zero and the ROM is 137k cells: pruning cuts power, leakage and cells together.
