# Phase 03: circuit power on the fixed network (Track A)

**Status:** in progress   **Dates:** 2026-12-01 →

## Goal
Cut routed power with the network bit-exact (R² unchanged): ≤ 5.2 µW mean on the current network, measured with
the official `flow/measure.sh`. Plan: `plans/master-plan.md`, Track A.

## What we did
- `project/tools/check_all.sh` (A0.3): SAT proof, RTL BIT-EXACT on the full test block (or `--quick`: 5 000 bins)
  of all three sessions with their test R², and the synthesis view on I2 w5000. One command, `summary.txt`.
- `project/tools/proxy_power.sh` (A0.2): power of the **synthesised** netlist, no P&R. It builds a run directory
  for the official `flow/gls.sh` + `flow/power.sh`: the Yosys netlist, an SDF written by OpenSTA for the unplaced
  netlist, an empty SPEF. No wires, clock tree, hold or flow buffers: only differences between netlists count.
  To validate against the routed baseline.
- A1 operand isolation, two variants in `work/a1a`, `work/a1b` (copies of `sub/`):
  - a1a: the ROM byte reaches the adder only in its add cycle (`w_rom & rq`), 8 AND per neuron.
  - a1b: the same, with the enable passed through a `dlygate4sd3_1` (like the membrane bits) so the weight leaves
    the adder when the new membrane arrives, not ~1 ns earlier (fewer glitches).
  - Why it is bit-exact: `wr` is only used in a cycle with `rq` set; bias (`wb`), leak (`dec`) and reset do not
    read it. Variant (b) of the review (gating the row-code lines) is not tried: the codes would go row → 0 → row,
    so the ROM trees would switch twice per row instead of once.

## Problems → fixes
| Problem | Cause | Fix |
|---|---|---|
| | | |

## Results
(pending: baseline I2 routed power; proxy validation; A1 proxy A/B)

## Decisions

## Next
Validate the proxy on the baseline, then A1a/A1b vs `sub/` on the proxy.
