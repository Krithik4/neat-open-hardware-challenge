#!/usr/bin/env bash
# Synthesis-level power proxy (master plan A0.2): power of the synthesised netlist, without placement and routing,
# for quick A/B of logic changes. It reuses the official tools: the netlist goes through flow/gls.sh (gate-level
# simulation with cell delays from an SDF that OpenSTA writes for the unplaced netlist) and flow/power.sh (OpenSTA with
# the measured activity of every pin). Wires have no parasitics (an empty SPEF), there is no clock tree, no hold
# buffers and no flow buffering: the number is lower than the routed one, and only differences between two netlists
# measured the same way mean anything. Validated against the routed measurement in phase 3.
#
# Usage (from the challenge repository, after `source env/env.sh`):
#   project/tools/proxy_power.sh <submission> <session> <synthesised netlist .nl.v> <out dir> [n_bins (1000)]
# The netlist: <harden work dir>/runs/<tag>/*-yosys-synthesis/neat_decoder.nl.v (SYNTH_ONLY=1 flow/harden.sh, or the
# synthesis step of any full run). Output: <out dir>/power/power.json, plus by-class / by-function reports.
set -euo pipefail
SUB="$(cd "${1:?usage: proxy_power.sh <submission> <session> <netlist> <out dir> [n_bins]}" && pwd)"
SESSION="${2:?}"
NL="$(cd "$(dirname "${3:?}")" && pwd)/$(basename "$3")"
OUT="${4:?}"
NB="${5:-1000}"
R="$(cd "$(dirname "$0")/../.." && pwd)"
F="$R/flow"
source "$R/env/env.sh" > /dev/null
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
eval "$("$NEAT_PYTHON" "$R/evaluate/subm.py" "$SUB/submission.json" "$SESSION")"   # INCDIR CLK_NS TOP MACRO_*
TOP="${TOP:-neat_decoder}"

# a run directory of the shape flow/gls.sh and flow/power.sh expect
RUN="$OUT/run"
mkdir -p "$RUN/final/nl" "$RUN/final/sdf/nom_tt_025C_1v80" "$RUN/final/spef/nom"
# flatten: the synthesis netlist keeps one module per ROM column; the routed netlist (and the checks of
# flow/power.sh) are flat
if [[ ! -s "$RUN/final/nl/$TOP.nl.v" ]]; then
  LIB_V="$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
  yosys -q -p "read_liberty -lib $LIB_V; read_verilog $NL; hierarchy -top $TOP; flatten; opt_clean -purge;
               write_verilog -noattr -noexpr $RUN/final/nl/$TOP.nl.v" > "$OUT/flatten.log" 2>&1 ||
    { tail -n 20 "$OUT/flatten.log"; exit 1; }
fi
cat > "$RUN/final/spef/nom/$TOP.nom.spef" <<SPEF
*SPEF "ieee 1481-1999"
*DESIGN "$TOP"
*DATE ""
*VENDOR "none"
*PROGRAM "proxy_power.sh"
*VERSION "0"
*DESIGN_FLOW "NAME_SCOPE LOCAL" "PIN_CAP NONE"
*DIVIDER /
*DELIMITER :
*BUS_DELIMITER []
*T_UNIT 1 NS
*C_UNIT 1 PF
*R_UNIT 1 OHM
*L_UNIT 1 HENRY

*D_NET clk 0
*CONN
*P clk I
*END
SPEF
LIB_SC="$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
cat > "$OUT/write_sdf.tcl" <<TCL
read_liberty $LIB_SC
read_verilog $RUN/final/nl/$TOP.nl.v
link_design $TOP
create_clock -name clk -period $CLK_NS [get_ports clk]
write_sdf -divider . $RUN/final/sdf/nom_tt_025C_1v80/$TOP.sdf
TCL
if [[ ! -s "$RUN/final/sdf/nom_tt_025C_1v80/$TOP.sdf" ]]; then
  echo "==> SDF of the unplaced netlist (OpenSTA)"
  nix --extra-experimental-features "nix-command flakes" develop --accept-flake-config "$LIBRELANE_ROOT" -c \
    sta -no_splash -exit "$OUT/write_sdf.tcl" > "$OUT/write_sdf.log" 2>&1 || { tail -n 20 "$OUT/write_sdf.log"; exit 1; }
fi

STREAM="$R/data/streams/$SESSION/test_w$NB.hex"
[[ -f "$STREAM" ]] || "$NEAT_PYTHON" "$R/data/make_stream.py" "$R/data/prepared/$SESSION.npz" -o "$STREAM" \
  --start 0 --n_bins "$NB"
T0=$(date +%s)
grep -q D_NET "$OUT/gls/design.spef" 2> /dev/null || { [[ -f "$OUT/gls/design.spef" ]] && cp "$RUN/final/spef/nom/$TOP.nom.spef" "$OUT/gls/design.spef"; }
if [[ ! -s "$OUT/gls/rt.json" ]]; then
  "$F/gls.sh" "$RUN" "$SUB" "$SESSION" "$STREAM" "$OUT/gls" "$NB" || true
  grep -q '"clk_cycles_in_window": [0-9]' "$OUT/gls/rt.json" 2> /dev/null ||
    { echo "the gate-level simulation did not finish (see $OUT/gls/sim.log)"; exit 1; }
fi
TOP="$TOP" MACRO_CELL="${MACRO_CELL:-}" MACRO_INSTANCES="${MACRO_INSTANCES:-}" \
  "$F/power.sh" "$RUN" "$OUT/gls" "$CLK_NS" "$OUT/power"
"$NEAT_PYTHON" "$F/tools/power_by_class.py" "$OUT" > "$OUT/by_class.txt" 2>&1 || true
"$NEAT_PYTHON" "$R/project/tools/power_by_function.py" "$OUT" > "$OUT/by_function.txt" 2>&1 || true
echo "proxy power ($SESSION, $NB bins, $(( ($(date +%s) - T0) / 60 )) min):"
grep -E '"p_total_uW"|"p_' "$OUT/power/power.json" | head -n 8
