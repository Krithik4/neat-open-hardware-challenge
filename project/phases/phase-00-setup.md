# Phase 00: setup and reproducibility

**Status:** done   **Dates:** 2026-12-01 → 2026-12-01

## Goal
Install the pinned toolchain on this machine and confirm that our numbers match the organisers', so that what we
measure here is what they will measure.

## What we did
- Read the challenge (README, RULES, INTERFACE, TIPS, FAQ, flow docs) and both baselines; three research passes
  (baseline model, baseline circuit and power, literature) → `research/`.
- Installed: OSS CAD Suite 2026-10-24 (Icarus `s20260301-664-g9cfecc9c9`) in `~/oss-cad-suite`; `.venv` with
  numpy 1.26.4, h5py 3.16.0, torch 2.2.2+cpu; Nix 2.35.4 with the FOSSi cache; LibreLane 3.0.16 in `~/librelane`;
  sky130A PDK `8afc8346…` in `~/.ciel`.
- Downloaded the three recordings (MD5 ok) and ran `data/make_all.sh` (37 s).
- Starter design: trained, scored, simulated, hardened and measured (in `work/smoke/`, `work/starter_*`).
- Baseline: retrained on `data/sandbox` (test block blanked, as the organisers do) and compared with the shipped
  files.

## Problems → fixes
| Problem | Cause | Fix |
|---|---|---|
| WSL shows only ~11 GB RAM | `.wslconfig` on the Windows side sets `memory=12GB` | Fine for P&R of the baseline (~11 GB) and one-session power (~7 GB); full `evaluate.sh` (~21 GB) must run power one session at a time, or raise `memory=` on Windows |
| GPU unusable for training | pinned torch 2.2.2/cu121 has no kernels for the RTX 5060 (sm_120) | Train on CPU, which is also what reproduces on the organisers' machine |
| Nix installer needs sudo | — | The user ran it with `!`; systemd was already on in `/etc/wsl.conf` |
| Icarus reports `…-dirty` version | build tag of the release | `env.sh` matches on the tag only: no warning, no effect |

## Results
| Check | Expected | Here |
|---|---|---|
| Starter mean test R² | 0.4081 | **0.4081** |
| Starter RTL vs Python model (200 bins) | BIT-EXACT, real time | **BIT-EXACT, 0 overruns** |
| Starter P&R (I2, 50 %) | PASS, ~4 min | **PASS, 7 min** |
| Starter power (I2) | 0.553 µW | **0.5533 µW** (4.5 min) |
| Baseline retrain on sandbox data | identical files | **`rtl/gen/` and affine constants byte-identical** (9.9 min) |

So: training on this Intel CPU reproduces the organisers' weights exactly, and the flow gives their power numbers.

## Decisions
- Go for both records with one design; working target R² ≥ 0.74 at ≤ 5.0 µW.
- Never use SRAM22; train on CPU only; compare ideas on validation with ≥ 5 seeds.

## Next
Phase 01: docs and harness (seed farm, train-only validation, raster cache, power A/B), and the baseline's
P&R and power on this machine.
