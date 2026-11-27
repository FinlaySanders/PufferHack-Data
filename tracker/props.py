"""Intrinsics and extrinsics: role/race level tables (attrib.c via catalog_meta), gain/loss and proof messages
(tracker/catalog.json, cat intrinsic), enlightenment windows, status-line conditions, and worn/wielded/carried items
(objects.c oc_oprop, artilist.h via tracker/objdata.json)."""
import functools
import json
import os
import re

from . import doname as D

_HERE = os.path.dirname(os.path.abspath(__file__))
_CACHE = {}

COND_PROP = {'Blind': 'blinded', 'Deaf': 'deaf', 'Conf': 'confusion', 'Stun': 'stunned', 'Hallu': 'halluc',
             'Stone': 'stoned', 'Slime': 'slimed', 'Strngl': 'strangled', 'FoodPois': 'sick', 'TermIll': 'sick',
             'Lev': 'levitation', 'Fly': 'flying'}
STATUS_PROPS = {'blinded', 'deaf', 'confusion', 'stunned', 'halluc', 'stoned', 'slimed', 'strangled', 'sick',
                'levitation', 'flying'}
# extrinsic slots that confer an item's oc_oprop (worn armor/accessories); artifacts also when wielded/carried
WORN_SLOTS = {'body', 'shield', 'helmet', 'gloves', 'boots', 'cloak', 'shirt', 'armor', 'left_ring', 'right_ring',
              'amulet'}


# intrinsic changes the catalogue does not carry as an 'intrinsic' effect (source line in nle-stock/src)
EXTRA_RULES = [
    (r'^You feel that eating the .+ was a bad idea\.$', [('aggravate_monster', True)]),       # eat.c:704
    (r'^Ulch - that .+ was tainted, you cannibal!', [('aggravate_monster', True)]),             # eat.c maybe_cannibal
    (r'^So this is how you repay loyalty\?$', [('aggravate_monster', True)]),                 # pray.c:1453
    (r'^You feel very self-conscious\.$', [('see_invis', True)]),                             # fountain.c:310-319
    (r'^You feel hidden!$', [('invis', True), ('see_invis', True)]),                           # eat.c:1003-1005
    (r'^You are slowing down\.$', [('fast', False)]),                                          # timeout.c:118-125
    (r'^Your limbs are getting oozy\.$', [('fast', False)]),                                   # timeout.c:340-343
]
EXTRA_RULES = [(re.compile(r), eff) for r, eff in EXTRA_RULES]
# role intrinsics set in u_init.c outside the attrib.c level tables
ROLE_OUTSIDE = {'Knight': ['jumping']}                                                         # u_init.c:709


def _form_name(title_part):
    """the polymorph form shown as the status title ('Vampire Lord', cut 'Master Mind Fla') -> monst.c name"""
    forms = D.objdata()['forms']
    t = title_part.strip().lower()
    if t in forms:
        return t
    c = [k for k in forms if k.startswith(t)] if len(t) >= 4 else []
    return c[0] if len(c) == 1 else None


def kits():
    if 'kits' not in _CACHE:
        _CACHE['kits'] = json.load(open(os.path.join(_HERE, 'kits.json')))
    return _CACHE['kits']


def meta():
    if 'meta' not in _CACHE:
        _CACHE['meta'] = json.load(open(os.path.join(_HERE, 'catalog_meta.json')))
    return _CACHE['meta']


@functools.lru_cache(maxsize=1 << 16)
def _hit(text):
    """the first rule a message matches: (extra effect, None, None), (None, catalog entry, match) or (None, None, None)"""
    for rx, eff in EXTRA_RULES:
        if rx.match(text):
            return eff, None, None
    for rx, e in catalog_rules():
        mm = rx.match(text)
        if mm:
            return None, e, mm
    return None, None, None


def _pname(p):
    return p.lower() if p else p


def catalog_rules():
    """compiled intrinsic-relevant catalog entries: (regex, entry)"""
    if 'rules' in _CACHE:
        return _CACHE['rules']
    cat = json.load(open(os.path.join(_HERE, 'catalog.json')))
    ops = {'intrinsic', 'intrinsic_map', 'has_property', 'intrinsics', 'extrinsic', 'timed', 'status', 'lycanthropy',
           'polyform', 'newman', 'intrinsic_or_timed', 'enlightenment_follows'}
    out = []
    for e in cat['entries']:
        if e.get('scope') not in ('message', 'prompt'):
            continue
        if (e.get('effect') or {}).get('op') not in ops:
            continue
        try:
            out.append((re.compile(e['regex']), e))
        except re.error:
            continue
    _CACHE['rules'] = out
    _CACHE['enl'] = (cat['enlightenment'], [(re.compile(p), kind, arg) for p, kind, arg in cat['enlightenment_patterns']])
    return out


