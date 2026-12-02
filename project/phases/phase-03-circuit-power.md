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
| Proxy: OpenSTA rejected the header-only SPEF (`syntax error`, line 15) | a SPEF needs at least one net | write one dummy net (`clk`, 0 pF) |
| Proxy: `check_annotation` reported 137 213 activities "lost" (`u_rom_u_col_0/cl106/...`) | the Yosys netlist keeps one module per ROM column; the checker (and the routed netlist) are flat | flatten with Yosys (`flatten; opt_clean -purge`) before the simulation; the 105-min hierarchical run was discarded |
| Three flat proxies in parallel swapped 8 GB | each `iverilog` compile of the flat netlist peaks at ~4 GB (+ 3 training jobs) | at most 2 proxies at once while the farm runs |

## Results
- A1a and A1b RTL on I2 w5000: output identical to `sub/` (bit-exact by construction, now checked).
- Cells after synthesis (`SYNTH_ONLY`, I2): `sub/` 205 985; a1a 208 586 (+2 601); a1b 208 344 (+2 359). ~7 min each.
- **A0.1 baseline I2 routed power: 5.3453 µW** (reported 5.345: reproduced). `measure.sh` took 5 h 43 min, peak
  7.4 GB. By class: logic 2.532, buffers 1.049, gated clock trees 0.750, flip-flops 0.726, hold 0.256 µW. By function:
  the three neuron-adder groups (`g_n_*`) 1.757 µW, ROM column logic 0.722, top-level FFs 0.807, flow buffers 0.757.
- Proxy timing: the gate-level simulation of 1 000 bins on the synthesised netlist takes ~105 min.
(pending: proxy validation on the baseline; A1 proxy A/B)

## Decisions

## Next
Validate the proxy on the baseline, then A1a/A1b vs `sub/` on the proxy.
