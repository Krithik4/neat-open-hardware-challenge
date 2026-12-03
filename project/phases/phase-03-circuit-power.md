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
- **Where the flow buffers go** (routed baseline, each buffer chain traced back to the signal at its root, measured
  power per instance): 1.022 µW in flow buffers, of which **0.447 µW on the 16 `rb` code lines and 0.195 µW on
  the 14 `ra` lines** (both groups): the row codes reach a NOR2 in every column (56 872 NOR2s, ~2 000 loads per
  line). Everything else is < 0.05 µW each.
- **A2 dropped as planned**: all top-level logic (grant chain, W2 select, y-sum, high-pass) is 0.078 µW, so a better
  grant or isolated sums can save at most ~1.5 %.
- **A3s, shared row decoders** (`gen_rtl.py --rom shared --cluster 32`, variant `work/a3s`): the row lines are
  decoded once per cluster of 32 columns (8 clusters) instead of in every column, so the code lines drive ~16 loads
  per cluster instead of ~2 000, and the row lines stay inside a cluster. **1 792 decode NOR2s instead of 56 872**
  (−55k cells, ~21 % of the chip). Same ROM function; config, image and affine byte-identical; `neat_weights.vh`
  identical across sessions. Expected: most of the 0.64 µW code-line buffers + ~0.24 µW of column-local code
  buffers + leakage of 55k cells. The synthesis proxy has no wires or flow buffers, so it shows only part of this;
  the verdict needs P&R.
- A3s ROM check: both ROM netlists (cells, `NEAT_SYNTH`) simulated on every code they can get (each group: no row
  or one of the 224 rows, both groups at once too): **1 020 vectors, 0 mismatches, no X**. The full SAT miter
  (5.5 M variables) used 7.6 GB and was stopped after 68 min to make room for P&R.
- Combined run `work/a13` (a1a + A3s): P&R started 02:03. It was killed in global routing when WSL restarted at
  10:09, then abandoned because a1a turned out to be a loss (next item).
- **A1a proxy, I2, 1 000 bins: 3.855 µW vs `sub` 3.557 µW (+0.298, +8 %)**. Combinational logic went up by 0.287 µW,
  leakage by 0.013 µW. Likely cause: before, `wr` changed once per add (old row → new row); with isolation it goes
  0 → row → 0, so every adder evaluates twice per add. **A1 is a no-go.** a1b (delayed enable) has the same 0 → row → 0
  pattern and was not finished.
- A3s RTL, I2 w5000: identical to `sub` on the first 3 368 bins. The sim hit its 13 600 s limit (machine
  overloaded) and was not rerun; together with the exhaustive ROM check this is enough.
- Proxy speed: four proxies + 12–16 training jobs → ~165 bins in 2.3 h (load 41 on 20 threads). Keep it to ≤ 2
  proxies with a light farm.
- **A3s alone, routed**: P&R started 10:12, then `measure.sh` I2 5 000 bins (≈ 20:00); A3s synth proxy running in
  parallel.
- **A3s synth proxy, I2 1 000 bins: 3.331 µW vs `sub` 3.557 (−0.226 µW, −6.4 %)**; cells after synthesis 150 905
  (−55 080). Proxy took 2 h 20 min with the farm running. The flow-buffer part (~0.64 µW of code-line buffers in the
  routed baseline) only shows up after P&R.

## Decisions
- 2026-12-02: A1 (operand isolation at the adder input) dropped: +8 % on the proxy. The adder switching has to be
  cut by changing fewer inputs, not by zeroing them between adds.

## Next
Validate the proxy on the baseline, then A1a/A1b vs `sub/` on the proxy.
- **A3s + target-3 network** (`work/a3t3`: A3s RTL, network `B2_s4500_t3` pair 1,2, train-only fit, exported
  with the best read-out): I2 5.87 spikes/bin over the whole session (`sub`: ~11.8). Synth proxy started 12:50 to
  measure the spike saving against A3s (3.331 µW).
- **A3s + target-3 network, synth proxy I2: 2.854 µW** (A3s 3.331, `sub` 3.557): −0.477 µW from the spike penalty
  alone, −0.703 µW (−19.8 %) together. If the proxy deltas carry over to the routed chip (plus the code-line buffers
  that A3s removes, which the proxy cannot see), the routed I2 number would be ≈ 4.2–4.6 µW against 5.345.- **A3s cluster 32 does not route**: global routing was still removing overflow after 8 h (baseline 15 min, zero
  overflow); stopped at 19:35. Each cluster drives 448 row lines across 32 columns. Next: two final candidates on
  the new network, P&R + I2 power in parallel: F0 (per-column ROM, safe) and F8 (shared decoders per 8 columns,
  4× shorter row lines, ~49k fewer cells). Chain: `work/final_chain.sh` (also ROM check of F8 and `check_all` of sub).- 2026-12-02 23:00: F0 at post-P&R STA, F8 in detailed routing (global routing passed in normal time). F8 ROM
  check: 1 020 vectors, 0 mismatches.