def enl_map():
    catalog_rules()
    return _CACHE['enl']


_SPELL_ROW = re.compile(r'^(.+?)\s{2,}(\d+)\s+(\w+)\s+(\d+)%\s*(\S.*)?$')
_SKILL_ROW = re.compile(r'^\s*[*#]?\s*([a-z][a-z -]*?)\s+\[(Unskilled|Basic|Skilled|Expert|Master|Grand Master|Restricted)\]')


class Props:
    def __init__(self, tr):
        self.tr = tr
        self.intr = {}      # prop -> set of intrinsic sources: exper race outside proof enlight form
        self.timed = {}     # prop -> source (status | msg)
        self.status = {}    # strangled/sick/stoned/... from timed messages
        self.form = None
        self.lycanthropy = None
        self.spells = {}    # name -> t: turn last studied, retention: the menu's band, wt: turn that band first showed
        self.spells_doubt = None  # turn of an amnesia scroll (spell.c losespells) not yet followed by a spell menu
        self.skills = {}    # #enhance name -> level word, from the menu rows plus the advances since
        self.skill_adv = {} # advances of skills no menu row has shown (a missing session)
        self.skills_lost = 0  # levels lost since the last #enhance menu (attrib.c adjabil lose_weapon_skill takes back an
                              # advance without a message when no slot is free)
        self.xl = None
        self.xl_max = None
        self.changed = True
        self.last_rows = None
        self.evidence = []
        self.proof_worn = {}
        self._ext_ver = -1
        self._ext = {}

    # -- seeds
    def seed(self):
        """level-1 role and race intrinsics are silent (attrib.c adjabil); infravision for non-humans"""
        self.level(self.xl or 1, force=True)
        if self.tr.stats.get('turn', 1) <= 1:
            for p in ROLE_OUTSIDE.get(self.tr.hero.get('role'), ()):
                self._intr(p, 'outside', True, 'u_init')

    def _table(self):
        m = meta()
        v = self.tr.version or '3.6.6'
        tab = m.get('level_intrinsics_3.4.3' if v.startswith('3.4') else 'level_intrinsics_3.6.6', {})
        role, race = self.tr.hero.get('role'), self.tr.hero.get('race')
        return tab.get(role, []), tab.get(race, [])

    def level(self, xl, force=False):
        """attrib.c adjabil: a level gain grants the abilities of the levels in (old, new], a loss takes away those
        in (new, old]; abilities removed since (attrcurse, stoning, quantum mechanic) are not given back otherwise"""
        if xl is None:
            return
        if xl == self.xl and not force:
            return
        old = None if force else self.xl
        if old is not None and xl < old and (self.skills or self.skill_adv):
            self.skills_lost += old - xl
            self.changed = True
        self.xl = xl
        self.xl_max = max(self.xl_max or 0, xl)
        role_t, race_t = self._table()
        for src, t in (('exper', role_t), ('race', race_t)):
            for e in t:
                p, lv = _pname(e['prop']), e['level']
                if old is None:
                    gain, lose = lv <= xl, lv > xl
                else:
                    gain, lose = old < lv <= xl, xl < lv <= old
                if gain:
                    cur = self.intr.setdefault(p, set())
                    if src not in cur:
                        cur.add(src)
                        self.changed = True
                elif lose and src in self.intr.get(p, ()):
                    self.intr[p].discard(src)
                    if not self.intr[p]:
                        del self.intr[p]
                    self.changed = True

    def conditions(self, conds, st):
        want = {COND_PROP[c] for c in conds if c in COND_PROP}
        cur = {p for p, s in self.timed.items() if s == 'status'}
        if want != cur:
            for p in cur - want:
                del self.timed[p]
            for p in want - cur:
                self.timed[p] = 'status'
            self.changed = True
        form = None
        if st.get('hd') is not None:
            form = st.get('title', '').split(' the ', 1)[-1] if st.get('title') else 'polymorphed'
            form = _form_name(form) or form
        if form != self.form:
            self.form = form
            self.changed = True

    # -- messages
    def message(self, text, m):
        eff, e, mm = _hit(text)
        if eff is not None:
            for p, v in eff:
                self._intr(p, 'outside', v, 'extra')
            self.evidence.append({'f': self.tr.f, 'turn': self.tr.turn, 'id': 'extra:' + text[:40]})
            return True
        if e is not None:
            self._apply(e, mm, text)
            return True
        return False

    def _apply(self, e, mm, text):
        ef = e['effect']
        op = ef.get('op')
        if 'Hallu' in self.tr.stats.get('conds', []) and e['id'].endswith('_h') is False and op == 'intrinsic' \
                and e['cat'] == 'intrinsic' and e['event'] == 'intrinsic_gain' and e['id'].startswith('eat_'):
            pass
        if op == 'intrinsic':
            p = _pname(ef['prop'])
            self._intr(p, 'outside', ef.get('value', True), e['id'])
        elif op == 'intrinsic_map':
            w = None
            for g in mm.groups():
                if g and g.strip() in ef['map']:
                    w = g.strip()
            if w is None:
                for k in ef['map']:
                    if k in text:
                        w = k
            if w is not None:
                p = _pname(ef['map'][w])
                src = 'outside' if e['id'].startswith('pray') else 'exper'
                self._intr(p, src, ef.get('value', True), e['id'])
        elif op == 'intrinsics':
            for p in ef['props']:
                self._intr(_pname(p), 'outside', True, e['id'])
        elif op == 'has_property':
            p = _pname(ef['prop'])
            if self.tr.wizard and e['scope'] == 'prompt':
                return
            if not self.held(p):
                self._intr(p, 'proof', True, e['id'])
                if self._unid_worn():
                    # an unidentified worn item may be the source: holds while the equipment stays the same
                    self.proof_worn[p] = self._worn_sig()
        elif op == 'intrinsic_or_timed' and self._permanent_invis():
            self._intr(_pname(ef['prop']), 'outside', True, e['id'])
        elif op in ('timed', 'intrinsic_or_timed'):
            p = _pname(ef['prop'])
            if ef.get('value', True):
                self.timed[p] = 'msg'
            else:
                self.timed.pop(p, None)
            self.changed = True
        elif op == 'status':
            st = ef.get('status')
            if ef.get('value'):
                self.status[st] = self.tr.turn
            else:
                self.status.pop(st, None)
            self.changed = True
        elif op == 'lycanthropy':
            self.lycanthropy = ef.get('value')
            self.changed = True
        elif op == 'extrinsic':
            self.evidence.append({'f': self.tr.f, 'id': e['id'], 'prop': _pname(ef['prop']), 'value': ef.get('value')})
        elif op == 'enlightenment_follows':
            pass
        self.evidence.append({'f': self.tr.f, 'turn': self.tr.turn, 'id': e['id']})

    def _permanent_invis(self):
        """self_invis_message (potion.c:455): a wand of make invisible zapped at yourself (zap.c:2394) or a blessed
        potion (potion.c:744) give the intrinsic, anything else is timed"""
        s = self.tr.sel
        if s is None or s.get('n_after', 99) > 4:
            return False
        if s['verb'] == 'zap':
            return True
        if s['verb'] == 'drink':
            snap = (s.get('removed') or (None,))[0]
            it = snap if snap is not None else self.tr.inv.get(s.get('letter') or '')
            return bool(it and (it.get('d') or {}).get('buc') == 'blessed')
        return False

    def _intr(self, p, src, value, why):
        cur = self.intr.setdefault(p, set())
        if value:
            if src not in cur:
                cur.add(src)
                self.changed = True
        else:
            if cur:
                cur.difference_update({'outside', 'proof', 'enlight', 'exper', 'race'} if src == 'outside' else {src})
                self.changed = True
            if not cur:
                del self.intr[p]

    def _unid_worn(self):
        return any((set(it['w']) & WORN_SLOTS or 'weapon' in it['w']) and (it.get('d') is None
                   or D.obj_lookup(it['d']['base']) is None) for it in self.tr.inv.values())

    def _worn_sig(self):
        """what is worn or wielded: a proof (resisted ray, control prompt) holds only while this stays the same,
        since it may come from equipment whose identity is not known"""
        return frozenset((it['l'], tuple(it['w'])) for it in self.tr.inv.values() if it['w'])

    def held(self, p):
        return bool(self.intr.get(p)) or p in self.timed or p in self.extrinsics()

    # -- windows
    def enlightenment(self, w, tr):
        enl, pats = enl_map()
        found = []
        for x in w['items']:
            ln = (x.get('line') or x.get('text') or '').strip()
            if not ln.startswith(('You ', 'Your ')):
                continue
            p = _enl_line(ln, enl, pats)
            if p:
                found.append(p)
        unid = self._unid_worn()
        for p in found:
            if p in STATUS_PROPS:
                continue
            if not self.held(p):
                self._intr(p, 'enlight', True, 'enlightenment')
                if unid:
                    # an unidentified worn item may be the source: holds while the equipment stays the same
                    self.proof_worn[p] = self._worn_sig()
        if found:
            self.evidence.append({'f': tr.f, 'turn': tr.turn, 'id': 'enlightenment', 'props': found})

    def spells_window(self, w):
        shown = set()
        for x in w['items']:
            t = x.get('text') or ''
            m = _SPELL_ROW.match(t)
            if m:
                name, ret = m.group(1).strip(), (m.group(5) or '').strip()
                shown.add(name)
                s = self.spells.setdefault(name, {})
                if s.get('retention') != ret or 'wt' not in s:
                    s['wt'] = self.tr.turn
                    self.changed = True
                s.update(level=int(m.group(2)), school=m.group(3), fail=int(m.group(4)), retention=ret, f=self.tr.f)
        if shown and not w.get('npages'):
            # the whole list: a spell not in it is gone (3.4.3 losespells drops spells from the end of the list)
            for name in [n for n in self.spells if n not in shown]:
                del self.spells[name]
                self.changed = True
            if self.spells_doubt is not None:
                self.spells_doubt = None
                self.changed = True

    def spell_learned(self, name, study=True):
        """spell.c study_book: a new spell or a refreshed one is known for KEEN turns from now; 'quite well already'
        leaves the count alone (more than a tenth of KEEN left, 1000 turns in 3.4.3)"""
        s = self.spells.setdefault(name, {})
        s['learned_f'] = self.tr.f
        s['t' if study else 'well'] = self.tr.turn
        self.changed = True

    def spells_forgotten(self):
        if self.spells:
            self.spells_doubt = self.tr.turn
            self.changed = True

    SKILL_LEVELS = ('Restricted', 'Unskilled', 'Basic', 'Skilled', 'Expert', 'Master', 'Grand Master')

    def enhance_window(self, w):
        """#enhance rows (weapon.c enhance_weapon_skill): every skill the role can train, with its level"""
        for x in w['items']:
            t = x.get('text') or x.get('line') or ''
            m = _SKILL_ROW.match(t)
            if m:
                if self.skills.get(m.group(1)) != m.group(2):
                    self.skills[m.group(1)] = m.group(2)
                    self.changed = True
                if self.skill_adv.pop(m.group(1), None):
                    self.changed = True
        if self.skills_lost:
            self.skills_lost = 0
            self.changed = True

    def skill_advanced(self, name):
        cur = self.skills.get(name)
        if cur in self.SKILL_LEVELS[:-1]:
            self.skills[name] = self.SKILL_LEVELS[self.SKILL_LEVELS.index(cur) + 1]
        else:
            self.skill_adv[name] = self.skill_adv.get(name, 0) + 1
        self.changed = True

    # -- extrinsics from equipment
    def extrinsics(self):
        if self._ext_ver != self.tr.inv_ver:
            self._ext = extrinsics_of(self.tr.inv.values())
            self._ext_ver = self.tr.inv_ver
        return self._ext

    def rows_dict(self):
        sig = self._worn_sig() if self.proof_worn else None
        for p, lets in list(self.proof_worn.items()):
            if lets != sig:
                src = self.intr.get(p)
                if src is not None:
                    src.discard('proof')
                    src.discard('enlight')
                    if not src:
                        del self.intr[p]
                del self.proof_worn[p]
                self.changed = True
        cur = {}
        for p, s in self.intr.items():
            if s:
                cur[p] = sorted(s)
        for p, s in self.timed.items():
            cur.setdefault(p, []).append('timed' if s == 'msg' else 'status')
        for p, s in self.extrinsics().items():
            cur.setdefault(p, []).extend(s)
        if self.form:
            for p in D.objdata()['forms'].get(self.form, ()):
                if 'form' not in cur.setdefault(p, []):
                    cur[p].append('form')
        return cur

    def rows(self):
        out = {'p': self.rows_dict()}
        if self.status:
            out['status'] = dict(self.status)
        if self.form:
            out['form'] = self.form
        if self.lycanthropy:
            out['lycanthropy'] = True
        if self.spells:
            out['spells'] = {n: {k: v[k] for k in ('t', 'retention', 'wt', 'well') if k in v} for n, v in self.spells.items()}
        if self.spells_doubt is not None:
            out['spells_doubt'] = self.spells_doubt
        if self.skills:
            out['skills'] = dict(self.skills)
        if self.skill_adv:
            out['skill_adv'] = dict(self.skill_adv)
        if self.skills_lost:
            out['skills_lost'] = self.skills_lost
        if out == self.last_rows:
            return None
        self.last_rows = json.loads(json.dumps(out))
        return out


