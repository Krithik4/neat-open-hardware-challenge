# Evaluation: baseline: recurrent SNN 96-256-2, hardwired hidden layers, read-out in flip-flops

Score (mean test R²): **0.7372**. Average power (mean of the sessions): **4.740 µW** (limit 10 µW). Eligible: **yes**.

Layout: 232 978 standard cells with 1.796 mm² of area, on a die of 6.20 mm² at 20 % utilisation. Hold margin of the timing repair: 0.3 ns. Worst slack at the typical corner (tt, 1.8 V, 25 °C): setup 118.27 ns, hold 0.35 ns. Over all nine corners: setup 116.49 ns (max_ss_100C_1v60), hold 0.05 ns (max_ff_n40C_1v95).

Place and route: run u20 accepted after 270 min.

Slow signal edges (slew violations) on clock pins and on pins of memory blocks, at the nine corners. They are reported and do not reject a layout. Found: 1 clock pin and 0 pins of memory blocks with a violation at one corner or more. At the typical corner with nominal parasitics: 1 clock pin and 0 pins of memory blocks, of 2100 pins with a violation in the whole design. The worst, each at its worst corner:

| pin | cell | corner | slew ns | limit ns |
|---|---|---|---|---|
| clk | port | max_ss_100C_1v60 | 1.732 | 0.750 |

Accuracy and checks, on the whole test block (the empty-stream check and the zero-image run on 5000 bins; the zero-image R² is information for the committee):

| session | R² | R² x | R² y | synthesis view = RTL | real time | empty R² | zero-image R² |
|---|---|---|---|---|---|---|---|
| indy_20160622_01 | 0.7752 | 0.775 | 0.775 | yes | yes | -0.001 | -0.002 |
| indy_20160630_01 | 0.6674 | 0.582 | 0.753 | yes | yes | -0.003 | 0.000 |
| indy_20170131_02 | 0.7690 | 0.774 | 0.764 | yes | yes | -0.002 | 0.000 |

Power, on the first 5000 test bins of the routed circuit:

| session | power µW | leakage µW | energy/bin nJ | cycles/bin | latency max µs | routed circuit = RTL |
|---|---|---|---|---|---|---|
| indy_20160622_01 | 5.672 | 0.743 | 22.690 | 35.5 | 9.0 | yes |
| indy_20160630_01 | 4.314 | 0.742 | 17.257 | 27.0 | 7.2 | yes |
| indy_20170131_02 | 4.234 | 0.745 | 16.935 | 26.1 | 8.2 | yes |

Activity per bin: the power window (the routed circuit, first 5000 bins) and the whole test block (the synthesis view).

| session | cycles/bin window | cycles/bin block | active µs/bin window | active µs/bin block |
|---|---|---|---|---|
| indy_20160622_01 | 35.5 | 33.3 | 7.09 | 6.66 |
| indy_20160630_01 | 27.0 | 26.1 | 5.39 | 5.21 |
| indy_20170131_02 | 26.1 | 24.8 | 5.22 | 4.96 |

Lint of the Verilog files outside rtl/gen/: nothing to inspect.
Files over 1 MB or binary in pipeline/ and in rtl/ outside rtl/gen/, for the committee: pipeline/__pycache__/snn_m2.cpython-312.pyc (0.0 MB, binary).
Our retraining on the sandbox data: indy_20160622_01 identical, indy_20160630_01 identical, indy_20170131_02 identical.
