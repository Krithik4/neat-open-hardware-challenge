# The baseline circuit, the flow and where the power goes

Source: `submissions/baseline/rtl/` (our copy: `project/sub/rtl/`), `flow/`, `TIPS.md`, `flow/LESSONS.md`.

## How power is measured (`flow/measure.sh`, `flow/power.sh`, `flow/tools/power_sta.tcl`)
- Routed netlist simulated in Icarus with SDF **cell** delays at the typical corner (wire delays dropped). The VCD
  covers the first 5 000 test bins, starting after the config load (load is never counted).
- **Glitches count** where cell-delay differences create them. Every toggle counts; activity = toggles × period /
  window, so **the clock period cancels out**: only energy per bin and leakage matter.
- OpenSTA `report_power` at TT, 1.8 V, 25 °C: internal + switching (with SPEF wires) + leakage (state-dependent,
  weighted by measured duty). Unannotated pins cost 0.
- Root clock correction: P = P_STA − (1 − d)·P_root, d = clock duty. Only `dlclkp`/`sdlclkp` end the root tree; a
  clock gated with other logic is charged at the full clock rate.
- About 99.8 % of the window the clock is stopped, so idle logic values decide each cell's leakage state.

## Architecture (`rtl/neat_decoder.v`, `rtl/neat_neuron.v`)
- **Cycle schedule per bin:** each event takes 2 cycles: the row codes are registered, then the membranes add
  (`rq` → `v_clk`). After the tick: S_BIAS (256 bias adds), S_LEAK (leak, fire, reset, load the spike register),
  S_SPK (one spike per cycle, lowest first: add its W2 bytes to 6 integrators, select its recurrent row, the
  group adds it next cycle, overlapped), S_DONE (out_valid). About **11 + 2·events + spikes cycles** at 200 ns:
  42 / 32 / 32 cycles per bin. Real-time slack is huge (max latency 12.6 µs of 4 ms).
- **ROM:** one `keep_hierarchy` module per neuron (`neat_rom_col_j`), 224 local rows (96 inputs + 128 recurrent).
  Rows selected by two registered one-hot codes per group, ra = row/16 (14 lines), rb = row%16 (16 lines).
  Each nonzero row: one `nor2_1` row line; each weight bit: an OR tree of `nor4_1`/`nand4_1`. **137 213 ROM cells,
  over half the design.** Each code line drives ~1 800–2 048 NOR2 inputs.
- **Neuron datapath** `neat_nrn`: one 15-bit adder for v + w (row add / bias) and v − (v >> K1) (leak), saturation,
  fire, reset. Under `NEAT_SYNTH` a drive-1 netlist of 124–135 cells mapped by ABC and **proved by SAT**
  (`pipeline/cells/`). ~33 000 cells in total. It is purely combinational on `v`, `wr`, `wb`.
- **Hold:** one `dlygate4sd3_1` per membrane bit, placed in the RTL (3 584 cells).
- **Clock gates (472 `dlclkp_1`):** core gate on `en_q`; behind it: membranes per group (1 792 FFs each), row codes
  per group, spike register (one gate per 16 bits), read-out integrators, high-pass. Config: a gate on `cfg_valid`,
  then one gate per 32-bit word (448).
- **Config:** 448 × 32 = 14 336 flip-flops (bias + W2). W2 bytes reach the read-out through a 256-way one-hot AND-OR
  driven by `grant`.
- **Spike arbitration:** `grant = spk & (~spk + 1)`: a 256-bit ripple chain, re-evaluated every spike cycle.
- Totals: 260 250 cells, 18 424 flip-flops, 7.13 mm² at 20 % utilisation (27 % final).

## Where the power goes (session I2, 5.345 µW; `flow/tools/power_by_class.py`)
| Kind of cell | Cells | Activity µW | Leakage µW | Total µW |
|---|---|---|---|---|
| logic (adders + ROM) | 182 189 | 2.182 | 0.351 | 2.532 |
| buffers and inverters | 48 278 | 0.915 | 0.134 | 1.049 |
| gated clock trees | 3 700 | 0.716 | 0.033 | 0.750 |
| flip-flops | 18 424 | 0.576 | 0.151 | 0.726 |
| hold delay cells | 7 167 | 0.225 | 0.030 | 0.256 |
| root clock tree | 20 | 0.036 | 0.000 | 0.037 |
| clock gates | 472 | 0.006 | 0.005 | 0.011 |

