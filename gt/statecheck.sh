#!/bin/bash
# statecheck.sh KEYLOG...: full-state lean vs stock comparison with the stock-diff harness binaries (read-only use): RNG,
# messages and all 24 snapshot sections at every key; prints one line per log (sjob.sh's commands, without its divergence copies)
SD=/puffertank/experiments/stock-diff-20261102; L=${FORK_LIB:-/puffertank/experiments/engine-loop-20261101/plain/trk_lean}
FR=$($SD/src/pick_replay.sh --state $L) || exit 2
for f in "$@"; do
  n=$(basename $f .keys); W=/dev/shm/nhtrk_st_$$_$n; mkdir -p $W
  STATE_OUT=$W/fs LD_LIBRARY_PATH=$L timeout 900 $FR $f /puffertank/experiments/nethack-perf-20260917/dat $W/f > $W/fork.txt 2>/dev/null
  STATE_OUT=$W/ss STATE_LIB=$SD/st/sd_stock.so $SD/src/stock_replay_st $f $SD/ref/libnethack_stock37_clang.so $SD/ref/stock_nethackdir $W/s > $W/stock.txt 2>/dev/null
  echo "$n $(python3 $SD/src/cmp.py $W/fork.txt $W/stock.txt | head -1) | $(python3 $SD/src/statecmp.py $W/fs $W/ss obs.bl)"
  rm -rf $W
done
