"""Item-name grammar: parse and re-render the inventory text NetHack prints for an object (doname).

Order (objnam.c doname_base 929-1270, add_erosion_words, 3.6.6): [count|a|an|the|some] [empty] [cursed|blessed|uncursed]
[broken|locked|unlocked] [greased] [poisoned] [erosion] [rustproof|fireproof|corrodeproof|fixed] [+N|-N] [partly used]
[partly eaten] xname [containing N items] [(suffix)...]. curses perm_invent rows have no article (cursinvt.c:114-119)."""
import functools
import json
import os
import re

_ART = re.compile(r'^(?:(\d+) |(an?|the|some) )')
_BUC = ('cursed', 'blessed', 'uncursed')
_LOCK = ('broken', 'locked', 'unlocked')
_EROS1 = ('rusty', 'burnt', 'cracked')
_EROS2 = ('corroded', 'rotted')
_PROOF = ('rustproof', 'fireproof', 'corrodeproof', 'fixed', 'tempered', 'rotproof')
_DEG = {'very': 2, 'thoroughly': 3}
_SPE = re.compile(r'^[+-]\d+$')
_PAREN = re.compile(r' \(([^()]*)\)$')
_CHARGES = re.compile(r'^(\d+):(-?\d+)$')
_CONTAIN = re.compile(r' containing (\d+) items?$')
_PRICE = re.compile(r'^(unpaid|contents|for sale), (\d+) zorkmids?$')
_CANDLES = re.compile(r'^(no|\d+) candles?(?: attached|, lit)$')
_HANDS = r'(?:hand|paw|claw|pincer|tentacle|forehoof|foreclaw|front leg|fin|appendage|arm|limb)'
_RING = re.compile(r'^on (left|right) ' + _HANDS + r'$')
_WEP = re.compile(r'^(tethered )?weapon in ' + _HANDS + r's?(?:, [a-z ]+)?$')

# worn slot names follow the ground-truth JSONL (gt/py/gt2jsonl.py); armor slots by objects.c oc_armcat
ARMCAT_SLOT = {'suit': 'body', 'shield': 'shield', 'helm': 'helmet', 'gloves': 'gloves', 'boots': 'boots',
               'cloak': 'cloak', 'shirt': 'shirt'}


def parse(text):
    """doname text (with or without article) -> dict. Unknown leading words stay in 'base'."""
    c, lists = _parse(text)
    d = c.copy()
    for k in lists:
        d[k] = c[k].copy()
    return d


@functools.lru_cache(maxsize=1 << 17)
def _parse(text):
    d = _parse1(text)
    return d, tuple(k for k, v in d.items() if type(v) is list)


def _parse1(text):
    d = {'quan': 1}
    s = text.strip()
    m = _ART.match(s)
    if m:
        if m.group(1):
            d['quan'] = int(m.group(1))
        else:
            d['article'] = m.group(2)
            if m.group(2) == 'some':
                d['quan_vague'] = True
        s = s[m.end():]
    sfx = []
    while True:
        m = _PAREN.search(s)
        if not m:
            break
        sfx.insert(0, m.group(1))
        s = s[:m.start()]
    if sfx:
        d['sfx'] = sfx
        for x in sfx:
            _suffix(d, x)
    m = _CONTAIN.search(s)
    if m:
        d['contains'] = int(m.group(1))
        s = s[:m.start()]
    words = s.split(' ')
    i = 0
    n = len(words)

    def word():
        return words[i] if i < n else None
    if word() == 'empty' and n > 1:
        d['empty'] = True
        i += 1
    if word() in _BUC and i + 1 < n:
        d['buc'] = words[i]
        i += 1
    if word() in _LOCK and i + 1 < n:
        d['lock'] = words[i]
        i += 1
    if word() == 'greased' and i + 1 < n:
        d['greased'] = True
        i += 1
    if word() == 'poisoned' and i + 1 < n:
        d['poisoned'] = True
        i += 1
    for _ in range(2):
        deg = 1
        j = i
        if word() in _DEG and i + 2 < n + 1:
            deg = _DEG[words[i]]
            j = i + 1
        w = words[j] if j < n else None
        if w in _EROS1 and j + 1 < n and 'eros1' not in d:
            d['eros1'], d['eros1_word'] = deg, w
            i = j + 1
        elif w in _EROS2 and j + 1 < n and 'eros2' not in d:
            d['eros2'], d['eros2_word'] = deg, w
            i = j + 1
    if word() in _PROOF and i + 1 < n:
        d['proof'] = words[i]
        i += 1
    if i < n and _SPE.match(words[i]) and i + 1 < n:
        d['spe'] = int(words[i])
        i += 1
    if i + 2 < n + 1 and words[i:i + 2] == ['partly', 'used']:
        d['partly_used'] = True
        i += 2
    if i + 2 < n + 1 and words[i:i + 2] == ['partly', 'eaten']:
        d['partly_eaten'] = True
        i += 2
    if word() == 'diluted' and i + 1 < n:
        d['diluted'] = True
        i += 1
    base = ' '.join(words[i:])
    for kw in (' named ', ' called '):
        k = base.find(kw)
        if k > 0:
            d[kw.strip()] = base[k + len(kw):]
            base = base[:k]
    if ' named ' in d.get('called', ''):
        d['called'], d['named'] = d['called'].split(' named ', 1)
    d['base'] = base
    return d


