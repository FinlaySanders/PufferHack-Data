#!/bin/bash
# reach_one.sh KEYLOG...: REACH summary line per key log (no ground-truth files)
for f in "$@"; do
W=/dev/shm/gtreach_$$; mkdir -p $W
/puffertank/experiments/nh-tracker-20261105/gt/gt_replay $f /puffertank/experiments/nethack-perf-20260917/dat $W 2>&1 >/dev/null | grep '^REACH' || echo "REACH $f FAILED"
rm -rf $W
done
