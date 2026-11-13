#!/bin/bash
# run_all.sh: every frame-layer validation; results in validation/results/frames/. GT corpora from run_gt.sh live in
# data/frames_gt/ (copied from /dev/shm/nhtrk_frames_gt).
cd /puffertank/experiments/nh-tracker-20261105/validation/frames
O=../results/frames; D=${GTDIR:-/puffertank/experiments/nh-tracker-20261105/data/frames_gt}; mkdir -p $O
for v in plain human three inv champ; do python3 score_gt.py $D/$v --examples 10 --json $O/gt_$v.json > $O/gt_$v.log 2>&1; done
for v in plain champ; do
  python3 score_gt.py $D/$v --suffix .ta.v1.ttyrec.bz2 --examples 10 --json $O/gt_${v}_ta.json > $O/gt_${v}_ta.log 2>&1
  python3 score_gt.py $D/$v --suffix .ta.v1.ttyrec.bz2 --no-capture --examples 5 > $O/gt_${v}_ta_nocap.log 2>&1
done
python3 dumplog_tail.py $O/dumplog_tail.json > $O/dumplog_tail.log 2>&1
python3 human_checks.py $O/human_checks.json > $O/human_checks.log 2>&1
python3 timing.py $O/timing.json > $O/timing.log 2>&1
(cd ../.. && python3 -m pytest -q tests/ > validation/results/frames/pytest.log 2>&1)
echo RUN_ALL_DONE
