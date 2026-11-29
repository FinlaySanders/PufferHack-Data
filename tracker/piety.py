"""Alignment record, prayer timeout and genocides: what the messages and the attributes windows tell (pray.c, attrib.c,
mon.c, read.c of 3.6.6). The observations go on the tracker's luck_obs list; account() reads them back."""
import functools
import json
import os
import re

_P = [(k, re.compile(rx)) for k, rx in (
    ('god_well', r'You feel that .+ is (?:well-pleased|pleased as punch)\.'),  # pray.c pleased: record >= 14
    ('god_pleased', r'You feel that .+ is (?:pleased|ticklish)\.'),  # 4..13
    ('god_sat', r'You feel that .+ is (?:satisfied|full)\.'),  # 0..3
    ('helm_on', r'Your mind oscillates (?:briefly|wildly)\.'),  # attrib.c uchangealign: record 0
    ('helm_off', r'Your mind is (?:back in sync with your body|much of a muchness)\.'),
    ('new_dir', r'You have a (?:sudden )?sense of a new direction\.'),
    ('crowned', r'I crown thee\.\.\.|Thou shalt be my Envoy of Balance!|Thou art chosen to .+ for My Glory!'),
    ('wiz_dead', r'\b[Kk]ill(?:ed)? the Wizard of Yendor\b|\bWizard of Yendor is (?:killed|destroyed)\b|'
                 r'You feel vaguely nervous\.|So thou thought thou couldst \w+ me, fool\.'),  # u.uevent.udemigod (wizard.c)
    ('gets_angry', r' gets angry!'),  # mon.c setmangry: -1, or -5
    ('caitiff', r'You caitiff!'),
    ('dishonor', r'You dishonorably '),
    ('hypocrite', r'You feel like a hypocrite\.'),
    ('bad_idea', r'That was (?:probably )?a bad idea\.\.\.'),  # mon.c xkilled: the quest leader, or a guardian
)]
_GENO = re.compile(r"\bWiped out all ([A-Za-z' -]+?)\.")  # read.c do_genocide, do_class_genocide: one line a species
_GENO_CLASS = re.compile(r'^What class of monsters do you wish to genocide\?')
MON = json.load(open(os.path.join(os.path.dirname(__file__), 'mon_class.json')))  # monst.c: name -> [class symbol, G_GENO]
_SPECIES = {}
_ENL = (('al', re.compile(r'^You (?:are|were) (piously |devoutly |fervently |stridently |haltingly |nominally |)aligned\b')),
        ('al', re.compile(r'^You have (strayed|sinned|transgressed)\b')),
        ('pray', re.compile(r'^You can (not )?safely pray\b')),  # cmd.c: only while the game goes on
        ('anger', re.compile(r'^.+ (?:is|was) (extremely |very |)angry with you\b')),
        ('crowned', re.compile(r'^You (?:are|were) the (?:Hand of Elbereth|Envoy of Balance|Glory of Arioch)\b')))
BANDS = ('transgressed', 'sinned', 'strayed', 'nominally', 'haltingly', '', 'stridently', 'fervently', 'devoutly', 'piously')
_LO = (-99, -8, -3, 0, 1, 3, 4, 9, 14, 20)  # priest.c piousness: the least record of each band
PRAY_OK = (350, 1496, 2505)  # the middle draw of rnz(350) + kick * rnz(1000) at kick 0, 1, 2 (pray.c pleased; rnd.c rnz)
SMITE = 299  # the middle draw of rnz(300): pray.c angrygods
WISH = 100  # zap.c makewish: rn1(100, 50)
MAXVALUE = 24
RECOVER = 500  # turns for an emptied record to be back at the cap: seen short at 299, full at 571 (354 games)
_GOOD = {'hopeful', 'reconcile', 'clover', 'gift'}  # said to a hero in good standing: no anger, record >= 0
_OTHER = {'conflict', 'power_up', 'power_down', 'convert', 'reject', 'own_race', 'altar_blood', 'fake_amulet', 'strong_anger',
          'mollified', 'mollified_some', 'inadequacy', 'absolved', 'angry'}


def band(rec):
    """the record -> the band's word"""
    return BANDS[max(i for i, lo in enumerate(_LO) if rec >= lo)] if rec >= -99 else BANDS[0]


def span(word):
    """the band's word -> (least, most) record"""
    i = BANDS.index(word)
    return (None if i == 0 else _LO[i]), (None if i == len(BANDS) - 1 else _LO[i + 1] - 1)


def cap(turn):
    """align.h ALIGNLIM"""
    return 10 + max(0, turn or 0) // 200


