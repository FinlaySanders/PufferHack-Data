#!/bin/bash
# run_gt.sh OUTDIR KEYLOG...: engine ground truth for the frame-layer check. Per key log: gtmsg/gt_replay_msg (lean engine,
# message putstr capture), its v3 ttyrec converted to NAO-style v1 with one settled frame per input wait (v3_to_v1.py).
# Writes OUTDIR/<name>.gt.bz2 and OUTDIR/<name>.v1.ttyrec.bz2 (and with TYPEAHEAD="P SEED" also <name>.ta.v1.ttyrec.bz2,
# where a fraction P of the input waits get no think time).
T=/puffertank/experiments/nh-tracker-20261105; O=$1; shift; mkdir -p $O
export NETHACKDIR=$T/gt/hack O T TYPEAHEAD
one() {
  n=$(basename $1 .keys); W=/dev/shm/nhtrk_fl_$n_$$_$RANDOM; mkdir -p $W
  TTYREC_OUT=$W/t.ttyrec.bz2 GT_OUT=$W/gt GT_SECTIONS=u timeout 600 $T/gtmsg/gt_replay_msg $1 $T/gt/hack $W/f > /dev/null 2>$W/reach.txt
  bzip2 -c $W/gt > $O/$n.gt.bz2
  python3 $T/validation/frames/v3_to_v1.py $W/t.ttyrec.bz2 $O/$n.v1.ttyrec.bz2 > /dev/null
  [ -n "$TYPEAHEAD" ] && python3 $T/validation/frames/v3_to_v1.py $W/t.ttyrec.bz2 $O/$n.ta.v1.ttyrec.bz2 --typeahead $TYPEAHEAD > /dev/null
  echo "$n $(grep REACH $W/reach.txt | cut -d' ' -f3- | cut -c1-200)"
  rm -rf $W
}
export -f one
printf '%s\n' "$@" | nice -n 10 xargs -P 24 -I{} bash -c 'one {}'