def _suffix(d, x):
    w = d.setdefault('worn', [])
    m = _CHARGES.match(x)
    if m:
        d['recharged'], d['charges'] = int(m.group(1)), int(m.group(2))
        return
    if _WEP.match(x) or x == 'wielded':
        w.append('weapon')
    elif x in ('alternate weapon; not wielded',) or x.startswith('wielded in other '):
        w.append('swapweapon')
    elif x in ('at the ready', 'in quiver', 'in quiver pouch'):
        w.append('quiver')
    elif x.startswith('being worn') or x.startswith('being donned') or x.startswith('being doffed'):
        w.append('worn')
        if x.endswith('slippery'):
            d['slippery'] = True
        if x.startswith('being d'):
            d['transit'] = x.split(';')[0]
    elif x == 'embedded in your skin':
        w.append('worn')
        d['skin'] = True
    elif _RING.match(x):
        w.append(_RING.match(x).group(1) + '_ring')
    elif x == 'lit':
        d['lit'] = True
    elif x == 'chained to you':
        w.append('ball')
    elif x == 'laid by you':
        d['laid'] = True
    elif x.startswith('attached to '):
        d['leashed'] = x[12:]
    elif _PRICE.match(x):
        m = _PRICE.match(x)
        d['price_kind'], d['price'] = m.group(1), int(m.group(2))
    elif _CANDLES.match(x):
        m = _CANDLES.match(x)
        d['candles'] = 0 if m.group(1) == 'no' else int(m.group(1))
        if x.endswith('lit'):
            d['lit'] = True
    elif x == 'no charge':
        d['no_charge'] = True
    else:
        d.setdefault('other_sfx', []).append(x)
    if not w:
        del d['worn']


_SFX_ORDER = ('worn', 'lit', 'price')


def render(d, with_count=True):
    """parsed dict -> text without article (count kept when quan != 1), as the curses panel shows it."""
    p = []
    if with_count and d.get('quan', 1) != 1:
        p.append(str(d['quan']))
    if d.get('empty'):
        p.append('empty')
    if d.get('buc'):
        p.append(d['buc'])
    if d.get('lock'):
        p.append(d['lock'])
    if d.get('greased'):
        p.append('greased')
    if d.get('poisoned'):
        p.append('poisoned')
    for k in ('eros1', 'eros2'):
        if d.get(k):
            if d[k] > 1:
                p.append('very' if d[k] == 2 else 'thoroughly')
            p.append(d[k + '_word'])
    if d.get('proof'):
        p.append(d['proof'])
    if 'spe' in d:
        p.append('%+d' % d['spe'])
    if d.get('partly_used'):
        p.append('partly used')
    if d.get('partly_eaten'):
        p.append('partly eaten')
    if d.get('diluted'):
        p.append('diluted')
    p.append(d['base'])
    if d.get('called'):
        p.append('called ' + d['called'])
    if d.get('named'):
        p.append('named ' + d['named'])
    s = ' '.join(p)
    if 'contains' in d:
        s += ' containing %d item%s' % (d['contains'], '' if d['contains'] == 1 else 's')
    for x in d.get('sfx', ()):
        s += ' (%s)' % x
    return s


