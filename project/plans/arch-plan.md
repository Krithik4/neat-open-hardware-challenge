# Architecture plan: the same network for less energy

> **Status 2026-12-01.** A0: baseline P&R reproduced (PASS, 248 min, 8.8 GB); power measurement running. Order,
> gates and compute now live in `master-plan.md` (Track A). This file keeps the idea details.

Starting point: the baseline circuit (`research/baseline-circuit.md`), 5.985 µW mean (7.15 / 5.35 / 5.47),
260 250 cells. Target: **≤ 5.0 µW mean with the baseline network bit-exact**, then carry every change over to the
new network from the model plan. A power record alone needs ≤ 5.38 µW.

Energy model (our fit): ≈ 4.4 nJ fixed + 1.29 nJ per event + 0.73 nJ per spike per bin, + 0.71 µW leakage.
Session I1 has the most events (8.4/bin) and the most power: event cost is the biggest lever.

Rules for every change: bit-exact against `snn_m2.py`; synthesis view identical; new hand netlists proved by SAT
(`pipeline/cells/prove.sh`); measured with `plans/eval-protocol.md`.

## A0. Measurement harness (phase 1)
- Reproduce the baseline here: harden I2, measure 1 000 and 5 000 bins, `power_by_class.py`. Compare with
  5.345 µW.
- A **power-by-function** script: group OpenSTA per-instance power by hierarchy (neuron k, ROM column k, row codes,
  config, read-out, spike path, clock trees). We need this to see where each change acts.
- 1 000-bin A/B windows on I2 for quick decisions.

## A1. Operand isolation at the neuron adders (highest expected gain)
- **Problem:** `neat_nrn` is combinational on `v`, `wr`, `wb`. After each membrane update the old ROM row is still
  on `wr`, so all 256 adders compute `v' + w` again for nothing (~1 useless evaluation per event and per spike row,
  plus after bias and leak). The ROM outputs also ripple through the adders whenever the row codes change.
- **Change:** force the adder's weight operand to 0 unless this group adds in this cycle (`rq[g]`, `bias_q`,
  `leak`). Best place: fold an AND with `rq` into the netlist (re-map `pipeline/cells/neuron.v` with ABC, redo the
  SAT proof). Alternative: gate the ROM row lines (`ca`/`cb`) themselves, so the ROM trees are quiet too.
- **Risk:** +2–8 cells per neuron; timing unaffected (200 ns clock). The idle adder output must not feed back.
- **Expected:** −0.3 to −0.8 µW.

## A2. Spike path and read-out
- `grant = spk & (~spk + 1)` is a 256-bit ripple carry chain that glitches every spike cycle and drives the row
  encoders, `grant_g` and the 2 × 256 × 8-bit AND-OR of W2 bytes.
- **Change:** a log-depth priority encoder (tree), or a registered one-hot grant computed a cycle ahead; isolate the
  y-sum and the 25-bit high-pass subtractors so their inputs only move in S_DONE.
- **Expected:** −0.1 to −0.3 µW. Bit-exact by construction (same order of spikes).

## A3. Row-code fanout and wires (buffers: 1.05 µW)
- Each of the 2 × 30 code lines drives ~2 000 NOR2 inputs through flow-built buffer trees.
- **Change:** a local inverter per ROM column module for its code lines (smaller, local nets); try utilisation
  22–25 % (30 % does not route).
- **Expected:** −0.1 to −0.3 µW. Needs P&R to judge.

## A4. ROM encoding and sparsity (with model plan M4)
- Zero weights delete the row's NOR2 and its tree inputs. At 40 % sparsity that is ~50k cells fewer: less
  leakage, shorter wires, and room under the 300k cap.
- Sign-magnitude encoding: ~11 % fewer ones per weight; needs a conditional negate in the adder (re-proof).
- **Expected:** −0.3 to −0.8 µW together with pruning.

## A5. Hold cells (0.26 µW)
- One `dlygate4sd3_1` per membrane bit (3 584) + ~3 600 flow-inserted. Try cheaper delay elements or longer
  intrinsic paths; check what the flow still inserts and where.
- **Expected:** −0.05 to −0.1 µW.

## A6. Smaller items
- Idle values that put the most cells in low-leakage states.
- Fewer cycles per bin: serve one spike per group per cycle (Wr is block-diagonal). Saves clock-tree pulses but
  changes the read-out saturation order: bit-exact only if no read-out add saturates (check in the model).
- Config clock gates: 448 gates for static words cost little in the window; leave as is.

## Not doing (measured dead ends)
SRAM22 (2.3 µW leakage), per-neuron clock gates (+9 %), utilisation ≥ 30 % (does not route), latch config storage
(~0.01 µW), a different clock period (energy per bin is unchanged), bias in the leak cycle (repair crashed), a
rewritten adder (+0.18 µW).

## Order
A0 → A1 → A2 → A3 (each measured alone) → A4 with the pruned network → A5/A6 if time allows.
