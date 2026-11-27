# piety_score.py TRACK2.jsonl.gz [dev|held|all] [anchor=1] [quiet=1] [-v]: the alignment and prayer accounts against what
# the game showed: attributes windows in mid-game (band, "can [not] safely pray"), the dump's band at the end, and what each
# sacrifice told of the timeout.
import sys, json, gzip, collections
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline')); import paths
from tracker import luck as L, piety as PI
C = collections.Counter
S = os.path.dirname(os.path.abspath(__file__))
which = sys.argv[2] if len(sys.argv) > 2 else 'all'
anchor = int(sys.argv[3]) if len(sys.argv) > 3 else 1
quiet = int(sys.argv[4]) if len(sys.argv) > 4 else 1
verbose = '-v' in sys.argv
dev = set(json.load(open(f'{S}/cand354.json'))[:120])
MAJOR = {'Stone', 'Slime', 'Strngl', 'FoodPois', 'TermIll'}
MINOR = {'Blind', 'Stun', 'Conf', 'Hallu'}


def trouble(c):
    """pray.c in_trouble, as far as the status line tells: 2 major, 1 minor, 0 none"""
    if not c:
        return 0
    conds = set(c.get('conds') or ())
    hp, mx, xl = c.get('hp'), c.get('hpmax'), c.get('xl') or 1
    low = False
    if hp is not None and mx:
        mx = min(mx, 15 * xl)
        div = 5 if xl <= 5 else 6 if xl <= 13 else 7 if xl <= 21 else 8 if xl <= 29 else 9
        low = hp <= 5 or hp * div <= mx
    if conds & MAJOR or c.get('hunger') in ('Weak', 'Fainting', 'Fainted') or low:
        return 2
    return 1 if conds & MINOR or c.get('hunger') == 'Hungry' else 0


def hell(c, valley):
    if not c:
        return False
    if c.get('branch'):
        return c['branch'] == 'gehennom'
    return c.get('dungeon') == 'main' and valley is not None and (c.get('depth') or 0) >= valley


al_mid, al_end, pr, sac, pk = C(), C(), C(), C(), C()
bad = []
for ln in gzip.open(sys.argv[1], 'rt'):
    g = json.loads(ln)
    if 'err' in g or (which == 'dev') != (str(g['gid']) in dev) and which != 'all':
        continue
    rd = L.readings(g['obs'])
    valley = next((m[8] for m in g['marks'] if m[0] == 'special' and m[1] == 'valley'), None)
    last = max([r['turn'] for r in g['rows']] + [0])
    notes, stops = PI.account(rd, chaotic=g['align'] == 'Cha', at=[(max(r['s'] for r in g['rows']) if g['rows'] else 0, last + 1)],
                              anchor=anchor, quiet=quiet)
    by = {}
    for n in notes:
        by.setdefault((n['s'], n['turn'], n['k'].split(':')[0]), n)
    for o in rd:
        n = by.get((o['s'], o['turn'] if o['turn'] is not None else 0, o['k']))
        if o['k'] == 'enl' and not o.get('final') and n:
            if o.get('al') is not None:
                p = PI.band(n['record'])
                al_mid[('all', p == o['al'])] += 1
                al_mid[('known' if n['known'] else 'unknown', p == o['al'])] += 1
                al_mid[('base', o['al'] == 'piously')] += 1
                if p != o['al']:
                    bad.append(('AL-MID', g['gid'], o['turn'], 'said', p or 'aligned', 'was', o['al'] or 'aligned', 'known', n['known']))
            if o.get('complete') and (o.get('pray') is not None or o.get('anger')):
                c = o.get('ctx')
                tr, safe = trouble(c), o.get('pray') == 1
                other = o.get('band', 0) < 0 or bool(o.get('anger')) or o.get('al') in PI.BANDS[:3] or hell(c, valley)
                thr = (0, 100, 200)[tr]
                pred = n['timeout'] <= thr and not other
                pr[('all', pred == safe)] += 1
                pr[('base', safe)] += 1
                grp = 'other cause' if other else 'timeout only'
                pr[(grp, pred == safe)] += 1
                if not other:
                    pr[('timeout only, was ' + ('safe' if safe else 'unsafe'), pred == safe)] += 1
                    pr[('timeout only, T<=200 rule', (n['timeout'] <= 200) == safe)] += 1
                # the ledger's own word on the other causes
                full = n['timeout'] <= thr and not n['anger'] and n['record'] >= 0 and o.get('band', 0) >= 0 and not hell(c, valley)
                pr[('ledger anger+record', full == safe)] += 1
                if pred != safe:
                    bad.append(('PRAY', g['gid'], o['turn'], 'T', n['timeout'], 'kick', n['kick'], 'trouble', tr, 'safe', safe, 'other', other,
                                [(e['k'], e['turn']) for e in rd if e['k'] in ('pray_ok', 'angry', 'wish', 'crowned', 'wiz_dead', 'convert') and o['turn'] - 3000 <= (e['turn'] or 0) <= o['turn']][-6:]))
    for n in notes:
        k = n['k']
        if k.startswith('sac:'):
            was = k[4:] in ('hopeful', 'reconcile')   # the timeout was running
            sac[('all', (n['timeout'] > 0) == was)] += 1
            sac[('base', not was)] += 1
            sac[(k[4:], (n['timeout'] > 0) == was)] += 1
        elif k == 'pray_ok':
            pk[('pray_ok: T<=200', n['timeout'] <= 200)] += 1
            pk[('pray_ok: T<=0', n['timeout'] <= 0)] += 1
        elif k == 'angry':
            pk[('angry after prayer: T>0', n['timeout'] > 0)] += 1
    t = g['truth'].get('al')
    if t is not None and stops[0]:
        e = stops[0]
        r = e['record'] + (10 if g['asc'] else 0)
        p = PI.band(min(r, PI.cap(last)) if g['asc'] else r)
        al_end[('all', p == t)] += 1
        al_end[('base', t == 'piously')] += 1
        if p != t:
            bad.append(('AL-END', g['gid'], last, 'said', p or 'aligned', 'was', t or 'aligned', 'known', e['known']))


def show(name, c):
    print(name)
    for k in sorted({k for k, _ in c}):
        a, b = c[(k, True)], c[(k, False)]
        print(f'   {k:34s} {a:6d}/{a + b:<6d} = {100 * a / max(1, a + b):5.1f}%')


print(f'set={which} anchor={anchor} quiet={quiet}')
show('alignment band, mid-game windows', al_mid); show('alignment band, end of game (dump)', al_end)
show('can [not] safely pray, mid-game windows', pr); show('timeout running? at each sacrifice in good standing', sac); show('prayers', pk)
if verbose:
    for b in bad:
        print('  ', *b)