def strip_article(text):
    m = _ART.match(text)
    if m and not m.group(1):
        return text[m.end():]
    return text


# objnam.c makeplural/makesingular (3.6.6, 2141-2602): compounds, as_is[], one_off[] and the suffix rules
_COMPOUNDS = (' of ', ' labeled ', ' called ', ' named ', ' above', ' versus ', ' from ', ' in ', ' on ', ' a la ',
              ' with', ' de ', " d'", ' du ', '-in-', '-at-')
_SPLIT = re.compile('|'.join(re.escape(c) for c in _COMPOUNDS))
_AS_IS = ('boots', 'shoes', 'gloves', 'lenses', 'scales', 'eyes', 'gauntlets', 'iron bars', 'bison', 'deer', 'elk',
          'fish', 'fowl', 'tuna', 'yaki', '-hai', 'krill', 'manes', 'moose', 'ninja', 'sheep', 'ronin', 'roshi',
          'shito', 'tengu', 'ki-rin', 'Nazgul', 'gunyoki', 'piranha', 'samurai', 'shuriken')
_ONE_OFF = (('child', 'children'), ('cubus', 'cubi'), ('culus', 'culi'), ('djinni', 'djinn'), ('erinys', 'erinyes'),
            ('foot', 'feet'), ('fungus', 'fungi'), ('goose', 'geese'), ('knife', 'knives'), ('labrum', 'labra'),
            ('louse', 'lice'), ('mouse', 'mice'), ('mumak', 'mumakil'), ('nemesis', 'nemeses'), ('ovum', 'ova'),
            ('ox', 'oxen'), ('passerby', 'passersby'), ('rtex', 'rtices'), ('serum', 'sera'), ('staff', 'staves'),
            ('tooth', 'teeth'))


def _split(s):
    m = _SPLIT.search(s)
    return (s[:m.start()], s[m.start():]) if m else (s, '')


def _lookup(w, to_plural):
    lw = w.lower()
    for a in _AS_IS:
        if lw.endswith(a.lower()):
            return w
    if lw in ('slice', 'mongoose'):
        return w + 's' if to_plural else w
    if to_plural and lw.endswith('ox') and not lw.endswith('muskox'):
        return w + 'es'
    for sing, plur in _ONE_OFF:
        same, other = (plur, sing) if to_plural else (sing, plur)
        if lw.endswith(same):
            return w
        if lw.endswith(other):
            return w[:len(w) - len(other)] + same
    return None


@functools.lru_cache(maxsize=None)
def makeplural(s):
    if s.lower().startswith('pair of '):
        return s
    head, rest = _split(s)
    head = head.rstrip()
    if len(head) == 1 or not head[-1:].isalpha():
        return head + "'s" + rest
    r = _lookup(head, True)
    if r is not None:
        return r + rest
    lw = head.lower()
    if lw == 'ya' or lw.endswith(' ya') or lw.endswith(('ae', 'matzot')):
        return head + rest
    if lw[-1] == 'f' and len(lw) >= 2 and not lw.endswith('erf') and lw[-2] in 'lraeiou':
        return head[:-1] + 'ves' + rest
    if lw.endswith('ium'):
        return head[:-2] + 'a' + rest
    if lw.endswith(('alga', 'hypha', 'larva', 'amoeba', 'vertebra')):
        return head + 'e' + rest
    if len(lw) > 3 and lw.endswith('us') and not lw.endswith(('lotus', 'wumpus')):
        return head[:-2] + 'i' + rest
    if lw.endswith('sis'):
        return head[:-2] + 'es' + rest
    if lw.endswith(('dex', 'dix', 'tex')) and len(lw) >= 5 and not lw.endswith('index'):
        return head[:-2] + 'ices' + rest
    if lw[-1] in 'zxs' or (len(lw) >= 2 and lw[-1] == 'h' and lw[-2] in 'cs' and not (
            len(lw) >= 4 and ((lw[-3] == 'e' and lw[-4] in 'mt') or (lw[-3] == 'o' and lw[-4] in 'lp')))) \
            or lw.endswith('ato') or lw.endswith('dingo'):
        return head + 'es' + rest
    if lw[-1] == 'y' and len(lw) >= 2 and lw[-2] not in 'aeiou':
        return head[:-1] + 'ies' + rest
    return head + 's' + rest


