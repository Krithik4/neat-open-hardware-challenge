# Our tools

All run with the repository's Python after `source env/env.sh`, e.g. `"$NEAT_PYTHON" project/tools/farm.py ...`.
Outputs go to `work/` (git-ignored).

| Script | What it does | Time |
|---|---|---|
| `farm.py <tag> [--pairs 5] [--jobs 3] [--fit train] [-- <snn_train options>]` | trains a recipe with seed pairs (1,2), (3,4), … in parallel, one thread each, deterministic; caches each network's hidden spikes; scores the read-out on validation → `work/farm/<tag>/summary.json` | ~12 min per pair; ~0.75 GB per job |
| `raster.py <model.pt> <out.npz>` | runs the exact integer hidden layer over train+val of each session (+ 5 000 silent bins) and stores the spikes | ~75 s |
| `readout_lab.py <cache.npz>... [--lam] [--null_weight] [--hp] [--k2] [--mode train\|trainval]` | fits export.py's read-out on cached spikes and scores it: validation R² (mode train) or fit R² (mode trainval, `--check` compares with export.py's files) | ~1.5 min per cache |
| `power_by_function.py <measure dir> [--depth 2] [--rules r.json]` | splits a `flow/measure.sh` result by RTL hierarchy and kind of cell | seconds |
| `common.py` | paths, sessions, the pipeline's deterministic environment | |

## Checks done (phase 01)
- `readout_lab.py --mode trainval --check project/sub/models` on the shipped network's cache: same int8 W2 and
  a, b as `export.py` for all three sessions (fit R² 0.8125 / 0.7460 / 0.8260, as in `models/export.json`).
- `fast_readout` uses one matrix product per bin and falls back to the one-spike-at-a-time path whenever an
  integrator could saturate, so it is bit-exact with `snn_m2.readout_only`.
- `power_by_function.py` on the starter design sums to 0.554 µW (power.json: 0.553).

## Validation protocol in short
`--fit train` trains on the training block only; the read-out and the affine constants are fitted on the training
block; the circuit's integer read-out runs from reset over the validation block. See `plans/eval-protocol.md`.
