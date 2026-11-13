#!/bin/bash
# build_inv_corpus.sh N EVERY: rebuild N corpus games per tier with 'i'+ESC injected (inject_i.py) into
# data/corpus_inv/<tier>/ (gt/corpus_one.sh); a game is kept when its final turn and key count match the original.
R=/puffertank/experiments/nh-tracker-20261105
N=${1:-12}; EVERY=${2:-4}
W=/dev/shm/nhtrk_inv; mkdir -p $W
one() {
  tier=$1; name=$2; EVERY=$3; R=/puffertank/experiments/nh-tracker-20261105; W=/dev/shm/nhtrk_inv
  plan=""; [ -f $R/data/corpus/$tier/$name.plan ] && plan=$R/data/corpus/$tier/$name.plan
  /puffertank/venv/bin/python -I $R/validation/state/inject_i.py $R/data/corpus/$tier/$name.keys $R/data/corpus/$tier/$name.gt.bz2 $W/$name.keys $EVERY 1 $plan > /dev/null
  bash $R/gt/corpus_one.sh $R/data/corpus_inv $tier $name $W/$name.keys ${plan:+$W/$name.plan} > /dev/null 2>&1
  a=$(grep -o "turn=[0-9]*" $R/data/corpus/$tier/$name.res); b=$(grep -o "turn=[0-9]*" $R/data/corpus_inv/$tier/$name.res)
  echo "$tier $name orig_$a inj_$b $( [ "$a" == "$b" ] && echo SAME || echo DIVERGED )"
}
export -f one
for tier in early mid late; do
  ls $R/data/corpus/$tier/*.state.jsonl.gz | xargs -n1 basename | sed 's/.state.jsonl.gz//' | awk -v n=$N 'NR%7==3' | head -$N | sed "s/^/$tier /"
done | xargs -P 16 -n 2 bash -c 'nice -n 10 bash -c "one $0 $1 '$EVERY'"' > $R/data/corpus_inv/build.log 2>&1
cat $R/data/corpus_inv/build.log | awk '{print $NF}' | sort | uniq -c
