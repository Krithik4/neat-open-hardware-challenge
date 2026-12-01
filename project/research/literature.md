# Literature: decoders for these recordings, and low-power BMI hardware

Researched 2026-12-01. **Note on comparability:** some papers use other splits (Liu et al.: 65/10/25) or average
over 6 sessions (Indy + Loco). Indy-only means below were computed from per-session values where given.
I1 = indy_20160622_01, I2 = indy_20160630_01, I3 = indy_20170131_02.

## Bottom line
- On these three sessions at the 50/25/25 split, nobody clearly beats **~0.72–0.73** mean R². Our baseline (0.726)
  is already there. Values of 0.77–0.78 exist only for single easy sessions (I1, I3) or with long-latency windows.
- **I2 caps everyone (0.55–0.65).** The baseline gets 0.639 on it, 0.549 on its x axis. Most of the remaining gain
  is in I2.
- So R² gains will come from: I2 robustness, read-out and output filtering, training fidelity, regularisation. Not
  from a fancier network.

## Accuracy results
| Model | Indy R² (I1 / I2 / I3 → mean) | Size / cost | Source |
|---|---|---|---|
| **Our baseline: recurrent int SNN 2×128** | 0.764 / 0.639 / 0.775 → **0.726** | 260k cells, 5.99 µW | this repo |
| AEGRU (BioCAS'24 GC, 1st on R²) | 0.76 / 0.65 / 0.76 → ~0.723 | 45.5 kB, ~25k MAC/step | arXiv 2410.22283 |
| Vanilla GRU (same paper) | 0.74 / 0.64 / 0.75 | | |
| bigRSNN (Zenke lab), 65/10/25 split | 0.770 / 0.585 / 0.772 → ~0.709 | 4.6 MB, 38.7k AC/step | arXiv 2409.01762 |
| tinyRSNN (64 units) | 0.752 / 0.545 / 0.746 → ~0.681 | 21 kB, ~213 AC/step | same |
| Event-based LSTM (EvFilter input) | 0.733 (5 Indy sessions) | ~16.5k MAC | arXiv 2505.05983 |
| Streaming 3-layer LIF SNN (EvFilter) | 0.703 | 640–790 AC | same |
| rEFH (Makin 2018, unsupervised, more data) | 0.730 | | same, J Neural Eng 2018 |
| UKF / linear / steady-state KF | 0.614 / 0.479 / 0.425 | | same |
| Rivelli adaptive pruning (SNN3) | dense 0.662 / 0.507 / 0.581; pruned 90 %: 0.654 / 0.492 / 0.565 | ~38 AC/step | arXiv 2504.11568 |
| sky130-snn-bmi (H=64, same task) | 0.583 | 1.82 µW (16-bit, gated) | github AmirrezaYousefzadeh/sky130-snn-bmi |
| NeuroBench baselines (SNN / ANN) | 0.593 (6-session avg) | ~20 kB | NeuroBench leaderboard |

## Tricks that transfer, with reported effect
| Trick | Reported effect | Cost in our circuit | Priority |
|---|---|---|---|
| Output smoothing (Bessel/IIR on outputs) | +5–8 % R² on SNN baselines (arXiv 2312.15889) | a small IIR at the output: tiny | high; check against our 3 integrators + high-pass |
| Several read-out heads / time constants | bigRSNN averages 5 heads; ours has 3 integrators (+0.01–0.02) | 2 bytes per neuron per head | medium |
| Auxiliary loss: reconstruct firing rates (Poisson NLL) | +0.03 (6-session avg), AEGRU | training only: free | high |
| Dropout 0.1–0.3 on input/hidden, input noise | standard in all top entries | free | medium |
| Activity regularisation (rate cap ~10 Hz) | keeps accuracy, cuts ops | free, **also cuts our power** (0.73 nJ per spike) | high |
| Gradual magnitude pruning to ~45–50 % | ~free (tinyRSNN, AEGRU: 0.70 → 0.71) | **deletes ROM gates**: less leakage, switching, cells | high |
| Aggressive per-layer pruning (90 %) | −0.01 on I1/I3, I2 fragile | | low |
| Global one-shot pruning | sharp drop | | avoid |
| Pretrain on all sessions, fine-tune per session | Zenke's main trick; one team found pooling hurt | our hidden weights are shared, so only per-session read-out/bias can fine-tune | medium |
| int8 / Q1.7 QAT | ~free | already done | — |
| Learnable per-neuron time constants | Zenke, GAP9 SNN | ours: K1 ∈ {4,5,6} hardwired; could be learned per neuron | low–medium |
| Lower-rate recurrent core | helped R² in one GC entry | fewer cycles | low (protocol is per bin) |
| Event pre-filtering of the input (EvFilter-SPD) | +0.01–0.03 on all decoders | a filter per channel: area | low–medium |

## Review of an external strategy document (2026-12-01)
An external "winning strategy" write-up proposed an sGRU with input traces, CSD weights, an S4D model and a
logic-gate network. We checked its claims against the rules and the data:
- **Rejected:**
  - *Per-session pruned weights in logic:* the rules forbid it. One layout serves all sessions; `rtl/gen/*.vh` must
    be identical across sessions.
  - *3-bit spike-count compression:* the input is 1 bit per channel per bin.
  - *CSD / power-of-two weights to remove multipliers:* spikes are binary, so weights are only added; there are
    no multipliers.
  - *Projected R² of 0.745–0.78:* no evidence; published decoders reach ~0.72–0.73 on these sessions.
  - *Leakage of 0.05–0.15 µW per 1 000 cells:* the baseline measures ~0.003.
  - *~15 % active channels:* the measured figure is 4–9 %.
  - *sGRU / S4D cores:* dense per-bin work of ~20k operations against ~4k event-driven adds, and a full rewrite.
- **Adopted** (all cheap to test):
  - a 2-pole shift-add output smoother;
  - per-channel exponential input traces as a linear skip path into the read-out;
  - auxiliary acceleration/position losses next to rate reconstruction (training only);
  - fewer weight bits (6-bit) together with pruning, to shrink the ROM.

## Low-power silicon lessons
- **sky130-snn-bmi** (the challenge's own source): hardwired weights + clock gating + stopping the clock between
  bins are decisive. SRAM core 40 nJ/bin, hardwired 9.8 → 5.4 nJ/bin gated. Leakage ≈ 1.5 µW/mm² of cells at TT.
  A free-running clock tree costs ~35 µW at 50 MHz. 12-bit state was free there (but cost −0.05 R² in our
  baseline).
- Other chips (NeuRAD Kalman ASIC ~588 µW system; Bi-SNN 65 nm 3.5 µW/channel; GAP9 MCU SNN 1.9 µJ/inference) are
  far above our budget or use other inputs. Not directly useful.

## Sources
NeuroBench leaderboard https://github.com/NeuroBench/neurobench/blob/main/leaderboard.rst ·
NeuroBench paper https://arxiv.org/abs/2304.04640 · Liu et al. https://arxiv.org/abs/2409.01762 (code:
https://github.com/fmi-basel/neural-decoding-RSNN) · Rivelli et al. https://arxiv.org/abs/2504.11568 ·
AEGRU https://arxiv.org/abs/2410.22283 · hybrid GRU/SNN https://arxiv.org/abs/2409.04428 ·
RTnet https://arxiv.org/abs/2506.13400 · event-based decoders https://arxiv.org/abs/2505.05983 ·
SNN + output filtering https://arxiv.org/abs/2312.15889 · POSSM https://arxiv.org/abs/2506.05320 ·
sky130-snn-bmi https://github.com/AmirrezaYousefzadeh/sky130-snn-bmi · BioCAS 2024 GC
https://ieee-dataport.org/competitions/ieee-biocas-2024-grand-challenge-neural-decoding-motor-control-non-human-primates
· Makin 2018 https://pubmed.ncbi.nlm.nih.gov/29192609/

Not found: official BioCAS GC per-team table (PDF would not extract), Makin per-session numbers
(Zenodo 3854034 `refh_results.csv`).