@functools.lru_cache(maxsize=None)
def makesingular(s):
    head, rest = _split(s)
    r = _lookup(head, False)
    if r is not None:
        return r + rest
    lw = head.lower()
    if lw.endswith('s'):
        if lw.endswith('es'):
            if lw.endswith('ies'):
                if lw.endswith('cookies') or (lw.endswith('pies') and (len(lw) == 4 or lw[-5] == ' ')) \
                        or (lw.endswith('genies') and (len(lw) == 6 or lw[-7] == ' ')) or lw.endswith(('mbies', 'yries')):
                    return head[:-1] + rest
                return head[:-3] + 'y' + rest
            if len(lw) >= 4 and (lw[-4] in 'lr' or lw[-4] in 'aeiou') and lw.endswith('ves'):
                if lw.endswith(('cloves', 'nerves')):
                    return head[:-1] + rest
                return head[:-3] + 'f' + rest
            if lw.endswith(('eses', 'oxes', 'nxes', 'ches', 'uses', 'sses', 'atoes', 'dingoes', 'aleaxes')):
                return head[:-2] + rest
            return head[:-1] + rest
        if lw.endswith('us'):
            if not lw.endswith(('tengus', 'hezrous')):
                return head + rest
            return head[:-1] + rest
        if lw.endswith('ss') or lw.endswith(' lens') or lw == 'lens':
            return head + rest
        return head[:-1] + rest
    if lw.endswith('matzot') or lw.endswith('ae'):
        return head[:-1] + rest
    return head + rest


def singular(base):
    """display base of a stack -> singular xname (both sides of a comparison go through it)"""
    return makesingular(base)


def key(d):
    """merge identity: everything the display says except count, worn/lit/price suffixes (mergable() requires equal
    knowledge flags, so a merged pick-up prints the same description as the stack)."""
    return (singular(d['base']), d.get('called'), d.get('named'), d.get('buc'), d.get('eros1'), d.get('eros2'),
            d.get('proof'), d.get('spe'), d.get('greased'), d.get('poisoned'), d.get('partly_eaten'), d.get('lock'),
            d.get('charges'), d.get('recharged'), d.get('diluted'))


_CONT_CUT = re.compile(r' containing(?: \d*(?: \w*)?)?$')


def base_key(d):
    """type identity only: singular base + called + named."""
    return (singular(_CONT_CUT.sub('', d['base'])), d.get('called'), d.get('named'))


# ---------------------------------------------------------------- object table lookups

_HERE = os.path.dirname(os.path.abspath(__file__))
_OBJ = None


def objdata():
    global _OBJ
    if _OBJ is None:
        _OBJ = json.load(open(os.path.join(_HERE, 'objdata.json')))
        o = _OBJ
        o['by_name'] = {}
        o['by_desc'] = {}
        groups = {}
        for x in o['objects']:
            if x.get('shuffle') is not None:
                groups.setdefault(x['shuffle'], []).append(x)
        for x in o['objects']:
            if x['name']:
                o['by_name'].setdefault(full_name(x), x)
                o['by_name'].setdefault(x['name'], x)
            if x['desc'] and (x['name'] or x.get('shuffle') is not None):
                # a shuffled appearance can belong to any type of its group (o_init.c shuffle_all); nameless entries
                # are the spare appearances of a class (objects.c extra scroll labels, wand/ring/potion descriptions)
                lst = o['by_desc'].setdefault(desc_name(x), [])
                for y in (groups[x['shuffle']] if x.get('shuffle') is not None else [x]):
                    if y not in lst and y['name']:
                        lst.append(y)
        o['arti'] = {a['name']: a for a in o['artifacts']}
        for a in o['artifacts']:
            if a['name'].startswith('The '):
                o['arti'][a['name'][4:]] = a
    return _OBJ


