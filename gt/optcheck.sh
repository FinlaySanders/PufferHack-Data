#!/bin/bash
# optcheck.sh KEYLOG TOKENS: does a display option leave the game alone? core+display RNG and messages vs the unedited log
G=/puffertank/experiments/nh-tracker-20261105/gt; W=/dev/shm/gtopt_$$; mkdir -p $W
/puffertank/venv/bin/python -I $G/py/kl_options.py $1 $W/e.keys "$2"
GT_DIGEST=1 $G/gt_replay $1 $G/hack $W/a > $W/a.dig 2>/dev/null
GT_DIGEST=1 TTYREC_OUT=$W/e.ttyrec.bz2 $G/gt_replay $W/e.keys $G/hack $W/b > $W/b.dig 2>$W/b.err; rc=$?
r=$(diff <(awk '{print $1,$2,$4,$5,$7,$8}' $W/a.dig) <(awk '{print $1,$2,$4,$5,$7,$8}' $W/b.dig) >/dev/null && echo RNG_SAME || echo RNG_DIFF)
m=$(diff <(sed 's/.* | //' $W/a.dig) <(sed 's/.* | //' $W/b.dig) | grep -c '^<')
echo "$(basename $1) [$2] rc=$rc keys=$(wc -l < $W/b.dig)/$(wc -l < $W/a.dig) $r msg_lines_differ=$m ttyrec_bytes=$(bzcat $W/e.ttyrec.bz2 2>/dev/null | wc -c)"
[ -n "$KEEP" ] && cp $W/e.ttyrec.bz2 $KEEP
rm -rf $W
