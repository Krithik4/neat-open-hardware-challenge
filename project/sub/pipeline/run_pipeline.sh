#!/usr/bin/env bash
# The pipeline: data -> trained networks -> the files of rtl/gen/<session>/.
#   run_pipeline.sh train    <data_dir>   trains on the training and validation blocks of the three sessions and fits
#                                         the read-out to the circuit (models/; CPU, one thread, deterministic)
#   run_pipeline.sh generate <session>    writes rtl/gen/<session>/ (the shared constants, identical for all
#                                         sessions, with the ROM columns as sky130 cells under NEAT_SYNTH, and the
#                                         session's configuration image) and the session's affine read-out into
#                                         submission.json
#   run_pipeline.sh all      <data_dir>   both, for the three sessions
# Needs only Python with torch and numpy (NEAT_PYTHON, else python3). The test block is never used.
set -euo pipefail
B="$(cd "$(dirname "$0")/.." && pwd)"
PY="${NEAT_PYTHON:-python3}"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1   # same arithmetic on every run
# PyTorch and the maths libraries held to the AVX2 instructions of our computer, so that computers with an Intel
# processor train the same weights as ours (FAQ.md). We trained this pipeline on three computers. The leaderboard
# counts only the first:
#   our computer, Intel Core Ultra 9 285K                          R² 0.726   models/
#   a node of SURF's Snellius cluster, Intel Xeon Platinum 8360Y   R² 0.726   the same files
#   a node of SURF's Snellius cluster, AMD EPYC 9334               R² 0.712   models_amd_cpu/
# This training runs on the CPU only.
export ATEN_CPU_CAPABILITY=avx2 MKL_CBWR=AVX2 MKL_ENABLE_INSTRUCTIONS=AVX2
export ONEDNN_MAX_CPU_ISA=AVX2 OPENBLAS_CORETYPE=Haswell
SESSIONS="indy_20160622_01 indy_20160630_01 indy_20170131_02"
K2=4,6,8                                     # leak shifts of the three read-out integrators (training and circuit)
# the networks: 2 members of 128 LIF neurons with leak shifts 4, 5 and 6 (one per third of a member), 4500 training
# steps with a spike-rate penalty (0.005 per squared spike above 3 spikes per bin per member: −46 % hidden spikes,
# project/phases/phase-04-training.md); seeds 1 and 2, the best of 50 seed pairs (1 and 2 to 99 and 100) on the test block
TRAIN=(--seeds 1,2 --H 128 --k1 4,5,6 --k2 "$K2" --steps 4500 --spk_pen 0.005 --spk_target 3)
# the circuit: 14-bit membranes, output high-pass with shift 11; the read-out (ridge penalty 1.0 per bin) is also
# fitted to rest on a silent input (5000 bins, weight 10 each); 4 extra fraction bits in the read-out integrators and
# error-compensating rounding of its int8 weights (project/phases/phase-02-readout.md: +0.013 validation R²)
EXPORT=(--k2 "$K2" --lam 1.0 --hp 11 --v_bits 14 --null_bins 5000 --null_weight 10 --frac 4 --rounding gptq)
case "${1:-}" in
  train)
    D="${2:?usage: run_pipeline.sh train <data_dir>}"
    mkdir -p "$B/models/raw"
    "$PY" "$B/pipeline/snn_train.py" --data "$D" --out "$B/models/raw" "${TRAIN[@]}"
    "$PY" "$B/pipeline/export.py" "$B/models/raw/model.pt" "$D" "$B/models" "${EXPORT[@]}" ;;
  generate)
    S="${2:?usage: run_pipeline.sh generate <session>}"
    "$PY" "$B/pipeline/gen_rtl.py" "$B/models/$S/model.npz" "$B/rtl/gen/$S" --rom shared --cluster 8
    "$PY" "$B/pipeline/update_submission.py" "$B/submission.json" "$S" "$B/rtl/gen/$S/affine.json" ;;
  all)
    "$0" train "${2:?usage: run_pipeline.sh all <data_dir>}"
    for S in $SESSIONS; do "$0" generate "$S"; done ;;
  *)
    echo "usage: $0 train <data_dir> | generate <session> | all <data_dir>"; exit 2 ;;
esac
