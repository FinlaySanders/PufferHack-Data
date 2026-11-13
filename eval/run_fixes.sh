#!/bin/bash
# run_fixes.sh: the eval/FIXES.md runs. Every set is scored with the post-fix scripts twice: the post-fix tracker into
# eval/results_post and the pre-fix snapshot (snapshots/prefix) into eval/results_pre. eval/results keeps REPORT.md's.
T=/puffertank/experiments/nh-tracker-20261105; PY="/puffertank/venv/bin/python -I"
cd $T
for side in post pre; do
  O=$T/eval/results_$side; mkdir -p $O
  if [ $side = pre ]; then export TRACKER_ROOT=$T/snapshots/prefix; else unset TRACKER_ROOT; fi
  for set in corpus corpus_inv corpus_inv_paged heldout heldout_inv var_longname var_stream var_disclose; do
    $PY eval/score_turns.py --corpus $T/data/$set --out $O/$set.json 2> $O/$set.log
  done
  $PY eval/human_eval.py --out $O/human.json --rows $O/human_rows 2> $O/human.log
  $PY eval/human_eval.py --heldout --out $O/heldout_human.json --rows $O/heldout_human_rows 2> $O/heldout_human.log
  for set in corpus_inv corpus_inv_paged heldout_inv; do
    $PY eval/human_eval.py --gt data/$set --out $O/listing_$set.json 2> $O/listing_$set.log
  done
done
echo done > $T/eval/run_fixes.done