# Final Status / Current Status lines (cmd.c status section) for properties the status line also shows
STATUS_PHRASES = {'blind': 'blinded', 'temporarily blind': 'blinded', 'deaf': 'deaf', 'stunned': 'stunned',
                  'confused': 'confusion', 'hallucinating': 'halluc', 'levitating': 'levitation', 'flying': 'flying',
                  'turning to stone': 'stoned', 'turning into slime': 'slimed', 'being strangled': 'strangled',
                  'terminally sick from food poisoning': 'sick', 'terminally ill': 'sick'}
# enlightenment (cmd.c attributes_enlightenment) has a line for these; the others are never reported
def reported():
    enl, _ = enl_map()
    out = {_pname(v) for v in enl.values() if v.isupper() and '(' not in v}
    out.update(('see_invis', 'regeneration', 'aggravate_monster', 'conflict', 'halluc_res', 'half_phdam', 'half_spdam',
                'sleepy', 'hunger', 'fumbling', 'lifesaved'))
    out.discard('protection')  # reported only as a defense bonus from rings/divine protection (cmd.c 2847-2858)
    out.update(STATUS_PHRASES.values())
    return out


def _enl_line(ln, enl, pats):
    m = re.match(r'^You (?:are|were) (.+)\.$', ln)
    if m and m.group(1) in STATUS_PHRASES:
        return STATUS_PHRASES[m.group(1)]
    for rx, kind, arg in pats:
        m = rx.match(ln)
        if not m:
            continue
        if kind == 'prop':
            return _pname(arg) if not arg.startswith(('LUCK', 'PROTECTION(', 'INVIS(')) else None
        if kind == 'phrase':
            ph = m.group('p')
            p = enl.get(ph)
            if p is None:
                ph2 = re.sub(r'^(?:very |extremely )', '', ph)
                p = enl.get(ph2)
            if p is None:
                return None
            if p in ('VERY_FAST',):
                return 'fast'
            if p.startswith(('MC', 'LUCK', 'CROWNED', 'UMCONF', 'UDAMINC', 'UHITINC', 'INVIS(')):
                return None
            if p.startswith('PROTECTION('):
                return 'protection'
            return _pname(p)
        return None
    return None