_PFX = {'=': 'ring of ', '!': 'potion of ', '?': 'scroll of ', '+': 'spellbook of ', '/': 'wand of '}
_DSFX = {'=': ' ring', '!': ' potion', '+': ' spellbook', '/': ' wand', '"': ' amulet', '*': ' gem'}


_PRECIOUS = ('dilithium crystal', 'ruby', 'diamond', 'sapphire', 'black opal', 'emerald', 'opal')


def full_name(x):
    """identified xname of an object type (objnam.c xname: 'ring of X', 'potion of X', 'wand of X', GemStone()
    gems get ' stone')"""
    n = x['name']
    c = x['cls']
    if c in _PFX and not n.startswith(_PFX[c].strip()):
        return _PFX[c] + n
    if c == '*' and (n == 'flint' or (x.get('mat') == 20 and n not in _PRECIOUS)):
        return n + ' stone'
    return n


def desc_name(x):
    """unidentified xname: 'ruby ring', 'scroll labeled X', 'pink potion', 'oak wand', 'hexagonal amulet'..."""
    c, ds = x['cls'], x['desc']
    if c == '?':
        return 'scroll labeled ' + ds if x['magic'] else ds + ' scroll'
    if c == '*':
        return ds + (' stone' if x.get('mat') == 21 else ' gem')
    if c in _DSFX:
        return ds + _DSFX[c]
    return ds


_CLASS_WORDS = [(re.compile(r'\b(ring)\b'), '='), (re.compile(r'\bamulet\b|\bAmulet of Yendor\b'), '"'),
                (re.compile(r'\bwand\b'), '/'), (re.compile(r'\bpotion\b'), '!'), (re.compile(r'\bscroll\b'), '?'),
                (re.compile(r'\bspellbook\b|\bbook of the dead\b|\bBook of the Dead\b'), '+'),
                (re.compile(r'\bcorpse\b|\begg\b|\btin\b'), '%'), (re.compile(r'\bgold pieces?\b'), '$'),
                (re.compile(r'\b(?:gem|stone|rock|flint|luckstone|loadstone|touchstone)\b'), '*')]


JAPANESE = {'wakizashi': 'short sword', 'ninja-to': 'broadsword', 'nunchaku': 'flail', 'naginata': 'glaive',
            'osaku': 'lock pick', 'koto': 'wooden harp', 'shito': 'knife', 'tanko': 'plate mail', 'kabuto': 'helmet',
            'yugake': 'leather gloves', 'gunyoki': 'food ration', 'sake': 'potion of booze'}


def obj_lookup(base):
    """singular display base -> objdata entry when the base names one type (identified name or fixed appearance)."""
    o = objdata()
    b = singular(base)
    b = JAPANESE.get(b, b)
    if b.startswith(('moist ', 'wet ')) and b.endswith('towel'):
        b = 'towel'
    if b in ('potion of holy water', 'potion of unholy water'):
        b = 'potion of water'  # objnam.c xname: known-BUC water is shown as (un)holy water
    x = o['by_name'].get(b) or o['by_name'].get(base)
    if x is not None:
        return x
    a = o['arti'].get(b) or o['arti'].get(base)
    if a is not None:
        return o['by_name'].get(a['base'])
    if b.startswith(('pair of ', 'set of ')):
        x = o['by_name'].get(JAPANESE.get(b.split(' of ', 1)[1], b.split(' of ', 1)[1]))
        if x is not None:
            return x
    c = o['by_desc'].get(b)
    if c and len(c) == 1:
        return c[0]
    return None


def types_for(base):
    """every object type a display base can be: the identified type, or all types sharing the appearance"""
    o = objdata()
    x = obj_lookup(base)
    if x is not None:
        return [x]
    b = singular(base)
    if b.startswith(('pair of ', 'set of ')):
        b = b.split(' of ', 1)[1]
    return o['by_desc'].get(b, [])


