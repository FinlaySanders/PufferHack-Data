# scoreboard.py [TIER] [--show FIELD [N]]: how right the tracker is, field by field. Each game is tracked afresh
# (build/phtrack DIR TRAJ TRACKER SUMMARY) into PHDATA/scoreboard/TIER/.
#   TIER  fixtures (default, seconds): fixtures/; sample (minutes): the local games whose id hashes to 0 mod 16;
#         full (half an hour): every local game with a dump. The end of each trajectory, the state the start-state
#         library reads, against the game's dump; a game counts when its recording runs to its last turn.
#         engine (minutes): PufferHack replays of trained-policy games (groundtruth/corpus.py). Every 50 turns a start is
#         built from the tracker's state as library.py builds one, and the engine's full description of the built hero
#         (ph_hero_dump) is diffed against the real hero's at that turn: every field the export holds, nothing picked by
#         hand; what the hero could not know is reported apart (the start draws it by a rule)
# For each field: how many values the dump gives, and of those how many the tracker has right, has no value for (the
# start-state library then fills them by a rule), and has wrong. Every disagreement goes to PHDATA/scoreboard/TIER.json;
# --show FIELD [N] prints N of one field from there without measuring again.
import os, re, sys, glob, json, random, hashlib, subprocess, collections
from concurrent.futures import ThreadPoolExecutor
import paths, track, library
from tracker import trajectory, binding

