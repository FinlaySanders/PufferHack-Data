"""Luck (you.h: Luck = u.uluck + u.moreluck). observe() notes every message the game gives when u.uluck changes, with what
sizes the change; account() does the arithmetic over a game: those events, the timeout (timeout.c nh_timeout) and the
carried luck items (attrib.c stone_luck, set_moreluck)."""
import functools, json, os, re
from . import piety as PI

LUCKMAX, LUCKADD = 10, 3
DIFF = json.load(open(os.path.join(os.path.dirname(__file__), 'mon_difficulty.json')))  # monst.c: name -> [difficulty, undead]

_P = [(k, re.compile(rx)) for k, rx in (
    ('gem_buddy', r' gratefully accepts your gift\.'),  # dothrow.c gem_accept: +5 identified, +2 named or called, +1 unknown
    ('gem_cross', r' hesitatingly accepts your gift\.'),  # rn2(7)-3 identified, else rn2(3)-1
    ('clover', r'You (?:glimpse a four-leaf clover at your |think something brushed your |see crabgrass at your )'),
    ('hopeful', r'You have a hopeful feeling\.|You realize that the gods are not like you and I\.'),  # pray.c dosacrifice: +1 if negative
    ('reconcile', r'You have a feeling of reconciliation\.|Overall, there is a smell of fried onions\.'),  # negative -> 0
    ('mollified_some', r' seems (?:slightly mollified|groovy)\.'),  # +1 if negative
    ('mollified', r' seems (?:mollified|cosmic \(not a new fact\))\.'),  # negative -> 0, anger gone
    ('own_race', r"You'll regret this infamous offense!"),  # -5, god angered
    ('altar_blood', r'The blood covers the altar!'),  # +2 (-2 on Moloch's)
    ('power_up', r'You feel the power of .+ increase\.'),
    ('power_down', r'Unluckily, you feel the power of .+ decrease\.'),
    ('convert', r' accepts your allegiance\.'),  # -3
    ('reject', r' rejects your sacrifice!'),  # -5, god angered
    ('fake_amulet', r'You realize you have made a (?:mistake|boo-boo)\.'),
    ('murder', r'You murderer!'),  # mon.c xkilled: -2
    ('guilty', r'You feel guilty\.\.\.'),  # co-aligned unicorn: -5
    ('pet_died', r'You hear the (?:rumble of distant thunder\.\.\.|studio audience applaud!)'),  # killed a pet: -1
    ('cannibal', r'You cannibal!'),  # eat.c: -2..-5
    ('mirror', r"That's bad luck!"),  # uhitm.c: -2
    ('throne_up', r'You feel your luck is changing\.'),
    ('throne_curse', r'A curse upon thee for sitting upon this most holy throne!'),  # -1 or -2 if Luck > 0
    ('gem_glass', r' graciously accepts your gift\.'),  # glass, not known to be: nothing
    ('gem_junk', r' is not interested in your junk\.'),
    ('inadequacy', r'You have a feeling of inadequacy\.|The gods seem tall\.'),
    ('absolved', r'You feel partially absolved\.'),
    ('gift', r'(?:An object appears|Something lands) (?:at|beneath) your |Use my gift wisely!'),
    ('conflict', r'You sense a conflict between '),
    ('strong_anger', r'You have a strong feeling that .+ is angry\.\.\.'),
    ('fullmoon', r'You are lucky!  Full moon tonight\.'),  # allmain.c, undone at save (save.c)
    ('friday13', r'Watch out!  Bad things can happen on Friday the 13th\.'),
    ('pray', r'You begin praying to '),
    ('pray_hell', r'Since you are in Gehennom, '),
    ('pray_ok', r'You feel (?:that .+ is (?:well-pleased|pleased|satisfied|pleased as punch|ticklish|full)\.|a hopeful feeling\.)'),
    ('angry', r'You feel that .+ is (?:displeased|bummed)\.|Thou must relearn thy lessons!|Thou hast angered me\.|'
              r'Thou durst call upon me\?'),  # pray.c angrygods: after a prayer made too soon, -3
)]
_CATCH = re.compile(r'^(?:(.+) |)(It|\S+) catches (?!and drops )(?:the |an? )?(.+?)\.(?:  |$)')  # dothrow.c thitmonst: a unicorn
_CONSUMED = re.compile(r'Your sacrifice (?:is consumed in a (?:flash of light|burst of flame)!|disappears!|sprouts wings and a '
                       r'propeller and roars away!|puffs up, swelling bigger and bigger, and pops!|collapses into a cloud of '
                       r'dancing particles and fades away!)')  # pray.c consume_offering
