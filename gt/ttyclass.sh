#!/bin/bash
# ttyclass.sh TIER NAME: re-renders a corpus game's engine screens and classifies every decoder-vs-engine screen
# mismatch with py/ttycheck_3way.py (decoder vs pyte vs libtmt-wrap pyte vs NLD converter v1 vs engine)
G=/puffertank/experiments/nh-tracker-20261105/gt; C=/puffertank/experiments/nh-tracker-20261105/data/corpus
W=/dev/shm/nhtrk_cls_$2; rm -rf $W; mkdir -p $W
GT_TTY=$W/tty $G/gt_replay $C/$1/$2.keys $G/hack $W/f > /dev/null 2>&1
echo "$1 $2 $(/puffertank/venv/bin/python -I $G/py/ttycheck_3way.py $C/$1/$2.nao.ttyrec.bz2 $W/tty 2>/dev/null)"
rm -rf $W
