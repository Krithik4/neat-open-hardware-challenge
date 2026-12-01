# The baseline network and its training

Source: `submissions/baseline/` (our copy: `project/sub/`). Line references are to `pipeline/`.

## Network (bit-exact integer model: `snn_m2.py`, class `M2`)
Per 4 ms bin, H = 256 neurons = 2 members × 128, int8 weights in [−127, 127], 14-bit saturating membranes:
```
v[j] += W1[c][j]          each active channel c, ascending            (saturate at 14 bits)
v[j] += B[j]              per-session bias row
vl = v - (v >> K1[j]);  s[j] = vl >= 256;  v[j] = s ? 0 : vl           K1 = 4/5/6, one per third of a member
o[r] = o[r] - (o[r] >> K2[r])                                          K2 = 4, 6, 8 (16/64/256 bins); 12+K2 bits
for each fired k, ascending:  o[r] += W2[r][k];  v[j] += Wr[k][j]       Wr block-diagonal (each member on itself)
y = Σ_r (o[r] >> S2[r]);  out = y - (lp >> 11);  lp += out              high-pass, ~2048 bins ≈ 8 s
host:  velocity = a * out + b, per axis and session
```
| Part | Size | Shared or per session | Storage |
|---|---|---|---|
| W1, 96 × 256 | 24 576 B | shared | hardwired ROM |
| Wr, 2 × 128 × 128 | 32 768 B | shared | hardwired ROM |
| K1, K2, S2 (= 0,0,0), HP (= 11) | constants | shared | `neat_config.vh` |
| B, 256 | 256 B | per session | flip-flops (config port) |
| W2, 3 × 256 × 2 | 1 536 B | per session | flip-flops (config port) |
| a, b per axis | 16 B | per session | `submission.json` |

Weight density 0.992 (almost no zeros). About 3.5 % of W1 and 2.2 % of Wr sit at the ±127 clip.

## Training recipe (`snn_train.py`, `export.py`, `run_pipeline.sh`)
- **Data:** train + val blocks of all 3 sessions (`snn_train.py:233`, `fit = (tr[0], va[1])`). Labels normalised
  per session (float64 mean/sd, rounded to 8 decimals).
- **Batch:** 21 chunks × 3 sessions, L = 256 bins, first 64 bins not in the loss. MSE on normalised velocity.
- **Forward:** int8 weights with straight-through rounding; the circuit's floor in the leak; **no membrane
  saturation; no high-pass**; read-out integrators linear (no floor), per-session W2 and gain/offset learned and
  then thrown away.
- **Surrogate:** fast sigmoid, slope 5. **BPTT by hand** (one CPU thread; faster than autograd on a GPU).
- **Dropout** 0.1 on each neuron's total drive. **Adam** (hand-written), lr 2.0 in integer units, cosine to 0.05×,
  1 500 steps. Init N(0, 40²). **EMA** of weights (decay up to 0.99), EMA is saved.
- **Two members** trained side by side, seeds 29 and 30 (best of 50 pairs on test).
- **Read-out fit (`export.py`):** run the exact `M2` hidden layer over train+val, ridge regression of velocity on
  the leaky-integrated spikes of 3 integrators (768 features, unit-variance scaled, λ = 1.0 × n), **features
  without high-pass and without the floor**. Plus 5 000 silent-input bins with weight 10 → mean velocity (fixes
  empty-stream R²). Quantise to int8 with one gain per axis (`np.rint`). Then run the exact integer read-out with
  HP = 11 and fit a, b by least squares.
- **Runtime:** 9.9 min on this machine. **Determinism:** 1 thread, deterministic algorithms, AVX2 env lines.
  Verified: our retrain on `data/sandbox` gives byte-identical `rtl/gen/` and affine constants.

## Results
| Session | Test R² (x / y) | Events/bin | Hidden spikes/bin | Cycles/bin | µW |
|---|---|---|---|---|---|
| I1 indy_20160622_01 | 0.7636 (0.765 / 0.762) | 8.4 | 14.4 | 42.1 | 7.146 |
| I2 indy_20160630_01 | **0.6387 (0.549 / 0.728)** | 5.3 | 10.0 | 31.6 | 5.345 |
| I3 indy_20170131_02 | 0.7754 (0.779 / 0.772) | 3.9 | 13.1 | 32.0 | 5.465 |
| Mean | **0.7259** | | | | **5.985** |

- Fit R² on train+val: 0.812 / 0.746 / 0.826. I2 drops 0.11 from fit to test: the largest generalisation gap.
- Seeds: 50 pairs, mean test 0.705, sd 0.011, range 0.648–0.726 (one pair lost 0.19 on one session).
- Empty-stream R² ≈ −0.005 (passes the ≤ 0.1 check).

## Ablations reported by the authors (validation R²)
| Change | Effect |
|---|---|
| Output high-pass (running mean subtracted) | **+0.08** |
| Refit gain/offset by least squares on circuit outputs | +0.02 |
| Ridge on 3 integrators vs 1 | +0.01 to +0.02 |
| 2 networks summed vs 1 | +0.014; 3 networks: +0.022 |
| 12-bit membranes (trained without saturation) | −0.05 |
| Silent-input rows in the ridge | −0.002 (but empty-stream R² −2.8 → ~0) |
| No AVX2 lines (Xeon) / AMD CPU | 0.709 / 0.712 test (other weights) |

## Weak points we can attack (our analysis)
1. **Read-out fit ignores the high-pass** that the circuit applies. Fit on high-passed features or end to end.
2. **λ untuned**, one value for all sessions/axes. I2-x is the weakest output and over-fits most.
3. **int8 rounding is naive**; integrator 3 uses only |W2| ≤ 46 (S2 = 0).
4. **Training ≠ circuit**: 256-bin chunks (192 in the loss) vs 256-bin integrators and an 8 s high-pass; no
   saturation, no high-pass in training. Loss still falling at step 1 500.
5. **Hyperparameters fixed, not searched**: steps, dropout, surrogate slope, lr, init, EMA.
6. **Power-blind training**: nothing rewards fewer spikes or zero weights, and both cost power directly.

## Speed of the tools
- `M2.run`: ~6 800 bins/s → a test block in 8–20 s, train+val in 40–70 s per session.
- `readout_only`: replays only the read-out on a stored raster → read-out experiments in seconds.
- Honest validation needs training on the training block only (a switch at `snn_train.py:233`).
