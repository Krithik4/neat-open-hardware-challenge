# Baseline: two recurrent integer SNNs, a hardwired hidden layer and a multi-timescale read-out

A spiking decoder, placed and routed once for the three sessions: 96 inputs, two recurrent networks of 128 leaky
integrate-and-fire neurons each, trained separately, and one read-out that sums them with three leaky integrators
per axis. 8-bit weights, 14-bit membranes. The input and recurrent weights are the same for every session and
hardwired, one small ROM per neuron. What belongs to a session, the bias row and the read-out weights (1 792 bytes),
sits in flip-flops loaded through the configuration port. The neuron datapaths and the ROM columns are sky130 drive-1
cells, placed directly in the Verilog. It is the first record of the leaderboard. The alternative baseline
(`../alternative_baseline/`) is listed among the other eligible entries. The numbers below come from the scripts of
this repository. This is an expert design: [`../../TIPS.md`](../../TIPS.md) holds its lessons in short form.

| part | size | shared or per session | storage |
|---|---|---|---|
| input weights W1, 96 × 256 | 24 576 B | shared | hardwired, one ROM column of drive-1 cells per neuron |
| recurrent weights Wr, two blocks of 128 × 128 | 32 768 B | shared | hardwired, one ROM column of drive-1 cells per neuron |
| bias row B | 256 B | per session | flip-flops (addressed configuration words) |
| read-out weights W2, 256 × 2 axes × 3 integrators | 1 536 B | per session | flip-flops (addressed configuration words) |
| affine read-out a, b per axis | 16 B | per session | host (`submission.json`) |

## Model

Per 4 ms bin, with the active channels c of the bin in ascending order (`pipeline/snn_m2.py` is the bit-exact integer
model of the RTL; every add saturates at 14 bits):

    v[j] += W1[c][j]                     for every event c of the bin, as it arrives
    v[j] += B[j]                         the bias row of the session
    vl = v - (v >> K1[j]);  s[j] = (vl >= 256);  v[j] = s[j] ? 0 : vl
    o[r] = o[r] - (o[r] >> K2[r])        three integrators per axis, K2 = 4, 6, 8 (16, 64 and 256 bins)
    for every neuron k that fired, ascending:   o[r] += W2[r][k]   and   v[j] += Wr[k][j]
    y = o[0] + o[1] + o[2];   out = y - (lp >> 11);   lp += out          (a slow high-pass, about 8 s)
                                                              host read-out: velocity = a * out + b per axis

The leak shift K1 is 4, 5 or 6, for a third of each network each. Wr is block diagonal: each network recurs on
itself only. The circuit can also shift an integrator down before the sum, so that the int8 weights of every
integrator use their range (`pipeline/export.py` chooses the shifts); the shipped networks need no shift.

## Run it

From the root of the challenge repository, after `source env/env.sh`. Work on a copy, so that the files of this
folder stay as we evaluated them:

    cp -r submissions/baseline mybase
    B=mybase S=indy_20160630_01
    $B/pipeline/run_pipeline.sh all data/prepared  # train both networks, fit the read-out, write rtl/gen/<session>/
    tb/run_rtl.sh $B $S data/streams/$S/test_full.hex work/n630
    "$NEAT_PYTHON" tb/score.py $B/submission.json $S data/prepared/$S.npz work/n630/out.txt
    "$NEAT_PYTHON" $B/pipeline/check_bitexact.py $B/models/$S/model.npz data/prepared/$S.npz work/n630/out.txt
    $B/pipeline/cells/make_netlists.sh work/cells   # the neuron netlists again, compared with rtl/neat_neuron.v
    $B/pipeline/cells/prove.sh work/cells           # the proof that they compute the neuron's code
    flow/harden.sh $B $S work/hn630 && flow/measure.sh $B $S work/hn630/runs/accepted work/mn630
    evaluate/evaluate.sh $B work/eval_baseline     # or everything at once, as we run it

## Training

