#!/bin/bash
# make_corpus.sh: rebuilds the tracker ground-truth corpus (data/corpus) from scratch, as run on 2026-11-05:
#   1. human kits from the 391 NAO dumplogs (py/dumplog_kit.py) and their scen9 key logs (data/late_kit, 6000 keys max)
#   2. random late-game scen9 key logs (data/late_scen: bases 100-139 x 8 games, 4000 keys max)
#   3. the game list (py/select_corpus.py: early = trainer + masked agent, mid = champion, late = 1 + 2)
#   4. per game: replay, stock check, NAO stream, JSONL, screen checks (corpus_one.sh), 24 processes at nice 10
#   5. summaries: data/corpus_res.txt (py/corpus_checks.py), data/corpus_summary.tsv (py/corpus_summary.py),
#      py/jsonl_selfcheck.py
set -e
T=/puffertank/experiments/nh-tracker-20261105; G=$T/gt; D=$T/data; PY="/puffertank/venv/bin/python -I"
cd $T
bash $G/build.sh
mkdir -p $D/kits $D/late_kit/keys $D/late_scen/keys $D/corpus
$PY - <<'EOF'
import glob, random, subprocess
D = '/puffertank/experiments/nh-tracker-20261105'
fs = sorted(glob.glob('/puffertank/experiments/nld-nao-route-20261006/dumplogs/*.txt'))
sel = random.Random(20261105).sample(fs, 100)
allf = sel + [f for f in fs if f not in set(sel)]
with open(D + '/data/kits/kit_map.txt', 'w') as m:
    for i, f in enumerate(allf):
        n = 's%d_0000' % (200 + i)
        out = subprocess.run(['/puffertank/venv/bin/python', '-I', D + '/gt/py/dumplog_kit.py', f, '%s/data/kits/%s.kit' % (D, n),
                              D + '/gt/rc_scen9', '%s/data/kits/%s.rc' % (D, n)], capture_output=True, text=True).stdout.strip()
        m.write('%s %s\n' % (n, out))
EOF
export NETHACKDIR=$G/hack
seq 200 590 | nice -n 10 xargs -P 24 -I{} sh -c "SCEN_KIT=$D/kits/s{}_0000.kit $G/scen9 $D/late_kit/keys {} 1 6000 $D/kits/s{}_0000.rc 0 > /dev/null 2>&1 || echo s{} FAILED"
seq 100 139 | nice -n 10 xargs -P 24 -I{} sh -c "$G/scen9 $D/late_scen/keys {} 8 4000 $G/rc_scen9 0 > /dev/null 2>&1 || echo s{} FAILED"
$PY $G/py/select_corpus.py $D/corpus_list.txt
(awk '$1=="mid"' $D/corpus_list.txt; awk '$1!="mid"' $D/corpus_list.txt) | nice -n 10 xargs -P 24 -L 1 $G/corpus_one.sh $D/corpus > $D/corpus_run.log
cat $D/corpus/*/*.res > $D/corpus_res.txt
$PY $G/py/corpus_checks.py $D/corpus_res.txt
$PY $G/py/corpus_summary.py $D/corpus $D/corpus_summary.tsv
$PY $G/py/jsonl_selfcheck.py $D/corpus