@functools.lru_cache(maxsize=1 << 16)
def _scan(t):
    return (tuple(k for k, rx in _P if rx.search(t)), tuple(mm.group(1) for mm in _GENO.finditer(t)),
            bool(_GENO_CLASS.match(t)))


_NONE = ((), (), False)


def observe(tr, t):
    ks, geno, cls = sc = _scan(t)
    if sc == _NONE:
        return
    base = {'s': tr.luck_ctx.get('s', 0), 'f': tr.f, 'turn': tr.turn}
    for k in ks:
        o = dict(base, k=k)
        if k == 'new_dir' and 'sudden' in t:
            o['sudden'] = 1
        elif k == 'bad_idea' and 'probably' in t:
            o['prob'] = 1   # a guardian, or the leader once the quest is done
        tr.luck_obs.append(o)
    for what in geno:
        tr.luck_obs.append(dict(base, k='geno', what=what))
    if cls:
        tr.luck_obs.append(dict(base, k='geno_class'))


def lines(texts):
    """the alignment, prayer, anger and crowning lines of an attributes window's texts"""
    o = {}
    for ln in texts:
        for k, rx in _ENL:
            mm = rx.match(ln)
            if mm:
                o[k] = 1 if k == 'crowned' else mm.group(1).strip() if k == 'al' else int(not mm.group(1)) if k == 'pray' else \
                    {'extremely ': 3, 'very ': 2}.get(mm.group(1), 1)
    return o


def worth(what, chaotic=False):
    """a corpse's value on the altar (pray.c dosacrifice): difficulty + 1, an undead one more to a hero who is not
    chaotic, a unicorn three more. None for a corpse not known"""
    from .luck import DIFF, _CORPSE
    mm = _CORPSE.match(what or '')
    d = DIFF.get(mm.group(1)) if mm else None
    if d is None:
        return None
    return min(MAXVALUE, d[0] + 1 + (1 if d[1] and not chaotic else 0) + (3 if 'unicorn' in mm.group(1) else 0))


def species(plural):
    """the monst.c name of a species as the genocide messages and the dump name it (objnam.c makeplural); the text itself
    where no monster matches"""
    if not _SPECIES:
        from .doname import makeplural
        _SPECIES.update({makeplural(n).lower(): n for n in MON})
    plural = plural.strip().rstrip('.!').strip()
    return _SPECIES.get(plural.lower(), plural)


def genocided(obs, upto=None):
    """the species wiped out (monst.c names), in order; upto: (session, turn), exclusive. A class genocide prints one line
    a species and a recording often loses the last of them, so the first line after the question names the class and
    every line of that class stands for all its species that can be genocided"""
    out, asked, sym = [], None, None
    for o in obs:
        at = (o['s'], o['turn'] or 0)
        if upto is not None and at >= tuple(upto):
            continue
        if o['k'] == 'geno_class':
            asked, sym = at, None
        elif o['k'] == 'geno':
            n = species(o['what'])
            c = MON.get(n)
            names = [n]
            if c and asked and asked[0] == at[0] and 0 <= at[1] - asked[1] <= 1:
                sym = sym or c[0]
                if c[0] == sym:
                    names = [m for m, v in MON.items() if v[0] == c[0] and v[1]]
            out += [m for m in names if m not in out]
    return out


