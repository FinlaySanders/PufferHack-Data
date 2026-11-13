#!/bin/bash
# corpus_one.sh OUT TIER NAME KEYLOG [PLAN]: one ground-truth game for the tracker corpus, into OUT/TIER/:
#   NAME.keys (+ .plan)         the key log (stock-diff format) and, for scen games, the per-key plan/wiz flags
#   NAME.ttyrec.bz2              NLE ttyrec v3 written by the lean engine (keys on channel 1)
#   NAME.nao.ttyrec.bz2 (+.idx)  NAO-style v1 stream (ONLCR, human-like timing; py/ttyrec_nao.py): what the tracker reads
#   NAME.gt.bz2                  gt_replay delta text (py/gtparse.py reads it)
#   NAME.state.jsonl.gz          full player state per key change (py/gt2jsonl.py)
#   NAME.res                     one line: stock check, screen checks (py/ttycheck_ref.py), reach, timings
G=/puffertank/experiments/nh-tracker-20261105/gt; SD=/puffertank/experiments/stock-diff-20261102
PY="/puffertank/venv/bin/python -I"
O=$1/$2; n=$3; K=$4; P=$5
mkdir -p $O; W=/dev/shm/nhtrk_c_$2_$n; rm -rf $W; mkdir -p $W
cp $K $O/$n.keys
[ -n "$P" ] && cp $P $O/$n.plan
t0=$(date +%s.%N)
TTYREC_OUT=$O/$n.ttyrec.bz2 GT_OUT=$W/gt GT_TTY=$W/tty GT_TTYC=$W/ttyc GT_DIGEST=1 $G/gt_replay $K $G/hack $W/f > $W/fork.txt 2>$W/reach.txt
t1=$(date +%s.%N)
$SD/src/stock_replay $K $SD/ref/libnethack_stock37_clang.so $SD/ref/stock_nethackdir $W/s > $W/stock.txt 2>/dev/null
st=$(cmp -s <(awk '{print $1,$2,$4,$5,$7,$8}' $W/fork.txt; sed 's/.* | //' $W/fork.txt) <(awk '{print $1,$2,$4,$5,$7,$8}' $W/stock.txt; sed 's/.* | //' $W/stock.txt) && echo STOCK_SAME || echo STOCK_DIFF)
t2=$(date +%s.%N)
seed=$(echo -n $n | cksum | cut -d' ' -f1)
$PY $G/py/ttyrec_nao.py $O/$n.ttyrec.bz2 $O/$n.nao.ttyrec.bz2 --seed $seed > /dev/null
$PY $G/py/gt2jsonl.py $W/gt $O/$n.state.jsonl.gz --keys $K --idx $O/$n.nao.ttyrec.bz2.idx --name $n --tier $2 --source $K ${P:+--plan $P} > $W/j.txt
bzip2 -c $W/gt > $O/$n.gt.bz2
t3=$(date +%s.%N)
$PY $G/py/ttyrec_nao.py $O/$n.ttyrec.bz2 $W/raw.ttyrec.bz2 --seed $seed --raw > /dev/null
$PY $G/py/ttyrec_nao.py $O/$n.ttyrec.bz2 $W/var.ttyrec.bz2 --seed $((seed + 1)) --chunk --anim 0.3 > /dev/null
chk=$($PY $G/py/ttycheck_ref.py $O/$n.nao.ttyrec.bz2 $W/raw.ttyrec.bz2 $W/var.ttyrec.bz2 $W/tty $W/ttyc 2>/dev/null | tail -1)
inf=$($PY $G/py/ttycheck_trk.py $O/$n.nao.ttyrec.bz2 $W/tty 2>/dev/null | head -1 | grep -o 'size=[0-9x]*')
t4=$(date +%s.%N)
echo "$2 $n $st $(cat $W/j.txt) check[$chk] inferred_$inf $(grep REACH $W/reach.txt | cut -d' ' -f3-) $(awk -v a=$t0 -v b=$t1 -v c=$t2 -v d=$t3 -v e=$t4 'BEGIN{printf "t_replay=%.2f t_stock=%.2f t_conv=%.2f t_check=%.2f", b-a, c-b, d-c, e-d}')" > $O/$n.res
cat $O/$n.res
rm -rf $W