_OUTCOME = {'clover', 'hopeful', 'reconcile', 'mollified_some', 'mollified', 'inadequacy', 'absolved', 'gift', 'conflict',
            'power_up', 'power_down', 'convert', 'reject', 'own_race', 'altar_blood', 'fake_amulet', 'strong_anger', 'angry'}
_ACCEPT = {'gem_buddy': 'buddy', 'gem_cross': 'cross', 'gem_glass': 'glass', 'gem_junk': 'junk'}
_SAC = re.compile(r'^There (?:is|are) (.+?) here; sacrifice (?:it|one)\?')
_CORPSE = re.compile(r"^(?:(?:an?|the|\d+) )?(?:(?:blessed|uncursed|cursed|partly eaten) )*(.+?)(?:'s?)? corpses?\b")
_ENL = (('band', re.compile(r'^You (?:are|were) (extremely |very )?(un)?lucky\b')),
        ('more', re.compile(r'^You (?:have|had) (extra|reduced) luck\b')),
        ('good_stays', re.compile(r'^Good luck (?:does|did) not time out for you\b')),
        ('bad_stays', re.compile(r'^Bad luck (?:does|did) not time out for you\b')))
_MAGIC = re.compile(r'^\s*(?:Current|Final) Attributes:')


def _text(tr, verbs):
    """what the object of the current selection reads as: its text, or the candidates' texts when the letter is unknown"""
    s = tr.sel
    if s is None or s['verb'] not in verbs or s.get('stale'):
        return None, None
    rem = s.get('removed')
    if rem and rem[0] is not None:
        return rem[0].get('t'), None
    l = s.get('letter')
    if l and l in tr.inv:
        return tr.inv[l].get('t'), None
    return None, [tr.inv[c].get('t') for c in s.get('cands') or () if c in tr.inv]


def _offered(tr, ctx):
    """the corpse a sacrifice took: the one on the altar the hero said yes to, else the one chosen from the pack"""
    sac, s = ctx.pop('sac', None), tr.sel
    if sac is not None and tr.f - sac[1] <= 12 and not (s is not None and s['verb'] == 'sacrifice' and s['f'] > sac[1]):
        return sac[0], None
    what, cands = _text(tr, ('sacrifice',))
    return what, cands and [c for c in cands if c and 'corpse' in c and not re.search(r'\b(?:lizard|lichen)\b', c)]


@functools.lru_cache(maxsize=1 << 16)
def _scan(t):
    """(sacrifice offer, catch, consumed, the kinds said after it), or None when the message says nothing here"""
    sac, catch, cons = _SAC.match(t), _CATCH.search(t), _CONSUMED.search(t)
    rest = t[cons.end():] if cons else t
    ks = tuple(k for k, rx in _P if rx.search(rest))
    return (sac, catch, cons, ks) if sac or catch or cons or ks else None