def extrinsics_of(inv_rows):
    """props conferred by an inventory given as timeline rows ({l, t, w}, t possibly the 'id' true name): worn
    armor/accessories by objects.c oc_oprop, artifacts when wielded/worn or carried (artilist.h)"""
    o = D.objdata()
    out = {}
    for it in inv_rows:
        ws = set(it.get('w') or ())
        d = it.get('d') if not it.get('id') else None
        if d is None:
            t = it.get('id') or it.get('t')
            if not t:
                continue
            d = D.parse(t)
        art = o['arti'].get(d.get('named') or '') or o['arti'].get(d['base'])
        if art is not None:
            for p in art['carried']:
                out.setdefault(p, []).append('artifact:' + it['l'])
            if 'weapon' in ws or (ws & WORN_SLOTS):
                for p in art['wielded']:
                    out.setdefault(p, []).append('artifact:' + it['l'])
        if ws & WORN_SLOTS:
            x = D.obj_lookup(d['base'])
            if x is not None and x.get('prop') and x['name'] and D.singular(d['base']) in (
                    D.full_name(x), x['name'], 'pair of ' + x['name'], 'set of ' + x['name']):
                out.setdefault(x['prop'], []).append('item:' + it['l'])
                if x['name'] == 'alchemy smock':
                    out.setdefault('acid_res', []).append('item:' + it['l'])
    return out