def classify(base):
    """object class symbol of a display base, or None"""
    o = objdata()
    b = singular(base)
    x = obj_lookup(b)
    if x is not None:
        return x['cls']
    c = o['by_desc'].get(b) or o['by_desc'].get(b.split(' of ', 1)[-1] if b.startswith(('pair of ', 'set of ')) else '')
    if c:
        cl = {y['cls'] for y in c}
        if len(cl) == 1:
            return cl.pop()
    if b.startswith('T-shirt'):
        return '['
    if b.startswith(('figurine of ', 'statue of ')):
        return '(' if b[0] == 'f' else '`'
    if 'glob of ' in b:
        return '%'
    for rx, cl in _CLASS_WORDS:
        if rx.search(b):
            return cl
    return None


SUFFIXES = ('being worn', 'being donned', 'being doffed', 'embedded in your skin', 'on left hand', 'on right hand',
            'weapon in hand', 'weapon in hands', 'wielded', 'alternate weapon; not wielded', 'wielded in other hand',
            'in quiver', 'in quiver pouch', 'at the ready', 'lit', 'chained to you', 'tethered weapon in hand',
            'laid by you', 'being worn; slippery')
_NAMES = None


def _all_names():
    global _NAMES
    if _NAMES is None:
        o = objdata()
        ns = set()
        for x in o['objects']:
            if not x['name']:
                continue
            for n in (x['name'], full_name(x)) + ((desc_name(x),) if x['desc'] else ()):
                ns.add(n)
                if x['cls'] == '[' and (x.get('armcat') in ('boots', 'gloves') or n.endswith(('boots', 'gloves', 'gauntlets'))):
                    ns.add('pair of ' + n)
                if n.endswith('dragon scales'):
                    ns.add('set of ' + n)
        for a in o['artifacts']:
            ns.add(a['name'])
        ns.update(JAPANESE)
        _NAMES = sorted(ns)
    return _NAMES


def complete_cut(text, old=None):
    """complete a row cut at the curses panel width (cursinvt.c:136): a partial '(suffix' and a partial object name
    are completed when exactly one candidate fits; returns (text, complete_flag)"""
    t = text.rstrip()
    sfx_ok = True
    m = re.search(r' \(([^()]*)$', t)
    if m:
        part = m.group(1)
        c = [x for x in SUFFIXES if x.startswith(part)]
        if old is not None:
            c2 = [x for x in old.get('sfx', ()) if x.startswith(part)]
            if c2:
                c = c2[:1]
        t = t[:m.start()]
        if c and all(x.startswith('being ') for x in c) and len(c) > 1:
            c = ['being worn']
        if c and all(x.startswith('weapon in hand') for x in c):
            c = c[:1]
        if c and all(x.startswith('in quiver') for x in c):
            c = c[:1]
        if len(c) == 1:
            t += ' (%s)' % c[0]
        else:
            sfx_ok = False
        return t, sfx_ok
    m = _CONT_CUT.search(t)
    if m:
        return t[:m.start()], False
    d = parse(t)
    if d.get('called') or d.get('named') or d.get('sfx'):
        return t, False
    b = d['base']
    sing = singular(b)
    if b in _all_names() or sing in _all_names():
        return t, False
    ns = _all_names()
    import bisect
    i = bisect.bisect_left(ns, b)
    c = []
    while i < len(ns) and ns[i].startswith(b):
        c.append(ns[i])
        i += 1
    if d.get('quan', 1) != 1:
        c = c or []
    if len(c) == 1:
        d['base'] = makeplural(c[0]) if d.get('quan', 1) != 1 else c[0]
        return render(d), False
    return t, False



def nle_otyp(base):
    """NLE object index of a display base that names one type (tracker/objdata.json otyp is the MAIL-on numbering,
    one higher from the scroll of mail on; tools/build_nle_otyp.py); None for a shuffled appearance or the mail"""
    x = obj_lookup(base)
    return x.get('nle_otyp') if x is not None else None
