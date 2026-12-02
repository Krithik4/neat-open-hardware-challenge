#!/usr/bin/env bash
# Correctness gate for a submission (master plan A0.3): everything that must hold before a power or score run counts.
#   1. SAT proof of the hand-mapped neuron (pipeline/cells/prove.sh)
#   2. RTL simulation of the whole test block of each session, BIT-EXACT against the integer model, real time met,
#      and its test R² (tb/score.py)
#   3. synthesis view on the 5 000-bin window of one session gives the same out.txt as the RTL
# Usage (from the challenge repository, after `source env/env.sh`):
#   project/tools/check_all.sh <submission> <work dir> [--quick]
# --quick: the 5 000-bin window instead of the whole test block in step 2 (minutes instead of hours).
# The three sessions run in parallel (Icarus, small memory); the synthesis view runs after them (~3 GB, 21 min).
# Writes <work dir>/summary.txt; exit code 1 if any check fails.
set -uo pipefail
B="${1:?usage: check_all.sh <submission> <work dir> [--quick]}"
W="${2:?usage: check_all.sh <submission> <work dir> [--quick]}"
QUICK="${3:-}"
SESSIONS="indy_20160622_01 indy_20160630_01 indy_20170131_02"
SV_SESSION=indy_20160630_01
PY="${NEAT_PYTHON:-python3}"
mkdir -p "$W"
S_OUT="$W/summary.txt"
: > "$S_OUT"
fail=0
note() { echo "$*" | tee -a "$S_OUT"; }

note "== check_all $B ($(date +%F\ %H:%M))"
if "$B/pipeline/cells/prove.sh" "$W/prove" > "$W/prove.log" 2>&1; then note "SAT proof: PASS"
else note "SAT proof: FAIL (see $W/prove.log)"; fail=1; fi

STREAM=test_full.hex
[[ "$QUICK" == "--quick" ]] && STREAM=test_w5000.hex
for S in $SESSIONS; do
  ( tb/run_rtl.sh "$B" "$S" "data/streams/$S/$STREAM" "$W/rtl_$S" > "$W/rtl_$S.log" 2>&1 ) &
done
wait
for S in $SESSIONS; do
  if ! grep -q "^PASS" "$W/rtl_$S.log"; then note "$S RTL: FAIL (see $W/rtl_$S.log)"; fail=1; continue; fi
  bx=$("$PY" "$B/pipeline/check_bitexact.py" "$B/models/$S/model.npz" "data/prepared/$S.npz" "$W/rtl_$S/out.txt" \
       2>&1 | tail -n 1)
  [[ "$bx" == "BIT-EXACT" ]] || fail=1
  sc=""
  [[ "$STREAM" == test_full.hex ]] && sc=$("$PY" tb/score.py "$B/submission.json" "$S" "data/prepared/$S.npz" \
                                          "$W/rtl_$S/out.txt" 2>&1 | grep "R²" | tail -n 1)
  note "$S RTL ($STREAM): $bx, real time met. $sc"
done

if [[ "$QUICK" == "--quick" ]]; then REF="$W/rtl_$SV_SESSION/out.txt"
else
  tb/run_rtl.sh "$B" "$SV_SESSION" "data/streams/$SV_SESSION/test_w5000.hex" "$W/rtl_w_$SV_SESSION" \
    > "$W/rtl_w_$SV_SESSION.log" 2>&1
  REF="$W/rtl_w_$SV_SESSION/out.txt"
fi
tb/run_rtl.sh "$B" "$SV_SESSION" "data/streams/$SV_SESSION/test_w5000.hex" "$W/sv_$SV_SESSION" --synth-view \
  > "$W/sv_$SV_SESSION.log" 2>&1
if cmp -s "$REF" "$W/sv_$SV_SESSION/out.txt"; then note "synthesis view ($SV_SESSION, w5000): IDENTICAL"
else note "synthesis view ($SV_SESSION, w5000): DIFFERENT (see $W/sv_$SV_SESSION.log)"; fail=1; fi

[[ $fail == 0 ]] && note "ALL CHECKS PASS" || note "SOME CHECKS FAILED"
exit $fail