TIERS = ('fixtures', 'sample', 'full', 'engine')
MON = json.load(open(f'{paths.REPO}/nethack/mon_class.json'))
ARMOUR = {'body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'shirt', 'amulet', 'blindfold', 'armor'}
ATTRS = (('st', 'strength'), ('dx', 'dexterity'), ('co', 'constitution'), ('in', 'intelligence'), ('wi', 'wisdom'),
         ('ch', 'charisma'))
HUNGER = {'satiated': 'Satiated', 'hungry': 'Hungry', 'weak from severe hunger': 'Weak', 'fainting': 'Fainting', 'fainted': 'Fainted',
          'starved': 'Starved'}  # cmd.c status_enlightenment: eat.c hu_stat, lowercased
ENC = ('burdened', 'stressed', 'strained', 'overtaxed', 'overloaded')
LUCK_ITEMS = ('luckstone', 'Heart of Ahriman', 'Master Key of Thievery', 'Orb of Fate', 'Tsurugi of Muramasa')


def games(tier):
    if tier == 'engine':
        return sorted(os.path.dirname(f) for f in glob.glob(f'{paths.DATA}/groundtruth/*/truth.txt.gz'))
    if tier == 'fixtures':
        return sorted(glob.glob(f'{paths.REPO}/fixtures/*/*/*'))
    dirs = sorted(os.path.dirname(f) for f in glob.glob(f'{paths.GAMES}/*/*/*/dump.txt'))
    if tier == 'sample':
        dirs = [d for d in dirs if int(hashlib.sha1(d.split('/data/games/')[1].encode()).hexdigest(), 16) % 16 == 0]
    return [d for d in dirs if os.path.exists(d + '/game.json')]


def run(d, out):
    gid = json.load(open(d + '/game.json'))['gameid']
    traj, summ = f'{out}/{gid}.jsonl.gz', f'{out}/{gid}.summary.json'
    newest = max([os.path.getmtime(track.BIN)] + [os.path.getmtime(f'{d}/{x}') for x in os.listdir(d)])
    if os.path.exists(summ) and os.path.getmtime(summ) > newest:  # tracked by this build from these recordings already
        return traj, summ
    q, why = track.phtrack(d, traj, track.version(), summ, *(['--frames'] if os.path.exists(d + '/truth.txt.gz') else []))
    return (traj, summ) if q and not q.get('error') else (None, why or q.get('error'))


def end_state(traj):
    last = None
    it = trajectory.read(traj)
    next(it)
    for _, st in it:
        last = st
    return last or {}


def dump_sections(path):
    """the dump's sections: name -> its lines (stripped); items as (letter, text); containers as [(name, [text])]"""
    sec, cur, items, conts = {}, None, [], []
    for raw in open(path, errors='replace').read().splitlines():
        line = raw.rstrip()
        if line and not line[0].isspace() and line.endswith(':'):
            cur = line[:-1]
            if cur.startswith('Contents of '):
                conts.append((cur[len('Contents of '):], []))
            sec.setdefault(cur, [])
            continue
        if not line.strip():
            if cur and not cur.startswith('Contents of ') and cur != 'Inventory':
                cur = None
            continue
        if cur is None:
            continue
        s = line.strip()
        if cur == 'Inventory':
            m = re.match(r'^([A-Za-z$]) - (.*)$', s)
            if m:
                items.append((m.group(1), m.group(2)))
        elif cur.startswith('Contents of '):
            conts[-1][1].append(s)
        else:
            sec[cur].append(s)
    return sec, items, conts


class Score:
    def __init__(self):
        self.n = collections.defaultdict(lambda: [0, 0, 0])  # compared, right, unknown
        self.bad = collections.defaultdict(list)
        self.none = collections.defaultdict(list)  # a few values per field and game the tracker had none for

    def add(self, field, truth, mine, gid, note=''):
        """one value: right when equal, unknown when the tracker has none"""
        c = self.n[field]
        c[0] += 1
        if mine is None:
            c[2] += 1
            if len(self.none[field]) < 20:
                self.none[field].append((gid, note, truth))
        elif mine == truth:
            c[1] += 1
        else:
            self.bad[field].append((gid, note, truth, mine))

    def merge(self, o):
        for k, v in o.n.items():
            for i in range(3):
                self.n[k][i] += v[i]
        for k, v in o.bad.items():
            self.bad[k] += v
        for k, v in o.none.items():
            self.none[k] += v


def parse(text):
    if not text.strip():
        return {}, {}
    d = binding.doname(text)
    return d.get('parse') or {}, d


def dump_buc(p, text):
    """the BUC a dump line states: its word, holy water's blessing, else uncursed (the dump shows every BUC)"""
    return p.get('buc') or ('cursed' if 'unholy water' in text else 'blessed' if 'holy water' in text else 'uncursed')


def erosion(p):
    return (p.get('eros1') or 0, p.get('eros2') or 0, bool(p.get('proof')))


def worn_slots(slots):
    return sorted('worn' if s in ARMOUR else s for s in slots or ())


def doubts(it):
    """the fields the tracker flags as maybe changed unseen on its item (track.c): every one (u: play no recording holds, a
    kit letter known by its class; ul: a predicted letter), else those its own flags name: uq the count (between its
    bounds, the item maybe gone when they reach 0), ub BUC, ut the type or its look, ue the enchantment, uc the charges,
    ur a partly eaten piece's remainder, uo whether it went rotten, uk whether the hero knows its proofing (the hunger ledger's)"""
    if not it:
        return set()
    if it.get('u') or it.get('ul'):
        return ALL_FIELDS
    f = set()
    if it.get('uq'):
        f |= {'quantity', 'weight'} | ({'present'} if it['uq'][0] <= 0 else set())
    if it.get('ub'):
        f |= {'blessed/cursed', 'hero knows blessed/cursed'}
    if it.get('ut'):
        f |= {'type', 'hero has seen', 'weight'}
    if it.get('ue'):
        f |= {'enchantment', 'hero knows enchantment/charges/contents'}
    if it.get('uc'):
        f |= {'charges', 'recharged'}
    if it.get('ur'):  # what the piece's meals left (eat.c consume_oeaten)
        f.add('weight')
    if it.get('uo'):  # whether the world spun (eat.c rottenfood sets orotten)
        f.add('rotten')
    if it.get('uk'):  # the stack it split from (mkobj.c splitobj copies rknown)
        f.add('hero knows proofing')
    return f


ALL_FIELDS = {'present', 'type', 'quantity', 'blessed/cursed', 'enchantment', 'charges', 'recharged', 'erosion', 'rotten', 'erodeproof',
              'greased', 'weight', 'worn/wielded', 'hero knows blessed/cursed', 'hero knows enchantment/charges/contents',
              'hero has seen', 'hero knows proofing'}


def quantity_rows(sc, gid, it, q, note):
    """an item whose count the tracker gives between bounds: whether the real count (0: gone) lies between them"""
    if it and it.get('uq') and not (it.get('u') or it.get('ul')):
        lo, hi = it['uq']
        sc.add('item (unsure): quantity: bounds hold', True, lo <= q <= hi, gid, f'{note} truth={q} bounds={lo},{hi}')


def item_fields(sc, gid, l, truth_text, it):
    """one dump line against the tracker's item; a field its flags say may have changed unseen is counted apart (doubts)"""
    tp, td = parse(truth_text)
    fs = doubts(it)
    w = lambda k: 'item (unsure)' if k in fs else 'item'
    sc.add(f"{w('present')}: present", True, True if it else False, gid, l)
    if not it:
        return
    note = f'{l} {truth_text}'
    ty = td.get('nle')
    if ty is None and (td.get('singular') or '').startswith('tin of '):  # objnam.c tin_details names the contents, not the type
        ty = OBJ_BY['tin']['nle_otyp']
    elif ty is None and td.get('singular') and td['singular'] == ((binding.doname(it.get('base') or '') or {}).get('singular')):
        ty = it.get('otyp')  # a name the text gives no type for (the player's fruit, objnam.c xname): the same name is the same object
    sc.add(f"{w('type')}: type", ty, it.get('otyp'), gid, note)
    sc.add(f"{w('quantity')}: quantity", tp.get('quan') or 1, it.get('q') or 1, gid, note)
    quantity_rows(sc, gid, it, tp.get('quan') or 1, note)
    sc.add(f"{w('blessed/cursed')}: blessed/cursed", dump_buc(tp, truth_text), it.get('buc'), gid, note)
    if tp.get('spe') is not None:
        sc.add(f"{w('enchantment')}: enchantment", tp['spe'], it.get('spe'), gid, note)
    if tp.get('charges') is not None:
        sc.add(f"{w('charges')}: charges", tp['charges'], it.get('chg'), gid, note)
    mp, _ = parse(f"{it.get('pre') or ''} {it.get('base') or ''}".strip())
    sc.add(f"{w('erosion')}: erosion", erosion(tp)[:2], erosion(mp)[:2], gid, note)
    # the dump names every proofing: the hero knew it only where the screen showed it (its word, or rk)
    kn = ' (hero knows)' if erosion(mp)[2] or it.get('rk') else ' (hero does not know)'
    sc.add(f"{w('erodeproof')}: erodeproof" + kn, erosion(tp)[2], erosion(mp)[2], gid, note)
    sc.add(f"{w('worn/wielded')}: worn/wielded", worn_slots(tp.get('worn')), worn_slots(it.get('worn')), gid, note)


def bag_kind(name, otyp):
    """an object's type, or that of a corpse, egg or tin whose name gives its contents (objnam.c xname, tin_details)"""
    if otyp is None and name:
        for t, ok in (('corpse', name.endswith(' corpse')), ('egg', name.endswith(' egg')), ('tin', name.startswith('tin of '))):
            if ok:
                return OBJ_BY[t]['nle_otyp']
    return otyp


def bag_fields(sc, gid, conts, inv):
    """the dump's container stacks against the tracker's lists; a stack the tracker found in a list it knows to be partial
    (in_partial), or missing while any carried container's list is partial or was never listed, is counted apart"""
    truth = [parse(t) + (t,) for _, lst in conts for t in lst]
    mine, partial, gaps = [], set(), False
    stack = list(inv)
    while stack:
        it = stack.pop()
        if it.get('n_in') is None and 'in' not in it and (it.get('base') or '').split(' ')[-1] in ('bag', 'sack', 'box', 'chest'):
            gaps = True
        gaps |= bool(it.get('in_partial'))
        for x in it.get('in') or ():
            mine.append(x)
            stack.append(x)
            if it.get('in_partial'):
                partial.add(id(x))
    # within a type (a corpse, egg or tin by its name: objnam.c names the contents), then by the same name (the player's
    # fruit), then among the stacks of no known type by class: the tracked stack with the same count and blessed/cursed
    # first; one whose BUC the hero does not know (null: the dump discloses it) fits any
    kind = {id(x): bag_kind(x.get('base'), x.get('otyp')) for x in mine}
    tk = [bag_kind(td.get('singular'), td.get('nle')) for _, td, _ in truth]
    q = lambda v: v.get('q') or 1
    fits = (lambda y, n, b: q(y) == n and y.get('buc') == b, lambda y, n, b: q(y) == n and y.get('buc') in (None, b),
            lambda y, n, b: y.get('buc') in (None, b), lambda y, n, b: True)
    stages = (lambda i, y: tk[i] is not None and kind[id(y)] == tk[i], lambda i, y: y.get('base') == truth[i][1].get('singular'),
              lambda i, y: kind[id(y)] is None and (y.get('cls') == truth[i][1].get('cls') or None in (y.get('cls'), truth[i][1].get('cls'))))
    pair, left = {}, list(mine)
    for s in stages:
        for f in fits:
            for i, (tp, td, t) in enumerate(truth):
                y = None if i in pair else next((y for y in left if s(i, y) and f(y, tp.get('quan') or 1, dump_buc(tp, t))), None)
                if y is not None:
                    left.remove(y)
                    pair[i] = y
    for i, (tp, td, t) in enumerate(truth):
        x = pair.get(i)
        w = 'bag stack (partial list)' if (id(x) in partial if x is not None else gaps) else 'bag stack'
        sc.add(f'{w}: present', True, True if x is not None else False, gid, t)
        if x is None:
            continue
        o = tk[i] if tk[i] is not None or x.get('base') != td.get('singular') else kind[id(x)]
        sc.add(f'{w}: type', o, kind[id(x)], gid, t)
        sc.add(f'{w}: quantity', tp.get('quan') or 1, x.get('q') or 1, gid, t)
        sc.add(f'{w}: blessed/cursed', dump_buc(tp, t), x.get('buc'), gid, t)


def num(s):
    m = re.search(r'-?\d+', s)
    return int(m.group(0)) if m else None


def attr_value(s, strength=False):
    """strength on the tracker's st_raw scale: 3..18, 18/xx = 18 + xx, 18/** = 118, 19..25 = 119..125 (a dump writes 18/** as
    18/100, cmd.c attrval)"""
    m = re.match(r'^(\d+)(?:/(\d\d|100|\*\*))?$', s or '')
    if not m:
        return None
    v = int(m.group(1))
    if m.group(2):
        return v + (100 if m.group(2) == '**' else int(m.group(2)))
    return v + 100 if strength and v > 18 else v


def piety(record):
    if record is None:
        return None
    for lo, word in ((20, 'piously'), (14, 'devoutly'), (9, 'fervently'), (4, 'stridently')):
        if record >= lo:
            return word
    return {3: 'aligned', 0: 'nominally'}.get(record) or ('haltingly' if record > 0 else 'strayed' if record >= -3
                                                        else 'sinned' if record >= -8 else 'transgressed')


def luck_band(luck):
    if luck is None:
        return None
    a = abs(luck)
    return 'none' if not luck else ('extremely ' if a >= 10 else 'very ' if a >= 5 else '') + ('un' if luck < 0 else '') + 'lucky'


# objnam.c makeplural's tables, as the dump's genocided list spells the species
AS_IS = ('bison', 'deer', 'elk', 'fish', 'fowl', 'tuna', 'yaki', '-hai', 'krill', 'manes', 'moose', 'ninja', 'sheep', 'ronin',
         'roshi', 'shito', 'tengu', 'ki-rin', 'nazgul', 'gunyoki', 'piranha', 'samurai', 'shuriken', 'ae', 'matzot')
ONE_OFF = (('child', 'children'), ('cubus', 'cubi'), ('culus', 'culi'), ('djinni', 'djinn'), ('erinys', 'erinyes'), ('foot', 'feet'),
           ('fungus', 'fungi'), ('goose', 'geese'), ('knife', 'knives'), ('labrum', 'labra'), ('louse', 'lice'), ('mouse', 'mice'),
           ('mumak', 'mumakil'), ('nemesis', 'nemeses'), ('ovum', 'ova'), ('ox', 'oxen'), ('passerby', 'passersby'),
           ('rtex', 'rtices'), ('serum', 'sera'), ('staff', 'staves'), ('tooth', 'teeth'))
NO_MEN = ('albu', 'antihu', 'anti', 'ata', 'auto', 'bildungsro', 'cai', 'cay', 'ceru', 'corner', 'decu', 'des', 'dura', 'fir', 'hanu',
          'het', 'infrahu', 'inhu', 'nonhu', 'otto', 'out', 'prehu', 'protohu', 'subhu', 'superhu', 'talis', 'unhu', 'sha', 'hu', 'un',
          'le', 're', 'so', 'to', 'at', 'a')


def plural(name):
    """objnam.c makeplural for monster names: the first word of a compound, its as-is and one-off tables, then the endings"""
    for sep in (' of ', ' labeled ', ' called ', ' named ', ' above', ' versus ', ' from ', ' in ', ' on ', ' a la ', ' with', ' de ',
                " d'", ' du ', '-in-', '-at-'):
        if sep in name:
            i = name.index(sep)
            return plural(name[:i]) + name[i:]
    low = name.lower()
    if len(low) == 1:
        return name + "'s"
    if low.endswith(AS_IS) or low.endswith('craft'):
        return name
    if low in ('slice', 'mongoose'):
        return name + 's'
    if len(low) > 2 and low.endswith('ox') and not low.endswith('muskox'):
        return name + 'es'
    if len(low) >= 4 and low.endswith('man') and any(low[:-3].endswith(w) and (len(low) - 3 == len(w) or low[-4 - len(w)] == ' ') for w in NO_MEN):
        return name + 's'
    for one, more in ONE_OFF:
        if low.endswith(more):
            return name
        if low.endswith(one):
            return name[:-len(one)] + more
    if low.endswith('man'):
        return name[:-2] + 'en'
    if low.endswith('f') and (low[-2] in 'lraeiou') and not low.endswith('erf'):
        return name[:-1] + 'ves'
    if low.endswith('ium'):
        return name[:-2] + 'a'
    if low.endswith(('alga', 'hypha', 'larva', 'amoeba', 'vertebra')):
        return name + 'e'
    if len(low) > 3 and low.endswith('us') and not low.endswith(('lotus', 'wumpus')):
        return name[:-2] + 'i'
    if low.endswith('sis'):
        return name[:-2] + 'es'
    if low.endswith(('dex', 'dix', 'tex')) and not low.endswith('index'):
        return name[:-2] + 'ices'
    ksound = len(low) >= 4 and ((low[-3] == 'e' and low[-4] in 'mt') or (low[-3] == 'o' and low[-4] in 'lp'))
    if low[-1] in 'zxs' or (low[-1] == 'h' and low[-2] in 'cs' and not ksound) or low.endswith(('ato', 'dingo')):
        return name + 'es'
    if low[-1] == 'y' and low[-2] not in 'aeiou':
        return name[:-1] + 'ies'
    return name + 's'


SINGULAR = {plural(m): m for m in MON} | {m: m for m in MON}
DUMP_CONDUCT = {'unvegan': 'vegan', 'unvegetarian': 'vegetarian'}  # ph_build's names -> its export's


def score_game(d, out):
    try:
        return _score_game(d, out)
    except Exception as e:
        sc = Score()
        sc.add('games: scored', True, False, d, f'{type(e).__name__}: {e}')
        return sc


def _score_game(d, out):
    traj, summ = run(d, out)
    gid = d.split('/data/games/')[-1] if '/data/games/' in d else d.split('/fixtures/')[-1]
    sc = Score()
    if traj is None:
        sc.add('games: tracked', True, False, gid, summ)
        return sc
    sm = json.load(open(summ))
    rec = sm.get('reconcile') or {}
    sc.add('games: tracked', True, True, gid)
    sc.add('games: recorded to the end', True, bool(rec.get('complete')), gid)
    if not rec.get('complete'):
        return sc
    st = end_state(traj)
    sec, items, conts = dump_sections(d + '/dump.txt')
    inv = st.get('inv') or []
    by = {x.get('l'): x for x in inv}
    for l, t in items:
        if l != '$':
            item_fields(sc, gid, l, t, by.get(l))
    bag_fields(sc, gid, conts, inv)
    s = st.get('stats') or {}
    for line in sec.get('Basics', ()):
        for what, cur, mx in (('hit points', 'hp', 'hpmax'), ('energy points', 'pw', 'pwmax')):
            m = re.match(rf'^You had (?:all (\d+)|(\d+) out of (\d+)) {what}?', line)
            if m:
                a, b = (int(m.group(1)),) * 2 if m.group(1) else (int(m.group(2)), int(m.group(3)))
                sc.add(what, a, s.get(cur), gid)
                sc.add(f'max {what}', b, s.get(mx), gid)
        m = re.match(r'^Your armor class was (-?\d+)\.$', line)
        if m:
            sc.add('armour class', int(m.group(1)), s.get('ac'), gid)
        if line.startswith('Your wallet'):
            sc.add('gold', 0 if 'empty' in line else num(line), s.get('gold'), gid)
    for line in sec.get('Background', ()):
        m = re.search(r'\ba level (\d+) ', line)
        if m:
            sc.add('experience level', int(m.group(1)), s.get('xl'), gid)
        m = re.match(r'^You had (\d+) experience points?', line)
        if m:
            e, eb = int(m.group(1)), st.get('exp_bounds')
            sc.add('experience points', e, s.get('exp'), gid)
            if eb:  # no showexp: the level's range
                sc.add('experience points: bounds hold', True, eb[0] <= e and (eb[1] is None or e <= eb[1]), gid, f'bounds={eb}')
            else:
                sc.add('experience points: settled', e, s.get('exp'), gid)
    worn_bonus, gop = library.attr_bonus(inv, (sm.get('hero') or {}).get('role'), s.get('hunger'),
                                         'wounded_legs' in ((st.get('props') or {}).get('p') or {}))
    for k, word in ATTRS:
        for line in sec.get('Final Characteristics', ()):
            m = re.match(rf'^Your {word} was (\S+?)(?: \((?:base:(\S+?), )?(?:peak:\S+?, )?(?:innate )?limit:\S+?\))?\.$', line)  # cmd.c one_characteristic
            if not m:
                continue
            cur = attr_value(m.group(1), k == 'st')
            mine = s.get('st_raw') if k == 'st' else s.get(k)
            sc.add('attribute shown', cur, mine, gid, word)
            if '(' not in line:  # the innate value hidden (polymorphed, a stuck cursed item): the dump states no base
                continue
            base = attr_value(m.group(2), k == 'st') if m.group(2) else cur
            hid = k == 'st' and (mine == 125 or gop)  # gauntlets of power show 25: the base the tracker carried through them
            guess = None if mine is None or worn_bonus[k] is None else mine - worn_bonus[k]
            if k == 'st' and (hid or isinstance(st.get('st_base'), int)):  # the tracker's own, from whole status lines
                guess = st.get('st_base')
            sb = st.get('st_base_bounds') if k == 'st' else None
            sc.add('attribute base', base, None if sb else guess, gid, f'{word} gop={gop}')  # settled values only
            if sb:  # draws nothing showed under the gauntlets: the carried value, and the bounds
                sc.add('attribute base: bounds hold', True, sb[0] <= base <= sb[1], gid, f'{word} bounds={sb}')
            sc.add('attribute base: unsettled' if sb or guess is None else 'attribute base: settled', base, guess, gid, f'{word} gop={gop}')
    lines = sec.get('Final Attributes', ())
    pio = next((m.group(1) or 'aligned' for m in (re.match(r'^You were (?:(\w+) )?aligned\.$', x) for x in lines) if m), None)
    pio = pio or next((w for w in ('strayed', 'sinned', 'transgressed') if f'You have {w}.' in lines or f'You had {w}.' in lines), None)
    if pio:
        rc, rb = st.get('record'), st.get('record_bounds')
        sc.add('alignment record (band)', pio, piety(rc), gid, str(rc))
        if rb:  # draws the screen never told left the record between bounds
            sc.add('alignment record (band): bounds hold', True, pio in {piety(x) for x in range(rb[0], rb[1] + 1)}, gid, f'record={rc} bounds={rb}')
        else:
            sc.add('alignment record (band): settled', pio, piety(rc), gid, str(rc))
    band = next((m.group(1) for m in (re.match(r'^You were ((?:extremely |very )?(?:un)?lucky)\.$', x) for x in lines) if m), 'none')
    luck = st.get('luck')
    more = st.get('moreluck') or 0
    shown = lambda x, m=more: luck_band(max(-10, min(10, x + (st.get('luck_day') or 0))) + m)
    lb, mb = st.get('luck_bounds'), st.get('moreluck_bounds')
    sc.add('Luck (band)', band, None if luck is None else shown(luck), gid, f'luck={luck} more={more}')
    # ... where the tracker holds it for certain, and where draws the screen never told left it between bounds
    if lb or mb:
        lo, hi = lb or (luck, luck)
        sc.add('Luck (band): bounds hold', True, band in {shown(x, m) for x in range(lo, hi + 1) for m in {more, *(mb or ())}}, gid, f'luck={luck} more={more} bounds={lb} {mb}')
    else:
        sc.add('Luck (band): settled', band, None if luck is None else shown(luck), gid, f'luck={luck} more={more}')
    extra = 'You had extra luck.' in lines
    sc.add('extra luck', extra, more > 0, gid)
    if mb:
        sc.add('extra luck: bounds hold', True, extra in {m > 0 for m in {more, *mb}}, gid, f'more={more} bounds={mb}')
    else:
        sc.add('extra luck: settled', extra, more > 0, gid)
    sc.add('god angry', any(x.endswith('was angry with you.') for x in lines), bool(st.get('anger')), gid)
    status = sec.get('Final Status', ())
    hung = next((HUNGER[w] for w in HUNGER for x in status if x.startswith(f'You were {w}')), None)
    sc.add('hunger status', hung or 'Not hungry', s.get('hunger') or 'Not hungry', gid)
    enc = next((w.capitalize() for w in ENC for x in status if x.startswith(f'You were {w}')), None)
    sc.add('encumbrance', enc or 'Unencumbered', s.get('enc') or 'Unencumbered', gid)
    pr = rec.get('props') or {}
    # apart: what a worn item of a type the hero did not know gives (the dump's identities give it, reconcile.c with_identities)
    drawn = set(pr.get('missed') or ()) - set((pr.get('with_identities') or {}).get('missed') or ())
    # and what the tracker leaves unsure (props.unsure: held or not, the screen not telling)
    sp = st.get('props') or {}
    maybe, since, held = set(sp.get('unsure') or ()), set(sp.get('since') or ()), set(sp.get('p') or ())
    if '*' in maybe:  # after play no recording holds, a property not held and not shown since may have come
        maybe |= {p for p in set(pr.get('missed') or ()) | set(pr.get('extra') or ()) | set(pr.get('both') or ()) if p not in held and p not in since}
    part = lambda p: 'properties: drawn' if p in drawn else 'properties: unsure' if p in maybe else 'properties: settled'
    for p in pr.get('both') or ():
        sc.add('properties', True, True, gid, p)
        sc.add(part(p), True, True, gid, p)
    for p in pr.get('missed') or ():
        sc.add('properties', True, False, gid, f'missed {p}')
        sc.add(part(p), True, False, gid, f'missed {p}')
    for p in pr.get('extra') or ():
        sc.add('properties', False, True, gid, f'extra {p}')
        sc.add(part(p), False, True, gid, f'extra {p}')
    gen = [x for k, v in sec.items() if k in ('Genocided or extinct species', 'Genocided species') for x in v]
    truth = {SINGULAR.get(x, x) for x in gen if '(extinct)' not in x and not re.match(r'^\d+ species', x)}
    mine = set(st.get('genocided') or ())
    # counters the tracker holds open (play no recording holds) are lower bounds: what it saw must be in the dump
    opened = set((st.get('conduct') or {}).get('open') or ())
    for m in truth | mine:
        sc.add('genocided species', m in truth, m in mine, gid, m)
        if 'genocides' not in opened:
            sc.add('genocided species: settled', m in truth, m in mine, gid, m)
    if 'genocides' in opened:
        sc.add('genocided species: lower bound holds', True, mine <= truth, gid, ' '.join(sorted(mine - truth)))
    w = (rec.get('conduct') or {}).get('wishes')
    if isinstance(w, list) and len(w) == 2 and w[1] is not None:
        sc.add('wishes made', w[1], w[0], gid)
        if 'wishes' in opened:
            sc.add('wishes made: lower bound holds', True, w[0] <= w[1], gid, f'tracker {w[0]} dump {w[1]}')
        else:
            sc.add('wishes made: settled', w[1], w[0], gid)
    return sc


OBJ = {o['nle_otyp']: o for o in json.load(open(f'{paths.REPO}/nethack/objdata.json'))['objects'] if o.get('nle_otyp') is not None}
OBJ_BY = {o['name']: o for o in OBJ.values()}
SHUFFLED = {c: [p for p in OBJ.values() if p['cls'] == c and p.get('desc') and not p.get('known')] for c in '"!=?+/'}
PROPS = json.load(open(f'{paths.REPO}/nethack/objdata.json'))['props']
FROMFORM = 0x10000000  # prop.h: conferred by the polymorph form
FROMEXPER, FROMRACE = 0x01000000, 0x02000000  # prop.h: the role and race level tables
SCALARS = ('slots', 'luck', 'align', 'prayer', 'anger', 'turn', 'xl', 'exp', 'nutrition', 'hunger', 'moreluck', 'protection',
           'spellprot', 'gold', 'moon', 'friday13', 'enc', 'speed')
ATTR_NAMES = ('strength', 'intelligence', 'wisdom', 'dexterity', 'constitution', 'charisma')
STEP = 50  # the engine tier builds a start every STEP turns of each game
BUILD = f'{paths.REPO}/engine/build_ckpts'


def parse_dump(lines):
    """nle_hero_dump's lines -> the hero as fields. A line kind this parser does not know is counted under 'unparsed', so a
    field added to the export shows up in the table until it is compared"""
    f = {'items': {}, 'bags': [], 'attr': {}, 'prop': {}, 'spell': {}, 'skill': {}, 'event': {}, 'achieve': set(), 'killed': set(),
         'pet': [], 'gen': set(), 'disco': set(), 'called': {}, 'conduct': {}, 'unparsed': collections.Counter()}
    last = None
    for ln in lines:
        ln = ln.rstrip('\n')
        k, rest = (ln.split(' ', 1) + [''])[:2]
        if k in ('inv', 'in'):
            text, otyp = rest[2:].rsplit('\t', 1)
            last = {'l': rest[0], 'text': text, 'otyp': int(otyp)}
            (f['items'].__setitem__(rest[0], last) if k == 'inv' else f['bags'].append(last))
        elif k == 'obj' and last is not None:
            last.update({a: int(v, 16) if a == 'worn' else int(v) for a, v in (x.split('=') for x in rest.split())})
        elif k == 'attr':
            i, _, b, _, m, _, c = rest.split()
            f['attr'][int(i)] = (int(b), int(m), int(c))
        elif k == 'prop':
            i, *kv = rest.split()
            f['prop'][PROPS[int(i) - 1]] = {a: int(v, 16) if a != 'timeout' else int(v) for a, v in (x.split('=') for x in kv)}
        elif k in ('spell', 'skill'):
            name, v = rest.rsplit(' ', 1)
            f[k][name] = int(v)
        elif k == 'event':
            name, v = rest.split()
            f['event'][name] = int(v)
        elif k in ('achieve', 'killed', 'genocided'):
            f[{'genocided': 'gen'}.get(k, k)].add(rest)
        elif k == 'pet':
            f['pet'].append(rest.split(' tame=')[0])
        elif k == 'lycn':
            f['lycn'] = rest
        elif k == 'disco':
            f['disco'].add(int(rest.split()[0]))
        elif k == 'called':
            o, t = rest.split(' ', 1)
            f['called'][int(o)] = t
        elif k in ('hp', 'pw'):
            f[k], f[k + 'max'] = map(int, rest.split())
        elif k == 'conduct':
            v = rest.split()
            f['conduct'] = dict(zip(v[::2], map(int, v[1::2])))
        elif k == 'hero':
            f['hero'] = rest
        elif k in SCALARS:
            f[k] = int(rest)
        elif k:
            f['unparsed'][k] += 1
    return f


def truths(path):
    """truth.txt.gz (groundtruth/corpus.py) -> {turn: (the recording's time of the truth's screen, the hero's dump then)}"""
    import gzip
    out, cur = {}, None
    for ln in gzip.open(path, 'rt', errors='replace'):
        if ln.startswith('K '):
            _, _, turn, at = ln.split()
            out[int(turn)] = int(at), (cur := [])
        elif ln.startswith('E '):
            cur = None
        elif cur is not None:
            cur.append(ln)
    return out


def known_type(x, disco):
    o = OBJ.get(x['otyp'])
    return o is not None and (not o.get('desc') or x['otyp'] in disco or bool(o.get('known')))


def known_drawn(x, disco):
    """the type is unknown and the types its look may be disagree on oc_uses_known, which mkobj.c mksobj turns into the
    object's known flag: the start draws it with the type (rings, drums, bags)"""
    o = OBJ.get(x['otyp'])
    if o is None or known_type(x, disco):
        return False
    if o['cls'] in SHUFFLED:  # o_init.c shuffle_all: the whole class
        pool = [p for p in SHUFFLED[o['cls']] if p['otyp'] not in disco]
    else:
        pool = [p for p in OBJ.values() if p['cls'] == o['cls'] and p.get('desc') == o['desc']]
    return len({p['uses_known'] for p in pool}) > 1


SHUFFLE_RANGES = [(OBJ_BY[a]['otyp'], OBJ_BY[b]['otyp']) for a, b in (('helmet', 'helm of telepathy'), ('leather gloves', 'gauntlets of dexterity'),
                  ('cloak of protection', 'cloak of displacement'), ('speed boots', 'levitation boots'))]
CONTAINERS = {'large box', 'chest', 'ice box', 'sack', 'oilskin sack', 'bag of holding'}  # obj.h Is_container


def look_weights(x, disco):
    """the weights of the types an object's look may be, as the start draws one for a type the hero does not know
    (library.py draw_unknown): o_init.c shuffle swaps looks, never weights; the pool as obj_shuffle_range gives it, or the
    types sharing the look, less the ones discovered"""
    o = OBJ.get(x['otyp'])
    if o is None:
        return set()
    rng = next(((a, b) for a, b in SHUFFLE_RANGES if a <= o['otyp'] <= b), None)
    if o['cls'] in SHUFFLED:
        pool = [p for p in SHUFFLED[o['cls']] if p['otyp'] not in disco]
    elif rng:
        pool = [p for p in OBJ.values() if rng[0] <= p['otyp'] <= rng[1] and p['otyp'] not in disco]
    else:
        pool = [p for p in OBJ.values() if p['cls'] == o['cls'] and p.get('desc') == o['desc']]
    return {p['wt'] for p in pool} | {o['wt']}


def weight_drawn(x, disco):
    """the type is unknown to the hero and the types its look may be weigh differently"""
    return not known_type(x, disco) and len(look_weights(x, disco)) > 1


def weight_bounds(x, y, it, disco):
    """the least and most the built object y may weigh, as the tracker holds it (x: the real one at its letter, for the
    hero's knowledge): its count between bounds, a partly eaten remainder (1 to whole), a type drawn among its look's,
    contents never listed in full (any), any field in doubt (anything)"""
    if it and (it.get('u') or it.get('ul')):
        return 0, INF
    lo = hi = y['owt']
    q = y['quan'] or 1
    if it and it.get('uq'):
        lo, hi = lo * it['uq'][0] // q, -(-hi * it['uq'][1] // q)
    o = OBJ.get(y['otyp'], {})
    if it and it.get('ur'):
        base = (it.get('base') or '').lower()
        full = (library.MON_DIFF.get(base[:-7]) or [0] * 5)[4] if base.endswith(' corpse') else o.get('wt', 0)
        lo, hi = min(lo, 1), max(hi, full * max(q, (it.get('uq') or [0, 0])[1]))
    if (it and it.get('ut')) or (x and weight_drawn(x, disco)):
        ws = look_weights(x or y, disco)
        lo, hi = min(lo, min(ws) * q), max(hi, max(ws) * q)
    if o.get('name') in CONTAINERS and (not it or 'in' not in it or it.get('in_partial')):
        lo, hi = min(lo, o['wt']), INF
    return lo, hi


def capacity(f):
    """hack.c weight_cap for a hero in its own form: 25 * (Str, acurrstr's scale, + Con) + 50, at most 1000, or 1000 while
    levitating"""
    a, lev = f['attr'], f['prop'].get('levitation')
    if 0 not in a or 4 not in a:
        return None
    s = a[0][2]
    s = s if s <= 18 else 19 + s // 50 if s <= 121 else min(s, 125) - 100
    return 1000 if lev and (lev['intrinsic'] or lev['extrinsic']) else min(25 * (s + a[4][2]) + 50, 1000)


def enc_level(w, wc):
    """hack.c calc_capacity: the load past the capacity in halves of it"""
    return 0 if w <= wc else 5 if wc <= 1 else min((w - wc) * 2 // wc + 1, 5)


INF = 10 ** 9


def weight_part(x, it, disco, fs):
    """the weight row an object falls in: unsure (a flag on the count, the type or a partly eaten remainder), type drawn, a
    container whose contents the tracker never listed in full, else settled"""
    if 'weight' in fs:
        return 'item (unsure): weight'
    if weight_drawn(x, disco):
        return 'item: weight (type drawn)'
    if OBJ.get(x['otyp'], {}).get('name') in CONTAINERS and (not it or 'in' not in it or it.get('in_partial')):
        return 'item: weight (contents unknown)'
    return 'item: weight'


def item_diff(sc, gid, x, y, disco, where, it=None):
    """one object of the real hero (x) against the built one (y): every field the export holds, the ones the hero may not
    know split by whether they knew (what they did not know, the start draws by a rule); it: the tracker's item, whose
    flags put the fields they doubt apart (doubts)"""
    kn = lambda flag: ' (hero knows)' if flag else ' (hero does not know)'
    fs = doubts(it)
    w = lambda k: 'item (unsure)' if k in fs else where
    note = f"{x['l']} {x['text']}"
    sc.add(f"{w('present')}: present", True, y is not None, gid, note)
    if y is None:
        return
    sc.add(f"{w('type')}: type" + kn(known_type(x, disco)), x['otyp'], y['otyp'], gid, note)
    sc.add(f"{w('quantity')}: quantity", x['quan'], y['quan'], gid, note)
    quantity_rows(sc, gid, it, x['quan'], note)
    sc.add(f"{w('blessed/cursed')}: blessed/cursed" + kn(x['bknown']), x['buc'], y['buc'], gid, note)
    cls = OBJ.get(x['otyp'], {}).get('cls')
    if cls in ('[', ')', '='):  # a ring shows an enchantment only by its type: one of a type unknown is not known (mkobj.c sets known on the rest)
        sc.add(f"{w('enchantment')}: enchantment" + kn(x['known'] and (cls != '=' or known_type(x, disco))), x['spe'], y['spe'], gid, note)
    elif cls == '/' or (cls == '(' and OBJ.get(x['otyp'], {}).get('charged')):
        sc.add(f"{w('charges')}: charges" + kn(x['known']), x['spe'], y['spe'], gid, note)
        sc.add(f"{w('recharged')}: recharged" + kn(x['known']), x['recharged'], y['recharged'], gid, note)
    if cls == '%':  # obj.h: orotten in oeroded (eat.c rottenfood); ph_build cannot set it (objnam.c readobjnam), so the tracker's own
        sc.add(f"{w('rotten')}: rotten (food)", x['eroded'], max(y['eroded'], int(bool((it or {}).get('rot')))), gid, note)
    else:
        sc.add(f"{w('erosion')}: erosion", (x['eroded'], x['eroded2']), (y['eroded'], y['eroded2']), gid, note)
    sc.add(f"{w('erodeproof')}: erodeproof" + kn(x['rknown']), x['proof'], y['proof'], gid, note)
    sc.add(f"{w('greased')}: greased", x['greased'], y['greased'], gid, note)
    if 'owt' in x and 'owt' in y:  # the engine's weight (quantity, a corpse's species, a container's contents, partly eaten)
        sc.add(weight_part(x, it, disco, fs) if where == 'item' else f'{where}: weight', x['owt'], y['owt'], gid, note)
    for k, what in (('bknown', 'knows blessed/cursed'), ('known', 'knows enchantment/charges/contents'), ('dknown', 'has seen'),
                    ('rknown', 'knows proofing')):
        drawn = k == 'known' and known_drawn(x, disco)
        sc.add(f"{w('hero ' + what)}: hero {what}" + (' (type drawn)' if drawn else ''), x[k], y[k], gid, note)
    if where.startswith('item'):
        sc.add(f"{w('worn/wielded')}: worn/wielded", x['worn'], y['worn'], gid, note)


def drawn_prop(f, v, drew=()):
    """a worn piece of a type the hero did not know gives the property (the export's extrinsic is a mask of wear slots); drew:
    the letters whose type the start drew (library.py draw_unknown), which wearing them there may have made known (do_wear.c)"""
    return bool(v and v['extrinsic']) and any(x['worn'] & v['extrinsic'] and (l in drew or not known_type(x, f['disco'])) for l, x in f['items'].items())


def hero_diff(sc, gid, t, b, inv=(), props=None, form=False, hid=None, conduct=None):
    """the built hero b against the real hero t, every field of the export; inv: the tracker's items, whose flags put the
    fields they doubt apart (doubts), as the record's unsettled steps are; props: the tracker's (its claims, p, and the
    properties it leaves unsure); form: the status line showed HD (polymorphed: hack.c weight_cap by the form, and no start
    is polymorphed); hid: the tracker's strength base and its bounds while gauntlets of power hide it; conduct: the
    tracker's counters, with those it holds open"""
    claims, maybe = (props or {}).get('p') or {}, (props or {}).get('unsure') or {}
    if '*' in maybe:  # after play no recording holds, a property not held and not shown since may have come
        maybe = {**maybe, **{n: None for n in set(t['prop']) | set(b['prop']) if n not in claims and n not in ((props or {}).get('since') or ())}}
    tmaybe = (props or {}).get('unsure_timed') or {}  # held for certain, whether a timeout runs too unsure
    mine = {i.get('l'): i for i in inv}
    drew = {l for l, i in mine.items() if i.get('drawn') is not None}
    for l, x in t['items'].items():
        if l != '$':
            item_diff(sc, gid, x, b['items'].get(l), t['disco'], 'item', mine.get(l))
    lo = hi = 0
    for l, y in b['items'].items():
        if l == '$':
            lo, hi = lo + (y['quan'] + 50) // 100, hi + (y['quan'] + 50) // 100
            continue
        a, z = weight_bounds(t['items'].get(l), y, mine.get(l), t['disco'])
        lo, hi = lo + a, hi + z
        if l not in t['items']:
            fs = doubts(mine.get(l))
            sc.add(f"{'item (unsure)' if 'present' in fs else 'item'}: extra", False, True, gid, f"{l} {y['text']}")
            quantity_rows(sc, gid, mine.get(l), 0, f"{l} {y['text']}")
    # encumbrance (hack.c calc_capacity): unsure where the doubts on the weights the start holds reach another level
    wc = capacity(b)
    part = 'polymorphed form' if form else 'settled' if wc is None or enc_level(lo, wc) == enc_level(hi, wc) else 'unsure or drawn weights'
    sc.add(f'enc: {part}', t.get('enc'), b.get('enc'), gid)
    # a container the tracker never listed, or listed only in part, holds what mkobj.c mkbox_cnts drew: its stacks apart
    full = {l for l, it in mine.items() if 'in' in it and not it.get('in_partial')}
    mine = list(b['bags'])
    for x in t['bags']:
        y = next((y for y in mine if y['otyp'] == x['otyp']), None)
        y = y or next((y for y in mine if OBJ.get(y['otyp'], {}).get('cls') == OBJ.get(x['otyp'], {}).get('cls')), None)
        if y is not None:
            mine.remove(y)
        item_diff(sc, gid, x, y, t['disco'], 'bag stack' if x['l'] in full else 'bag stack (partial list)')
    for y in mine:
        sc.add('bag stack: extra', False, True, gid, y['text'])
    own = lambda f: f.get('luck', 0) - (f.get('moon') == 4) + f.get('friday13', 0)  # Luck less the day's base
    sc.add('Luck', own(t), own(b), gid)
    for k in SCALARS + ('hp', 'hpmax', 'pw', 'pwmax', 'hero'):
        if k not in ('luck', 'moon', 'friday13', 'speed'):
            sc.add(k, t.get(k), b.get(k), gid)
    for i, name in enumerate(ATTR_NAMES):
        if i in t['attr'] and i in b['attr']:
            sc.add('attribute base', t['attr'][i][0], b['attr'][i][0], gid, name)
            sc.add('attribute shown', t['attr'][i][2], b['attr'][i][2], gid, name)
            v, bd = hid if hid and not i else (0, None)
            if bd:
                sc.add('attribute base: bounds hold', True, bd[0] <= t['attr'][i][0] <= bd[1], gid, f'{name} bounds={bd}')
            sc.add('attribute base: unsettled' if bd or v is None else 'attribute base: settled', t['attr'][i][0], b['attr'][i][0], gid, name)
    held = lambda v: bool(v and (v['intrinsic'] or v['extrinsic']))
    form = lambda v: bool(v and v['intrinsic'] & FROMFORM)
    for name in sorted(set(t['prop']) | set(b['prop']) | {p for p, src in claims.items() if 'form' in src and p in PROPS}):
        tv, bv = t['prop'].get(name), b['prop'].get(name)
        if held(tv) or held(bv):
            sc.add('property held', held(tv), held(bv), gid, name)
        # apart: what an item of a type the hero did not know gives or takes (the start draws the type, library.py draw_unknown);
        # no start is polymorphed (ph_build.c has no form line): where the form's bits (polyself.c set_uasmon) differ, the tracker's claim
        part = 'drawn' if drawn_prop(t, tv) or drawn_prop(b, bv, drew) else 'unsure' if name in maybe else 'settled'
        mine = name in claims if form(tv) != form(bv) or ('form' in claims.get(name, ()) and not held(bv)) else held(bv)
        if bv and not bv['extrinsic'] and bv['intrinsic'] & (FROMEXPER | FROMRACE) and not bv['intrinsic'] & ~(FROMEXPER | FROMRACE):
            mine = name in claims  # a level table's alone: ph_build grants the tables at the level (attrib.c adjabil), and cannot take away one a loss took (sit.c attrcurse)
        if held(tv) or held(bv) or mine:
            sc.add(f'property held: {part}', held(tv), mine, gid, name)
        if (tv and tv['timeout']) or (bv and bv['timeout']):  # the time left is drawn (library.py status_lines): that it runs is the check
            sc.add('property timed', bool(tv and tv['timeout']), bool(bv and bv['timeout']), gid, name)
            part = 'unsure' if part == 'settled' and name in tmaybe else part
            sc.add(f'property timed: {part}', bool(tv and tv['timeout']), bool(bv and bv['timeout']), gid, name)
        if tv and tv['timeout']:
            sc.add('property timeout (drawn)', tv['timeout'], bv['timeout'] if bv else None, gid, name)
    for name in sorted(set(t['spell']) | set(b['spell'])):
        sc.add('spell known', name in t['spell'], name in b['spell'], gid, name)
        if name in t['spell'] and name in b['spell']:
            sc.add('spell retention', t['spell'][name], b['spell'][name], gid, name)
    for name in sorted(set(t['skill']) | set(b['skill'])):
        sc.add('skill level', t['skill'].get(name), b['skill'].get(name), gid, name)
    for name in sorted(set(t['event']) | set(b['event'])):
        sc.add('progress flag', t['event'].get(name, 0), b['event'].get(name, 0), gid, name)
    # a counter the tracker holds open (it may have grown unseen) is a lower bound: the start has what it saw; one with
    # bounds holds a guess between them (a meal whose item no line showed)
    cd = conduct or {}
    dump = lambda k: DUMP_CONDUCT.get(library.CONDUCT.get(k), library.CONDUCT.get(k))
    opened = {dump(k) for k in cd.get('open') or ()}
    bounds = {dump(k): (lo - cd.get(k, 0), hi - cd.get(k, 0)) for k, (lo, hi) in (cd.get('bounds') or {}).items()}
    for name in sorted(set(t['conduct']) | set(b['conduct'])):
        tv, bv = t['conduct'].get(name, 0), b['conduct'].get(name, 0)
        lo, hi = bounds.get(name, (0, 0))
        sc.add('conduct', tv, bv, gid, name)
        if name in opened:
            sc.add('conduct: lower bound holds', True, tv >= bv + lo, gid, f'{name} truth={tv} built={bv} bounds={lo},{hi}')
        elif name in bounds:
            sc.add('conduct: bounds hold', True, bv + lo <= tv <= bv + hi, gid, f'{name} truth={tv} built={bv} bounds={lo},{hi}')
        else:
            sc.add('conduct: settled', tv, bv, gid, name)
    for what, ts, bs in (('achievement', t['achieve'], b['achieve']), ('unique killed', t['killed'], b['killed']),
                         ('genocided species', t['gen'], b['gen']), ('discovery', t['disco'], b['disco'])):
        for name in sorted(ts | bs, key=str):
            sc.add(what, name in ts, name in bs, gid, OBJ.get(name, {}).get('name', name) if what == 'discovery' else name)
    for o in sorted(set(t['called']) | set(b['called'])):
        sc.add('called type', t['called'].get(o), b['called'].get(o), gid, OBJ.get(o, {}).get('name', o))
    sc.add('pets', sorted(t['pet']), sorted(b['pet']), gid)
    sc.add('lycanthropy', t.get('lycn', ''), b.get('lycn', ''), gid)
    for k, n in t['unparsed'].items():
        sc.add(f'unparsed export line: {k}', n, None, gid)


def score_engine(d, out):
    """a ground-truth game: the tracker on its recording, a start built from the tracker's state every STEP turns, and
    each built hero against the real one at that moment (hero_diff): the tracker's state after the very screen the truth
    was taken at (run: a step for every key), the game waiting for a command on both sides"""
    traj, summ = run(d, out)
    gid = d.rsplit('/', 1)[-1]
    sc = Score()
    sc.add('games: tracked', True, traj is not None, gid, '' if traj else summ)
    if traj is None:
        return sc
    tr = truths(d + '/truth.txt.gz')
    it = trajectory.read(traj)
    head = next(it)
    at = {t: T for T, (t, _) in tr.items() if T % STEP == 0}
    known, last, rows = set(), None, []  # rows: (turn, the tracker's state when the truth of that turn was taken)
    for _, st in it:
        inv = st.get('inv')
        if inv is not None and inv is not last:
            last = inv
            known |= library.known_types(inv)
        known |= library.known_types([], st.get('disco'))
        if st['t'] in at:
            rows.append((at[st['t']], {**head, **st, 'known': sorted(known)}))
    os.makedirs(f'{out}/{gid}', exist_ok=True)
    with open(f'{out}/{gid}/manifest.tsv', 'w') as man:
        for T, rec in rows:
            name = f'{gid}_t{T}'
            open(f'{out}/{gid}/{name}.spec', 'w').write(library.spec(rec))
            man.write(f"{name}\t{library.options(rec)}\t{out}/{gid}/{name}.spec\t{library.ac_column(rec)}\n")
    res = subprocess.run([BUILD, f'{paths.PH}/build/dat', f'{out}/{gid}/manifest.tsv', f'{out}/{gid}'], capture_output=True,
                         text=True, env={**os.environ, 'BUILD_DUMP': f'{out}/{gid}'}).stdout
    built = {l.split('\t')[0]: l for l in res.splitlines()}
    for T, rec in rows:
        name = f'{gid}_t{T}'
        ok = os.path.exists(f'{out}/{gid}/{name}.truth') and '\trc=0\t' in built.get(name, '')
        sc.add('starts: built', True, ok, gid, built.get(name, 'no result')[-200:])
        if ok:
            t, b = parse_dump(tr[T][1]), parse_dump(open(f'{out}/{gid}/{name}.truth', errors='replace'))
            ri = rec.get('inv') or []
            hid = (rec.get('stats') or {}).get('st_raw') == 125 or library.attr_bonus(ri, rec.get('role'))[1]
            hero_diff(sc, f'{gid} t{T}', t, b, ri, rec.get('props'), (rec.get('stats') or {}).get('hd') is not None,
                      (rec.get('st_base'), rec.get('st_base_bounds')) if hid else None, rec.get('conduct'))
            # the record where the tracker holds it for certain, and where what the screen never told left it between bounds
            sc.add('align: unsettled' if rec.get('record_bounds') else 'align: settled', t.get('align'), b.get('align'), f'{gid} t{T}')
            if rec.get('record_bounds') and isinstance(t.get('align'), int) and isinstance(b.get('align'), int):
                lo, hi = rec['record_bounds']
                sc.add('align: bounds hold', True, lo <= t['align'] - (b['align'] - (rec.get('record') or 0)) <= hi, f'{gid} t{T}', f"truth={t['align']} bounds={lo},{hi}")
            sc.add('anger: unsettled' if rec.get('anger_bounds') else 'anger: settled', t.get('anger'), b.get('anger'), f'{gid} t{T}')
            if rec.get('anger_bounds') and isinstance(t.get('anger'), int) and isinstance(b.get('anger'), int):
                lo, hi = rec['anger_bounds']
                sc.add('anger: bounds hold', True, lo <= t['anger'] - (b['anger'] - (rec.get('anger') or 0)) <= hi, f'{gid} t{T}', f"truth={t['anger']} bounds={lo},{hi}")
            own = lambda f: f.get('luck', 0) - (f.get('moon') == 4) + f.get('friday13', 0)
            sc.add('Luck: unsettled' if rec.get('luck_bounds') else 'Luck: settled', own(t), own(b), f'{gid} t{T}')
            if rec.get('luck_bounds'):
                lo, hi = rec['luck_bounds']
                sc.add('Luck: bounds hold', True, lo <= own(t) - (own(b) - (rec.get('luck') or 0)) <= hi, f'{gid} t{T}', f'truth={own(t)} bounds={lo},{hi}')
            nb = rec.get('nutrition_bounds')
            sc.add('nutrition: unsettled' if nb else 'nutrition: settled', t.get('nutrition'), b.get('nutrition'), f'{gid} t{T}')
            if nb and isinstance(t.get('nutrition'), int) and isinstance(b.get('nutrition'), int):
                sc.add('nutrition: bounds hold', True, nb[0] <= t['nutrition'] - (b['nutrition'] - (rec.get('nutrition') or 0)) <= nb[1], f'{gid} t{T}', f"truth={t['nutrition']} bounds={nb[0]},{nb[1]}")
            mb = rec.get('moreluck_bounds')  # a luck item whose blessing or curse went unseen
            sc.add('moreluck: unsettled' if mb else 'moreluck: settled', t.get('moreluck'), b.get('moreluck'), f'{gid} t{T}')
            if mb and isinstance(t.get('moreluck'), int) and isinstance(b.get('moreluck'), int):
                sc.add('moreluck: bounds hold', True, mb[0] <= t['moreluck'] - (b['moreluck'] - (rec.get('moreluck') or 0)) <= mb[1], f'{gid} t{T}', f"truth={t['moreluck']} bounds={mb[0]},{mb[1]}")
            sc.add('prayer: drawn' if rec.get('prayer_drawn') else 'prayer: counted', t.get('prayer'), b.get('prayer'), f'{gid} t{T}')
            pb = rec.get('prayer_bounds')  # the timeout's bounds over the draws nothing showed (ledger.c PrayOp)
            if pb and isinstance(t.get('prayer'), int) and isinstance(b.get('prayer'), int):
                sc.add('prayer: bounds hold', True, pb[0] <= t['prayer'] - (b['prayer'] - (rec.get('prayer') or 0)) <= pb[1], f'{gid} t{T}',
                       f"truth={t['prayer']} bounds={pb[0]},{pb[1]}")
            if isinstance(t.get('align'), int) and isinstance(b.get('align'), int):
                sc.add('alignment record (band)', piety(t['align']), piety(b['align']), f'{gid} t{T}')
    return sc


def calibrate(dirs, out, K=20, fit=False):
    """the starts' draws (library.sample) against the engine games' truth, wherever the tracker held a value open, at the
    engine tier's points: per number, how often the truth fell in the middle 80% of K draws (80% when the draws are
    calibrated; ties split at random) and how often a draw or the tracker's own value hit it; per item doubt (a curse, a
    charge, a count), the draws' odds of the truth against the tracker's own value, and their reliability (outcomes the
    draws gave p came true p of the time). fit: instead, the odds the draws take where no rule of the game draws the value
    (library.py ODDS): how far the truth fell from the tracker's own value, per number, and how often an unseen event of
    each kind left the items as the tracker holds them"""
    off = collections.defaultdict(collections.Counter)
    kept = collections.defaultdict(lambda: [0, 0])
    BUC = {'blessed': 1, 'uncursed': 0, 'cursed': -1}
    num = collections.defaultdict(lambda: [0, 0, 0.0, 0, 0, 0])
    cat = collections.defaultdict(lambda: [0, 0.0, 0])
    rel = collections.defaultdict(lambda: [0, 0.0, 0])
    KIND = {0: 'blessed/cursed after a curse', 1: 'charges after an unseen use', 2: 'charges after an unseen use',
            3: 'count after an unseen use', 4: 'count after an unseen use'}

    def one(d):
        traj, _ = run(d, out)
        if traj is None:
            return
        tr = truths(d + '/truth.txt.gz')
        at = {t: T for T, (t, _) in tr.items() if T % STEP == 0}
        it = trajectory.read(traj)
        head = next(it)
        for _, st in it:
            if st.get('t') not in at:
                continue
            rec, T = {**head, **st}, at[st['t']]
            items = [x for x in rec.get('inv') or [] if x.get('ug')]
            bounds = {k: rec.get(k) for k in ('prayer_bounds', 'luck_bounds', 'record_bounds', 'anger_bounds', 'nutrition_bounds')}
            if not items and not any(bounds.values()):
                continue
            t = parse_dump(tr[T][1])
            own = t['luck'] - (t.get('moon') == 4) + t.get('friday13', 0) if isinstance(t.get('luck'), int) else None
            if fit:
                for key, bk, y in (('luck', 'luck_bounds', own), ('record', 'record_bounds', t.get('align')), ('anger', 'anger_bounds', t.get('anger')),
                                   ('nutrition', 'nutrition_bounds', t.get('nutrition'))):
                    if bounds[bk] and isinstance(y, int) and isinstance(rec.get(key), int):
                        off[key][y - rec[key]] += 1
                        off[f'{key}|{library.width_band(*bounds[bk])}'][y - rec[key]] += 1
                        off[f'{key}|{library.width_band(*bounds[bk])}|{library.edge(rec[key], *bounds[bk])}'][y - rec[key]] += 1
                ev = collections.defaultdict(list)
                for x in items:
                    for g in x['ug']:
                        ev[(g[0], g[1])].append(x)
                for (eid, kind), xs in ev.items():
                    if kind == 0:
                        continue
                    right = True
                    for x in xs:
                        ti = t['items'].get(x['l'])
                        if kind in (1, 2):
                            right &= ti is not None and library._charges(x) == ti['spe']
                        else:
                            right &= (ti['quan'] if ti else 0) == (x.get('q') or 1)
                    k = kept['charge' if kind in (1, 2) else 'use']
                    k[0] += 1; k[1] += right
                continue
            draws = [library.sample(rec, k) for k in range(K)]
            rng = random.Random(f'{d}|{T}')
            for name, key, bk, y in (('prayer timeout', 'prayer', 'prayer_bounds', t.get('prayer')), ('Luck', 'luck', 'luck_bounds', own),
                                     ('alignment record', 'record', 'record_bounds', t.get('align')),
                                     ("god's anger", 'anger', 'anger_bounds', t.get('anger')),
                                     ('nutrition', 'nutrition', 'nutrition_bounds', t.get('nutrition'))):
                if not bounds[bk] or not isinstance(y, int):
                    continue
                v = [dr[key] for dr in draws]
                lt, eq = sum(x < y for x in v), sum(x == y for x in v)
                u = (lt + rng.random() * eq) / K
                n = num[name]
                n[0] += 1; n[1] += 0.1 <= u <= 0.9; n[2] += eq / K; n[3] += rec.get(key) == y; n[4] += u < 0.1; n[5] += u > 0.9
            for x in items:
                ti = t['items'].get(x['l'])
                for kind in sorted({g[1] for g in x['ug']}):
                    if kind == 0 and x.get('buc') not in ('blessed', 'uncursed'):
                        continue  # a blessed/cursed state the hero never knew: unknowable, nothing held to draw from
                    if kind == 0:
                        get, y, mine = lambda r: BUC.get(r.get('buc')), ti and ti['buc'], BUC.get(x.get('buc'))
                    elif kind in (1, 2):
                        get, y, mine = library._charges, ti and ti['spe'], library._charges(x)
                    else:
                        get, y, mine = lambda r: r.get('q') or 1, ti['quan'] if ti else 0, x.get('q') or 1
                    vals = collections.Counter(next((get(r) for r in dr['inv'] if r.get('l') == x['l']), 0 if kind >= 3 else None) for dr in draws)
                    c = cat[KIND[kind]]
                    c[0] += 1; c[1] += vals.get(y, 0) / K; c[2] += mine == y
                    for val, m in vals.items():
                        r = rel[(KIND[kind], min(9, m * 10 // K))]
                        r[0] += 1; r[1] += m / K; r[2] += val == y

    with ThreadPoolExecutor(min(len(dirs), (os.cpu_count() or 8) - 4)) as ex:  # tracked in parallel first, then read in order
        list(ex.map(lambda d: run(d, out), dirs))
    for d in dirs:
        one(d)
    if fit:
        return {'offset': {k: {str(o): n for o, n in sorted(c.items())} for k, c in off.items()},
                'kept': {k: round(r / n, 4) for k, (n, r) in kept.items()}, 'events': {k: n for k, (n, _) in kept.items()},
                'games': len(dirs), 'tracker': track.version()}
    pc = lambda a, b: f'{100 * a / b:.1f}%' if b else '-'  # noqa: E731
    lines = [f'{len(dirs)} games, {K} draws a point, tracker {track.version()}', '',
             '| value | open points | truth in the draws\' middle 80% | below, above it | a draw hits it | the tracker\'s own value hits it |',
             '|---|---|---|---|---|---|']
    lines += [f'| {k} | {n[0]:,} | {pc(n[1], n[0])} | {pc(n[4], n[0])}, {pc(n[5], n[0])} | {pc(n[2], n[0])} | {pc(n[3], n[0])} |' for k, n in num.items()]
    lines += ['', '| item doubt | doubted items | the draws\' odds of the truth | the tracker\'s own value right |', '|---|---|---|---|']
    lines += [f'| {k} | {c[0]:,} | {pc(c[1], c[0])} | {pc(c[2], c[0])} |' for k, c in cat.items()]
    lines += ['', '| item doubt | odds given | outcomes | came true |', '|---|---|---|---|']
    lines += [f'| {k} | {pc(r[1], r[0])} | {r[0]:,} | {pc(r[2], r[0])} |' for (k, b), r in sorted(rel.items())]
    return '\n'.join(lines)


def table(sc):
    n_ = sc.n if isinstance(sc, Score) else sc
    rows = ['| field | compared | right | no value | wrong |', '|---|---|---|---|---|']
    for f in sorted(n_, key=lambda k: (k.split(':')[0] != 'games', k)):
        n, ok, un = n_[f]
        pct = lambda x: f'{100 * x / n:.1f}%' if n else '-'
        rows.append(f'| {f} | {n:,} | {pct(ok)} | {pct(un)} | {pct(n - ok - un)} |')
    return '\n'.join(rows)


# The README's status chart: one row per part of the hero, on the engine games held out from rule writing. The bar is what
# the screen lets anyone work out: exact (the screen settles the value), range (hidden, but the game's rules bound it) and
# unknowable (the hero never learned it, so the start draws it). The numbers are the tracker's: correct (its exact values that
# match the game) and covered (its ranges that hold the truth). docs/status.json keeps the numbers the chart and the tables
# are drawn from, so CI can check them without the games.
ITEM_FIELDS = ('present', 'quantity', 'type', 'blessed/cursed', 'enchantment', 'charges', 'recharged', 'erosion', 'erodeproof',
               'greased', 'worn/wielded', 'weight', 'rotten (food)')
KNOWS = ('hero has seen', 'hero knows blessed/cursed', 'hero knows enchantment/charges/contents', 'hero knows proofing')


def item_rows(F, fields):
    """the (exact, range, unknown) rows of these item fields: what the hero did not know, or a type the start drew, is
    unknown; the rows of items flagged unsure are ranges"""
    ex, rg, un = [], [], []
    for k in F:
        for pre, to in (('item: ', ex), ('item (unsure): ', rg)):
            if k.startswith(pre) and 'bounds hold' not in k and k[len(pre):].split(' (')[0] in fields:
                (un if '(hero does not know)' in k or '(type drawn)' in k or '(contents unknown)' in k else to).append(k)
    return ex, rg, un


def pair(f):
    return [f + ': settled'], [f + ': unsettled'], [], [f + ': bounds hold']


def both(f, g):
    return tuple(x + y for x, y in zip(pair(f), pair(g)))


# part: (exact rows, range rows, unknown rows, covered rows), the human games' rows, and whether its ranges are still to come
PARTS = (
    ('status line', lambda F: (['hp', 'hpmax', 'pw', 'pwmax', 'xl', 'exp', 'gold', 'turn', 'hunger', 'enc: settled'], [], [], []),
     ('hit points', 'max hit points', 'energy points', 'max energy points', 'experience level', 'gold', 'hunger status',
      'encumbrance', 'armour class', 'experience points: settled'), False),
    ('attributes', lambda F: (['attribute shown', 'attribute base: settled'], ['attribute base: unsettled'], [],
                              ['attribute base: bounds hold']), ('attribute shown', 'attribute base: settled'), False),
    ('inventory', lambda F: item_rows(F, ITEM_FIELDS) + (['item (unsure): quantity: bounds hold'],),
     ('item: present', 'item: type', 'item: quantity', 'item: blessed/cursed', 'item: enchantment', 'item: charges',
      'item: erosion', 'item: worn/wielded'), False),
    ('item knowledge', lambda F: (lambda e, r, u: (e + ['discovery', 'called type'], r, u, []))(*item_rows(F, KNOWS)), (), False),
    ('properties', lambda F: (['property held: settled', 'property timed: settled', 'lycanthropy', 'protection', 'spellprot'],
                              ['property held: unsure', 'property timed: unsure'], ['property held: drawn', 'property timed: drawn'], []),
     ('properties: settled',), False),
    ('spells and skills', lambda F: (['spell known', 'spell retention', 'skill level', 'slots'], [], [], []), (), False),
    ('Luck', lambda F: both('Luck', 'moreluck'), ('Luck (band): settled', 'extra luck: settled'), False),
    ('alignment', lambda F: both('align', 'anger'), ('alignment record (band): settled', 'god angry'), False),
    ('prayer timeout', lambda F: (['prayer: counted'], ['prayer: drawn'], [], ['prayer: bounds hold']), (), False),
    ('nutrition', lambda F: pair('nutrition'), (), False),
    ('conduct', lambda F: (['conduct: settled'], ['conduct: lower bound holds', 'conduct: bounds hold'], [],
                           ['conduct: lower bound holds', 'conduct: bounds hold']), ('wishes made: settled', 'genocided species: settled'), False),
    ('pets', lambda F: (['pets'], [], [], []), (), False),
)
UNTRACKED = 'the world (level maps, monsters, items on the floor, shops), story events and achievements, attribute exercise'
TARGET = {'correct': 99.5, 'covered': 99.0}


def rate(F, rows, given=False):
    v = [F[r] for r in rows if r in F and F[r][0]]
    n = sum(x[0] - (x[2] if given else 0) for x in v)
    return 100 * sum(x[1] for x in v) / n if n else None


def status_parts(st):
    E, H = st['engine'], st['human']
    out = []
    for part, rows, human, todo in PARTS:
        ex, rg, un, cov = rows(E)
        n = [sum(E[r][0] for r in x if r in E) for x in (ex, rg, un)]
        tot = sum(n) or 1
        out.append({'part': part, 'exact': 100 * n[0] / tot, 'range': 100 * n[1] / tot, 'unknown': 100 * n[2] / tot,
                    'correct': rate(E, ex), 'covered': rate(E, cov), 'todo': todo, 'human': rate(H, human, True)})
    return out


SPLITS = (': settled', ': unsettled', ': counted', ': drawn')  # a scalar checked again apart, by what the tracker held


def overall(F, human=False):
    """(correct, covered) over every field: what the hero could not know is left out of both, and a scalar checked apart
    by what the tracker held is counted there only"""
    tot = {'correct': [0, 0], 'covered': [0, 0]}
    for k, (n, ok, un) in F.items():
        if k.startswith('games') or k.startswith('starts') or k.endswith(': extra') or any(k + x in F for x in SPLITS):
            continue
        if 'bounds hold' in k or 'lower bound holds' in k:
            c = 'covered'
        elif k.endswith(': unsettled') or 'unsure' in k or 'drawn' in k or 'does not know' in k or 'polymorphed' in k or 'unknown' in k:
            continue
        else:
            c = 'correct'
        tot[c][0] += n - (un if human else 0); tot[c][1] += ok
    return [100 * ok / n if n else None for n, ok in (tot['correct'], tot['covered'])]


pct = lambda x: '–' if x is None else f'{int(x * 10) / 10:.1f}'


def status_svg(parts, games, total):
    """the chart, drawn as tracker/demo.py draws the README's clip: a terminal box of characters, a bar per part of exact (█),
    range (▒) and unknowable (░), its correct and covered numbers (red under target), and the overall ones"""
    W, CW, LH, BAR, C1, C2 = 126, 7.826, 19, 72, 103, 120  # cells across, cell width, row height (a gap between bars), bar width, number edges
    X = lambda c: f'{8 + c * CW:.1f}'  # noqa: E731
    Y = lambda r: f"{8 + r * LH + 13.5:.1f}"  # noqa: E731
    KIND = (('exact', '█', '#2da44e'), ('range', '▒', '#d4a72c'), ('unknowable', '░', '#7d8590'))
    rows = len(parts) + 4
    w, h = 16 + W * CW, 16 + (rows + 1) * LH
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}" '
           'font-family="DejaVu Sans Mono, Menlo, Consolas, ui-monospace, monospace" font-size="13" fill="#c8c8cf" xml:space="preserve">',
           f'<rect width="{w:.0f}" height="{h:.0f}" fill="#0b0b10"/>']
    title = f'Tracker on {games} held-out engine games'
    y0, y1, xl, xr, xt = 8 + LH / 2, 8 + (rows + 0.5) * LH, 8 + CW / 2, 8 + (W - 0.5) * CW, 8 + (len(title) + 4.5) * CW
    out.append(f'<path d="M{xt:.1f} {y0:.1f}H{xr:.1f}V{y1:.1f}H{xl:.1f}V{y0:.1f}H{8 + 1.5 * CW:.1f}" fill="none" stroke="#c8c8cf"/>')
    out.append(f'<text x="{X(3)}" y="{Y(0)}" font-weight="bold">{title}</text>')
    c = 21
    for name, ch, col in KIND:
        out.append(f'<text x="{X(c)}" y="{Y(1)}" fill="{col}">{ch}</text><text x="{X(c + 2)}" y="{Y(1)}" fill="#7d8590">{name}</text>')
        c += len(name) + 5
    out.append(f'<text x="{X(C1)}" y="{Y(1)}" fill="#7d8590" text-anchor="end">correct</text>'
               f'<text x="{X(C2)}" y="{Y(1)}" fill="#7d8590" text-anchor="end">covered</text>')

    def row(r, name, shares, correct, covered, todo=False):
        out.append(f'<text x="{X(2)}" y="{Y(r)}">{name}</text>')
        n = [int(BAR * x / 100) for x in shares]
        for i in sorted(range(3), key=lambda i: BAR * shares[i] / 100 - n[i], reverse=True)[:BAR - sum(n)] if sum(shares) else ():
            n[i] += 1  # largest remainders, so the bar is always BAR cells
        c = 21
        for k, (_, ch, col) in zip(n, KIND):
            if k:
                out.append(f'<text x="{X(c)}" y="{Y(r)}" fill="{col}" textLength="{k * CW:.1f}" lengthAdjust="spacingAndGlyphs">{ch * k}</text>')
            c += k
        for v, right, target in ((correct, C1, 'correct'), (covered, C2, 'covered')):
            low = todo and target == 'covered' or v is not None and v < TARGET[target]
            t = 'no range yet' if todo and target == 'covered' else pct(v)
            out.append(f'<text x="{X(right)}" y="{Y(r)}" text-anchor="end"{' fill="#e05555"' if low else ''}>{t}</text>')
    for i, p in enumerate(parts):
        row(2 + i, p['part'], [p[k if k != 'unknowable' else 'unknown'] for k, _, _ in KIND], p['correct'], p['covered'], p['todo'])
    out.append(f'<text x="{X(2)}" y="{Y(len(parts) + 3)}" font-weight="bold">overall</text>'
               f'<text x="{X(C1)}" y="{Y(len(parts) + 3)}" text-anchor="end" font-weight="bold">{pct(total[0])}</text>'
               f'<text x="{X(C2)}" y="{Y(len(parts) + 3)}" text-anchor="end" font-weight="bold">{pct(total[1])}</text>')
    return '\n'.join(out + ['</svg>']) + '\n'


def status_readme(st):
    hc, _ = overall(st['human'], True)
    return ("![status](docs/status.svg)\n\n"
            f"Per part of the hero: how much is exact, a range or unknowable, how often the exact values are **correct**, and how "
            f"often the ranges **cover** the true value, on {st['heldout_games']} engine games never used to write the tracker's "
            "rules, whose true state is known at every turn. What is unknowable is left out of both: no reader of the screen could "
            "know it, and a start state draws it as the game would. On "
            f"{st['human_games']} human games, {pct(hc)}% of what the tracker gives matches the end-of-game dump. Red is under "
            f"target ({TARGET['correct']:g}% correct, {TARGET['covered']:g}% covered). Details: `docs/validation.md`.")


def status_table(st):
    rows = ['| part | exact % | range % | unknowable % | correct % | covered % | human games right % |', '|---|---|---|---|---|---|---|']
    for p in status_parts(st):
        cov = 'no range yet' if p['todo'] else pct(p['covered'])
        rows.append(f"| {p['part']} | {pct(p['exact'])} | {pct(p['range'])} | {pct(p['unknown'])} | {pct(p['correct'])} | {cov} | "
                    f"{pct(p['human'])} |")
    return '\n'.join(rows)


def put_block(path, tag, text, write):
    doc = open(path).read()
    a, b = doc.index(f'<!-- {tag}: scoreboard.py --write -->') + len(f'<!-- {tag}: scoreboard.py --write -->'), doc.index(f'<!-- /{tag} -->')
    new = doc[:a] + '\n' + text + '\n' + doc[b:]
    if write:
        open(path, 'w').write(new)
    return new == doc


def status(write):
    """--write: docs/status.json from PHDATA's engine and sample results, then the chart and tables drawn from it; --check:
    whether the README's, docs/status.svg's and docs/validation.md's are the ones docs/status.json gives"""
    sj, sv = f'{paths.REPO}/docs/status.json', f'{paths.REPO}/docs/status.svg'
    if write:
        E = json.load(open(f'{paths.DATA}/scoreboard/engine.json'))
        H = json.load(open(f'{paths.DATA}/scoreboard/sample.json'))
        assert E['tracker'] == H['tracker'] and 'heldout' in E, 'measure both tiers with one tracker first'
        st = {'tracker': E['tracker'], 'heldout_games': E['heldout_games'], 'human_games': H['games'],
              'engine': E['heldout'], 'human': H['fields']}
        json.dump(st, open(sj, 'w'), indent=0, sort_keys=True)
    st = json.load(open(sj))
    svg = status_svg(status_parts(st), st['heldout_games'], overall(st['engine']))
    ok = os.path.exists(sv) and open(sv).read() == svg
    if write:
        open(sv, 'w').write(svg)
    fields = (f"By part, as the README's chart draws it:\n\n{status_table(st)}\n\n"
              f"Every field, engine games held out from rule writing ({st['heldout_games']}), tracker {st['tracker']}:\n\n"
              f"{table(st['engine'])}\n\nHuman games ({st['human_games']}), against their dumps:\n\n{table(st['human'])}")
    ok = put_block(f'{paths.REPO}/README.md', 'status', status_readme(st), write) and ok
    ok = put_block(f'{paths.REPO}/docs/validation.md', 'fields', fields, write) and ok
    if not write and not ok:
        sys.exit('README.md, docs/status.svg or docs/validation.md is not what docs/status.json gives; run scoreboard.py --write')


if __name__ == '__main__':
    args = sys.argv[1:]
    if paths.want_help():
        paths.usage(__file__, 0)
    if args and args[0] in ('--write', '--check'):
        status(args[0] == '--write')
        sys.exit()
    if args and args[0] == 'calibrate':  # calibrate dev|rules|wide|heldout [K]: the starts' draws against the truth
        rules = sorted(os.path.dirname(f) for f in glob.glob(f'{paths.DATA}/groundtruth_rules/*/truth.txt.gz'))
        sets = {'dev': [d for d in games('engine') if os.path.basename(d).startswith('g0000')], 'rules': rules[:100], 'wide': rules[100:400],
                'heldout': [d for d in games('engine') if not os.path.basename(d).startswith('g0000')]}
        subprocess.check_call(['make', '-s', '-C', paths.REPO])
        os.makedirs(f'{paths.DATA}/scoreboard/calibrate', exist_ok=True)
        if args[1] == 'fit':  # the odds library.py draws by, from the 400 rule games (never the held-out ones)
            odds = calibrate(rules, f'{paths.DATA}/scoreboard/calibrate', fit=True)
            json.dump(odds, open(f'{paths.REPO}/nethack/draw_odds.json', 'w'), indent=1)
            print(json.dumps({k: v for k, v in odds.items() if k != 'offset'}), {k: sum(c.values()) for k, c in odds['offset'].items()})
            sys.exit()
        print(calibrate(sets[args[1]], f'{paths.DATA}/scoreboard/calibrate', int(args[2]) if len(args) > 2 else 20))
        sys.exit()
    tier = args[0] if args and args[0] in TIERS else 'fixtures'
    out = f'{paths.DATA}/scoreboard/{tier}'
    if tier == 'engine':
        subprocess.check_call(['make', '-s', '-C', paths.REPO, 'engine'])
    if '--show' in args:
        f = args[args.index('--show') + 1]
        k = int(args[args.index('--show') + 2]) if len(args) > args.index('--show') + 2 else 20
        for row in json.load(open(f'{out}.json'))['bad'].get(f, [])[:k]:
            print(row)
        sys.exit()
    os.makedirs(out, exist_ok=True)
    dirs = games(tier)
    total, held = Score(), Score()  # held: the engine games no rule was written from (logs 1560-1699)
    fn = score_engine if tier == 'engine' else score_game
    with ThreadPoolExecutor(min(len(dirs), (os.cpu_count() or 8) - 4)) as ex:
        for d, s in zip(dirs, ex.map(lambda d: fn(d, out), dirs)):
            total.merge(s)
            if tier == 'engine' and not os.path.basename(d).startswith('g0000'):
                held.merge(s)
    print(f'{tier}: {len(dirs)} games, tracker {track.version()}')
    print(table(total))
    res = {'tracker': track.version(), 'games': len(dirs), 'fields': total.n, 'bad': total.bad, 'none': total.none}
    if tier == 'engine':
        res['heldout'], res['heldout_games'] = held.n, sum(not os.path.basename(d).startswith('g0000') for d in dirs)
    json.dump(res, open(f'{out}.json', 'w'))
