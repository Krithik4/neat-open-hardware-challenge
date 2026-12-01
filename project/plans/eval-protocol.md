# Evaluation protocol: how we decide whether an idea works

The seed noise (sd ≈ 0.011 R²) is as large as the record margin (0.01), and power runs take hours. Without a fixed
protocol we would chase noise. These rules apply to every experiment.

## Accuracy (model ideas)
1. **Train on the training block only** (`--fit train`), score on the **validation block**. Test is never looked
   at during development.
2. **≥ 5 seed pairs per variant**, the same seed list for every variant (paired comparison). Report the mean ± sd
   over seeds, per session and overall, plus the paired difference to the reference (mean and sd of the
   per-seed differences).
3. **Accept** an idea when the paired mean gain is > 2× its standard error and no session drops by more than 0.005.
   Ideas that are within the noise and add complexity are rejected.
4. **Read-out-only ideas** use cached hidden rasters (`project/tools/`), so they cost seconds per variant and can
   use all seeds.
5. The **reference row** in `experiments/log.md` is the baseline recipe under this same protocol, measured on this
   machine. Our numbers are compared to it, never to the 0.726 test number.
6. **Final pick:** train the accepted recipe with many seeds on train+val (as the real pipeline does), score on
   test, ship the best (allowed by RULES.md §5). Write the seed into `run_pipeline.sh`.

## Power (circuit ideas)
1. The network stays **bit-exact**: `check_bitexact.py` on the full test block of all 3 sessions, and the
   synthesis view (`tb/run_rtl.sh --synth-view`) gives the same `out.txt`. Hand netlists pass their SAT proof.
2. **Quick A/B:** `SYNTH_ONLY=1 flow/harden.sh` for cell counts (minutes), then harden + `flow/measure.sh … 1000`
   (1 000-bin window) on session I2, against the reference circuit measured the same way.
3. **Confirm:** full 5 000-bin `flow/measure.sh` on I2, then on all three sessions before submitting. Run one
   session at a time (12 GB RAM).
4. Always save `flow/tools/power_by_class.py` output, so we see *which* class moved.
5. The layout varies by ~0.003 µW between identical runs and 4–6 % with utilisation: differences below ~1 % are
   noise.

## Both together
Model changes that alter the network (pruning, spike penalties, new constants) change both numbers. For those, the
accuracy protocol decides first; then the circuit is regenerated and measured with the power protocol.

## Reproducibility gate (before any submission)
- `evaluate/regenerate.sh project/sub work/regenN` twice gives identical files (and identical to ours).
- `evaluate/subm.py --check project/sub` passes.
- Empty-stream R² ≤ 0.1, all bins in real time, routed outputs equal RTL outputs.