def account(obs, chaotic=False, at=(), anchor=True, quiet=True):
    """The prayer timeout (u.ublesscnt), the god's anger (u.ugangr > 0) and the alignment record (u.ualign.record)
    through a game, from luck.readings(obs). at: [(session, turn)], the states to report (before that turn's events).
    anchor: an attributes window corrects the running values, after it is noted. quiet: a sacrifice that draws no word
    is taken to show the timeout had run out.
    The timeout: 300 at the start, one less a turn, the middle draw wherever the game rolls one, and corrected by what a
    sacrifice or a prayer shows of it. The record: a hero who fights is held at the cap (ALIGNLIM = 10 + turn / 200),
    so it is taken there until something empties it ('known' while so); from then it is the least the messages allow,
    until the god is heard well-pleased again or RECOVER turns have gone by.
    Returns (notes, stops): the state {'turn', 's', 'k', 'timeout', 'anger', 'record', 'known', 'kick'} noted at each
    event that tells of it and at each attributes window, and the states at `at`"""
    T, tt, anger, crowned, demigod, gifts = 300, 1, False, False, False, 0
    free, rec, since = True, 0, 0
    pray, notes, stops = None, [], [None] * len(at)

    def record(turn):
        return cap(turn) if free else min(rec, cap(turn))

    def state(s, turn, k):
        return {'turn': turn, 's': s, 'k': k, 'timeout': T, 'anger': anger, 'record': record(turn), 'known': free,
                'kick': crowned + demigod}

    def low(turn, r):
        nonlocal free, rec, since
        free, rec, since = False, r, turn

    def good():
        """something only a hero in good standing is told: the god is not angry, the record not negative"""
        nonlocal anger, rec
        anger = False
        if not free and rec < 0:
            rec = 0

    seq = [(o.get('s', 0), o.get('turn') if o.get('turn') is not None else 0, 1, i, o) for i, o in enumerate(obs)]
    seq += [(s, t, 0, i, {'k': 'at', 's': s, 'turn': t}) for i, (s, t) in enumerate(at)]
    seq.sort(key=lambda x: x[:4])
    for s, turn, _, i, o in seq:
        k = o['k']
        if turn > tt:
            T, tt = max(0, T - (turn - tt)), turn
        if not free and turn - since >= RECOVER:
            free = True
        if k == 'at':
            stops[i] = state(s, turn, k)
            continue
        if k == 'pray':
            pray = (turn, T)
        elif k == 'pray_ok':   # pleased(): heard with the timeout low enough, Luck >= 0, no anger, record >= 0
            notes.append(state(s, turn, k))
            good()
            T, pray = PRAY_OK[crowned + demigod], (turn, None)
        elif k == 'crowned':
            crowned = True
            if pray is not None and turn - pray[0] <= 5:   # crowned by this prayer: its timeout has the kick
                T = PRAY_OK[crowned + demigod]
        elif k == 'wiz_dead':
            demigod = True
        elif k == 'angry':   # angrygods(): the timeout is rolled anew
            if pray is not None and pray[1] and turn - pray[0] <= 6:
                notes.append(state(s, turn, k))
                anger = True   # prayed too soon: gods_upset
            T, pray = SMITE, None
        elif k in ('reject', 'own_race'):
            anger = True
        elif k == 'wish':
            T += WISH
        elif k == 'convert':
            T += 300
        elif k == 'sac':
            outs = set(o.get('out') or ())
            if outs & _GOOD or (quiet and not outs):
                notes.append(state(s, turn, 'sac:' + ('quiet' if not outs else sorted(outs & _GOOD)[0])))
                good()
            if 'hopeful' in outs:   # the timeout was running and still is
                v = worth(o.get('what'), chaotic)
                T = max(1, T - (v * (500 if chaotic else 300) // MAXVALUE if v else 0))
            elif 'reconcile' in outs:
                T = 0
            elif 'gift' in outs:   # the timeout had run out; a gift sets it
                T, gifts = 300 + 50 * gifts, gifts + 1
            elif 'clover' in outs or (quiet and not outs):
                T = 0
            elif 'mollified' in outs:
                anger = False
            elif outs & {'mollified_some', 'inadequacy'}:
                anger = True
            elif 'absolved' in outs:   # the record was negative and is 0 at most
                v = worth(o.get('what'), chaotic) or 1
                low(turn, min(0, (-1 if free or rec >= 0 else rec) + v))
        if k in ('helm_on', 'helm_off') or (k == 'new_dir' and o.get('sudden')):
            low(turn, 0)   # attrib.c uchangealign: the slate is wiped clean
        elif k == 'bad_idea' and not o.get('prob'):   # the leader: -(record + ALIGNLIM / 2), and the -20 a leader is worth
            low(turn, -(cap(turn) // 2) - 20)
        elif k == 'god_well':
            free = True
        elif k == 'god_pleased':   # 4..13: short of the cap once the cap is past 13
            if cap(turn) > 13 and (free or not 4 <= rec <= 13):
                low(turn, 4)
        elif k == 'god_sat':
            if free or not 0 <= rec <= 3:
                low(turn, 0)
        elif k == 'enl':
            notes.append(state(s, turn, k))
            if not anchor or o.get('final'):
                continue
            if o.get('crowned'):
                crowned = True
            if o.get('anger'):
                anger = True
            elif o.get('pray') is not None:
                anger = False
            if o.get('pray') == 1 and T > 200:
                T = 0   # safe with the timeout this far out: it had run down unseen
            if o.get('al') is not None:
                a, b = span(o['al'])
                if o['al'] == 'piously':
                    free = True
                elif b is not None and cap(turn) > b and (free or not ((a is None or rec >= a) and rec <= b)):
                    low(turn, a if a is not None else b)
    return notes, stops
