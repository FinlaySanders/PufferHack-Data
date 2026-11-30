"""ctrack/doname.c, the item-name grammar, on the texts of tests/data/doname.jsonl.gz (the texts the tracker handed to it
on 32 games, and every object, appearance and artifact name, singular and plural) against what tracker/doname.py, the
Python reference it was ported from, gave for each (in the history at commit dda3e9a)."""
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ctrack import binding as c  # noqa: E402


def test_doname():
    rows = [json.loads(ln) for ln in gzip.open(os.path.join(c.ROOT, 'tests/data/doname.jsonl.gz'), 'rt', encoding='utf-8')]
    got = c.doname([r['text'] for r in rows])
    assert len(got) == len(rows) > 5000
    bad = [(r['text'], k, g.get(k), v) for r, g in zip(rows, got) for k, v in r['want'].items() if g.get(k) != v]
    assert not bad, '%d of %d differ, first: %r' % (len(bad), len(rows), bad[:5])