def observe(tr, t):
    ctx = tr.luck_ctx
    sc = _scan(t)
    if sc is None:
        if ctx.get('offer') is not None:
            ctx['offer'] = None
        return
    mm, catch, cons, ks = sc
    if mm:
        ctx['sac'] = (mm.group(1), tr.f)
        return
    base = {'s': ctx.get('s', 0), 'f': tr.f, 'turn': tr.turn}
    mm = catch
    if mm and ('unicorn' in (mm.group(1) or '') + mm.group(2) or (
            tr.sel is not None and tr.sel['verb'] in ('throw', 'fire') and tr.f - tr.sel['f'] <= 12)):
        o = dict(base, k='gem', by=((mm.group(1) or '') + ' ' + mm.group(2)).strip(), gem=mm.group(3))
        o['what'], o['cands'] = _text(tr, ('throw', 'fire'))
        if o['what'] is None:  # the letter typed is not shown: one of the gems carried
            o['cands'] = [it.get('t') for it in tr.inv.values() if it.get('c') == '*'] or o['cands']
        tr.luck_obs.append(o)
        ctx['gem'] = o
    if cons:
        what, cands = _offered(tr, ctx)
        o = dict(base, k='sac', what=what, cands=cands)
        tr.luck_obs.append(o)
        ctx['offer'] = o
    elif ctx.get('offer') is not None and not any(k in _OUTCOME for k in ks):
        ctx['offer'] = None   # the next message says what came of it, if anything did
    for k in ks:
        offer, gem = ctx.get('offer'), ctx.get('gem')
        if k in _OUTCOME and offer is not None:
            offer.setdefault('out', []).append(k)
        if k in _ACCEPT and gem is not None and tr.f - gem['f'] <= 6 and 'how' not in gem:
            gem['how'] = _ACCEPT[k]   # said only to a hero who can see
            continue
        o = dict(base, k=k)
        if k in _ACCEPT:
            o['what'], o['cands'] = _text(tr, ('throw', 'fire'))
            if o['what'] is None:
                o['cands'] = [it.get('t') for it in tr.inv.values() if it.get('c') == '*'] or o['cands']
        elif k == 'clover':
            o['what'], o['cands'] = (offer['what'], offer['cands']) if offer is not None else (None, None)
            if offer is None:
                o['what'], o['cands'] = _offered(tr, ctx)
        tr.luck_obs.append(o)


def window(tr, w, final=False):
    """the Luck lines of an attributes window; only the magical kind (and the end of the game) lists Luck at all"""
    lines = [(x.get('line') or x.get('text') or '').strip() for x in w['items']]
    o = {}
    for ln in lines:
        for k, rx in _ENL:
            mm = rx.match(ln)
            if mm:
                o[k] = ((-1 if mm.group(2) else 1) * (10 if mm.group(1) == 'extremely ' else 5 if mm.group(1) else 1)
                        if k == 'band' else (1 if mm.group(1) == 'extra' else -1) if k == 'more' else 1)
    o.update(PI.lines(lines))
    magic = final or any(_MAGIC.match(ln) for ln in lines)
    if not o and not magic:
        return
    o.update(k='enl', s=tr.luck_ctx.get('s', 0), f=tr.f, turn=tr.turn, final=int(bool(final)), magic=int(magic),
             page=w.get('page'), npages=w.get('npages'))
    tr.luck_obs.append(o)


_NOT_GEM = re.compile(r'\b(?:gray stones?|stones? called|luckstones?|touchstones?|loadstones?|flint|rocks?|worthless|gold pieces?|'
                      r'boulders?)\b|\(.*(?:weapon|wielded|in hand).*\)')


def gem_gain(what, cands=None):
    """a valuable gem given to a co-aligned unicorn: 5 if the hero knows the type, 2 if it carries a name, else 1"""
    def one(t):
        if not t:
            return None
        named = bool(re.search(r' (?:called|named) ', t))
        head = re.split(r' (?:called|named) ', t)[0]
        unknown = bool(re.search(r'\b(?:gems?|stones?)$', head))
        return 5 if not unknown else 2 if named else 1
    if what:
        return one(what), one(what), one(what)
    v = [x for x in map(one, [c for c in cands or () if c and not _NOT_GEM.search(c)]) if x is not None]
    return (min(v), max(set(v), key=v.count), max(v)) if v else (1, 5, 5)


_VALUABLE = re.compile(r'^(?:\d+ )?(?:dilithium crystal|diamond|rub(?:y|ie)|sapphire|black opal|emerald|opal|(?:jacinth|turquoise|'
                       r'citrine|aquamarine|amber|topaz|jet|chrysoberyl|garnet|amethyst|jasper|fluorite|obsidian|agate|jade) '
                       r'stone)s?\b')   # objnam.c xname of a gem the hero knows
_UNI = {'white': 'Law', 'gray': 'Neu', 'black': 'Cha'}


