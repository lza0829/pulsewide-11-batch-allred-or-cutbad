#!/bin/sh
# 综合晒单：两种合装口径都要干净无锁存，任一见到锁存痕迹即判败。
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
. "$ROOT/scripts/_toolenv.sh"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"
RTL="rtl/period_counter.v rtl/batch_pack.v rtl/duty_compare.v rtl/deadtime_insert.v rtl/edge_stamp.v rtl/mid_reload.v rtl/dual_channel.v rtl/fault_sticky.v rtl/pwm_shaper.v rtl/pwm_top.v"

LOG="$OUT/synth.log"
: > "$LOG"

fail=0
for ALLRED in 1 0; do
  echo "=== 合装口径 PWM_BATCH_ALLRED=$ALLRED ===" >> "$LOG"
  ROUND="$OUT/.synth_round"
  if ! yosys -Q -p "
    read_verilog -I rtl -D PWM_BATCH_ALLRED=$ALLRED $RTL
    hierarchy -check -top pwm_top
    proc; opt; fsm; opt; memory; opt
    check -assert
    stat
  " > "$ROUND" 2>&1; then
    cat "$ROUND" >> "$LOG"
    echo "SYNTH_FAIL yosys_error allred=$ALLRED" | tee -a "$LOG"
    fail=1
    rm -f "$ROUND"
    continue
  fi
  cat "$ROUND" >> "$LOG"
  if grep -E '\$_DLATCH|\$dlatch' "$ROUND" >/dev/null 2>&1; then
    echo "SYNTH_FAIL latch_markers_present allred=$ALLRED" | tee -a "$LOG"
    fail=1
  fi
  if grep -Ei "inferred latch|latches were inferred" "$ROUND" >/dev/null 2>&1; then
    echo "SYNTH_FAIL inferred_latch_wording allred=$ALLRED" | tee -a "$LOG"
    fail=1
  fi
  rm -f "$ROUND"
done

if [ "$fail" -ne 0 ]; then
  echo "SYNTH_FAIL" | tee -a "$LOG"
  exit 1
fi
echo "SYNTH_PASS no_latch_markers" | tee -a "$LOG"
