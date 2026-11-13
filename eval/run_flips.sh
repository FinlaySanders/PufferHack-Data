#!/bin/bash
# run_flips.sh: eval/flips.py over the corpus and the held-out games for both trackers -> eval/results_{pre,post}/flips_*.jsonl
T=/puffertank/experiments/nh-tracker-20261105; cd $T
for side in post pre; do
  if [ $side = pre ]; then export TRACKER_ROOT=$T/snapshots/prefix; else unset TRACKER_ROOT; fi
  for set in corpus heldout; do
    ls data/$set/*/*.state.jsonl.gz | sed 's|/\([^/]*\)\.state\.jsonl\.gz$| \1|' | nice -n 10 xargs -P 24 -L 1 /puffertank/venv/bin/python eval/flips.py > eval/results_$side/flips_$set.jsonl 2>/dev/null
  done
done
echo done > eval/run_flips.done