By function (older flow, 5.83 µW): neuron datapaths 2.11, ROM 0.98, row codes 0.51, membrane FFs 0.65, membrane
clock trees 0.62, membrane delay cells 0.29, config words 0.17, rest 0.52.

**Energy model (our fit over the 3 sessions):** ≈ 4.4 nJ fixed + **1.29 nJ per event + 0.73 nJ per spike** per bin,
plus 0.71 µW leakage. ≈ 0.59 nJ per active clock cycle. Consequences: fewer hidden spikes and cheaper events are
the levers; leakage is only 12 %.

## Lessons with numbers (LESSONS.md, TIPS.md, baseline README)
- **Drive-1 cells:** −30–55 % energy per transition vs drive 2. Hand-placed drive-1 netlists cut the neuron
  datapaths by 23 % and the ROM by 30 %.
- **Hold repair:** fast corner needs ~0.52 ns per reg-to-reg path. Flow-inserted delay cells inside the neuron
  logic drew 0.83 µW; one hand-placed delay cell per membrane bit → 0.29 µW.
- **Clock gates cost ~0.5 pJ per pulse** (own tree). One gate per 16 spike bits helped; per-neuron gates on 6
  membrane bits: **+9 %**. Many gates on one net can lose their clock (OpenROAD #9816).
- **Utilisation:** baseline routes only at 20 % (30/40/50 % congested). Denser saves 4–6 % on smaller designs.
- **Big constant tables:** one module per column with `keep_hierarchy`; a flat `case` did not route. Put the
  register directly behind a table or Yosys duplicates it.
- **Tried and failed:** a rewritten adder (+0.18 µW), bias in the leak cycle (229 cells/neuron, repair crashed),
  one row decoder per pair of neurons (congested), delaying the membrane input (0.24 %).
- **Leakage per cell (nW, TT, approximate):** dfxtp_1 8.4, dlxtp_1 7.9, dlclkp_1 8.8, dlygate4sd3_1 4.2,
  nor2_1 2.0, nor4_1 0.5, nand4_1 0.5, inv_1 5.3, xor2_1 4.3, fa_1 7.3. Latches instead of config FFs: ~0.01 µW.
- **SRAM22:** 2.3 µW leakage each, ~15 pJ/read. Never.

## Flow acceptance (flow/README.md, `check_metrics.py`)
All cells mapped; zero DRT violations; setup + hold at 9 corners (ss/tt/ff × min/nom/max RC); every register
clocked; ≤ 300k cells, ≤ 4 SRAM22. Hold-only failures retry with 0.4 then 0.5 ns margin; other failures fall back
to 20 % utilisation. Watchdogs: 8 h global route, 36 h total. Slew violations do not reject.

## Power opportunities with the network unchanged (our analysis, ranked)
1. **Operand isolation in `neat_nrn`:** after each update the old row stays on `wr`, so all 256 adders re-evaluate
   `v'+w` for nothing; also in gaps and after bias/leak. Zero `wr`/`wb` unless the group adds. Est. 0.3–0.8 µW.
2. **Spike path:** ripple `grant` glitches each spike cycle and fans into 2×256×8-bit AND-OR + row encoders. Tree or
   registered priority encoder; isolate the y-sum and high-pass until S_DONE. Est. 0.1–0.3 µW.
3. **Row-code fanout (buffers 1.05 µW):** local buffering per column module; try 22–25 % utilisation.
4. **ROM encoding:** sign-magnitude has ~11 % fewer ones; pruned (zero) weights delete gates. Needs the model track.
5. **Hold cells (0.26 µW):** cheaper delay elements per membrane bit.
6. **Idle-state leakage:** choose idle values for low-leakage states. Small.
Not worth it: clock period, latch config, finer clock gates, removing the high-pass, narrower membranes.
