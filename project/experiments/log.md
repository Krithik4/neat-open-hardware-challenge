# Experiment log

One row per experiment, including failures. Protocol: `plans/eval-protocol.md`. R² is **validation** (trained on
the training block only) unless marked *test*. Δ is the paired mean difference to the reference row.

| Id | Date | Phase | Change | Seeds | R² I1 / I2 / I3 → mean (± sd) | Δ vs ref | µW (I2, bins) | Verdict |
|---|---|---|---|---|---|---|---|---|
| E-000 | 2026-12-01 | 00 | Baseline as shipped (organisers' numbers) | 29,30 | *test* 0.764 / 0.639 / 0.775 → 0.7259 | — | 5.345 (5000) | reference for test/power |
| E-001 | 2026-12-01 | 01 | Baseline recipe (`farm.py E001_base`), trained on train block, read-out + affine on train, scored on val | 1,2…9,10 | 0.7582±0.0169 / 0.6856±0.0068 / 0.7366±0.0058 → **0.7268±0.0065** | ref | — | **reference** |