`pipeline/run_pipeline.sh train <data_dir>` trains both networks side by side on the training and validation blocks
of the three sessions: 1 500 steps of 21 chunks of 256 bins per session, Adam with cosine decay, dropout 0.1 on the
hidden drive, int8 weights with straight-through rounding, the circuit's floor in the leak, a fast-sigmoid surrogate
for the spike, and an exponential moving average of the weights. The backward pass through time is written out by
hand (`pipeline/snn_train.py`): it runs on one CPU thread, needs no GPU and gives the same weights on every run. Two
lines of `pipeline/run_pipeline.sh` hold PyTorch and the maths libraries to the AVX2 instructions of our computer.
Without them, a computer with other instructions trains another network: on a cluster node with an Intel Xeon it
scored R² 0.709 instead of 0.726. With them, that node trained the same weights. A node with an AMD EPYC trained
other weights even with them, with R² 0.712 ([FAQ.md](../../FAQ.md#the-evaluation)). We keep its networks in
`models_amd_cpu/`, for comparison. The leaderboard counts our run, in `models/`.

`pipeline/export.py` then fits the read-out to the circuit. It runs the exact integer model of the hidden layer over
the training and validation blocks and fits the read-out weights by ridge regression of the velocity on the three
integrators' responses (features scaled to unit variance, penalty 1.0 times the number of bins), rounded to int8 with
one gain per axis. The fit also contains 5000 bins of the hidden layer's response to a silent input, with the mean
velocity as its target, so that the output rests when there is no input. The host's affine read-out is fitted by
least squares to the integer outputs.

The seeds were chosen on the test block, as RULES.md (section 5) allows. We trained this recipe with 50 seed pairs
(1 and 2 to 99 and 100) and ship the pair with the best mean test R², 29 and 30. Over the 50 pairs the mean test R²
is 0.705, with a standard deviation of 0.011, from 0.648 to 0.726. One pair lost 0.19 on one session; without it the
standard deviation is 0.007. Nothing else was chosen on the test block: the weights are those of the last step, and
the hyperparameters were chosen on the validation block with networks trained on the training block alone.

## Architecture (`rtl/neat_decoder.v`, `rtl/neat_neuron.v`)

```mermaid
flowchart LR
  EV["events"] --> RC["row codes<br/>two one-hot codes per network"]
  SP["spike register<br/>256 bits"] --> RC
  RC --> ROM["256 ROM columns<br/>fixed weights W1 and Wr"]
  ROM --> NRN["256 neurons<br/>one adder and a 14-bit membrane each"]
  CFG["448 configuration words<br/>bias row and W2 of the session"] --> NRN
  NRN --> SP
  SP --> RO["read-out<br/>three integrators per axis, high-pass"]
  CFG --> RO
  RO --> OUT["out_x, out_y"]
```

- **No row register.** A weight row, the row of an input channel or the recurrent row of a neuron that fired, is
  selected by two registered one-hot codes, ra = row / 16 and rb = row % 16, which stay put until the next row.
  Each neuron has its own ROM column (one module per neuron, `keep_hierarchy`, in `rtl/gen/<session>/neat_weights.vh`):
  it forms the row lines it needs from ra and rb and ORs them into the bits of its weight. A weight bit switches at
  most once per row, and the neuron's adder takes it directly in the next cycle.
- **ROM columns of drive-1 cells.** Under `NEAT_SYNTH` a column is built from sky130 drive-1 cells, as
  `pipeline/gen_rtl.py --rom cells` writes it: one NOR2 per row on the inverted codes forms the row line, and each
  weight bit is a tree of NOR4 and NAND4 gates over the row lines whose weight has that bit set. Simulation reads the
  same columns as OR planes. With `--rom logic` the script writes the OR planes for synthesis to map instead.
- **One adder per neuron** does every update: the input and recurrent weights, the bias row, and the leak with
  threshold and reset (module `neat_nrn`, `rtl/neat_neuron.v`). Simulation reads it as code. Under `NEAT_SYNTH` it is
  a netlist of 124 to 135 drive-1 cells (about 800 µm²), one for each leak shift, 4, 5 and 6: the ABC script of
  LibreLane's default synthesis strategy (AREA 0) mapped the code onto a library of the drive-1 logic cells alone
  (`pipeline/cells/make_netlists.sh`), and a SAT proof in LibreLane's Yosys shows that each netlist computes the code
  for every input (`pipeline/cells/prove.sh`). The membrane flip-flops stay in `rtl/neat_decoder.v`.
- **A delay cell at each membrane bit.** At the fast corner the flow's hold repair wants every flip-flop-to-flip-flop
  path at least 0.3 ns longer than the clock uncertainty of 0.25 ns, and a membrane's loop through its own neuron is
  shorter. Under `NEAT_SYNTH` each membrane bit therefore reaches its neuron's logic through one
  `sky130_fd_sc_hd__dlygate4sd3_1`, which switches only when the bit changes. Without it, the repair puts its delay
  cells inside the neuron's logic, where they switch with every glitch of an update.
- **Two groups.** Each network has its own row codes and its own membrane clock gate. An input row goes to both; a
  recurrent row only to its own network, which is the only one clocked in that cycle.
- **Spikes one per cycle.** After the leak cycle, the cycle that serves a spike adds its W2 bytes to the six
  integrators and selects its recurrent row, which the membranes add in the next cycle. About 11 + 2 × events + spikes
  cycles per bin, with the cycles that the testbench adds.
- **Configuration in addressed words.** The 448 configuration words (the bias row, then W2 of x and y for each
  integrator) are 32-bit registers at the addresses 0 to 447 of `cfg_addr`, each with its own clock gate, opened by
  its address, behind one gate that runs only while words arrive. The port takes a word in every cycle.
- **Clock gating.** The core clock runs only while there is work. Behind it, separate clock gates serve each network's
  membranes and row codes, the spike register (one gate per 16 neurons), the integrators and the high-pass, each
  pulsing only in the cycles that write them. Under synthesis (`NEAT_SYNTH`) the gates are the sky130 `dlclkp` cell;
  in simulation `rtl/neat_clkgate.v` is its behavioural model.

## How this circuit came about

We built this network twice.

**The first circuit** left its logic to synthesis. It had the control, the row codes and the read-out of today's
circuit, but its neuron datapaths and ROM columns were ordinary code, its configuration words sat in a shift chain,
and its whole spike register had one clock gate. It had 233 239 cells on a 5.35 mm² die.

**Where its power went.** We measured the first 500 test bins of session indy_20160630_01 on the routed circuit
(`flow/measure.sh` with 500 bins) and split the power by function, from the power of each cell in OpenSTA and the
connections of the netlist. The neuron datapaths and the ROM with its row codes drew two thirds of it.

**This circuit** rebuilds the parts that drew most. The neuron datapaths and the ROM columns are netlists of drive-1
cells. Each membrane bit has its own delay cell. The configuration words are addressed registers. Later the spike
register got one clock gate per 16 neurons; the table shows this circuit before that last change.

| part | first circuit µW | this circuit µW |
|---|---|---|
| neuron datapaths and their buffers | 2.73 | 2.11 |
| ROM columns | 1.30 | 0.98 |
| row codes to the ROM columns (logic and buffers) | 0.83 | 0.51 |
| membrane flip-flops | 0.66 | 0.65 |
| clock trees of the membranes | 0.63 | 0.62 |
| delay cells on membrane paths (hold) | 0.52 | 0.29 |
| per-session words (flip-flops, clock gates, hold cells) | 0.25 | 0.17 |
| the rest (control, spikes, read-out, root clock) | 0.47 | 0.52 |
| **total, `flow/measure.sh`** | **7.42** | **5.83** |

Both columns were measured at 30 % utilisation with an earlier version of the flow, whose synthesis used drive-2
logic cells only. The parts add up to the total within 0.04 µW, because the split does not apply the root-clock
correction of `flow/measure.sh`. The official numbers of today's flow are in the section "Numbers" below.

**Drive-1 cells.** A drive-1 cell of `sky130_fd_sc_hd` has about half the input capacitance of its drive-2 version and
draws 30 to 55 % less internal energy per transition (typical library). Inside a neuron, where the wires are short,
it is strong enough. That earlier flow kept synthesis away from the drive-1 logic cells, and its OpenROAD does
not size cells down after placement, so all logic of the first circuit was drive 2. RULES.md (section 6) lets a
design place sky130 cells under `NEAT_SYNTH`, with a behavioural model for the simulation, and the evaluation checks
that both give the same outputs. This circuit does so for the two parts that switch most. Today the flow's synthesis
uses drive-1 cells as well, for the logic that a design leaves to it.

**The neuron datapaths.** `rtl/neat_neuron.v` holds the code of one neuron: one adder for the row add and for the
leak, saturation at 14 bits, the fire bit and the reset. Its drive-1 netlists cut the neuron datapaths from 2.73 to
2.11 µW.

**The ROM columns.** Each neuron has its own ROM column, selected by two one-hot row codes that reach all 128 neurons
of a network. Synthesis mapped a column of the first circuit to complex drive-2 gates on the codes, and the repair
buffered the long code wires heavily. Here a column is built from drive-1 cells, one NOR2 per row line and a tree of
NOR4 and NAND4 gates per weight bit, so that a code bit drives about 15 cell inputs per column instead of about 25.
The columns leaked 0.27 µW instead of 0.44 µW, and the row codes drew 0.51 µW instead of 0.83 µW.

**Delay cells at the membrane outputs.** In a version of this circuit without them, the hold repair put about 8 600
delay cells inside the neuron logic, where they switch with every glitch of every update: 0.83 µW. With one delay
cell at each membrane bit, all delay cells on membrane paths together drew 0.29 µW.

**The spike register.** After the leak cycle the circuit serves the spikes of the bin one per cycle, and each spike
cycle clears the granted spike. The first circuit clocked all 256 flip-flops of the spike register in every such
cycle; the register and its clock tree drew 0.11 µW. Here each block of 16 neurons has its own clock gate, opened in
the leak cycle and when the block holds the granted spike. Clock-tree synthesis gives every gated net a root buffer,
which costs about 0.5 pJ per pulse, much less than a pulse of the whole register.

**The per-session words.** The first circuit shifted its 448 configuration words through a chain of 14 336
flip-flops. A chain has a path from flip-flop to flip-flop at every stage, and the hold repair gave it 18 331 delay
cells that only leak. Here each 32-bit word is a register with its own clock gate, opened by its address, behind one
gate that runs only while words arrive.

## Numbers (this repository's scripts, 200 ns clock)

The accuracy comes from the simulation of the whole test block of each session. The power, and the events, spikes
and cycles per bin, come from the routed circuit at 20 % utilisation, over the first 5000 test bins of each session
([`evaluation/report.md`](evaluation/report.md)).

| session | test bins | R² | events per bin | hidden spikes per bin | clock cycles per bin | average power | of which leakage | energy per bin |
|---|---|---|---|---|---|---|---|---|
| indy_20160622_01 | 132 745 | 0.7636 | 8.4 | 14.4 | 42.1 | 7.15 µW | 0.71 µW | 28.6 nJ |
| indy_20160630_01 | 107 444 | 0.6387 | 5.3 | 10.0 | 31.6 | 5.35 µW | 0.71 µW | 21.4 nJ |
| indy_20170131_02 |  52 116 | 0.7754 | 3.9 | 13.1 | 32.0 | 5.47 µW | 0.71 µW | 21.9 nJ |
| **mean** | | **0.7259** | | | | **5.99 µW** | | |

The layout has 260 250 standard cells (tap cells not counted) with 1.89 mm² of area, on a die of 7.13 mm². Setup
and hold are met at all nine corners, with a hold margin of 0.3 ns. The empty stream and the image of zeros give an
R² within 0.01 of zero on every session. [`../../TIPS.md`](../../TIPS.md) splits the power by kind of cell.

The baseline declares 20 % utilisation. At 30 %, where the earlier flow placed it, the wires did not fit with
today's flow: the global router was still trying after four and a half hours.

The circuit computes the integer model of the network bit for bit, and gives the outputs of the first circuit on
every bin, with every result in time. With the earlier flow, whose synthesis used drive-2 cells only, and at 30 %,
this circuit drew 5.90 µW on average (7.03, 5.27 and 5.41 µW), and the first circuit 7.72 µW (9.21, 6.91 and
7.06 µW). A sparser layout draws a few per cent more ([`../../TIPS.md`](../../TIPS.md), section Utilisation).

## What did not work

Measured with the earlier flow (synthesis with drive-2 cells only), at 30 % utilisation, on the first 500 test
bins of session indy_20160630_01 unless stated otherwise:

- **Clock gates per neuron.** Gating the high 6 bits of each membrane separately (they change in one update in
  seven) costs more than it saves: clock-tree synthesis gives every gated clock net a `clkbuf_16` root buffer and
  leaf buffers, even for 6 or 8 flip-flops. That circuit drew 9 % more than the first one.
- **One row decoder per pair of neurons**, shared by two ROM columns. Its 224 row lines per pair congested global
  routing; we stopped the run.
- **A rewritten adder.** We split the add into an 8-bit add of the low byte and a step of +1, -1 or 0 of the high 6
  bits, with a separate leak subtractor that rests outside the leak cycle. It was bit-exact, but its larger logic
  drew 0.18 µW more than the single adder. One of its layouts also failed hold on the path from the fire logic to the
  spike register.
- **Higher utilisation.** At 40 % and 50 % global routing of this circuit stayed congested for hours (the router
  dropped the non-default rules of the configuration words' clock nets); we stopped both runs.
- **The bias in the leak cycle.** Adding the bias in the leak cycle saves one update of every membrane per bin, but
  needs a second, gated subtractor in each neuron (229 drive-1 cells instead of 135). The design was bit-exact, but
  the repair after global routing iterated on congestion for 20 hours, and then OpenROAD crashed (signal 11).
- **A later membrane.** Delaying the membrane at the neuron's logic by 1.2 ns more, tried in the SDF of the gate-level
  simulation only (first 200 test bins), changed the power by 0.24 %: the adder's glitches come from its own carry and
  saturation logic, not from the arrival of its operands.

## What we learned

The network and its read-out:

- **A flat ROM does not route; a column per neuron does.** The same network as one OR plane per weight bit, shared
  by all neurons, left 69 % of the placement tiles overflowed and did not route. One `keep_hierarchy` module per
  neuron routes, at the price of no sharing between the columns.
- **Fit the read-out to the circuit.** The gain and offset that gradient descent learns on short chunks with dropout
  are wrong for a decoder that runs continuously from reset. Refitting them by least squares on the circuit's own
  outputs gained 0.02 R² on the validation block, and a ridge read-out on three integrators with different time
  constants another 0.01 to 0.02.
- **Slow integrators need a high-pass.** The 256-bin integrator lets slow drifts of the hidden activity into the
  output. Subtracting a running mean of the output (one more pair of accumulators) recovered 0.08 R² on the
  validation block.
- **Ensembles are cheap in an event-driven circuit.** Two independently trained networks summed by one read-out gave
  +0.014 R² on the validation block, three +0.022. They cost area, not time: both networks are updated in the same
  cycles.
- **Narrow state costs accuracy.** 12-bit membranes lost 0.05 R² against 14 bits, for networks trained without
  saturation.
- **The empty-stream check constrains the read-out.** A recurrent hidden layer is active without input, driven by its
  bias, and the read-out first turned that activity into a large output: an empty-stream R² of -2.8 on one session.
  Adding the response to a silent input to the read-out fit fixed it, at a cost of 0.002 R².
- **A CPU is enough.** The networks are small. On a shared GPU, the many small kernels per time step of automatic
  differentiation were slower than a hand-written backward pass on one CPU thread, which is also deterministic and
  independent of the GPU model.
- **The seed matters as much as a design change.** Over 50 seed pairs the mean test R² of this recipe has a standard
  deviation of 0.011, and the best pair is 0.021 above the mean. That is as much as several of the changes above
  gained. A comparison of two recipes needs several seeds of each.

The circuit (numbers measured with the earlier flow):

- **Select rows with one-hot codes, not a row register.** The alternative baseline fetches a whole weight row into a
  row register and decodes a binary row address in every ROM column; most of its switching is in that machinery, not
  in the additions. Here a row is selected by two one-hot codes that change one line each, every column decodes its
  own rows, and the adders take the ROM's output directly. The price is fan-out: the two codes reach every neuron of a
  network.
- **Measure where the power goes before designing.** In the first circuit the neuron datapaths and the ROM with its
  row codes drew two thirds of the power.
- **The drive of a cell is a design choice.** Instantiated drive-1 cells cut the neuron datapaths by 23 % and the
  ROM with its row codes by 30 %. Check which cells your flow's synthesis may use.
- **Fewer cells beat cleverer arithmetic.** The rewritten adder should have switched less, but it had more cells and
  leaked more.
- **Fine clock gating is expensive here.** Each gated net gets its own root buffer, so a gate pays only when it stays
  closed for many cycles over many flip-flops.
- **Hold repair moves the power.** The repair puts its delay cells where it finds a short path, here inside the
  neuron logic, where they switch with every glitch. One delay cell at each flip-flop's output costs much less.

## Files

| Path | Contents |
|---|---|
| `submission.json` | the description of the submission: clock 200 ns, utilisation 20 %, the read-out constants of each session |
| `rtl/neat_decoder.v` | the core: control, row codes, membranes with their delay cells, configuration words, spikes and read-out |
| `rtl/neat_neuron.v` | the neuron datapath: the code, and under `NEAT_SYNTH` netlists of drive-1 cells |
| `rtl/neat_clkgate.v` | the behavioural clock gate of the RTL simulation (synthesis instantiates the sky130 cell) |
| `rtl/gen/<session>/` | generated: `neat_config.vh` (sizes and shifts) and `neat_weights.vh` (the ROM columns, drive-1 cells under `NEAT_SYNTH`), the same for every session; `neat_weights.hex`, the session's image of 448 words; `affine.json` |
| `pipeline/run_pipeline.sh` | the pipeline: `train <data_dir>`, `generate <session>`, `all <data_dir>` |
| `pipeline/snn_train.py` | training of both networks, with a hand-written backward pass through time |
| `pipeline/export.py` | the read-out fitted to the integer circuit, and the integer model of each session |
| `pipeline/snn_m2.py` | the bit-exact integer model of the circuit |
| `pipeline/gen_rtl.py` | writes `rtl/gen/<session>/`; `--rom cells` writes the ROM columns as drive-1 cells |
| `pipeline/check_bitexact.py` | compares a testbench output with the integer model, bin by bin |
| `pipeline/update_submission.py` | copies the affine read-out of a session into `submission.json` |
| `pipeline/cells/` | how the netlists of `rtl/neat_neuron.v` were made and proved: `make_netlists.sh` (with `drive1_lib.py`, `make_rtl.py` and `AREA_0.abc`, the ABC script of LibreLane 3.0.16's synthesis strategy AREA 0, copied verbatim) and `prove.sh`, against the reference datapath `neuron.v` |
| `models/` | the trained networks (`raw/`) and the integer model of each session |
| `models_amd_cpu/` | the same, trained on a cluster node with an AMD EPYC, for comparison (R² 0.712) |
