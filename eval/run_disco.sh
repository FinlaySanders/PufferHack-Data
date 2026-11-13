#!/bin/bash
# run_disco.sh: every identification the tracker learns, checked against the game's object table (eval/disco_check.py),
# on the corpus and the held-out games, pre-fix and post-fix -> eval/results_{pre,post}/disco_{corpus,heldout}.jsonl
T=/puffertank/experiments/nh-tracker-20261105; cd $T
for side in post pre; do
  if [ $side = pre ]; then export TRACKER_ROOT=$T/snapshots/prefix; else unset TRACKER_ROOT; fi
  for set in corpus heldout; do
    W=$T/eval/scratch/disco_${side}_$set; rm -rf $W; mkdir -p $W
    ls data/$set/*/*.state.jsonl.gz | sed 's|/\([^/]*\)\.state\.jsonl\.gz$| \1|' | nice -n 10 xargs -P 24 -L 1 sh -c '/puffertank/venv/bin/python eval/disco_check.py $0 $1 > '$W'/$1.jsonl 2>/dev/null'
    cat $W/*.jsonl > eval/results_$side/disco_$set.jsonl
  done
done
echo done > eval/run_disco.done
