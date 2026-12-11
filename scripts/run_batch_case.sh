#!/bin/sh
# 合装名册单份样本波形巡检。参数：
#   $1 $2 $3  三份作业周期刻度（未用槽位传 0）
#   $4        参跑槽位掩码（0..7）
#   $5 $6 $7  三份作业编号
#   $8 $9     期望有效过关掩码、期望移出掩码
# 合装口径：环境 PWM_BATCH_ALLRED=1 连坐空名，=0 只划坏名；
# 未设环境变量时沿用 rtl/pwm_params.vh 里的 PWM_BATCH_ALLRED 默认。
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
. "$ROOT/scripts/_toolenv.sh"
OUT="$ROOT/data/runs"
mkdir -p "$OUT"
cd "$ROOT"

DEFINE=""
if [ -n "${PWM_BATCH_ALLRED:-}" ]; then
  DEFINE="-D PWM_BATCH_ALLRED=$PWM_BATCH_ALLRED"
fi

P0="${1:-16}"; P1="${2:-20}"; P2="${3:-200}"
USED="${4:-7}"
ID0="${5:-1}"; ID1="${6:-2}"; ID2="${7:-3}"
EACC="${8:--1}"; EREJ="${9:--1}"

RTL="rtl/period_counter.v rtl/batch_pack.v rtl/duty_compare.v rtl/deadtime_insert.v rtl/edge_stamp.v rtl/mid_reload.v rtl/dual_channel.v rtl/fault_sticky.v rtl/pwm_shaper.v rtl/pwm_top.v"

TMP="$OUT/batch.$$"
mkdir -p "$TMP"
trap 'rm -rf "$TMP"' EXIT INT TERM

iverilog -g2012 -I rtl $DEFINE -o "$TMP/batch.vvp" $RTL tb/tb_batch_pack.v
vvp "$TMP/batch.vvp" \
    +P0="$P0" +P1="$P1" +P2="$P2" +USED="$USED" \
    +ID0="$ID0" +ID1="$ID1" +ID2="$ID2" \
    +EXPECT_ACC="$EACC" +EXPECT_REJ="$EREJ"
