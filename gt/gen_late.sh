#!/bin/bash
# gen_late.sh OUT BASES GAMES KEYS: scen9 key logs (one process per game), then ground truth for each: NLE ttyrec v3,
# GT text (bz2), and a lean-vs-stock RNG/message check of the log
G=/puffertank/experiments/nh-tracker-20261105/gt; SD=/puffertank/experiments/stock-diff-20261102; O=$1; mkdir -p $O/keys $O/gt
export NETHACKDIR=$G/hack
one() {
  n=$(printf "s%s_%04d" $1 $2); W=/dev/shm/nhtrk_gen_$n; mkdir -p $W
  $G/scen9 $O/keys $1 1 $3 $G/rc_scen9 $2 > /dev/null 2>&1 || echo "$n SCEN_FAILED"
  TTYREC_OUT=$O/gt/$n.ttyrec.bz2 GT_OUT=$W/gt GT_DIGEST=1 $G/gt_replay $O/keys/$n.keys $G/hack $W/f > $W/fork.txt 2>$W/reach.txt
  bzip2 -c $W/gt > $O/gt/$n.gt.bz2
  $SD/src/stock_replay $O/keys/$n.keys $SD/ref/libnethack_stock37_clang.so $SD/ref/stock_nethackdir $W/s > $W/stock.txt 2>/dev/null
  r=$(cmp -s <(awk '{print $1,$2,$4,$5,$7,$8}' $W/fork.txt; sed 's/.* | //' $W/fork.txt) <(awk '{print $1,$2,$4,$5,$7,$8}' $W/stock.txt; sed 's/.* | //' $W/stock.txt) && echo STOCK_SAME || echo STOCK_DIFF)
  echo "$n $r $(cut -c1-300 $W/reach.txt | grep REACH | cut -d' ' -f3-)"
  rm -rf $W
}
export -f one; export O G SD
for b in $2; do for g in $(seq 0 $(($3 - 1))); do echo "$b $g $4"; done; done | nice -n 10 xargs -P 24 -n 3 bash -c 'one "$@"' _
