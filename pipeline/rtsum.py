# rtsum.py A.jsonl [B.jsonl]: per-game rows/listings/dumplog recall of retrack outputs, side by side
import sys, json


def load(p):
    return {q['gameid']: q for q in map(json.loads, open(p)) if 'gameid' in q and 'pt' not in q}


def fmt(q):
    if q is None:
        return '-'
    r = q.get('reconcile') or {}
    e = ' ERR ' + q['error'][:60] if q.get('error') else ''
    return f"rows {q.get('rows')} list {q.get('listings')} ll {100 * (q.get('with_ll') or 0) / max(1, q.get('rows') or 0):.0f}% rec {r.get('both')}/{r.get('dumplog_items')} prec {r.get('both')}/{r.get('tracker_items')} props {r.get('props_both')}/{r.get('props_dumplog')}{e}"


A = load(sys.argv[1]); B = load(sys.argv[2]) if len(sys.argv) > 2 else {}
for g in sorted(A):
    print(g, A[g].get('version'), A[g].get('turns_xlog'), '|', fmt(A[g]), '|', fmt(B.get(g)) if B else '')
