#!/bin/bash
# make_evalsets.sh: the post-fix evaluation sets (eval/FIXES.md), built at nice 10 with 16 processes:
#   data/heldout          150 unused agent games (gt/py/evalsets.py select): 60 deep champion (Dlvl 6+, T 5K+), 40 random
#                         champion, 30 trainer, 20 masked; never used while fixing the tracker
#   data/heldout_inv      the same games with 'i' paged to the end at ~1 in 4 command waits
#   data/corpus_inv_paged the 42 corpus_inv games + 20 late-humankit + 10 late-random corpus games, 'i' paged to the end
#   data/var_disclose     60 corpus games that end in death, replayed with the end-of-game disclosure prompted
#   data/var_longname     80 early/mid corpus games with a 14-letter name (status line 1 reaches column 80)
T=/puffertank/experiments/nh-tracker-20261105; G=$T/gt; D=$T/data; PY="/puffertank/venv/bin/python -I"
L=$G/corpus_one_lite.sh
export NETHACKDIR=$G/hack
cd $T
# 1. held-out
nice -n 10 xargs -P 16 -L 1 $L $D/heldout < $D/heldout_list.txt > $D/heldout_build.log 2>&1
# 2. held-out with paged i
mkdir -p $D/keys_heldout_inv
for f in $D/heldout/*/*.gt.bz2; do
  tier=$(basename $(dirname $f)); n=$(basename $f .gt.bz2)
  $PY $G/py/evalsets.py paged $D/heldout/$tier/$n.keys $f $D/keys_heldout_inv/$n.keys 4 7 > /dev/null
  echo "$tier $n $D/keys_heldout_inv/$n.keys"
done > $D/heldout_inv_list.txt
nice -n 10 xargs -P 16 -L 1 $L $D/heldout_inv < $D/heldout_inv_list.txt > $D/heldout_inv_build.log 2>&1
# 3. corpus_inv_paged: same games as corpus_inv + late kit games
mkdir -p $D/keys_inv_paged
( ls $D/corpus_inv/*/*.state.jsonl.gz | sed 's|.*/corpus_inv/||; s|\.state\.jsonl\.gz||; s|/| |'
  ls $D/corpus/late/s2*.state.jsonl.gz $D/corpus/late/s3*.state.jsonl.gz $D/corpus/late/s4*.state.jsonl.gz $D/corpus/late/s5*.state.jsonl.gz | xargs -n1 basename | sed 's/.state.jsonl.gz//' | awk 'NR%17==5' | head -20 | sed 's/^/late /'
  ls $D/corpus/late/s1*.state.jsonl.gz | xargs -n1 basename | sed 's/.state.jsonl.gz//' | awk 'NR%23==7' | head -10 | sed 's/^/late /'
) | sort -u | while read tier n; do
  plan=""; [ -f $D/corpus/$tier/$n.plan ] && plan=$D/corpus/$tier/$n.plan
  $PY $G/py/evalsets.py paged $D/corpus/$tier/$n.keys $D/corpus/$tier/$n.gt.bz2 $D/keys_inv_paged/$n.keys 4 1 $plan > /dev/null
  echo "$tier $n $D/keys_inv_paged/$n.keys ${plan:+$D/keys_inv_paged/$n.plan}" | sed "s/ *\$//"
done > $D/inv_paged_list.txt
nice -n 10 xargs -P 16 -L 1 $L $D/corpus_inv_paged < $D/inv_paged_list.txt > $D/inv_paged_build.log 2>&1
# 4. disclosure variant: corpus agent games that end in death
mkdir -p $D/keys_disclose
grep -l "done=1" $D/corpus/early/*.res $D/corpus/mid/*.res | awk 'NR%3==1' | head -60 | while read r; do
  tier=$(basename $(dirname $r)); n=$(basename $r .res)
  $PY $G/py/evalsets.py disclose $D/corpus/$tier/$n.keys $D/keys_disclose/$n.keys
  echo "$tier $n $D/keys_disclose/$n.keys"
done > $D/disclose_list.txt
nice -n 10 xargs -P 16 -L 1 $L $D/var_disclose < $D/disclose_list.txt > $D/disclose_build.log 2>&1
# 5. long-name variant
mkdir -p $D/keys_longname
ls $D/corpus/early/*.res $D/corpus/mid/*.res | awk 'NR%2==0' | head -80 | while read r; do
  tier=$(basename $(dirname $r)); n=$(basename $r .res)
  $PY $G/py/evalsets.py longname $D/corpus/$tier/$n.keys $D/keys_longname/$n.keys
  echo "$tier $n $D/keys_longname/$n.keys"
done > $D/longname_list.txt
nice -n 10 xargs -P 16 -L 1 $L $D/var_longname < $D/longname_list.txt > $D/longname_build.log 2>&1
echo done > $D/evalsets.done
