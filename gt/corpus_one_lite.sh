#!/bin/bash
# corpus_one_lite.sh OUT TIER NAME KEYLOG [PLAN]: corpus_one.sh without the screen checks (ttycheck_*): key log, NLE
# ttyrec, stock check, NAO stream, gt delta and state JSONL, one .res line
G=/puffertank/experiments/nh-tracker-20261105/gt; SD=/puffertank/experiments/stock-diff-20261102
PY="/puffertank/venv/bin/python -I"
O=$1/$2; n=$3; K=$4; P=$5
mkdir -p $O; W=/dev/shm/nhtrk_l_${2}_${n}_$$; rm -rf $W; mkdir -p $W
cp $K $O/$n.keys
[ -n "$P" ] && cp $P $O/$n.plan
TTYREC_OUT=$O/$n.ttyrec.bz2 GT_OUT=$W/gt GT_DIGEST=1 $G/gt_replay $K $G/hack $W/f > $W/fork.txt 2>$W/reach.txt
$SD/src/stock_replay $K $SD/ref/libnethack_stock37_clang.so $SD/ref/stock_nethackdir $W/s > $W/stock.txt 2>/dev/null
st=$(cmp -s <(awk '{print $1,$2,$4,$5,$7,$8}' $W/fork.txt; sed 's/.* | //' $W/fork.txt) <(awk '{print $1,$2,$4,$5,$7,$8}' $W/stock.txt; sed 's/.* | //' $W/stock.txt) && echo STOCK_SAME || echo STOCK_DIFF)
seed=$(echo -n $n | cksum | cut -d' ' -f1)
$PY $G/py/ttyrec_nao.py $O/$n.ttyrec.bz2 $O/$n.nao.ttyrec.bz2 --seed $seed > /dev/null
$PY $G/py/gt2jsonl.py $W/gt $O/$n.state.jsonl.gz --keys $K --idx $O/$n.nao.ttyrec.bz2.idx --name $n --tier $2 --source $K ${P:+--plan $P} > $W/j.txt
bzip2 -c $W/gt > $O/$n.gt.bz2
echo "$2 $n $st $(cat $W/j.txt) $(grep REACH $W/reach.txt | cut -d' ' -f3-)" > $O/$n.res
cat $O/$n.res
rm -rf $W
