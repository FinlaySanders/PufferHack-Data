#!/bin/bash
# run_regress.sh: ground-truth regressions of the post-fix tracker (eval/review0/regress.py: a letter right at one
# command state and wrong at the next because of the tracker's own change) -> eval/results_post/gt_regressions.jsonl
T=/puffertank/experiments/nh-tracker-20261105; cd $T
W=$T/eval/scratch/regress; rm -rf $W; mkdir -p $W
ls data/corpus/*/*.state.jsonl.gz | sed 's|/\([^/]*\)\.state\.jsonl\.gz$| \1|' | nice -n 10 xargs -P 24 -L 1 sh -c '/puffertank/venv/bin/python eval/review0/regress.py $0 $1 > '$W'/$1.jsonl 2>/dev/null'
cat $W/*.jsonl > eval/results_post/gt_regressions.jsonl
echo done > eval/run_regress.done