def catch_gain(o, align):
    """(least, likeliest, most) for a gem a unicorn caught (dothrow.c gem_accept). The catch names the gem as the hero
    knows it; what the unicorn made of it is said only to a hero who can see, else its colour decides"""
    gem, how = o.get('gem') or '', o.get('how')
    if how in ('glass', 'junk') or re.search(r'\bworthless\b|\bglass\b|^(?:\d+ )?(?:gray |flint |luck|touch|load)?stones?\b|^(?:\d+ )?rocks?\b|^gold$',
                                             gem):
        return 0, 0, 0
    seen = how is not None
    if not seen:
        mm = re.search(r'\b(white|gray|black) unicorn', o.get('by') or '')
        how = 'buddy' if not mm or align is None or _UNI[mm.group(1)] == align else 'cross'
    if _VALUABLE.search(gem):
        return (5, 5, 5) if how == 'buddy' else (-3, 0, 3)
    v = 2 if re.search(r' (?:called|named) ', gem) else 1
    if how == 'buddy':
        return (v, v, v) if seen else (0, v if v == 2 else 0, v)   # unseen, it may be glass
    return (-1, 0, 1)


def clover_gain(what, chaotic=False, cands=None):
    """change_luck(value * LUCKMAX / (MAXVALUE * 2)), value = the corpse's difficulty + 1 (pray.c dosacrifice)"""
    if not what and cands:
        # asked from the pack with the answer unseen: not the corpses carried for their own sake
        c = [x for x in cands if x and 'corpse' in x and not re.search(r'\b(?:lizard|lichen)\b', x)]
        g = sorted(clover_gain(x, chaotic)[1] for x in c)
        if g:
            return g[0], g[len(g) // 2], g[-1]
    mm = _CORPSE.match(what or '')
    d = DIFF.get(mm.group(1)) if mm else None
    if d is None:
        return 1, 2, 5
    v = d[0] + 1 + (1 if d[1] and not chaotic else 0) + (3 if 'unicorn' in mm.group(1) else 0)
    g = v * LUCKMAX // 48  # 0: the message then means negative Luck was reset
    return g, g, g


_LUCKY = re.compile(r'\b(?:luckstones?|Heart of Ahriman|Orb of Fate|Tsurugi of Muramasa)\b')
_TYPED = re.compile(r'\b(?:flint stones?|touchstones?|loadstones?)\b')
_UNTYPED = re.compile(r'\b(?:gray stones?|stones? called (.+?))(?: named (.+?))?(?: \(.*\))?$')  # objnam.c: the four gray stones


def is_luck_item(t, gray=True):
    """a luckstone (the Heart of Ahriman is one) or a luck artifact (artifact.c confers_luck); None: a gray stone of
    unknown type, counted when gray is set. A name the hero gave it decides if it says so"""
    if _TYPED.search(re.split(r' (?:called|named) ', t)[0]):
        return False
    if _LUCKY.search(t):
        return True
    mm = _UNTYPED.search(t)
    if not mm:
        return False
    if re.search(r'\b(?:not?|non)[ -]?luck', ' '.join(x for x in mm.groups() if x).lower()):
        return False
    nm = re.sub(r'\b(?:not?|non)[ -]?\w+|!\w+', '', ' '.join(x for x in mm.groups() if x).lower())
    if 'luck' in nm:
        return True
    if re.search(r'flint|touch|load', nm):
        return False
    return gray


def carried(inv, gray=True):
    """(luck item carried, sign for the timeout, the Amulet carried, the Luck bonus) from an inventory row list. Items in
    bags do not count (invent is the open pack). attrib.c stone_luck: the timeout weighs blessed against cursed; the
    bonus (set_moreluck) counts an uncursed one as good. gray: an unidentified gray stone counts as a luckstone"""
    have, bl, al, amulet = False, 0, 0, False
    for it in inv or ():
        t = it.get('t') or ''
        if re.search(r'\bAmulet of Yendor\b', t) and 'cheap plastic' not in t:
            amulet = True
        if is_luck_item(t, gray):
            q = it.get('q') or 1
            d = -q if re.search(r'\bcursed\b', t) else q if re.search(r'\bblessed\b', t) else 0
            have, bl, al = True, bl + d, al + (d or q)
    return have, (bl > 0) - (bl < 0), amulet, 0 if not have else LUCKADD if al >= 0 else -LUCKADD


_BAND = {10: (10, 13), 5: (5, 9), 1: (1, 4), 0: (0, 0), -1: (-4, -1), -5: (-9, -5), -10: (-13, -10)}


def band(x):
    """Luck -> the band the attributes window names: +-10 extremely, +-5 very, +-1 plain, 0 no line"""
    return 0 if x == 0 else (1 if x > 0 else -1) * (10 if abs(x) >= 10 else 5 if abs(x) >= 5 else 1)


def readings(obs):
    """obs with the pages of one attributes window joined into one reading. 'complete': the Luck lines were on show
    (the last page seen); only a complete magical reading tells Luck"""
    out = []
    for o in obs:
        if o['k'] == 'enl' and out and out[-1]['k'] == 'enl' and (out[-1]['s'], out[-1]['turn']) == (o['s'], o['turn']) \
                and (o.get('page') or 0) > 1:
            p = out[-1]
            p.update({k: o[k] for k in ('band', 'more', 'good_stays', 'bad_stays', 'al', 'pray', 'anger', 'crowned') if k in o})
            p['magic'], p['page'] = p['magic'] or o['magic'], o['page']
            continue
        out.append(dict(o))
    for o in out:
        if o['k'] == 'enl':
            o['complete'] = bool(o['magic']) and (o.get('page') is None or o.get('page') == o.get('npages'))
    return out


def account(obs, rows, pick=1, align=None, gray=True, anchor=True, at=(), quiet=True):
    """u.uluck through the game. pick: 0 / 1 / 2 = every random-sized or unsized change at its least / likeliest / most.
    anchor: a complete magical reading corrects the running value (after it is noted). at: [(session, turn)] to report.
    quiet: a sacrifice that could have raised Luck and drew no word puts it at the top.
    Returns (notes [{'turn', 's', 'uluck', 'Luck', 'why'}] after each change and at each reading, the state at the last
    row, the states at `at`)"""
    clamp = lambda x: max(-LUCKMAX, min(LUCKMAX, x))
    chaotic = align == 'Cha'

    def gains(what):
        """a fresh corpse worth a point of Luck. A unicorn's or an undead's is taken when too old to be worth one"""
        mm = _CORPSE.match(what or '')
        d = DIFF.get(mm.group(1)) if mm else None
        return bool(d) and not d[1] and 'unicorn' not in what and 'partly eaten' not in what and (d[0] + 1) * LUCKMAX // 48 >= 1
    NONE = (False, 0, False, 0)
    st, cur = [], NONE   # the carried luck items by (session, turn)
    for r in rows:
        if 'inv' in r and r.get('turn') is not None:
            c = carried(r['inv'], gray)
            if c != cur:
                st.append((r.get('s') or 0, r['turn'], c))
                cur = c
    last_turn = {}
    for r in rows:
        if r.get('turn') is not None:
            last_turn[r.get('s') or 0] = r['turn']
    u, base, angry, turn, out = 0, 0, False, 1, []
    over = None   # (index into st, state): what a reading showed, until the tracked items next change

    def stone(t, s):
        i = -1
        for j, (ss, tt, cc) in enumerate(st):
            if (ss, tt) > (s, t):
                break
            i = j
        if over is not None and over[0] == i:
            return over[1], i
        return (st[i][2] if i >= 0 else NONE), i

    def more(t, s):
        return stone(t, s)[0][3]

    def run_to(t, s):
        nonlocal u, turn
        if t is None or t <= turn:
            return
        for k in range(turn // 300 + 1, t // 300 + 1):
            if u == base:
                break
            have, sign, amulet, _ = stone(k * 300, s)[0]
            if k % 2 and not (amulet or angry):
                continue
            if u > base and (not have or sign < 0):
                u -= 1
            elif u < base and (not have or sign > 0):
                u += 1
        turn = t

    def state(s, why):
        m = more(turn, s)
        return {'turn': turn, 's': s, 'uluck': u, 'base': base, 'more': m, 'Luck': u + m, 'why': why}

    seq = [(o.get('s', 0), o.get('turn') if o.get('turn') is not None else 0, 1, i, o) for i, o in enumerate(readings(obs))]
    seq += [(s, t, 0, i, {'k': 'at', 's': s, 'turn': t}) for i, (s, t) in enumerate(at)]
    for ss, tt in last_turn.items():   # every session is walked to its last turn, with the items it carried
        seq.append((ss, tt, 2, 0, {'k': 'end' if ss == max(last_turn) else 'eos', 's': ss, 'turn': tt}))
    seq.sort(key=lambda x: x[:4])
    stops, end = [None] * len(at), None
    cur_s, pray_turn, last_pray = 0, None, None
    for s, _, _, i, o in seq:
        k = o['k']
        if s != cur_s:
            run_to(last_turn.get(cur_s), cur_s)
            u = clamp(u - base)  # save.c undoes the day's adjustment
            base, cur_s = 0, s
        run_to(o.get('turn'), s)
        b = u
        if k == 'at':
            stops[i] = state(s, 'at')
            continue
        if k == 'end':
            end = state(s, 'end')
            continue
        if k == 'eos':
            continue
        if k == 'gem':
            u = clamp(u + catch_gain(o, align)[pick])
        elif k == 'sac':
            if not o.get('out'):   # nothing said: u.uluck stayed as it was, so not negative; at the top if it could gain
                u = LUCKMAX if quiet and all(map(gains, [o['what']] if o.get('what') else o.get('cands') or [None])) else max(u, 0)
        elif k == 'gem_buddy':
            u = clamp(u + gem_gain(o.get('what'), o.get('cands'))[pick])
        elif k == 'gem_cross':
            ident = gem_gain(o.get('what'), o.get('cands'))[1] == 5
            u = clamp(u + ((-3, 0, 3) if ident else (-1, 0, 1))[pick])
        elif k == 'clover':
            u = max(0, clamp(u + clover_gain(o.get('what'), chaotic, o.get('cands'))[pick]))
        elif k in ('hopeful', 'mollified_some', 'throne_up'):
            u = u + 1 if u < 0 else u
        elif k in ('reconcile', 'mollified'):
            u, angry = max(u, 0), False
        elif k in ('own_race', 'reject'):
            u, angry = clamp(u - 5), True
        elif k == 'altar_blood':
            u = clamp(u + 2)
        elif k == 'power_up':
            u = clamp(u + 1)
        elif k in ('power_down', 'fake_amulet', 'pet_died'):
            u = clamp(u - 1)
        elif k == 'convert':
            u = clamp(u - 3)
        elif k in ('murder', 'mirror'):
            u = clamp(u - 2)
        elif k == 'guilty':
            u = clamp(u - 5)
        elif k == 'cannibal':
            u = clamp(u - (5, 3, 2)[pick])
        elif k == 'throne_curse':
            if u + more(turn, s) > 0:
                u = clamp(u - (2, 1, 1)[pick])
        elif k == 'fullmoon':
            u, base = clamp(u + 1), base + 1
        elif k == 'friday13':
            u, base = clamp(u - 1), base - 1
        elif k == 'pray':
            pray_turn = o.get('turn')
        elif k == 'pray_hell':
            pray_turn = None
        elif k == 'pray_ok':   # can_pray: heard only with Luck >= 0 and no anger
            pray_turn, last_pray, angry = None, o.get('turn'), False
            u = max(u, -more(turn, s))
        elif k == 'angry':
            t = o.get('turn')
            if pray_turn is not None and t is not None and t - pray_turn <= 6:
                # too soon (prayer_done p_type 0): -3 and anger. Luck < 0 or anger alone (p_type 1) costs nothing
                if not angry and u + more(turn, s) >= 0:
                    u = clamp(u - 3)
                else:
                    soon = last_pray is not None and t - last_pray < 300
                    u = clamp(u - (3, 3 if soon else 0, 0)[pick])
                angry, pray_turn, last_pray = True, None, t
        if k == 'enl':
            n = state(s, 'enl')
            out.append(n)
            if anchor and o['complete']:
                m = {1: LUCKADD, -1: -LUCKADD}.get(o.get('more'), 0)
                lo, hi = _BAND[o.get('band', 0)]
                u = min(max(u, max(-LUCKMAX, lo - m)), min(LUCKMAX, hi - m))
                (have, sign, amulet, _), i = stone(turn, s)
                good, bad = 'good_stays' in o, 'bad_stays' in o
                seen = (m != 0, (good - bad if good or bad else sign) if m else 0, amulet, m)
                if seen != (have, sign, amulet, n['more']):
                    over = (i, seen)
        elif u != b:
            out.append(state(s, k))
    return out, end or state(cur_s, 'end'), stops
