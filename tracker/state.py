"""Frame-to-state tracker: frames.Game (tracker/frames.py) -> player state over time (stats, inventory, intrinsics,
extrinsics, conduct evidence). notes/state.md, tracker/FORMAT.md.

    from tracker.state import track
    tl = track('/path/game.ttyrec.bz2', dumplog='/path/dumplog.txt')
    tl.rows[-1]; tl.summary
    python -m tracker.state FILE [--dumplog D] [--out OUT.jsonl.gz]
"""
import functools
import json
import os
import re
import sys
import time

from . import cops as C
from . import doname as D
from . import ident as I
from . import luck as LK
from . import piety as PI
from . import props as P
from .items import CLASS_HEADERS

INVLETS = '$abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ#'
LET52 = INVLETS[1:-1]
LETORD = {c: i for i, c in enumerate(INVLETS)}
EXCLUSIVE = ('weapon', 'swapweapon', 'quiver', 'left_ring', 'right_ring', 'amulet')
ROLE_NAMES = {'Archeologist': 'Archeologist', 'Barbarian': 'Barbarian', 'Caveman': 'Caveman', 'Cavewoman': 'Caveman',
              'Healer': 'Healer', 'Knight': 'Knight', 'Monk': 'Monk', 'Priest': 'Priest', 'Priestess': 'Priest',
              'Rogue': 'Rogue', 'Ranger': 'Ranger', 'Samurai': 'Samurai', 'Tourist': 'Tourist', 'Valkyrie': 'Valkyrie',
              'Wizard': 'Wizard'}
RACE_ADJ = {'human': 'human', 'elven': 'elf', 'dwarven': 'dwarf', 'dwarvish': 'dwarf', 'gnomish': 'gnome', 'orcish': 'orc'}
_WELCOME = re.compile(r'welcome to NetHack!  You are an? (?P<rest>.+)\.$')
_WELCOME_BACK = re.compile(r', the(?P<rest>.*?), welcome back to NetHack!')

# getobj verbs (invent.c getobj; the class lists of every caller): classes listed completely in the prompt brackets
VERB_CLASSES = {'drink': '!', 'zap': '/', 'read': '?+', 'eat': '%', 'wield': ')', 'drop': None, 'adjust': None,
                'name': None, 'throw': ')', 'dip into': '!'}
VERB_SINGLE_CLASS = {'drink': '!', 'zap': '/', 'wear': '[', 'take off': '[', 'quaff': '!', 'dip into': '!'}
DISPLAY_VERBS = {'wield', 'ready', 'put on', 'adjust', 'identify', 'rub', 'call', 'name'}
CANCEL = re.compile(r"^(?:Never mind\.|You don't have that object\.|That is a silly thing to .+\.|You mime .+\.|"
                    r"You cannot .+ that!|Not carrying anything\.|You don't have anything (?:else )?to .+\.)$")
_GETOBJ = re.compile(r'^What do you want to (?P<verb>.+?)\? \[(?P<list>[^\]]*)\](?: (?P<ans>[a-zA-Z$#\-]))?$')
_PRINV = re.compile(r"^(?:(?P<prefix>You have a little trouble lifting|You have much trouble lifting|"
                    r"You have a little trouble removing|You have much trouble removing|You find old loot:|You ready:|"
                    r"Moving:|Splitting:|Merging:|Swapping:|Splitting and merging:|Collecting|Endgame prerequisite:|"
                    r"You catch:|You steal: ) )?(?P<letter>[a-zA-Z$#]) - (?P<item>.+)\.$")
_COUNT = re.compile(r'^Count: (\d+)$')
_DO_WHAT = re.compile(r'^Do what with (.+)\?$')
_EMPTY_DO_WHAT = re.compile(r'^(.+?) is (?:now )?empty\.\s+Do what with it\?$')
_CONTENTS_OF = re.compile(r'^Contents of (.+?):?$')
_DISCO_LINE = re.compile(r'^\s*\*?\s*(.+?) \((.+)\)$')
_DIP_VERB = re.compile(r'^dip (.+) into$')
_FLOOR_OFFER = re.compile(r'^There (?:is|are) (.+) here; (eat|quaff|drink) (?:it|them|one)\?')
_SEL_COUNT = re.compile(r'^(?:the |your )?\d+ ')
_BARE = ('potion', 'scroll', 'wand', 'ring', 'spellbook', 'amulet', 'gem', 'stone')
# end of game (end.c): the disclosure questions, and the death messages before them; life saving undoes a death
_END_Q = re.compile(r'^Do you want (?:your possessions identified|to see what you had when you (?:died|quit)|'
                    r'to see your attributes|an account of creatures vanquished|to see your conduct|'
                    r'to see the dungeon overview)\?')
_END_MSG = re.compile(r'^You (?:die|turn to stone)\.\.\.$|^You die(?: from .+)?\.$|^\"In return for thy service, I grant thee the gift of Immortality!\"$|^You ascend to the status of Demigod(?:dess)?\.\.\.$')
_END_UNDO = re.compile(r'^(?:But wait\.\.\.|OK, so you don\'t die\.|You survived that attempt on your life\.)')
# messages that only start a new command: a selection made before them is over
_NEW_COMMAND = re.compile(r'^(?:# \S|You begin praying to |Are you sure you want to pray\?)')
_TIN_START = re.compile(r'^(?:It is not so easy to open this tin\.|Using .+ you try to open the tin\.|You easily open the '
                        r'tin\.|The tin opens like magic!|The tin seems easy to open\.|You bite right into the metal tin|'
                        r'You succeed in opening the tin\.|You cannot handle the tin properly)')
_EAT_START = re.compile(r"^(?:This .+ (?:is|tastes|smells|was) |This (?:satiates|food really hits|tastes just like|tripe ration)|"
                        r"My, this is an? |You (?:finish|stop) |Blecch!|Ulch|Yak - dog food|Mmm|Ecch - that must have been "
                        r"poisonous|You have a very bad case of stomach acid|You feel (?:very )?sick\.|You feel guilty|"
                        r"You cannibal|You're having a hard time|That .+ was |Your .+ is getting|You seem unaffected by the "
                        r"poison|Oops!  The food is cursed|Cannibalism|You feel that eating|You bite into|The world spins|"
                        r"You feel deathly sick|You feel rather (?:light headed|trippy)|Everything suddenly goes dark|"
                        r"You now have a lesser case of|You don't feel very well|You peck the eyeball|Delicious!|"
                        r"A little goes a long way|Ugh\.  Rotten egg|Core dumped|.+ -- core dumped|Eating that is instantly "
                        r"fatal|\(It must have died too long ago|It doesn't seem at all sickening|You turn to stone|"
                        r"You fall asleep|You hear sinister laughter|The corpse rots away completely)")


def expand_letters(s):
    """getobj bracket text '- a-cfA-C or ?*' -> (letters in order, hands allowed)"""
    s = s.replace(' or ?*', '').strip()
    hands = False
    if s.startswith('-'):
        hands, s = True, s[1:].strip()
    if s in ('*', ''):
        return [], hands
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if i + 2 < len(s) and s[i + 1] == '-' and c in LETORD and s[i + 2] in LETORD:
            a, b = LETORD[c], LETORD[s[i + 2]]
            out.extend(INVLETS[a:b + 1])
            i += 3
        else:
            if c in LETORD:
                out.append(c)
            i += 1
    return out, hands


class Item(dict):
    pass


class Tracker:
    @property
    def inv_changed(self):
        return self._inv_changed

    @inv_changed.setter
    def inv_changed(self, v):
        self._inv_changed = v
        if v:
            self.inv_ver += 1

    def __init__(self, version=None, interface=None, wizard=False):
        self.inv_ver = 0
        self._inv_changed = True
        self.version = version or '3.6.6'
        self.wizard = wizard
        self.msgs = None
        self.cur_msg = None
        self.interface = interface
        self.inv = {}
        self.last_full = None  # turn of the last complete inventory view (full listing, or a curses panel that is not cut)
        self.emit_ll = False  # rows carry 'll' = last_full (track(..., ll=True))
        self.hero = {}
        self.stats = {}
        self.turn = -1
        self.f = -1
        self.sel = None
        self.pending = []
        self.disco = {}
        self.disco_doubt = set()
        self.called = {}
        self.props = P.Props(self)
        self.conduct = {'wishes': 0, 'prayers': 0, 'ate': 0, 'read': 0, 'polyself': 0, 'genocides': 0,
                        'artifact_wishes': 0, 'engraved_elbereth': 0}
        self.log = []
        self.listing = None
        self.last_msgs = []
        self.ctx = {}
        self.inv_changed = True
        self.final_identified = None
        self.final_contents = None
        self.final_attributes = None
        self.luck_obs, self.luck_ctx = [], {}
        self.end_f = None
        self.n_msgs = 0
        self.lastinvnr = -1
        self.ever = set()
        self.recent_removed = {}
        self.stash = {}  # contents of containers that left the inventory, by doname.base_key: back on a pick-up

    # ------------------------------------------------------------ inventory primitives
    def _item(self, l, text, conf, cls=None, cut=False, quan=None):
        d = D.parse(text) if text is not None else None
        if cls is None and d is not None:
            cls = D.classify(d['base'])
        if cls is None and l == '$':
            cls = '$'
        it = Item(l=l, t=D.render(d) if d is not None else None, d=d, c=cls, q=d['quan'] if d else quan,
                  w=self._slots(d, cls), k=conf, f=self.f)
        if cut:
            it['cut'] = True
        return it

    def _slots(self, d, cls):
        if d is None or 'worn' not in d:
            return []
        out = []
        for w in d['worn']:
            if w == 'worn':
                if cls == '"':
                    w = 'amulet'
                elif cls == '(':
                    w = 'blindfold'
                else:
                    cats = {x.get('armcat') for x in D.types_for(d.get('base') or '')}
                    w = D.ARMCAT_SLOT.get(cats.pop(), 'armor') if len(cats) == 1 else 'armor'
            out.append(w)
        return out

    def set_item(self, it, why):
        l = it['l']
        old = self.inv.get(l)
        if old is None and l in LET52:
            if l not in self.ever and why not in ('kit', 'status'):
                self.lastinvnr = LET52.index(l)
            self.ever.add(l)
        self.recent_removed.pop(l, None)
        if old is not None and old.get('d') and it.get('d') and old['d']['base'] != it['d']['base'] and \
                why == 'prinv-identify':
            self._learn_rename(old, it)
        for w in it['w']:
            if w in EXCLUSIVE:
                for o in self.inv.values():
                    if o is not it and w in o['w'] and o['l'] != l:
                        o['w'] = [x for x in o['w'] if x != w]
                        self._resfx(o)
        if old is not None and old.get('qu') and why == 'prinv' and it.get('k') == 'line+':
            it['qu'] = 1
        if it.get('d') and _is_container(it['d']['base']):
            src = None
            if old is not None and old.get('in') is not None and old.get('d') and _is_container(old['d']['base']):
                src = old  # the same slot: a container named, called or identified keeps what is inside
            n = 0 if it['d'].get('empty') else it['d'].get('contains')
            if src is None and (old is None or old.get('in') is None):
                src = self._unstash(D.base_key(it['d']), n)
            if src is not None and it.get('in') is None:
                it['in'] = src['in']
                if src.get('in_partial') or (src is not old and n is not None and n != len(src['in'])):
                    it['in_partial'] = 1  # also a container back in the pack whose shown count is not the kept list's
            if n == 0 and it.get('f') == self.f and it.get('in'):
                # a name read just now that says 'empty' (objnam.c doname: cknown and nothing inside)
                it['in'] = []
                it.pop('in_partial', None)
            if n is not None:
                # the count the game shows (objnam.c doname, 3.6) against the list held when it showed
                it['in_seen'] = [n, len(it['in']) if it.get('in') is not None else None, self.turn]
            elif old is not None and old.get('in_seen'):
                it['in_seen'] = old['in_seen']
        self.inv[l] = it
        it['why'] = why
        self.inv_changed = True

    def _resfx(self, o):
        d = o.get('d')
        if d is None:
            return
        keep = []
        for x in d.get('sfx', ()):
            dd = {}
            D._suffix(dd, x)
            ws = dd.get('worn', [])
            if ws and not (set(self._slots(dd, o['c'])) & set(o['w'])):
                continue
            keep.append(x)
        d['sfx'] = keep
        if not keep:
            d.pop('sfx', None)
        d['worn'] = [w for w in d.get('worn', []) if w in ('worn', 'ball') or w in o['w']]
        o['t'] = D.render(d)

    def remove(self, l, why, n=None):
        """remove n (all if None) from slot l; returns a copy of the slot before the change"""
        it = self.inv.get(l)
        if it is None:
            return None
        snap = _copy(it)
        if n is not None and it.get('qu') and it.get('q') is not None and it['q'] <= n:
            self.set_quan(it, 1)  # count was a guess (random starting kit): keep the stack, count unknown
            it['why'] = why
        elif n is not None and it.get('q') is not None and it['q'] > n:
            self.set_quan(it, it['q'] - n)
            it['why'] = why
        else:
            del self.inv[l]
            snap['rwhy'] = why
            self.recent_removed[l] = snap
            if it.get('in') is not None and it.get('d'):
                self.stash.setdefault(D.base_key(it['d']), []).append({'in': it['in'], 'in_partial': it.get('in_partial'), 'into': None})
        self.inv_changed = True
        return snap

    def restore(self, snap, n, why):
        """undo removing n of snap's stack (a heuristic choice that later evidence contradicted)"""
        l = snap['l']
        it = self.inv.get(l)
        if it is not None and it.get('d') and snap.get('d') and D.key(it['d']) == D.key(snap['d']):
            self.set_quan(it, (it.get('q') or 0) + n)
        elif it is None:
            it = _copy(snap)
            self.set_quan(it, n if snap.get('q') is None else min(snap['q'], n))
            self.inv[l] = it
        it['why'] = why
        self.inv_changed = True

    def container_letter(self, text, empty=None):
        """inventory letter of a container named in a message ('your bag', 'the bag of holding'); None for one on
        the floor. empty: the prompt said it is empty (True) or offered to take things out (False)"""
        t = text.strip()
        mine = t.startswith(('your ', 'Your '))
        if t.startswith(('the ', 'your ', 'The ', 'Your ')):
            t = t.split(' ', 1)[1]
        hits, _ = self.find(t, xname=True)
        hits = [h for h in hits if self.inv[h].get('c') == '(']
        self.ctx['container_alts'] = (list(hits), self.f) if len(hits) > 1 and mine else None
        if len(hits) > 1 and mine:
            # several carried containers share the name: one whose name says 'empty' has no take-out menu
            def says_empty(h):
                return bool(self.inv[h]['d'].get('empty')) and not self.inv[h].get('in')
            if empty is False:
                hits = [h for h in hits if not says_empty(h)] or hits
            elif empty:
                hits = [h for h in hits if says_empty(h)] or [h for h in hits if not self.inv[h].get('in')] or hits
                return min(hits, key=lambda h: (len(self.inv[h].get('in') or []), self.inv[h]['d'].get('contains') or 0))
            return max(hits, key=lambda h: (len(self.inv[h].get('in') or []), self.inv[h]['d'].get('contains') or 0))
        if len(hits) == 1 or (hits and mine):
            return hits[0]
        if mine:
            cs = [l for l, it in self.inv.items() if it.get('d') and _is_container(it['d']['base'])]
            if len(cs) == 1:
                return cs[0]
        return None

    def container_ref(self, text, floor=False, empty=None):
        """container_letter, or the stash key of a container that was carried and now lies on the floor ('the X' in the
        what-to-do menu: floor first)"""
        t = text.strip()
        mine = t.startswith(('your ', 'Your '))
        if t.startswith(('the ', 'your ', 'The ', 'Your ')):
            t = t.split(' ', 1)[1]
        d = D.parse(t)
        k = D.base_key(d) if d.get('base') else None
        if not mine:
            # yname (objnam.c): 'the X' is never a carried one; one that was carried before has a kept list
            return k if self.stash.get(k) else None
        return self.container_letter(text, empty)

    def _cont(self, c):
        if isinstance(c, tuple):
            return (self.stash.get(c) or [None])[-1]  # of same-named ones, the one set down last
        return self.inv.get(c)

    def _unstash(self, k, n):
        """the kept list of a container coming back into the pack; n = the item count its name shows, if any"""
        es = self.stash.get(k)
        if not es:
            return None
        if n is None:
            e = es[-1]
        elif n == 0:
            e = next((x for x in reversed(es) if not x['in']), None)  # an empty one is not a full one emptied unseen
        else:
            e = min(reversed(es), key=lambda x: abs(len(x['in']) - n))
        if e is not None:
            es.remove(e)
            if not es:
                del self.stash[k]
        return e

    def contents_add(self, c, text):
        it = self._cont(c)
        if it is None:
            return
        lst = it.get('in')
        if lst is None:
            lst = it['in'] = []
            it['in_partial'] = 1
        d = D.parse(text)
        for j, x in enumerate(lst):
            xd = D.parse(x)
            if D.key(xd) == D.key(d):
                xd['quan'] = xd.get('quan', 1) + d.get('quan', 1)
                xd['base'] = D.makeplural(D.singular(xd['base']))
                lst[j] = D.render(xd)
                break
        else:
            lst.append(D.render(d))
        self.inv_changed = True

    def contents_remove(self, c, d):
        it = self._cont(c)
        if it is None or it.get('in') is None:
            return
        lst = it['in']
        for j, x in enumerate(lst):
            xd = D.parse(x)
            if D.base_key(xd) == D.base_key(d):
                q = xd.get('quan', 1) - d.get('quan', 1)
                if q <= 0:
                    del lst[j]
                else:
                    xd['quan'] = q
                    if q == 1:
                        xd['base'] = D.singular(xd['base'])
                    lst[j] = D.render(xd)
                self.inv_changed = True
                return True

    def predict_letter(self):
        """invent.c assigninvlet: the first free letter after lastinvnr, cyclic over a-zA-Z"""
        used = set(self.inv)
        i = self.lastinvnr
        for _ in range(52):
            i = (i + 1) % 52
            if LET52[i] not in used:
                return LET52[i]
        return None

    def set_quan(self, it, q):
        it['q'] = q
        d = it.get('d')
        if d is not None:
            if (d.get('quan', 1) == 1) != (q == 1):
                d['base'] = D.singular(d['base']) if q == 1 else _plural(D.singular(d['base']))
            d['quan'] = q
            it['t'] = D.render(d)
        self.inv_changed = True

    def find(self, text, cands=None, loose=True, xname=False):
        """letters whose item matches a doname/xname text (exact knowledge first, then type identity; xname texts
        carry no BUC/enchantment/count, so only the type is compared)"""
        d = D.parse(text)
        pool = [self.inv[c] for c in cands if c in self.inv] if cands else list(self.inv.values())
        if not xname:
            k = D.key(d)
            hit = [it['l'] for it in pool if it.get('d') is not None and D.key(it['d']) == k]
            if hit or not loose:
                return hit, d
        bk = D.base_key(d)
        hit = [it['l'] for it in pool if it.get('d') is not None and D.base_key(it['d']) == bk]
        if hit:
            return hit, d
        sb = D.singular(d['base'])
        hit = [it['l'] for it in pool if it.get('d') is not None and D.singular(it['d']['base']) == sb]
        if not hit and sb.split(' ')[-1] in _BARE:
            # picked up blind: the item shows only its class word ('potion') until sight returns and the appearance
            # is learned silently (invent.c learn_unseen_invent)
            w = sb.split(' ')[-1]
            hit = [it['l'] for it in pool if it.get('d') is not None and D.singular(it['d']['base']) == w]
        return hit, d

    def _pick(self, hits):
        if not hits:
            return None
        if self.sel is not None and self.sel.get('letter') in hits:
            return self.sel['letter']
        if self.sel is not None:
            hs = [h for h in hits if h in self.sel['cands']]
            if len(hs) == 1:
                return hs[0]
        return hits[0]

    def placeholder(self, l, cls, why):
        it = Item(l=l, t=None, d=None, c=cls, q=None, w=[], k='placeholder', f=self.f)
        self.set_item(it, why)

    # ------------------------------------------------------------ knowledge
    def _learn_rename(self, old, new):
        """an identification showed a new name at a letter (identify.c prinv): the old appearance is that type, when the
        type is one the appearance can be (letter reuse, polymorph and #adjust change the base too)"""
        ob, nb = D.singular(old['d']['base']), D.singular(new['d']['base'])
        if old.get('c') and new.get('c') and old['c'] != new['c']:
            return
        o = D.objdata()
        x = D.obj_lookup(nb)
        if ob in o['by_desc'] and x is not None and x in D.types_for(ob) and len(D.types_for(ob)) > 1 and \
                not old['d'].get('called'):
            self.disco[ob] = (nb, new['d'].get('called'))
            for it in self.inv.values():
                if it is old or it.get('d') is None:
                    continue
                if D.singular(it['d']['base']) == ob and not it['d'].get('called'):
                    self._rename(it, new['d']['base'], new['d'].get('called'))

    def _rename(self, it, base, called=None):
        d = it['d']
        plural = d.get('quan', 1) != 1
        old = D.singular(d['base'])
        if old.startswith(('pair of ', 'set of ')) and not base.startswith(('pair of ', 'set of ')):
            base = old.split(' of ', 1)[0] + ' of ' + base
        d['base'] = _plural(base) if plural else D.singular(base)
        if called:
            d['called'] = called
        it['t'] = D.render(d)
        it['k'] = 'renamed'
        self.inv_changed = True

    def learn_type(self, appearance, name, why):
        """the game identified an object type: every carried item with that appearance shows the name. Only a shuffled
        appearance that can be that type is learned (not a bare 'potion' seen blind, not a fixed appearance)"""
        ap = D.singular(appearance)
        if ap == D.singular(name):
            return
        ts = D.types_for(ap)
        x = D.obj_lookup(name)
        if len(ts) <= 1 or (x is not None and x not in ts):
            return
        self.disco[ap] = (name, None)
        for it in self.inv.values():
            if it.get('d') is not None and D.singular(it['d']['base']) == ap:
                it['d'].pop('called', None)
                self._rename(it, name)
                it['why'] = why

    def call_type(self, appearance, name):
        ap = D.singular(appearance)
        self.called[ap] = name
        for it in self.inv.values():
            if it.get('d') is not None and D.singular(it['d']['base']) == ap:
                it['d']['called'] = name
                it['t'] = D.render(it['d'])
                self.inv_changed = True

    # ------------------------------------------------------------ selection (getobj answer is not on screen)
    def _set_sel(self, verb, cands, f, ans=None):
        self.sel = {'verb': verb, 'cands': cands, 'f': f, 'letter': ans, 'n_after': 0, 'answered': None,
                    'turn': self.turn}
        if ans is None and len(cands) == 1:
            self.sel['letter'] = cands[0]
            self.sel['how'] = 'single'
        elif ans is not None:
            self.sel['how'] = 'echo'

    def resolve_sel_letter(self, l, how):
        if self.sel is None or self.sel.get('letter'):
            return
        self.sel['letter'], self.sel['how'] = l, how
        if self.sel['verb'] == 'throw':
            self.ctx['last_throw'], self.ctx['last_throw_f'] = l, self.f
        for p in list(self.pending):
            if p['sel'] is self.sel:
                self._apply_pending(p, l)

    def resolve_sel(self, text, how, xname=False):
        if self.sel is None or self.sel.get('letter'):
            return self.sel and self.sel.get('letter')
        hits, d = self.find(text, self.sel['cands'], xname=xname)
        if not hits:
            return None
        if len(hits) > 1:
            its = [self.inv[h] for h in hits]
            if _SEL_COUNT.match(text.strip()):
                eq = [it['l'] for it in its if it.get('q') == d['quan']]
                if len(eq) == 1:
                    hits = eq
            if len(hits) > 1 and self.ctx.get('resume') is not None and self.f - self.ctx['resume'] <= 2:
                pe = [it['l'] for it in its if (it.get('d') or {}).get('partly_eaten')]
                if pe:
                    hits = pe[:1]
            if len(hits) > 1:
                hits = [max(its, key=lambda it: it.get('q') or 0)['l']]
                how = how + '-tie'
        self.resolve_sel_letter(hits[0], how)
        return hits[0]

    def use_selected(self, why, n=1, verb=None):
        s = self.sel
        if s is None or (verb and s['verb'] != verb):
            self.log.append({'f': self.f, 'turn': self.turn, 'ev': 'use_unknown', 'why': why})
            return
        l = s.get('letter')
        if l:
            s['removed'] = (self.remove(l, why, n), n)
            return
        p = {'sel': s, 'n': n, 'why': why, 'f': self.f}
        self.pending.append(p)
        for c in s['cands']:
            it = self.inv.get(c)
            if it is not None:
                it['u'] = 1
        self.inv_changed = True

    def _apply_pending(self, p, l):
        self.pending.remove(p)
        p['sel']['removed'] = (self.remove(l, p['why'], p['n']), p['n'])
        for c in p['sel']['cands']:
            it = self.inv.get(c)
            if it is not None and c != l:
                it.pop('u', None)

    def _bracket_resync(self, verb, lets):
        """letters in a getobj prompt exist; for verbs that list a whole class, the class has exactly those letters"""
        cls_full = VERB_CLASSES.get(verb, '')
        single = VERB_SINGLE_CLASS.get(verb)
        if verb == 'eat' and self.stats.get('hd') is not None:
            cls_full = ''
        if verb == 'throw' and any(self.inv.get(l, {}).get('c') == '*' for l in lets):
            cls_full = ''  # slinging: gems and rocks are listed instead of weapons (dothrow.c bullets[])
        lset = set(lets)
        for l in lets:
            it = self.inv.get(l)
            if l == '$' and self.version.startswith('3.4'):
                continue
            if it is None:
                snap = self.recent_removed.get(l)
                if snap is not None and (single is None or snap.get('c') in (None, single)) and \
                        (not cls_full or snap.get('c') in (None,) or _verb_member(verb, snap, cls_full) is not False):
                    self.inv[l] = _copy(snap)
                    self.inv[l]['k'] = 'restored'
                    self.inv[l]['u'] = 1
                    self.inv[l]['why'] = 'prompt-restore:' + verb
                    del self.recent_removed[l]
                    self.inv_changed = True
                    continue
                self.placeholder(l, single, 'prompt:' + verb)
            elif cls_full and l != '$' and _verb_member(verb, it, cls_full) is False:
                self.placeholder(l, single, 'prompt-class:' + verb)
        if cls_full is None:
            for l in list(self.inv):
                if l not in lset and not (l == '$' and verb == 'adjust'):
                    if l == '$' and self.stats.get('gold', 0) > 0:
                        continue
                    self.remove(l, 'prompt-absent:' + verb)
        elif cls_full:
            for l, it in list(self.inv.items()):
                if l not in lset and l != '$' and _verb_member(verb, it, cls_full):
                    self.remove(l, 'prompt-absent:' + verb)
        self._pending_from_brackets(verb, lset, cls_full)
        # a use still unresolved at the next prompt of its verb: a throw whose hit/miss line was replaced (a kill, a
        # --More-- skipped) most likely threw what the last named throw did; anything else stays unknown ('u')
        for p in [p for p in self.pending if p['sel']['verb'] == verb]:
            last = self.ctx.get('last_throw')
            if verb == 'throw' and last is not None and last in p['sel']['cands'] and last in self.inv and \
                    p['f'] - self.ctx.get('last_throw_f', -10 ** 9) < 200:
                p['sel']['letter'], p['sel']['how'] = last, 'repeat'
                self._apply_pending(p, last)
                if last in self.inv:
                    self.inv[last]['u'] = 1
            elif p in self.pending:
                self.pending.remove(p)

    def _pending_from_brackets(self, verb, lset, cls_full):
        """an unresolved use-up whose candidate letter is gone from a later complete list resolves to that letter"""
        for p in list(self.pending):
            gone = [c for c in p['sel']['cands'] if c not in lset and (cls_full is None or
                    (cls_full and (self._cls_of(c, p) or '#') in cls_full))]
            if len(gone) == 1 and verb == p['sel']['verb']:
                self.pending.remove(p)
                for c in p['sel']['cands']:
                    it = self.inv.get(c)
                    if it is not None:
                        it.pop('u', None)

    def _cls_of(self, c, p):
        it = self.inv.get(c)
        return it['c'] if it is not None else VERB_SINGLE_CLASS.get(p['sel']['verb'])

    def _check_ac(self):
        w = self.ctx.get('ac_watch')
        if w is None:
            return
        ac = self.stats.get('ac')
        final = self.f - w['f'] > 3
        if ac is None or (ac == w['ac0'] and not final):
            return
        self.ctx.pop('ac_watch', None)
        if final:
            ac = w['ac0'] if self.stats.get('ac') is None else self.stats['ac']
        bonus = (w['ac0'] - ac) if w['on'] else (ac - w['ac0'])
        fits = []
        for c in w['cands']:
            it = self.inv.get(c)
            if it is None or it.get('d') is None or it.get('c') != '[':
                continue
            base = _armor_ac(it)
            d = it['d']
            ero = max(d.get('eros1', 0), d.get('eros2', 0))
            if 'spe' in d:
                if base is None or d['spe'] + base - min(ero, base) == bonus:
                    fits.append((c, None))
            elif base is not None:
                spe = bonus - base + min(ero, base)
                if -10 <= spe <= 15:
                    fits.append((c, spe))
            else:
                fits.append((c, None))
        if len(fits) != 1:
            return
        c, spe = fits[0]
        it = self.inv[c]
        if len(w['cands']) > 1:
            (_wear if w['on'] else _unwear)(self, c, live=False)
            if self.sel is not None and self.sel.get('verb') in ('wear', 'take off') and not self.sel.get('letter'):
                self.sel['letter'], self.sel['how'] = c, 'ac-change'
        if spe is not None:
            it['d']['spe'] = spe
            it['t'] = D.render(it['d'])
            it['k'] = 'ac-inferred'
            it.pop('u', None)
            self.inv_changed = True

    # ------------------------------------------------------------ event handlers
    def on_status(self, st):
        if st is None:
            return
        keep = self.stats
        for k in ('st', 'st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'align', 'hp', 'hpmax', 'pw', 'pwmax', 'ac', 'xl', 'exp',
                  'hd', 'turn', 'score', 'loc', 'depth', 'home', 'dungeon', 'gold', 'title'):
            if k in st:
                keep[k] = st[k]
        if 'score' in st:
            self.ctx['score_ok'] = st['score']
        elif 'score_edge' in st:
            sc = self._edge_score(st['score_edge'], st)
            if sc is None:
                keep.pop('score', None)
            else:
                keep['score'] = sc
        for grp in (('loc', 'depth', 'home', 'dungeon'), ('xl', 'exp', 'hd')):
            if any(k in st for k in grp):
                for k in grp:
                    if k not in st:
                        keep.pop(k, None)
        if st.get('depth') is not None and st.get('dungeon') == 'main':
            self.ctx['maxdepth'] = max(self.ctx.get('maxdepth', 1), st['depth'])
        keep['hunger'] = st.get('hunger')
        keep['enc'] = st.get('enc')
        keep['conds'] = list(st.get('conds', []))
        g = st.get('gold')
        if self.ctx.get('ended') is not None:
            g = None  # after death the gold goes to the Magic Memory Vault (end.c): the end state keeps it
        if g is not None and not self.version.startswith('3.4'):  # 3.4.3 gold is not an inventory object
            it = self.inv.get('$')
            if g > 0 and (it is None or it.get('q') != g):
                self.set_item(self._item('$', '%d gold piece%s' % (g, '' if g == 1 else 's'), 'status', '$'), 'status')
            elif g == 0 and it is not None:
                self.remove('$', 'status')
        if not self.hero.get('role') and st.get('title') and 'xl' in st:
            role = role_from_title(st['title'])
            if role:
                self.hero['role'] = role
                self.props.seed()
        if self.ctx.get('ended') is not None:
            return  # the end state is frozen at the first end message (disclosure windows cover the status lines)
        if 'xl' in st:
            self.props.level(st['xl'])
        self.props.conditions(st.get('conds', []), st)
        if self.ctx.get('ac_watch'):
            self._check_ac()

    def _edge_score(self, v, st):
        """status line 1 reaches the last column (tty writes CO-1 columns, wintty.c:2714), so S:<v> may be the first
        digits of a longer score. botl_score (botl.c) is at least 4 x experience points (exper.c more_experienced adds
        4 * exp to u.urexp) plus 50 per level below the deepest reached, and changes little between status updates:
        keep v when it is consistent with both, otherwise the score is unknown (never the stale value)"""
        lo = 4 * (st.get('exp') or 0) + 50 * (max(self.ctx.get('maxdepth', 1), st.get('depth') or 1) - 1)
        prev = self.ctx.get('score_ok')
        if v < lo:
            return None
        if prev is not None and (v < prev // 2 or len(str(v)) < len(str(prev))):
            return None
        self.ctx['score_ok'] = v
        return v

    def on_window(self, w):
        kind = w['kind']
        title = w.get('title') or ''
        items = [x for x in w['items'] if 'letter' in x]
        cont = self.ctx.get('win_cont')
        pg, npg = w.get('page'), w.get('npages')
        sub = False
        cont_pg = cont is not None and pg and npg and pg > 1 and pg in cont['start'] and npg == cont['npages'] and \
            self.f - cont['f'] <= 3 and (not title or title == cont['title'] or kind in ('text', 'inventory', 'menu', 'other'))
        if cont_pg:
            # a later page continues the previous one (tty prints the menu title on page 1 only, wintty.c
            # process_menu_window; on a curses text page the frame layer takes the first line for a title): it keeps
            # that menu's kind, and rows before its first class header keep that page's class. The same holds for a
            # later page drawn again (a selection toggled on it) or gone back to
            own = title
            kind, title, sub = cont['kind'], cont['title'], cont['sub']
            cls = cont['start'][pg]
            fixed = [{'line': own}] if kind == 'attributes' and own and own != title else []  # a line, not a title
            for x in w['items']:
                if 'header' in x:
                    cls = x['cls']
                if 'letter' in x and not x.get('cls') and cls:
                    x = dict(x, cls=cls)
                fixed.append(x)
            items = [x for x in fixed if 'letter' in x]
            w = dict(w, items=fixed, kind=kind, title=title)
        elif kind == 'inventory' and not title:
            sub = self._candidate_list(items)
        if title.startswith(('What type of object', 'What kind of object')):
            self.ctx['type_inventory'] = w.get('f_last', self.f)  # the `I` class menu: the next list is one class
        if npg:
            last = None
            for x in w['items']:
                if x.get('cls'):
                    last = x['cls']
            start = cont['start'] if cont_pg else {}
            start[(pg or 1) + 1] = last or start.get(pg or 1)
            self.ctx['win_cont'] = {'page': pg or 1, 'npages': npg, 'title': title, 'kind': kind, 'sub': sub,
                                    'start': start, 'f': w.get('f_last', self.f)}
        if self.ctx.get('ended') is not None:
            self._end_window(w, kind, items)
            return
        if kind in ('container', 'menu') and title and title.endswith('?') and 'Do what with ' in title:
            # the what-to-do menu of a container (pickup.c use_container): 'your X' is carried, 'the X' is on the floor
            mm = _DO_WHAT.match(title) or _EMPTY_DO_WHAT.match(title)
            if mm:
                c = self.container_ref(mm.group(1), floor=True, empty=not title.startswith('Do what with '))
                cc = self.ctx.get('container')
                if cc is None or cc[0] != c or len(cc) < 3 or not 0 <= self.f - cc[1] <= 10:
                    self.ctx['container'] = (c, self.f, self.f)
                else:
                    self.ctx['container'] = (c, self.f, cc[2])
                if c is not None and ' is ' in title and self._cont(c).get('in') != []:
                    self._cont(c)['in'] = []
                    self._cont(c).pop('in_partial', None)
                    self.inv_changed = True
        if kind == 'take_out':
            self._take_out(w, title, items)
        if kind in ('inventory', 'select', 'identify', 'drop', 'put_in', 'menu'):
            inv_items = [x for x in items if x.get('cls') and x['cls'] != '-' and x['letter'] != '-']
            if kind == 'inventory' and not title and inv_items and not sub:
                self._listing(w, inv_items)
            elif kind == 'inventory' and inv_items:
                for x in inv_items:
                    self._upsert_listed(x, 'menu:getobj')  # a getobj '?' candidates menu shows a subset
            elif inv_items and kind != 'menu':
                for x in inv_items:
                    self._upsert_listed(x, 'menu:' + kind)
                if kind == 'drop':
                    self.ctx['drop_sel'] = [x['letter'] for x in inv_items if x.get('sel')]
        elif kind == 'contents':
            mm = _CONTENTS_OF.match(title)
            c = self.container_letter(D.strip_article(mm.group(1))) if mm else None
            cc = self.ctx.get('container')
            if cc is not None and self.f - cc[1] < 10 and (c is None or isinstance(cc[0], tuple)):
                c = cc[0]
            if c is not None and self._cont(c) is not None:
                it = self._cont(c)
                lst = [D.strip_article((x.get('line') or x.get('text') or '').strip()) for x in w['items'][1:]
                       if (x.get('line') or x.get('text') or '').strip() and 'header' not in x]
                if w.get('page') in (None, 1):
                    it['in'] = lst
                else:
                    it.setdefault('in', []).extend(lst)
                it.pop('in_partial', None)
                self.inv_changed = True
        elif kind == 'attributes':
            self.props.enlightenment(w, self)
            LK.window(self, w)
        elif kind == 'spells':
            self.props.spells_window(w)
        elif kind == 'enhance':
            self.props.enhance_window(w)
        elif kind == 'discoveries':
            self._discoveries(w)

    def _take_out(self, w, title, items):
        """the take-out menus of a carried container show what is inside (pickup.c menu_loot): the type menu names every
        class inside; the item menu lists every item of the chosen types, or everything when no type menu came first
        (query_category skips it for a single class). A bless/curse filter makes the list a subset."""
        cc = self.ctx.get('container')
        if cc is None or cc[0] is None or self._cont(cc[0]) is None or not 0 <= self.f - cc[1] <= 10:
            return
        c, opened = cc[0], cc[2] if len(cc) > 2 else cc[1]
        v = self.ctx.get('take_view')
        if v is None or v['open'] != opened:
            v = self.ctx['take_view'] = {'open': opened, 'typed': False, 'types': None, 'pages': {}}
        alts = self.ctx.get('container_alts')
        if alts is not None and c in alts[0] and 0 <= self.f - alts[1] <= 10:
            c = self._pick_container([h for h in alts[0] if h in self.inv], c, title, items, w, v)
        self.ctx['container'] = (c, self.f, opened)  # the menu stays up while the player picks
        it = self._cont(c)
        if 'type of objects' in title:
            names = [x.get('text') for x in items]
            sel = [x.get('text') for x in items if x.get('sel')]
            v['typed'], v['pages'] = True, {}
            if not sel or any(t not in CLASS_HEADERS and t not in ('All types', 'Auto-select every item') for t in sel):
                v['types'] = None
            elif any(t not in CLASS_HEADERS for t in sel):
                v['types'] = 'all'
            else:
                v['types'] = {CLASS_HEADERS[t] for t in sel}
            inside = {CLASS_HEADERS[t] for t in names if t in CLASS_HEADERS}
            if inside and not w.get('npages') and it.get('in'):
                keep = [x for x in it['in'] if _text_cls(x) is None or _text_cls(x) in inside]
                if len(keep) != len(it['in']):
                    it['in'] = keep
                    self.inv_changed = True
            return
        pg, npg = w.get('page') or 1, w.get('npages') or 1
        v['pages'][pg] = [(x.get('cls'), D.strip_article((x.get('text') or '').strip())) for x in items
                          if (x.get('text') or '').strip()]
        listed = [e for k in sorted(v['pages']) for e in v['pages'][k]]
        types = v['types'] if v['typed'] else 'all'
        old = it.get('in')
        if len(v['pages']) == npg and types is not None:
            if types == 'all':
                new = [t for _, t in listed]
                it.pop('in_partial', None)
            else:
                new = [x for x in old or [] if _text_cls(x) not in types] + [t for cl, t in listed if cl in types]
                if old is None:
                    it['in_partial'] = 1
        else:
            have = {D.base_key(D.parse(x)) for x in old or []}
            new = list(old or []) + [t for _, t in listed if D.base_key(D.parse(t)) not in have]
            if old is None:
                it['in_partial'] = 1
        if new != old:
            it['in'] = new
            self.inv_changed = True

    def _pick_container(self, cands, cur, title, items, w, v):
        """of several carried containers a prompt could mean, the one a take-out menu fits best: first by the item count
        in its name (the whole list has exactly that many, part of it at most), then by its kept list; a container
        never seen inside sits halfway"""
        types = 'type of objects' in title
        if types:
            inside = {CLASS_HEADERS[x.get('text')] for x in items if x.get('text') in CLASS_HEADERS}
        else:
            pages = {k: [t for _, t in e] for k, e in v['pages'].items()}
            pages[w.get('page') or 1] = [D.strip_article(x['text'].strip()) for x in items if (x.get('text') or '').strip()]
            keys = [D.base_key(D.parse(t)) for k in sorted(pages) for t in pages[k]]
            whole = len(pages) == (w.get('npages') or 1) and (not v['typed'] or v['types'] == 'all')

        def score(h):
            it = self.inv[h]
            n = 0 if it['d'].get('empty') else it['d'].get('contains')
            inn = it.get('in')
            if types:
                b = {_text_cls(x) for x in inn or []} - {None}
                return (n != 0, 0.5 if inn is None else len(inside & b) / max(len(inside | b), 1))
            ok = n is None or (len(keys) == n if whole else len(keys) <= n)
            have = {D.base_key(D.parse(x)) for x in inn or []}
            return (ok, 0.5 if inn is None else sum(k in have for k in keys) / max(len(keys), 1))
        best = max(cands, key=score, default=cur)
        return best if cur not in cands or score(best) > score(cur) else cur

    def _candidate_list(self, items):
        """an untitled inventory window right after a getobj prompt whose letters it stays within is that prompt's '?'
        candidate list (a subset), not a full listing; so is the class list after the `I` menu"""
        lets = {x['letter'] for x in items if x['letter'] != '-'}
        if self.sel is not None and self.sel.get('n_after', 9) == 0 and self.f - self.sel['f'] <= 3:
            # '?' lists the prompt's candidates; '*' lists the whole inventory (invent.c getobj): a full listing.
            # With no candidates ('[*]'), '?' lists the excluded items instead (altlets): a subset
            return not self.sel['cands'] or lets <= set(self.sel['cands']) | {'$'}
        ti = self.ctx.get('type_inventory')
        if ti is not None and self.f - ti <= 3:
            return True
        if any(_in_use(x['text']) for x in items) and all(x.get('cut') or _in_use(x['text']) for x in items) and any(
                l not in lets and not it['w'] for l, it in self.inv.items() if l != '$'):
            return True  # '[', '=', '"', '(' show only what is worn or in use (invent.c doprarm/doprring/doprtool)
        g = self.ctx.get('getobj')
        if g is None or self.f - g['f'] > 3 or g['n'] != self.n_msgs:
            return False  # a message since the prompt: it was answered, and this window is something else
        return bool(lets) and lets <= g['lets'] | {'$'}

    def _end_window(self, w, kind, items):
        """end-of-game disclosure (end.c disclose): the identified inventory, what each carried container holds and the
        final attributes are kept apart in the summary; they never change the tracked state"""
        if kind == 'inventory':
            self.final_identified = (self.final_identified or []) + [{'letter': x['letter'], 'text': x['text']}
                                                                    for x in items if x.get('cls')]
        elif kind == 'contents':
            lst = [D.strip_article((x.get('line') or x.get('text') or '').strip()) for x in w['items'][1:]
                   if (x.get('line') or x.get('text') or '').strip() and 'header' not in x]
            fc = self.final_contents = self.final_contents or []
            if w.get('page') in (None, 1) or not fc:
                fc.append({'title': w.get('title') or '', 'in': lst})
            else:
                fc[-1]['in'].extend(lst)
        elif kind == 'attributes':
            LK.window(self, w, final=True)
            enl, pats = P.enl_map()
            for x in w['items']:
                ln = (x.get('line') or x.get('text') or '').strip()
                p = P._enl_line(ln, enl, pats) if ln.startswith(('You ', 'Your ')) else None
                if p:
                    fa = self.final_attributes = self.final_attributes or []
                    if p not in fa:
                        fa.append(p)

    def _upsert_listed(self, x, why):
        if x['letter'] not in LETORD:  # a menu choice ('* - (list everything)'), not an inventory letter
            return
        old = self.inv.get(x['letter'])
        if not x.get('cut'):
            self.set_item(self._item(x['letter'], x['text'], 'seen', x.get('cls')), why)
            return
        raw = x['text'].rstrip()
        if old is not None and old.get('t') and old['t'].startswith(raw):
            old['k'] = 'seen'
            old['f'] = self.f
            old.pop('u', None)
            return
        text, sfx_known = D.complete_cut(raw, old.get('d') if old is not None else None)
        it = self._item(x['letter'], text, 'seen-cut', x.get('cls'), True)
        if old is not None and old.get('d') and it.get('d') and '(' not in raw and not sfx_known and \
                old['d'].get('sfx') and D.singular(old['d']['base']) == D.singular(it['d']['base']):
            # the suffix was cut off: keep the worn state the stack had (perm_invent rows carry no other marker)
            it['d']['sfx'] = list(old['d']['sfx'])
            it['d']['worn'] = list(old['d'].get('worn', []))
            it['w'] = list(old['w'])
            it['t'] = D.render(it['d'])
        self.set_item(it, why)

    def _listing(self, w, inv_items):
        """a full inventory listing ('i'): every listed item is exact; with all pages seen, other letters are gone"""
        for x in inv_items:
            self._upsert_listed(x, 'listing')
        np_, pg = w.get('npages'), w.get('page')
        lst = self.listing
        if lst is None or lst['f_end'] < self.f - 2 or (pg or 1) == 1:
            lst = self.listing = {'pages': set(), 'lets': set(), 'f_end': self.f}
        lst['pages'].add(pg or 1)
        lst['lets'].update(x['letter'] for x in inv_items)
        lst['f_end'] = w.get('f_last', self.f)
        if not np_ or len(lst['pages']) >= np_:
            if self.ctx.get('type_inventory') is not None and self.f - self.ctx['type_inventory'] < 4:
                return
            for l in list(self.inv):
                if l not in lst['lets'] and l != '$':
                    self.remove(l, 'listing-absent')
            self.pending = []
            for it in self.inv.values():
                it.pop('u', None)
            self.last_full = self.turn

    def on_panel(self, p):
        """curses perm_invent: the whole inventory in display order, entries cut at the panel width; when full, items
        past the last row are missing (cursinvt.c:86-87)"""
        items = [x for x in p['items'] if 'letter' in x]
        if self.ctx.get('ended') is not None or not items:
            return  # no entries: the end-of-game windows have replaced the panel (an empty pack reads 'Not carrying anything')
        shown = set()
        last_cls = None
        order = []
        for x in items:
            self._upsert_listed(x, 'panel')
            shown.add(x['letter'])
            if x.get('cls') and x['cls'] != last_cls:
                order.append(x['cls'])
                last_cls = x['cls']
        if not p.get('full'):
            for l in list(self.inv):
                if l not in shown:
                    self.remove(l, 'panel-absent')
            self.pending = []
            self.last_full = self.turn
        else:
            done = set(order[:-1])
            for l, it in list(self.inv.items()):
                if l not in shown and it.get('c') in done:
                    self.remove(l, 'panel-absent')
        for it in self.inv.values():
            if it['l'] in shown:
                it.pop('u', None)

    def _discoveries(self, w):
        for x in w['items']:
            ln = x.get('line') or ''
            m = _DISCO_LINE.match(ln)
            if m:
                name, ap = m.group(1), m.group(2)
                self.disco.setdefault(D.singular(ap), (name, None))

    def on_message(self, m, nxt):
        t = m['text']
        self.cur_msg = m
        self.n_msgs += 1
        if _END_UNDO.match(t):
            self.ctx.pop('ended', None)  # life saved (end.c:1171), or wizard mode declined to die
        elif _END_Q.match(t) or _END_MSG.match(t):
            if self.ctx.get('ended') is None:
                self.ctx['ended'] = self.f
                self.end_f = self.f
            return 'end'
        if self.ctx.get('ended') is not None:
            return 'ended'
        if self.ctx.get('ac_watch'):
            self._check_ac()
        fo = self.ctx.get('floor_offer')
        if fo is not None and fo[3] is not m:
            self._floor_answer(t)
        if self.sel is not None:
            self.sel['n_after'] += 1
            if self.sel['n_after'] == 1 and self.sel.get('answered') is None:
                self.sel['answered'] = not CANCEL.match(t)
                if not self.sel['answered']:
                    self.sel = None
                else:
                    wl = self.ctx.get('wear_last')
                    if wl is not None and wl[0] == self.sel['verb']:
                        wl[3] = True
                    self._after_answer(m)
            elif _NEW_COMMAND.match(t):
                self.sel['stale'] = True  # another command began: no later message belongs to this selection
        LK.observe(self, t)
        PI.observe(self, t)
        if t == 'In what direction?' and (self.sel is None or self.sel['n_after'] > 1):
            q = [it['l'] for it in self.inv.values() if 'quiver' in it['w']]
            self.sel = {'verb': 'fire', 'cands': q, 'f': self.f, 'letter': q[0] if len(q) == 1 else None,
                        'n_after': 0, 'answered': True, 'turn': self.turn, 'how': 'quiver', 'confirmed': False}
            return 'fire'
        tag = None
        if self.sel is not None and I.check(self, t):
            tag = 'ident'
        if m.get('prompt') or t.endswith(']') or _GETOBJ.match(t):
            if self._prompt(m, t):
                return 'prompt'
        h = HANDLERS.get(_first(t))
        if h:
            for rx, fn in h:
                mm = rx.match(t)
                if mm:
                    fn(self, mm, m)
                    return getattr(fn, '__name__', 'handler')
        for fn, mm in _any_hit(t):
            fn(self, mm, m)
            return getattr(fn, '__name__', 'handler')
        cid = C.apply(self, t)
        if cid:
            return 'cat:' + cid
        if self.props.message(t, m):
            return 'props'
        return tag

    def _floor_answer(self, t):
        """'There is X here; eat it?' (eat.c floorfood): the answer is not shown; the eat prompt follows a 'n', the meal
        follows a 'y'"""
        fo = self.ctx.pop('floor_offer')
        if fo[1] != 'eat':
            return
        g = _GETOBJ.match(t)
        if g and g.group('verb') == 'eat':
            return
        if _TIN_START.match(t):
            self.ctx['tin'] = {'letter': None, 'floor': True, 'f': self.f}
        elif _EAT_START.match(t):
            self.conduct['ate'] += 1

    def _prompt(self, m, t):
        g = _GETOBJ.match(t)
        if g:
            verb = g.group('verb')
            lets, hands = expand_letters(g.group('list'))
            self.ctx['getobj'] = {'f': self.f, 'lets': set(lets), 'verb': verb, 'n': self.n_msgs}
            dip = _DIP_VERB.match(verb)
            if dip:
                # dodip (potion.c): the object dipped is named in the second prompt; the potion dipped into is the
                # answer to it, never shown
                obj_l = None
                if self.sel is not None and self.sel['verb'] == 'dip':
                    obj_l = self.sel.get('letter') or self.resolve_sel(dip.group(1), 'dip-prompt')
                self._bracket_resync('dip into', lets)
                self._set_sel('dip into', lets, self.f, g.group('ans'))
                self.sel['dip_obj'] = obj_l
                self.sel['dip_text'] = dip.group(1)
                return True
            if verb.startswith('rub on the stone'):
                verb = 'rub on the stone'
            self._close_sel()
            if verb not in ('write on',):
                self._bracket_resync(verb, lets)
            self._wear_diff(verb, lets)
            self._set_sel(verb, lets, self.f, g.group('ans'))
            if verb in ('wear', 'take off'):
                self.ctx['ac_at_prompt'] = self.stats.get('ac')
            return True
        if t.startswith('What type of object') or t.startswith('What kind of object'):
            self.ctx['type_inventory'] = self.f
        mm = _FLOOR_OFFER.match(t)
        if mm:
            self.ctx['floor_offer'] = (self.f, mm.group(2), mm.group(1), self.cur_msg)
            return True
        return False

    def _wear_diff(self, verb, lets):
        """a wear/put on prompt omits worn items, take off/remove lists only worn ones: candidates that left the list
        since the last such prompt changed worn state (the answer letter is not on screen, topl.c:526-529)"""
        last = self.ctx.get('wear_last')
        if verb in ('wear', 'take off'):
            if last is not None and last[0] == verb and self.f - last[2] < 5000:
                gone = [c for c in last[1] if c not in lets and c in self.inv]
                if len(gone) == 1 and last[3] and not (set(self.inv[gone[0]]['w']) and verb == 'wear'):
                    (_wear if verb in ('wear', 'put on') else _unwear)(self, gone[0], live=False)
                    self.inv[gone[0]]['k'] = 'inferred'
            self.ctx['wear_last'] = [verb, list(lets), self.f, False]

    def _close_sel(self):
        self.sel = None

    def _after_answer(self, m):
        s = self.sel
        v = s['verb']
        if v == 'drink':
            self.use_selected('quaff', 1, 'drink')
        elif v == 'eat':
            if _TIN_START.match(m['text']):
                # a tin is used up only once opened and eaten or discarded (eat.c consume_tin use_up_tin)
                tins = [c for c in s['cands'] if c in self.inv and (self.inv[c].get('d') or {}).get('base', '')
                        .split(' ')[0] in ('tin', 'tins')]
                l = s.get('letter') if s.get('letter') in tins else (tins[0] if len(tins) == 1 else None)
                self.ctx['tin'] = {'letter': l, 'floor': False, 'f': self.f, 'cands': tins}
                return
            self.use_selected('eat', 1, 'eat')
            if not m['text'].startswith('You resume your meal'):
                self.conduct['ate'] += 1  # a resumed meal is not counted again (eat.c doeat, before uconduct.food++)
        elif v == 'throw':
            if s.get('letter') is None:
                c = [x for x in s['cands'] if x != '$']
                if len(c) == 1:
                    s['letter'], s['how'] = c[0], 'single-nongold'
                else:
                    m2 = [x for x in c if x in self.inv and _missile(self.inv[x])]
                    if len(m2) == 1:
                        s['letter'], s['how'] = m2[0], 'missile-type'
            self.use_selected('throw', 1, 'throw')
        elif v == 'wear':
            s['wear_cands'] = list(s['cands'])

    def tin_done(self, eaten):
        """the opened tin is used up (eat.c use_up_tin); eaten breaks the food conduct (eating_conducts)"""
        tn = self.ctx.pop('tin', None)
        if eaten:
            self.conduct['ate'] += 1
        if tn is None or tn['floor']:
            return
        if tn['letter'] is not None:
            self.remove(tn['letter'], 'tin', 1)
        else:
            for c in tn.get('cands') or ():
                if c in self.inv:
                    self.inv[c]['u'] = 1
            self.inv_changed = True

    # ------------------------------------------------------------ snapshot
    def inv_rows(self):
        out = []
        for l in sorted(self.inv, key=lambda c: LETORD.get(c, 99)):
            it = self.inv[l]
            r = {'l': l, 't': it['t'], 'c': it['c'], 'q': it['q'], 'w': it['w'], 'k': it['k']}
            if it.get('u'):
                r['u'] = 1
            if it.get('qu'):
                r['qu'] = 1
            if it.get('in') is not None:
                r['in'] = list(it['in'])
                n = (it.get('d') or {}).get('contains')
                if it.get('in_partial') or (n is not None and n != len(it['in'])):
                    r['in_partial'] = 1
            if it.get('in_seen'):
                r['in_seen'] = list(it['in_seen'])
            if it.get('in') and self.stash:
                # a container put inside this one: its own contents, by position in 'in'
                nest, used = {}, []
                for j, x in enumerate(it['in']):
                    xd = D.parse(x)
                    k = D.base_key(xd) if xd.get('base') and _is_container(xd['base']) else None
                    if not xd.get('contains'):
                        continue  # its name in the list says empty, or nothing about what is inside
                    es = [e for e in self.stash.get(k) or [] if e['in'] and e.get('into') == l and not any(e is u for u in used)]
                    st = min(es, key=lambda e: abs(len(e['in']) - xd['contains']), default=None)
                    if st is not None:
                        used.append(st)
                        nest[j] = list(st['in'])
                if nest:
                    r['nest'] = nest
            if it.get('cut'):
                r['cut'] = 1
            out.append(r)
        return out


_MISSILE = re.compile(r'\b(?:dagger|dart|shuriken|throwing star|boomerang|spear|javelin|arrow|bolt|ya|knife|'
                      r'stiletto|athame|scalpel|flint stone|rock|luckstone|loadstone|touchstone|gem|stone|'
                      r'throwing spear|crude dagger|runed dagger|bamboo arrow|crude arrow|runed arrow|dwarvish spear|'
                      r'stout spear|crude spear|runed spear)s?\b')


def _missile(it):
    d = it.get('d')
    return d is not None and bool(_MISSILE.search(D.singular(d['base'])))


def _in_use(text):
    d = D.parse(text)
    return bool(d.get('worn')) or d.get('lit') or any(x in ('in use', 'attached to you', 'chained to you')
                                                     for x in d.get('sfx', ()))


def _is_weptool(it):
    """tool wielded as a weapon (pick-axe, grappling hook, unicorn horn: objects.c oc_skill != P_NONE); None when the
    display does not tell"""
    d = it.get('d')
    if d is None:
        return None
    ts = D.types_for(d['base'])
    if not ts:
        return None
    w = {bool(x['cls'] == '(' and x.get('skill')) for x in ts}
    return w.pop() if len(w) == 1 else None


def _verb_member(verb, it, cls_full):
    """does the item belong to the classes a getobj verb lists completely? wield lists weapons and weapon-tools
    (wield.c wield_objs, invent.c:1531-1532); None when unknown"""
    c = it.get('c')
    if not c:
        return None
    if c in cls_full:
        return True
    if verb == 'wield' and c == '(':
        return _is_weptool(it)
    return False


def _plural(base):
    return D.makeplural(base)


def _first(t):
    i = t.find(' ')
    return t[:i] if i > 0 else t


# ---------------------------------------------------------------- message handlers

_ADJUST = ('Moving:', 'Splitting:', 'Merging:', 'Swapping:', 'Splitting and merging:', 'Collecting')


def h_prinv(tr, mm, m):
    l, text, prefix = mm.group('letter'), mm.group('item'), mm.group('prefix')
    if l == '$':
        return
    it = tr._item(l, text, 'line')
    s = tr.sel
    if prefix in _ADJUST:
        _adjust(tr, prefix, l, it, m)
        return
    if not prefix:
        # a thrown object picked back up returns to its letter: the newest unresolved throw from that letter is it
        for p in reversed(tr.pending):
            if p['sel']['verb'] in ('throw', 'fire') and l in p['sel']['cands'] and l in tr.inv:
                o = tr.inv[l]
                if o.get('d') is not None and D.base_key(o['d']) == D.base_key(it['d']):
                    p['sel']['letter'], p['sel']['how'] = l, 'picked-back'
                    tr._apply_pending(p, l)
                    break
    old = tr.inv.get(l)
    if s is not None and s['verb'] == 'dip into' and s['n_after'] <= 3 and not prefix and \
            (s.get('dip_obj') in (None, l)) and old is not None and old.get('d') is not None and \
            D.base_key(old['d']) != D.base_key(it['d']):
        # dipped into polymorph (potion.c:1986-1987): the object changed type, the potion is used up and known
        tr.set_item(it, 'poly-dip')
        _dip_used(tr, lambda c: any(x['name'] == 'polymorph' for x in D.types_for(c['d']['base'])) if c.get('d')
                  else True, 'potion of polymorph')
        return
    cc = tr.ctx.get('container')
    if cc is not None and cc[0] is not None and tr.f - cc[1] <= 6 and not prefix:
        if tr.contents_remove(cc[0], it['d']):
            tr.ctx['container'] = (cc[0], tr.f) + tuple(cc[2:])  # the next item taken out prints a few frames on
    identifying = tr.ctx.get('identify') is not None and tr.f - tr.ctx['identify'] <= 3
    by_prompt = s is not None and s['verb'] in DISPLAY_VERBS and s['n_after'] <= 2 and not s.get('displayed')
    display = prefix == 'You ready:' or by_prompt or identifying or _weapon_pair(tr, m, it)
    if by_prompt:
        s['displayed'] = True
        if not s.get('letter'):
            s['letter'] = l
            s['how'] = 'prinv'
    if old is not None and old.get('d') is not None and not display:
        same = D.key(old['d']) == D.key(it['d'])
        if same:
            ow, nw = set(old['w']), set(it['w'])
            if 'weapon' in nw:
                pass  # a pick-up merged into the wielded stack prints no suffix (objnam.c:1186): this shows the stack
            elif old.get('q') is not None:
                if not nw and ow:
                    # pick-up merged into a worn/wielded stack prints no suffix (objnam.c mrg_to_wielded)
                    it['d']['sfx'] = list(old['d'].get('sfx', []))
                    it['d']['worn'] = list(old['d'].get('worn', []))
                    it['w'] = list(old['w'])
                # quiver and alternate-weapon suffixes are printed on a merge (objnam.c:1207, 1213; addinv merges
                # into the quiver first, invent.c:908): the line shows the count picked up
                tr.set_quan(it, old['q'] + it['q'])
                it['k'] = 'line+'
                if old.get('u'):
                    it['u'] = 1
    tr.set_item(it, 'prinv-identify' if identifying else 'prinv')
    tr.ctx['identify'] = tr.f if identifying else tr.ctx.get('identify')


def _adjust(tr, prefix, l, it, m):
    """#adjust (invent.c doorganize): the line shows the stack now at l; the source letter is not shown. Moving: the
    stack left its letter; Swapping: the stack at l went to the source letter; Splitting: the source keeps the rest
    (an incompatible stack at l is bumped and printed next with 'Moving:'); Splitting and merging: part of the
    source joined the stack at l; Collecting / Merging: l itself, compatible stacks merged into it"""
    old = tr.inv.get(l)
    n = it.get('q') or 1
    bumped = tr.ctx.pop('adjust_bumped', None)
    if prefix == 'Moving:' and bumped is not None and tr.f - bumped[2] <= 1:
        tr.set_item(it, 'adjust')  # the incompatible stack that sat at the split's destination, now at a free letter
        return

    def match(c, exact):
        o = tr.inv.get(c)
        if o is None or o.get('d') is None or it.get('d') is None:
            return False
        return (D.key(o['d']) == D.key(it['d'])) if exact else (D.base_key(o['d']) == D.base_key(it['d']))
    others = [c for c in tr.inv if c != l and c != '$']
    src = None
    for exact in (True, False):
        if prefix in ('Moving:', 'Swapping:'):
            hs = [c for c in others if match(c, exact) and tr.inv[c].get('q') == n] or \
                [c for c in others if match(c, exact)]
        elif prefix == 'Splitting:':
            hs = [c for c in others if match(c, exact) and (tr.inv[c].get('q') or 0) > n]
        elif prefix == 'Splitting and merging:':
            k = n - ((old or {}).get('q') or 0)
            hs = [c for c in others if match(c, exact) and (tr.inv[c].get('q') or 0) > k]
        else:
            hs = []
        if len(hs) == 1:
            src = hs[0]
            break
        if len(hs) > 1:
            break
    if prefix == 'Moving:' and src is not None:
        tr.remove(src, 'adjust-move')
        tr.recent_removed.pop(src, None)
    elif prefix == 'Swapping:' and src is not None and old is not None:
        o = _copy(old)
        o['l'] = src
        tr.inv[src] = o
        o['why'] = 'adjust-swap'
    elif prefix == 'Swapping:' and old is not None:
        old['u'] = 1  # the displaced stack went to the source letter, which is not known
    elif prefix == 'Splitting:' and src is not None:
        tr.set_quan(tr.inv[src], tr.inv[src]['q'] - n)
        if old is not None:
            tr.ctx['adjust_bumped'] = (l, _copy(old), tr.f)
    elif prefix == 'Splitting and merging:' and src is not None:
        tr.set_quan(tr.inv[src], tr.inv[src]['q'] - (n - ((old or {}).get('q') or 0)))
    elif prefix == 'Merging:':
        for c in others:
            if match(c, True):
                tr.remove(c, 'adjust-merge')
                tr.recent_removed.pop(c, None)
    if src is None and prefix in ('Moving:', 'Swapping:', 'Splitting:', 'Splitting and merging:'):
        it['u'] = 1
    tr.set_item(it, 'adjust')


def _dip_used(tr, can_be, name=None):
    """the potion dipped into is used up (potion.c dodip 'poof'); can_be(item) narrows the candidates"""
    s = tr.sel
    if s is None or s['verb'] != 'dip into' or s.get('dip_used'):
        return None
    s['dip_used'] = True
    l = s.get('letter')
    if l is None:
        hs = [c for c in s['cands'] if c in tr.inv and can_be(tr.inv[c])]
        if len(hs) == 1:
            l = hs[0]
            tr.resolve_sel_letter(l, 'dip-outcome')
    if l is not None and name is not None and l in tr.inv and tr.inv[l].get('d') is not None:
        tr.learn_type(tr.inv[l]['d']['base'], name, 'dip')
    tr.use_selected('dip', 1, 'dip into')
    return l


_WEPSFX = re.compile(r'\((?:weapon in |wielded|alternate weapon|tethered weapon|at the ready|in quiver)')


def _weapon_pair(tr, m, it):
    """')' (doprwep) and 'x' (doswapweapon) print the wielded and the alternate weapon stacks together; a lone
    pick-up merging into a wielded stack prints only the count picked up"""
    if not it['w'] or not set(it['w']) & {'weapon', 'swapweapon'}:
        return False
    ms = tr.msgs
    i = m.get('_i')
    if ms is None or i is None:
        return False
    for j in (i - 1, i + 1):
        if 0 <= j < len(ms):
            o = ms[j]
            if abs(o['f'] - m['f']) <= 1 and _WEPSFX.search(o['text']) and o['text'][:1] != m['text'][:1] \
                    and o['text'][1:4] == ' - ':
                return True
            if abs(o['f'] - m['f']) <= 1 and o['text'] in ('You are empty handed.', 'You are now empty handed.',
                                                         'You have no secondary weapon readied.'):
                return True
    return False


_WORN_ONLY = {'body', 'cloak', 'helmet', 'gloves', 'boots', 'shield', 'shirt', 'armor', 'left_ring', 'right_ring', 'amulet',
              'blindfold'}


def _rank(tr, hits, d, whole=False, worn_ok=True):
    """the letter a message's object most likely is: a stack whose count equals the message's (theft takes a whole
    stack, steal.c:467), not worn armor or accessories when dropping or putting away (do.c canletgo), then the
    open selection"""
    if len(hits) <= 1:
        return hits[0] if hits else None
    hs = hits
    if not worn_ok:
        hs = [h for h in hs if not set(tr.inv[h]['w']) & _WORN_ONLY] or hs
    n = d.get('quan', 1) if not d.get('quan_vague') else None
    if n is not None:
        eq = [h for h in hs if tr.inv[h].get('q') == n]
        if eq:
            hs = eq
        elif whole:
            hs = [h for h in hs if tr.inv[h].get('q') is None] or hs
    return tr._pick(hs)


def h_drop(tr, mm, m):
    text = mm.group('item')
    if re.match(r'^\d+ gold pieces?$', text) or text.endswith(' gold piece') or 'gold pieces' in text:
        return
    cands = tr.ctx.get('drop_sel') or None
    hits, d = tr.find(text, cands)
    if not hits and cands:
        hits, d = tr.find(text)
    l = _rank(tr, hits, d, worn_ok=False)
    if l is None:
        tr.log.append({'f': tr.f, 'turn': tr.turn, 'ev': 'remove_unmatched', 'text': text})
        return
    tr.remove(l, 'drop', d.get('quan', 1) if not d.get('quan_vague') else None)
    if tr.sel is not None and tr.sel['verb'] == 'drop' and not tr.sel.get('letter'):
        tr.sel['letter'] = l


def h_altar(tr, mm, m):
    i = m.get('_i')
    if i and tr.msgs is not None and tr.msgs[i - 1]['text'] == 'You drop %s.' % mm.group('item'):
        return  # dropped while levitating over the altar: 'You drop' (do.c:648) already removed it
    h_drop(tr, mm, m)


def h_sight_back(tr, mm, m):
    """sight back: items picked up blind learn their appearance silently (invent.c learn_unseen_invent)"""
    for it in tr.inv.values():
        d = it.get('d')
        if d is not None and D.singular(d['base']) in _BARE:
            it['u'] = 1
            tr.inv_changed = True


def h_rotten_dark(tr, mm, m):
    """rotten food knocks you out before the meal starts (eat.c rottenfood, dont_start): the food is not used up"""
    s = tr.sel
    if s is not None and s['verb'] == 'eat' and s['n_after'] <= 4:
        h_stop_eating(tr, mm, {'text': 'You stop eating.'})


def h_name_one(tr, mm, m):
    """#name an object (do_name.c do_oname): the typed name; naming an elven dagger Sting makes the artifact"""
    if not m.get('typed'):
        return
    name = mm.group(2).strip()
    s = tr.sel
    l = s.get('letter') if s is not None and s['verb'] == 'name' else None
    if l is None and s is not None and s['verb'] == 'name':
        l = tr.resolve_sel(mm.group(1), 'name-prompt', xname=True)
    it = tr.inv.get(l) if l else None
    if it is not None and it.get('d') is not None and name:
        it['d']['named'] = name
        it['t'] = D.render(it['d'])
        it['k'] = 'msg'
        tr.inv_changed = True


def h_shk_grab(tr, mm, m):
    """a shopkeeper takes the pack of a hero who dies or digs out of the shop (shk.c:4030): everything not worn"""
    for l, it in list(tr.inv.items()):
        if l != '$' and not set(it['w']) - {'swapweapon', 'quiver'}:
            tr.remove(l, 'shk-grab')


def h_stolen(tr, mm, m):
    text = mm.group('item')
    if 'gold' in text and re.search(r'\bgold\b', text) and not re.search(r'\bgold (?:ring|amulet|wand|bracelet)', text):
        return
    hits, d = tr.find(text)
    l = _rank(tr, hits, d, whole=True)
    if l is None:
        tr.log.append({'f': tr.f, 'turn': tr.turn, 'ev': 'remove_unmatched', 'text': text})
        return
    tr.remove(l, 'stolen', d.get('quan', 1))


def h_put_in(tr, mm, m):
    text, cont = mm.group('item'), mm.group('cont')
    cc = tr.ctx.get('container')
    if cc is not None and 0 <= tr.f - cc[1] <= 10:
        c = cc[0]  # the container whose menu is open (one on the floor that was carried before has a kept list)
        tr.ctx['container'] = (c, tr.f) + tuple(cc[2:])  # the next item put in prints a few frames on
    else:
        c = tr.container_letter(cont)
    if c is not None and tr._cont(c) is not None:
        tr.contents_add(c, text)
    if re.match(r'^\d+ gold pieces?$', text):
        return
    hits, d = tr.find(text, tr.ctx.get('put_sel') or None)
    if not hits:
        hits, d = tr.find(text)
    l = _rank(tr, [h for h in hits if h != c], d, worn_ok=False)
    if l is None:
        tr.log.append({'f': tr.f, 'turn': tr.turn, 'ev': 'remove_unmatched', 'text': text})
        return
    snap = tr.remove(l, 'put_in', d.get('quan', 1))
    if snap is not None and snap.get('in') is not None and snap.get('d') and l not in tr.inv:
        st = tr._cont(D.base_key(snap['d']))
        if st is not None:
            st['into'] = c  # a container put inside another: its list goes with it


def h_container_ctx(tr, mm, m):
    """'Do what with your X?' (pickup.c use_container) / 'You open your X...': take-outs that follow come from X"""
    c = tr.container_ref(mm.group(1))
    tr.ctx['container'] = (c, tr.f)


def h_container_empty(tr, mm, m):
    cc = tr.ctx.get('container')
    # 'The bag is empty.' names the container just opened (pickup.c use_container), which may lie on the floor
    t = mm.group(1).split(' ', 1)[-1]
    if not _is_container(D.parse(t).get('base') or t):
        return  # 'Your wallet is empty.'
    c = cc[0] if cc is not None and 0 <= tr.f - cc[1] <= 3 else tr.container_ref(mm.group(1))
    if c is not None and tr._cont(c) is not None:
        tr._cont(c)['in'] = []
        tr.inv_changed = True


def h_read_disappears(tr, mm, m):
    tr.use_selected('read', 1, 'read')
    tr.conduct['read'] += 1


def h_book_gone(tr, mm, m):
    tr.use_selected('book', 1, 'read')


_CONTAINERS = ('bag', 'sack', 'box', 'chest', 'ice box', 'oilskin sack', 'bag of holding', 'bag of tricks')


_text_cls_cache = {}


def _text_cls(text):
    c = _text_cls_cache.get(text)
    if c is None:
        d = D.parse(text)
        c = _text_cls_cache[text] = (D.classify(d['base']) if d.get('base') else None) or ''
    return c or None


def _is_container(base):
    b = D.singular(base)
    return any(b == c or b.endswith(' ' + c) for c in ('bag', 'sack', 'box', 'chest')) or b in _CONTAINERS


def _copy(it):
    c = Item(it)
    if it.get('d') is not None:
        c['d'] = json.loads(json.dumps(it['d']))
    c['w'] = list(it.get('w', []))
    return c


def h_eat_name(tr, mm, m):
    s = tr.sel
    if s is not None and s['verb'] == 'eat' and not s.get('letter'):
        tr.resolve_sel(mm.group(1), 'eat-name', xname=True)


def h_finish_eating(tr, mm, m):
    text = mm.group(1)
    s = tr.sel
    if s is not None and s['verb'] == 'eat':
        tr.resolve_sel(text, 'eat-name', xname=True)


def h_stop_eating(tr, mm, m):
    """an interrupted meal is not used up: a single item stays as 'partly eaten'; one eaten from a stack is split off
    and re-added under a new letter (eat.c touchfood: splitobj + addinv)"""
    s = tr.sel
    if s is None or s['verb'] != 'eat':
        return
    mm2 = re.match(r'^You stop eating (.+)\.$', m['text'])
    if mm2 and not s.get('letter'):
        tr.resolve_sel(mm2.group(1), 'eat-name', xname=True)
    for p in list(tr.pending):
        if p['sel'] is s:
            tr.pending.remove(p)
            for c in s['cands']:
                if c in tr.inv:
                    tr.inv[c]['u'] = 1
            return
    rem = s.get('removed')
    if not rem or rem[0] is None:
        return
    snap = rem[0]
    if (snap.get('d') or {}).get('partly_eaten') or (snap.get('q') or 1) <= 1:
        it = _copy(snap)
        if it.get('d') is not None:
            it['d']['partly_eaten'] = True
            it['d']['quan'] = 1
            it['q'] = 1
            it['t'] = D.render(it['d'])
        it['k'] = 'msg'
        tr.inv[snap['l']] = it
        it['why'] = 'eat-stop'
    else:
        l2 = tr.predict_letter()
        if l2 is not None and snap.get('d') is not None:
            d = json.loads(json.dumps(snap['d']))
            d['partly_eaten'] = True
            d['quan'] = 1
            d['base'] = D.singular(d['base'])
            d.pop('sfx', None)
            d.pop('worn', None)
            it = Item(l=l2, t=D.render(d), d=d, c=snap.get('c'), q=1, w=[], k='predicted', f=tr.f, u=1)
            tr.set_item(it, 'eat-split')
    tr.inv_changed = True
    s['removed'] = None
    tr.log.append({'f': tr.f, 'turn': tr.turn, 'ev': 'partly_eaten', 'letter': snap['l']})


def h_wear_now(tr, mm, m):
    text = mm.group(1)
    s = tr.sel
    cands = s['cands'] if s is not None and s['verb'] in ('wear', 'put on') else None
    hits, d = tr.find(text, cands)
    if not hits:
        hits, d = tr.find(text)
    if not hits and cands:
        # Armor_on identified the type (do_wear.c makeknown, e.g. cloak of displacement): the candidate whose
        # appearance can be it
        x = D.obj_lookup(d['base'])
        hs = [c for c in cands if c in tr.inv and tr.inv[c].get('d') is not None and x is not None and
              x in D.types_for(tr.inv[c]['d']['base'])]
        if x is not None and len(hs) == 1:
            tr.learn_type(tr.inv[hs[0]]['d']['base'], D.full_name(x), 'wear-name')
            hits = hs
    l = tr._pick(hits)
    if l is not None:
        _wear(tr, l)


def _armor_ac(it):
    """base AC of an armor item if every object type consistent with its display shares one a_ac"""
    d = it.get('d')
    if d is None or it.get('c') != '[':
        return None
    cands = D.types_for(d['base'])
    acs = {c.get('ac') for c in cands if c.get('ac') is not None}
    return acs.pop() if len(acs) == 1 else None


def _ac_watch(tr, cands, on):
    """worn armor's +N is shown once worn (do_wear.c: 'evident because of status line AC'); the AC change gives it
    (ARM_BONUS = a_ac + spe - min(erosion, a_ac), do_wear.c find_ac) and tells candidates apart"""
    ac0 = tr.ctx.get('ac_at_prompt')
    if ac0 is None:
        return
    tr.ctx['ac_watch'] = {'cands': list(cands), 'ac0': ac0, 'on': on, 'f': tr.f}
    tr._check_ac()


def _wear(tr, l, live=True):
    it = tr.inv.get(l)
    if it is None or it.get('d') is None:
        return
    if it.get('c') == '[' and live:
        _ac_watch(tr, [l], True)
        it = tr.inv.get(l)
    d = it['d']
    if 'being worn' not in d.get('sfx', []):
        d.setdefault('sfx', []).append('being worn')
        d.setdefault('worn', []).append('worn')
    it['w'] = tr._slots(d, it['c'])
    it['t'] = D.render(d)
    it['k'] = 'msg'
    tr.inv_changed = True


def _unwear(tr, l, live=True):
    it = tr.inv.get(l)
    if it is None or it.get('d') is None:
        return
    if it.get('c') == '[' and live:
        _ac_watch(tr, [l], False)
        it = tr.inv.get(l)
    d = it['d']
    d['sfx'] = [x for x in d.get('sfx', []) if not x.startswith(('being worn', 'being d', 'on left', 'on right'))]
    if not d['sfx']:
        d.pop('sfx')
    d['worn'] = [w for w in d.get('worn', []) if w not in ('worn', 'left_ring', 'right_ring')]
    it['w'] = tr._slots(d, it['c'])
    it['t'] = D.render(d)
    it['k'] = 'msg'
    tr.inv_changed = True


def h_dressing_done(tr, mm, m):
    s = tr.sel
    if s is not None and s['verb'] == 'wear':
        if s.get('letter'):
            _wear(tr, s['letter'])
        else:
            _ac_watch(tr, [c for c in s['cands'] if c in tr.inv], True)


def h_were_wearing(tr, mm, m):
    text = mm.group(1)
    hits, d = tr.find(text)
    if not hits:
        hits = [it['l'] for it in tr.inv.values() if it.get('d') and D.singular(it['d']['base']) == D.singular(d['base'])
                and it['w']]
    l = tr._pick(hits)
    if l is not None:
        _unwear(tr, l)


SIMPLE_SLOT = {'boots': 'boots', 'shoes': 'boots', 'gloves': 'gloves', 'gauntlets': 'gloves', 'helmet': 'helmet',
               'hat': 'helmet', 'cloak': 'cloak', 'robe': 'cloak', 'apron': 'cloak', 'smock': 'cloak',
               'wrapping': 'cloak', 'shield': 'shield', 'shirt': 'shirt', 'suit': 'body', 'mail': 'body',
               'armor': 'body', 'jacket': 'body', 'coat': 'body'}


def h_takeoff_done(tr, mm, m):
    """'You finish taking off your <simple name>' (do_wear.c 3.6.3+: suit/cloak/helmet/... simple names)"""
    text = mm.group(1)
    s = tr.sel
    l = s.get('letter') if s is not None and s['verb'] == 'take off' else None
    if l is None:
        hits, d = tr.find(text)
        hits = [h for h in hits if tr.inv[h]['w']]
        if not hits:
            slot = SIMPLE_SLOT.get(text.split(' ')[-1])
            hits = [it['l'] for it in tr.inv.values() if slot in it['w']] or \
                [it['l'] for it in tr.inv.values() if 'armor' in it['w'] and it.get('d') and
                 D.singular(it['d']['base']).endswith(text.split(' ')[-1])]
        l = tr._pick(hits)
    if l is not None:
        _unwear(tr, l)


def h_gone_named(tr, text, why):
    hits, d = tr.find(text, xname=True)
    l = tr._pick(hits)
    if l is not None:
        tr.remove(l, why)


def h_wield_named(tr, text):
    hits, d = tr.find(text)
    l = tr._pick(hits)
    if l is None:
        return
    it = tr.inv[l]
    if it.get('d') is not None and 'weapon' not in it['w']:
        it['d'].setdefault('sfx', []).append('weapon in hands' if False else 'weapon in hand')
        it['d'].setdefault('worn', []).append('weapon')
        it['w'] = it['w'] + ['weapon']
        it['t'] = D.render(it['d'])
        it['k'] = 'msg'
        it['u'] = 1
        tr.set_item(it, 'wield-msg')


def _set_wielded(tr, l, buc=None):
    it = tr.inv.get(l)
    if it is None or it.get('d') is None:
        return
    for o in tr.inv.values():
        if o is not it and 'weapon' in o['w']:
            o['w'] = [x for x in o['w'] if x != 'weapon']
            tr._resfx(o)
    d = it['d']
    if buc:
        d['buc'] = buc
    if 'weapon' not in it['w']:
        d.setdefault('sfx', []).append('weapon in hand')
        d.setdefault('worn', []).append('weapon')
        it['w'] = it['w'] + ['weapon']
    it['t'] = D.render(d)
    it['k'] = 'msg'
    tr.inv_changed = True


def h_empty_handed(tr, mm, m):
    for it in tr.inv.values():
        if 'weapon' in it['w']:
            it['w'] = [x for x in it['w'] if x != 'weapon']
            tr._resfx(it)
            tr.inv_changed = True


def h_turn_to_dust(tr, mm, m):
    text = mm.group(1)
    hits, d = tr.find(text)
    l = tr._pick(hits)
    if l is not None:
        tr.remove(l, 'dust', 1)


def h_call(tr, mm, m):
    ap, ans = mm.group(1), (mm.group(2) or '').strip()
    d = D.parse(ap)
    s = tr.sel
    if s is not None:
        tr.resolve_sel(ap, 'call-prompt')
    if ans and m.get('typed'):
        tr.call_type(d['base'], ans)


def h_learn_selected(name):
    def fn(tr, mm, m):
        s = tr.sel
        l = s.get('letter') if s is not None else None
        if l and l in tr.inv and tr.inv[l].get('d') is not None:
            tr.learn_type(tr.inv[l]['d']['base'], name, 'learn')
    return fn


def h_wish(tr, mm, m):
    """one wish per prompt run (a getlin answer edited with backspace re-shows the prompt, curses getlin)"""
    i = m.get('_i')
    prev = tr.msgs[i - 1]['text'] if tr.msgs is not None and i else ''
    if not prev.startswith('For what do you wish?') and prev != 'Nothing fitting that description exists in the game.':
        tr.conduct['wishes'] += 1
        tr.luck_obs.append({'s': tr.luck_ctx.get('s', 0), 'f': tr.f, 'turn': tr.turn, 'k': 'wish'})
    tr.ctx['wish'] = tr.f


def h_multishot(tr, mm, m):
    n = int(mm.group(2))
    what = mm.group(3)
    s = tr.sel
    if s is None or s['verb'] not in ('throw', 'fire'):
        return
    if s['verb'] == 'fire' and not s.get('confirmed'):
        s['confirmed'] = True
        if s.get('letter'):
            tr.remove(s['letter'], 'fire', n)
        return
    p = next((p for p in tr.pending if p['sel'] is s), None)
    if p is not None:
        p['n'] = n
        tr.resolve_sel(what, 'throw-name')
        return
    if s.get('letter'):
        tr.remove(s['letter'], 'multishot', n - 1)


_MON_MISSILE = re.compile(r'^(?!You )(?:The |An? )?.+ (?:throws|shoots|fires|hurls|slings|spits|breathes) ')


def h_missile(tr, mm, m):
    """hero's missile hit/miss lines name the thrown object (uhitm.c, dothrow.c tmiss/hit)"""
    what = re.sub(r'^(?:\d+(?:st|nd|rd|th)) ', '', mm.group(1))
    s = tr.sel
    if s is None or s['verb'] not in ('throw', 'fire') or s['n_after'] > 8 or s.get('stale'):
        return
    i = m.get('_i')
    if i and tr.msgs is not None and _MON_MISSILE.match(tr.msgs[i - 1]['text']):
        return  # a monster's missile (mthrowu.c m_throw: '<mon> throws a dagger!' then the hit/miss line)
    if s['verb'] == 'fire':
        l = s.get('letter')
        if not s.get('confirmed') and l and l in tr.inv and tr.inv[l].get('d') is not None:
            if D.singular(D.parse(what)['base']).split(' ')[-1] in D.singular(tr.inv[l]['d']['base']):
                s['confirmed'] = True
                tr.remove(l, 'fire', 1)
        return
    if not s.get('letter'):
        tr.resolve_sel(what, 'missile-name', xname=True)
        return
    if s.get('how') == 'missile-type' and s.get('removed') and s['removed'][0] is not None:
        snap, n = s['removed']
        if snap.get('d') is not None and D.singular(D.parse(what)['base']) not in D.singular(snap['d']['base']):
            cands = [c for c in s['cands'] if c != snap['l'] and c in tr.inv]
            hits, _ = tr.find(what, cands, xname=True)
            if len(hits) == 1:
                tr.restore(snap, n, 'throw-undo')
                s['letter'], s['how'] = hits[0], 'missile-name'
                s['removed'] = (tr.remove(hits[0], 'throw', n), n)


def h_eros(tr, mm, m):
    who, verb, deg = mm.group(1), mm.group(2), mm.group(3) or ''
    hits, d = tr.find(who)
    if not hits:
        return
    hs = [h for h in hits if tr.inv[h]['w']] or hits
    it = tr.inv[hs[0]]
    dd = it['d']
    k = 'eros1' if verb in ('rusts', 'rust', 'burns', 'burn', 'smoulders', 'smoulder') else 'eros2'
    word = {'rusts': 'rusty', 'rust': 'rusty', 'burns': 'burnt', 'burn': 'burnt', 'smoulders': 'burnt',
            'smoulder': 'burnt', 'corrodes': 'corroded', 'corrode': 'corroded', 'rots': 'rotted', 'rot': 'rotted'}[verb]
    lvl = dd.get(k, 0)
    lvl = 3 if 'completely' in deg else min(3, lvl + 1)
    dd[k], dd[k + '_word'] = lvl, word
    it['t'] = D.render(dd)
    it['k'] = 'msg'
    tr.inv_changed = True


def h_buc_glow(tr, mm, m):
    who, col = mm.group(1), mm.group(2)
    hallu = 'Hallu' in tr.stats.get('conds', [])
    s = tr.sel
    dip = s is not None and s['verb'] == 'dip into' and s['n_after'] <= 3
    l = None
    if dip:
        # holy water uncurses (amber) or blesses (light blue), unholy water unblesses (brown) or curses (black); the
        # water is used up (potion.c H2Opotion_dip, dodip poof)
        want = None if hallu else {'light blue': 'blessed', 'amber': 'blessed', 'black': 'cursed', 'brown': 'cursed'}.get(col)
        _dip_used(tr, lambda c: _maybe_water(c, want))
        l = s.get('dip_obj')
    buc = {'amber': 'uncursed', 'brown': 'uncursed', 'light blue': 'blessed', 'black': 'cursed'}.get(col)
    if buc is None or hallu:
        return
    if l is None and s is not None and s['verb'] == 'dip':
        l = s.get('letter') or tr.resolve_sel(who, 'dip-glow')
    if l is None:
        hits, _ = tr.find(who)
        l = tr._pick(hits)
    if l is not None and l in tr.inv and tr.inv[l].get('d') is not None:
        it = tr.inv[l]
        d = it['d']
        sb = D.singular(d['base'])
        if sb in ('potion of water', 'potion of holy water', 'potion of unholy water'):
            # objnam.c xname: water whose BUC is known shows as holy/unholy water
            w = {'blessed': 'holy water', 'cursed': 'unholy water'}.get(buc, 'water')
            d['base'] = ('potions of ' if (it.get('q') or 1) != 1 else 'potion of ') + w
            d.pop('buc', None)
            if buc == 'uncursed':
                d['buc'] = buc
        else:
            d['buc'] = buc
        it['t'] = D.render(d)
        it['k'] = 'msg'
        tr.inv_changed = True


def _maybe_water(it, buc=None):
    """could the item be a potion of water of that BUC (None: uncursed water, 'any': any)?"""
    d = it.get('d')
    if d is None:
        return it.get('c') in (None, '!')
    if not any(x['name'] == 'water' for x in D.types_for(d['base'])):
        return False
    sb = D.singular(d['base'])
    b = d.get('buc') or ('cursed' if 'unholy' in sb else 'blessed' if 'holy water' in sb else None)
    if buc == 'any' or b is None:
        return True
    return b == (buc or 'uncursed')


def h_dip_water(tr, mm, m):
    """uncursed water: the dipped object is damaged (trap.c water_damage: dilutes, fades, gets wet); the water is
    used up"""
    s = tr.sel
    if s is None or s['verb'] != 'dip into' or s['n_after'] > 3:
        C.apply(tr, m['text'])  # water damage from other sources (trap.c water_damage)
        return
    _dip_used(tr, lambda c: _maybe_water(c, None))
    if 'dilute' in m['text']:
        l = s.get('dip_obj')
        if l is not None and l in tr.inv and tr.inv[l].get('d') is not None:
            it = tr.inv[l]
            it['d']['diluted'] = True
            it['t'] = D.render(it['d'])
            it['k'] = 'msg'
            tr.inv_changed = True


def h_dip_used(tr, mm, m):
    """dodip outcomes that use up the potion dipped into (potion.c: polymorph 'Nothing seems to happen.', oil, poison
    coating, towel)"""
    s = tr.sel
    t = m['text']
    if s is None or s['verb'] != 'dip into' or s['n_after'] > 3:
        C.apply(tr, t) or tr.props.message(t, m)
        return
    if t == 'Nothing seems to happen.':
        _dip_used(tr, lambda c: c.get('d') is None or any(x['name'] == 'polymorph' for x in D.types_for(c['d']['base'])),
                  'potion of polymorph')
    elif 'oil' in t or 'less rusty' in t or 'less corroded' in t:
        _dip_used(tr, lambda c: c.get('d') is None or any(x['name'] == 'oil' for x in D.types_for(c['d']['base'])))
    elif 'coating' in t:
        _dip_used(tr, lambda c: True)
    else:
        _dip_used(tr, lambda c: _maybe_water(c, 'any'))


def h_dip_mix(tr, mm, m):
    """'[N of] the X mix(es) with [one of] the Y...' (potion.c:142): Y is used up; X may have been split off"""
    s = tr.sel
    if s is None or s['verb'] != 'dip into' or s['n_after'] > 3:
        return
    what, into = mm.group(2), mm.group(3)
    if s.get('letter') is None:
        tr.resolve_sel(into, 'dip-mix', xname=True)
    _dip_used(tr, lambda c: True)
    s['mix'] = (int(mm.group(1)) if mm.group(1) else None)


def h_dip_mix_result(tr, mm, m):
    """the mixture (potion.c:149-201): explodes or evaporates (the dipped potions are gone) or becomes another
    potion, unidentified and with BUC unknown"""
    s = tr.sel
    if s is None or s['verb'] != 'dip into' or 'mix' not in s:
        return
    l = s.get('dip_obj')
    if l is None or l not in tr.inv:
        return
    t = m['text']
    n = s['mix']
    it = tr.inv[l]
    if 'explode' in t or 'evaporates' in t:
        tr.remove(l, 'dip-mix', n)
        return
    if n is not None and (it.get('q') or 0) > n:
        tr.set_quan(it, it['q'] - n)  # the mixed part was split off and re-added (hold_another_object)
        it['u'] = 1
        return
    mm2 = re.match(r'^The mixture looks (.+)\.$', t)
    d = it.get('d')
    if d is not None:
        d.pop('buc', None)
        if mm2:
            d['base'] = mm2.group(1) + (' potions' if (it.get('q') or 1) > 1 else ' potion')
            d['diluted'] = True
        else:
            d['base'] = 'potions of water' if (it.get('q') or 1) > 1 else 'potion of water'
            d.pop('diluted', None)
        it['t'] = D.render(d)
    it['k'] = 'msg'
    it['u'] = 1
    tr.inv_changed = True


def h_tin(tr, mm, m):
    """the end of opening a tin (eat.c consume_tin): eaten, discarded or empty, the tin is used up"""
    t = m['text']
    if t.startswith('You give up your attempt'):
        tr.ctx.pop('tin', None)
        return
    if t.startswith('The tin slips from your'):
        tn = tr.ctx.pop('tin', None)
        if tn is not None and not tn['floor'] and tn['letter'] is not None:
            tr.remove(tn['letter'], 'tin-dropped', 1)
        return
    tr.tin_done(t.startswith(('You consume', 'This makes you feel like')))


def h_rndcurse(tr, mm, m):
    """rndcurse (sit.c:332) curses random items silently: every item's BUC may have changed"""
    for it in tr.inv.values():
        if it.get('c') != '$':
            it['u'] = 1
    tr.inv_changed = True


def h_confused_uncurse(tr, mm, m):
    """confused remove curse (read.c:1273-1320): worn items get a random BUC and lose bknown"""
    for it in tr.inv.values():
        if it['w'] and it.get('d') is not None:
            it['d'].pop('buc', None)
            it['t'] = D.render(it['d'])
            it['u'] = 1
            it['k'] = 'msg'
    tr.inv_changed = True


def h_amnesia(tr, mm, m):
    """forget_objects (read.c:765, mhitu.c:1176): an unknown share of identified types and called names is forgotten,
    so identified items may show their appearance again"""
    tr.ctx['amnesia'] = tr.f
    if not mm.string.startswith('Your'):
        tr.props.spells_forgotten()  # the scroll (read.c forget ALL_SPELLS unless blessed); a mind flayer leaves spells alone
    tr.disco_doubt.update(tr.disco)
    for it in tr.inv.values():
        d = it.get('d')
        if d is None:
            continue
        x = D.obj_lookup(d.get('base') or '')
        c = it.get('c')
        if d.get('called') or (c and c in '!?/="+[(' and x is not None and x.get('desc') and
                               len(D.types_for(D.singular(d.get('base') or ''))) == 1):
            it['u'] = 1
    tr.inv_changed = True


def h_identify_prompt(tr, mm, m):
    tr.ctx['identify'] = tr.f


def h_prayer(tr, mm, m):
    tr.conduct['prayers'] += 1


def h_poly(tr, mm, m):
    tr.conduct['polyself'] += 1
    tr.ctx['poly_f'] = tr.f
    tr.ctx['poly_turn'] = tr.turn
    tr.props.message(m['text'], m)


def h_spell_learn(tr, mm, m):
    """studying a book makes its type known (spell.c learn: makeknown(booktype)), whatever the outcome"""
    spell = mm.group(1)
    tr.props.spell_learned(spell, study='quite well already' not in mm.string)
    name = 'spellbook of ' + spell
    s = tr.sel
    if s is None or s['verb'] != 'read':
        return
    l = s.get('letter')
    if l is None:
        want = D.obj_lookup(name)
        cands = [c for c in s['cands'] if c in tr.inv and tr.inv[c].get('c') == '+' and tr.inv[c].get('d') is not None
                 and want is not None and any(x['otyp'] == want['otyp'] for x in D.types_for(tr.inv[c]['d']['base']))]
        if len(cands) == 1:
            tr.resolve_sel_letter(cands[0], 'spell-name')
            l = cands[0]
    it = tr.inv.get(l) if l else None
    if it is not None and it.get('d') is not None:
        tr.learn_type(it['d']['base'], name, 'spell')


def h_write_with(tr, mm, m):
    s = tr.sel
    if s is not None and s['verb'] == 'write with':
        tr.resolve_sel(mm.group(1), 'engrave-name')


def h_engrave_text(tr, mm, m):
    if m.get('typed') and 'elbereth' in mm.group(1).lower():
        tr.conduct['engraved_elbereth'] += 1


def h_genocide(tr, mm, m):
    tr.conduct['genocides'] += 1


def h_skill_advanced(tr, mm, m):
    tr.props.skill_advanced(mm.group(1))


def h_rot_away(tr, mm, m):
    h_gone_named(tr, mm.group(1), 'rot')


def h_offer(tr, mm, m):
    h_gone_named(tr, mm.group(1), 'offer')


def h_resume(tr, mm, m):
    tr.ctx['resume'] = tr.f


def h_now_wield(tr, mm, m):
    h_wield_named(tr, mm.group(1))


def h_engrave_id(tr, mm, m):
    tr.learn_type(mm.group(1), mm.group(2), 'engrave-id')


h_learn_identify = h_learn_selected('scroll of identify')
h_learn_charging = h_learn_selected('scroll of charging')
h_learn_blank = h_learn_selected('scroll of blank paper')
for _n in ('identify', 'charging', 'blank'):
    globals()['h_learn_' + _n].__name__ = 'h_learn_' + _n


HANDLERS = {}
HANDLERS_ANY = []


def _reg(first, rx, fn):
    c = re.compile(rx)
    if first is None:
        HANDLERS_ANY.append((c, fn))
    else:
        HANDLERS.setdefault(first, []).append((c, fn))


for _l in INVLETS:
    _reg(_l, r"^(?P<prefix>)(?P<letter>[a-zA-Z$#]) - (?P<item>.+)\.$", h_prinv)
for _p in ('You', 'Moving:', 'Splitting:', 'Merging:', 'Swapping:', 'Splitting', 'Collecting', 'Endgame'):
    _reg(_p, _PRINV.pattern, h_prinv)
_reg('You', r'^You drop (?P<item>.+?)(?: into .+| down the drain)?\.$', h_drop)
_reg('There', r'^There is an? .+? flash as (?P<item>.+?) hits? the altar\.$', h_altar)
_reg(None, r'^(?P<item>.+) lands? on the altar\.$', h_altar)
_reg('You', r'^You put (?P<item>.+) into (?P<cont>.+)\.$', h_put_in)
_reg('Do', r'^Do what with (.+)\?', h_container_ctx)
_reg('You', r'^You (?:carefully )?open (.+)\.\.\.$', h_container_ctx)
_reg(None, r'^(.+?) is (?:now )?empty\.$', h_container_empty)
_reg(None, r'^(?P<mon>.+?) (?:quickly )?(?:stole|steals|snatches) (?P<item>.+?)[.!]$', h_stolen)
_reg('As', r'^As you (?:read the scroll, it disappears|(?:pronounce|cogitate) the formula on it, the scroll '
     r'disappears)\.$', h_read_disappears)
_reg('You', r'^You (?:read the scroll|(?:pronounce|cogitate) the formula on the scroll)\.$', h_read_disappears)
_reg('You', r'^You are now (?:most|more) skilled in ([a-z][a-z -]*?)\.', h_skill_advanced)
_reg('The', r'^The spellbook crumbles to dust!$', h_book_gone)
_reg('You', r'^You accidentally tear the spellbook to pieces\.$', h_book_gone)
_reg('You', r'^You finish eating (.+)\.$', h_finish_eating)
_reg('You', r'^You stop eating(?: .+)?\.$', h_stop_eating)
_reg('You', r'^You can see again\.$', h_sight_back)
_reg('The', r'^The world spins and .+\.$', h_rotten_dark)
_reg('What', r'^What do you want to name (?:this|these|the) (.+?)\? ?(.*)$', h_name_one)
_reg(None, r'^.+ grabs your backpack!$', h_shk_grab)
_reg('Your', r'^Your (.+?) rots? away\.$', h_rot_away)
_reg('You', r'^You resume (?:the last bite of )?your meal\.$', h_resume)
_reg('This', r'^This (.+?) (?:is|tastes|smells|was) .+[.!]$', h_eat_name)
_reg('You', r'^You now wield (.+?)(?: in your bare \w+)?\.$', h_now_wield)
_reg('You', r'^You are now wearing (.+)\.$', h_wear_now)
_reg('You', r'^You finish your dressing maneuver\.$', h_dressing_done)
_reg('You', r'^You were (?:wearing|wielding) (.+)\.$', h_were_wearing)
_reg('You', r'^You finish taking off (?:your )?(.+)\.$', h_takeoff_done)
_reg('You', r'^You are (?:now )?empty handed\.$', h_empty_handed)
_reg(None, r'^(?:The|Your) (.+) turns? to dust\.$', h_turn_to_dust)
_reg('Call', r'^Call (?:an? |the )?(.+?):(.*)$', h_call)
_reg('For', r'^For what do you wish\?', h_wish)
_reg('You', r'^You (throw|shoot|fire|hurl|sling) (\d+) (.+)\.$', h_multishot)
_reg('The', r'^The (.+?) (?:hits|misses|hit|miss|barely misses|just misses) .+[.!]$', h_missile)
_reg('Your', r'^Your (.+?) (rusts?|burns?|smoulders?|corrodes?|rots?)( further| completely)?!$', h_eros)
_reg(None, r'^Your (.+?) (?:softly )?glows? (amber|brown)\.$', h_buc_glow)
_reg('Your', r'^Your (.+?) (?:dilutes?(?: further)?|fades?)\.$', h_dip_water)
_reg(None, r'^(?:You consume .+\.|This makes you feel like .+!|You discard the open tin\.|It turns out to be empty\.|'
     r'KABOOM!!  The tin was booby-trapped!|You give up your attempt to open the tin\.|The tin slips from your .+\.)$',
     h_tin)
_reg(None, r'^(?:You feel as if you need some help\.|An? black glow surrounds you\.|You notice a black glow surrounding '
     r'you\.)$', h_rndcurse)
_reg('You', r'^You feel like you need some help\.$', h_confused_uncurse)
_reg(None, r'^(?:Who was that Maud person anyway\?|Thinking of Maud you forget everything else\.|As your mind turns inward '
     r'on itself, you forget everything else\.|Your mind releases itself from mundane concerns\.|Your brain is eaten!)$',
     h_amnesia)
_reg(None, r'^(?:Water gets into your .+!|Some water slides right off your .+\.)$', h_dip_water)
_reg(None, r'^(?:Nothing seems to happen\.|The towel soaks it up!|.+ forms? a coating on .+\.|A coating wears off .+\.|'
     r'.+ gleams? with an oily sheen\.|.+ (?:are|feel) less (?:corroded and rusty|rusty|corroded)\.|'
     r'You fill .+ with oil\.|The potion spills and covers your .+ with oil\.)$', h_dip_used)
_reg(None, r'^(?:(\d+) of the|The) (.+?) mix(?:es)? with (?:one of )?(.+?)\.\.\.$', h_dip_mix)
_reg(None, r'^(?:(?:BOOM!  )?They explode!|The mixture (?:glows brightly and )?evaporates\.|The mixture looks .+\.|'
     r'The mixture bubbles(?:, then clears)?\.)$', h_dip_mix_result)
_reg(None, r'^Your (.+?) glows? with an? (light blue|black) aura\.$', h_buc_glow)
_reg('What', r'^What would you like to identify', h_identify_prompt)
_reg('You', r'^You begin praying to .+\.$', h_prayer)
_reg('You', r'^You write in the dust with (.+)\.$', h_write_with)
_reg('You', r'^You (?:engrave|burn|melt|scrawl|write) (?:in|into|on) the .+ with (.+)\.$', h_write_with)
_reg('What', r'^What do you want to (?:write|engrave|burn|scrawl|melt) (?:in|into|on) .+ here\? (.*)$', h_engrave_text)
_reg(None, r'^(?:This is an? (?:identify|charging) scroll|This scroll seems to be blank)\.$', None)
HANDLERS_ANY = [(rx, fn) for rx, fn in HANDLERS_ANY if fn is not None]


@functools.lru_cache(maxsize=1 << 16)
def _any_hit(t):
    for rx, fn in HANDLERS_ANY:
        mm = rx.match(t)
        if mm:
            return ((fn, mm),)
    return ()
_reg('This', r'^This is an identify scroll\.$', h_learn_identify)
_reg('You', r'^You identify this as an identify scroll\.$', h_learn_identify)
_reg('This', r'^This is a charging scroll\.$', h_learn_charging)
_reg('This', r'^This scroll seems to be blank\.$', h_learn_blank)
_reg('This', r'^This (.+) is a (wand of (?:digging|fire|lightning))[.!]$', h_engrave_id)
_reg('You', r'^You (?:add|learn) (?:the )?"(.+?)"(?: spell)?(?: to your repertoire)?\.$', h_spell_learn)
_reg('Your', r'^Your knowledge of (?:the )?"(.+?)"(?: spell)? is (?:keener|restored)\.$', h_spell_learn)
_reg('You', r'^You know (?:the )?"(.+?)"(?: spell)? quite well already\.$', h_spell_learn)
_reg('You', r'^You (?:turn into|feel like a new) .+!$', h_poly)
_reg('Wiped', r'^Wiped out (?:all|some) .+\.$', h_genocide)
_reg('You', r'^You offer (?:the )?(.+?) to .+\.$', h_offer)


# ---------------------------------------------------------------- driver

class Timeline:
    def __init__(self):
        self.header = {}
        self.rows = []
        self.summary = {}

    def write(self, path):
        import gzip
        op = gzip.open(path, 'wt') if path.endswith('.gz') else open(path, 'w')
        with op as f:
            f.write(json.dumps({'type': 'game', **self.header}) + '\n')
            for r in self.rows:
                f.write(json.dumps(r, separators=(',', ':')) + '\n')
            f.write(json.dumps({'type': 'summary', **self.summary}) + '\n')


def events_of(g):
    """merged per-frame event stream: (frame, order, kind, payload)"""
    ev = []
    for i, m in enumerate(g.messages):
        ev.append((m['f'], 0, i, 'msg', m))
    for i, w in enumerate(g.windows):
        ev.append((w['f'], 1, i, 'win', w))
    for i, p in enumerate(g.panels):
        ev.append((p['f'], 2, i, 'panel', p))
    for i, (f, st, partial) in enumerate(g.status):
        if not partial:
            ev.append((f, 3, i, 'status', st))
    for i, e in enumerate(g.events):
        ev.append((e['f'], -1, i, 'event', e))
    ev.sort(key=lambda x: (x[0], x[1], x[2]))
    return ev


def hero_from_welcome(tr, text):
    m = _WELCOME.search(text)
    rest = None
    if m:
        rest = m.group('rest')
    else:
        m = _WELCOME_BACK.search(text)
        if m:
            rest = m.group('rest').strip()
    if not rest:
        return
    ws = rest.split()
    role = ROLE_NAMES.get(ws[-1])
    if role is None:
        return
    tr.hero['role'] = role
    if ws[-1] in ('Cavewoman', 'Priestess', 'Valkyrie'):
        tr.hero['gender'] = 'female'
    elif ws[-1] in ('Caveman', 'Priest'):
        tr.hero['gender'] = 'male'
    for w in ws[:-1]:
        if w in RACE_ADJ:
            tr.hero['race'] = RACE_ADJ[w]
        elif w in ('lawful', 'neutral', 'chaotic'):
            tr.hero['align'] = w
        elif w in ('male', 'female'):
            tr.hero['gender'] = w


_RANKS = None


def role_from_title(title):
    """'Name the Rank' -> role (role.c rank titles; a title cut at the status window edge matches by prefix)"""
    global _RANKS
    if _RANKS is None:
        _RANKS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ranks.json')))
    if ' the ' not in title:
        return None
    rank = title.split(' the ', 1)[1].strip()
    r = _RANKS.get(rank)
    if r is None and len(rank) >= 4:
        c = {v[0][0] for k, v in _RANKS.items() if k.startswith(rank)}
        r = [[c.pop(), 0]] if len(c) == 1 else None
    return r[0][0] if r else None


def seed_kit(tr):
    role, race = tr.hero.get('role'), tr.hero.get('race')
    kits = P.kits()
    k = kits.get(role, {})
    tm = k.get(race) or k.get('human') or (next(iter(k.values())) if k else None)
    if not tm:
        return
    for e in tm:
        if e['l'] in tr.inv:
            continue
        if e.get('opt'):
            # a letter most starting kits of this role and race fill (tools/build_kits.py): class only, may be absent
            it = Item(l=e['l'], t=None, d=None, c=e.get('c'), q=1, w=[], k='template', f=tr.f, u=1, qu=1)
            tr.set_item(it, 'kit')
            tr.lastinvnr = max(tr.lastinvnr, LET52.index(e['l']))
            tr.ever.add(e['l'])
            continue
        if e.get('text'):
            it = tr._item(e['l'], e['text'], 'template', e['c'])
            if e.get('text_share', 1) < 1:
                it['u'] = 1
            if e.get('quan_var'):
                it['qu'] = 1
        else:
            it = Item(l=e['l'], t=None, d=None, c=e['c'], q=None, w=[], k='template', f=tr.f)
        tr.set_item(it, 'kit')
        tr.lastinvnr = max(tr.lastinvnr, LET52.index(e['l']))
        tr.ever.add(e['l'])


def session_chain(firsts, turns=None):
    """The sessions of one game among a player's recordings of a period: the longest run whose first turns never go
    back, ending as late as it can (a session of another game, recorded between two of this one, breaks the run).
    firsts: the first turn each session shows, None where it shows none (kept). turns: the game's length, when known.
    Returns the set of kept indices."""
    idx = [i for i, t in enumerate(firsts) if t is not None and (turns is None or t <= turns)]
    best, prev = {}, {}
    for a, i in enumerate(idx):
        best[i], prev[i] = 1, None
        for j in idx[:a]:
            if firsts[j] <= firsts[i] and best[j] + 1 >= best[i]:
                best[i], prev[i] = best[j] + 1, j
    keep = {i for i, t in enumerate(firsts) if t is None}
    if idx:
        top = max(best.values())
        i = max(i for i in idx if best[i] == top)
        while i is not None:
            keep.add(i)
            i = prev[i]
    return keep


def first_turn(src, frames=2000):
    """the first turn a session's status line shows (a short pass over its first frames), or None"""
    from . import frames as F
    try:
        t = F.process(src, max_frames=frames, capture=False).frames.get('turn')
    except Exception:
        return None
    return next((int(x) for x in t if x > 0), None) if t is not None else None


def track(path_or_game, dumplog=None, version=None, hero=None, wizard=False, on_frame=None, frames_kw=None, ll=False,
          turns=None):
    """Run the frame layer (unless given a frames.Game) and the state tracker. on_frame(f0, f1, tr): the tracker
    state is the state of every settled frame f0..f1 (called after the events of f0, before those of f1 + 1).
    path_or_game may be a list: the sessions of one game in order (path, decompressed bytes or frames.Game each). One
    Tracker runs through all of them; rows carry 's' (session index) and at each restored session every carried item is
    marked u until a listing or panel shows it. A session of another game (session_chain; turns: this game's length)
    is left out: header sessions[i] = {'skipped': its first turn}."""
    from . import frames as F
    multi = isinstance(path_or_game, (list, tuple))
    srcs = list(path_or_game) if multi else [path_or_game]
    from .levels import LevelTracker
    tr, tl, kit_seeded, sessions, sec = None, Timeline(), False, [], [0.0, 0.0]
    lt = LevelTracker()
    firsts = [first_turn(x) if isinstance(x, (str, bytes)) else None for x in srcs] if len(srcs) > 1 else [None]
    keep = session_chain(firsts, turns)
    for si, src in enumerate(srcs):
        if si not in keep:
            sessions.append({'skipped': firsts[si]})
            continue
        t0 = time.time()
        lt.new_session(si)
        g = src if not isinstance(src, (str, bytes)) else F.process(src, levels=lt, **(frames_kw or {}))
        lt.add_messages(si, g.messages)
        t1 = time.time()
        if tr is None:
            tr = Tracker(version=version, interface=g.meta.get('interface'), wizard=wizard)
            tr.emit_ll = ll
            if hero:
                tr.hero.update({k: v for k, v in hero.items() if v})
        else:
            for it in tr.inv.values():
                it['u'] = 1
            tr.inv_changed = True
        kit_seeded = _track_session(tr, tl, g, si if multi else None, kit_seeded, on_frame)
        sec[0] += t1 - t0
        sec[1] += time.time() - t1
        sessions.append({'interface': g.meta.get('interface'), 'rows': g.meta.get('rows'), 'cols': g.meta.get('cols'),
                         'frames': len(g.frames.get('turn')) if g.frames.get('turn') is not None else 0,
                         'messages': len(g.messages), 'windows': len(g.windows), 'panels': len(g.panels)})
    kept = [x for x in sessions if 'skipped' not in x]
    tl.header = {'schema': 1, 'source': path_or_game if isinstance(path_or_game, str) else None,
                 'interface': kept[0]['interface'], 'rows': kept[0]['rows'], 'cols': kept[0]['cols'],
                 'version': tr.version, 'hero': dict(tr.hero), 'frames': sum(x['frames'] for x in kept)}
    if multi:
        tl.header['sessions'] = sessions
    lt.classify()
    _annotate_levels(tl.rows, lt)
    tl.summary = summarize(tr, tl, g)
    tl.summary['levels'] = lt.summary()
    if multi:
        for k in ('messages', 'windows', 'panels'):
            tl.summary[k] = sum(x[k] for x in kept)
    tl.summary['sec'] = {'frames': round(sec[0], 3), 'state': round(sec[1], 3)}
    if dumplog:
        from . import reconcile
        rec = reconcile.reconcile(tr, tl, dumplog)
        tl.summary['reconcile'] = rec
        tl.summary['annotated_items'] = reconcile.annotate(tl.rows, rec['identities'])
    tl.tracker = tr
    return tl


def _annotate_levels(rows, lt):
    """each row's level: stats 'lv' (levels.LevelTracker node), 'branch', 'special'"""
    import bisect
    iv = lt.index()
    keys = [(s, f0) for s, f0, _, _ in iv]
    for r in rows:
        st = r.get('stats')
        if st is None:
            continue
        s, f = r.get('s') or 0, r.get('f')
        i = bisect.bisect_right(keys, (s, f)) - 1
        nd = lt.nodes[iv[i][3]] if i >= 0 and iv[i][0] == s and iv[i][1] <= f <= iv[i][2] else None
        if nd is not None:
            st['lv'], st['branch'], st['special'] = nd['id'], nd['branch'], nd['special']


def _track_session(tr, tl, g, si, kit_seeded, on_frame):
    """One session (ttyrec) of a game through the tracker; returns whether the starting kit has been seeded."""
    tr.msgs = g.messages
    tr.luck_ctx['s'] = si or 0
    for i, m in enumerate(g.messages):
        m['_i'] = i
    ev = events_of(g)
    turn_arr = g.frames.get('turn')
    nfr = len(turn_arr) if turn_arr is not None else 0
    rows = tl.rows
    cur_turn = None
    last_f = -1
    started = False
    ei = 0
    # frames where the turn counter changes
    change = []
    if nfr:
        import numpy as np
        ta = turn_arr
        idx = np.flatnonzero(ta[1:] != ta[:-1]) + 1
        change = idx.tolist()
    ci = 0
    msgs = g.messages

    def emit(f_last, turn):
        r = row(tr, f_last, turn, g)
        if si is not None:
            r['s'] = si
        rows.append(r)

    no_clock = not nfr or int(turn_arr.max()) < 0
    last_sig = [None]

    def maybe_emit_untimed(f):
        sig = (tr.inv_ver, json.dumps(tr.stats, sort_keys=True, default=str))
        if sig != last_sig[0]:
            last_sig[0] = sig
            emit(f, None)

    while ei < len(ev) or ci < len(change):
        fe = ev[ei][0] if ei < len(ev) else 1 << 60
        fc = change[ci] if ci < len(change) else 1 << 60
        if fc <= fe:
            # turn counter moves at frame fc: the state after frames < fc is the end of the previous turn
            if cur_turn is not None and cur_turn >= 0:
                emit(fc - 1, cur_turn)
            cur_turn = int(turn_arr[fc])
            ci += 1
            continue
        f, _, i, kind, x = ev[ei]
        ei += 1
        if no_clock and f != last_f and last_f >= 0 and tr.stats:
            maybe_emit_untimed(last_f)
        if on_frame is not None and f != last_f and last_f >= 0:
            on_frame(last_f, f - 1, tr)
        last_f = f
        tr.f = f
        tr.turn = int(turn_arr[f]) if f < nfr else tr.turn
        if cur_turn is None and nfr:
            cur_turn = int(turn_arr[f])
        if kind == 'event':
            if x['event'] in ('new_game', 'restore'):
                m = next((mm for mm in msgs if mm['f'] == x['f'] and 'NetHack!' in mm['text']), None)
                if m:
                    hero_from_welcome(tr, m['text'])
                if x['event'] == 'new_game' and not kit_seeded and g.meta.get('interface') != 'curses':
                    seed_kit(tr)
                    kit_seeded = True
                tr.props.seed()
            continue
        if kind == 'msg':
            tr.on_message(x, None)
        elif kind == 'win':
            tr.on_window(x)
        elif kind == 'panel':
            tr.on_panel(x)
        elif kind == 'status':
            tr.on_status(x)
    if on_frame is not None and last_f >= 0:
        on_frame(last_f, max(nfr - 1, last_f), tr)
    if cur_turn is not None and cur_turn >= 0 and nfr:
        emit(nfr - 1, cur_turn)
    elif no_clock and last_f >= 0 and tr.stats:
        maybe_emit_untimed(last_f)
    return kit_seeded


def row(tr, f, turn, g):
    st = tr.stats
    r = {'type': 'turn', 'turn': turn, 'f': f, 't': int(g.frames['t'][f]) if f < len(g.frames['t']) else None}
    s = {k: st[k] for k in ('st', 'st_raw', 'dx', 'co', 'in', 'wi', 'ch', 'align', 'hp', 'hpmax', 'pw', 'pwmax', 'ac',
                            'xl', 'exp', 'hd', 'score', 'loc', 'depth', 'home', 'dungeon', 'gold', 'hunger', 'enc',
                            'conds', 'title') if st.get(k) is not None}
    r['stats'] = s
    if tr.inv_changed:
        cur = tr.inv_rows()
        key = [(x['l'], x['t'], x['q'], tuple(x['w']), x.get('u'), x.get('qu'), tuple(x.get('in') or ())) for x in cur]
        if key != tr.ctx.get('_emitted_inv'):
            tr.ctx['_emitted_inv'] = key
            r['inv'] = cur
        tr._inv_changed = False
    pr = tr.props.rows()
    if pr is not None:
        r['props'] = pr
    c = (tuple(tr.conduct.values()), len(tr.disco), len(tr.called))
    if c != tr.ctx.get('_emitted_kn'):
        tr.ctx['_emitted_kn'] = c
        r['conduct'] = dict(tr.conduct)
        if tr.disco or tr.called:
            r['disco'] = {k: v[0] for k, v in tr.disco.items()}
            r['called'] = dict(tr.called)
    if tr.log:
        r['log'] = tr.log
        tr.log = []
    if tr.emit_ll:
        r['ll'] = tr.last_full
    return r


def summarize(tr, tl, g):
    last = {}
    for r in tl.rows:
        for k in ('inv', 'props'):
            if k in r:
                last[k] = r[k]
    out = {'hero': dict(tr.hero), 'turns': len(tl.rows), 'final_turn': tl.rows[-1]['turn'] if tl.rows else None,
           'final_stats': tl.rows[-1]['stats'] if tl.rows else None, 'final_inv': last.get('inv'),
           'final_props': last.get('props'), 'conduct': dict(tr.conduct), 'disco': {k: v[0] for k, v in tr.disco.items()},
           'called': dict(tr.called), 'spells': tr.props.spells, 'final_identified': tr.final_identified,
           'final_contents': tr.final_contents,
           'final_attributes': tr.final_attributes, 'luck_obs': tr.luck_obs, 'end_f': tr.end_f, 'disco_doubt': sorted(tr.disco_doubt),
           'messages': len(g.messages), 'windows': len(g.windows), 'panels': len(g.panels)}
    return out


def load(path, parse=False):
    """read a timeline JSONL back into full per-turn states (inventory and props carried forward); parse=True adds
    each item's doname fields as 'd' (quan, buc, spe, charges, erosion, base, called, named, worn, ...)"""
    import gzip
    op = gzip.open(path, 'rt') if path.endswith('.gz') else open(path)
    header, rows, summary = None, [], None
    inv, props = [], {}
    with op as f:
        for ln in f:
            r = json.loads(ln)
            if r['type'] == 'game':
                header = r
            elif r['type'] == 'summary':
                summary = r
            else:
                if 'inv' in r:
                    inv = r['inv']
                    if parse:
                        for it in inv:
                            if it.get('t'):
                                it['d'] = D.parse(it['t'])
                if 'props' in r:
                    props = r['props']
                r['inv'], r['props'] = inv, props
                rows.append(r)
    return header, rows, summary


XLOG_ROLE = {'Arc': 'Archeologist', 'Bar': 'Barbarian', 'Cav': 'Caveman', 'Hea': 'Healer', 'Kni': 'Knight', 'Mon': 'Monk',
             'Pri': 'Priest', 'Rog': 'Rogue', 'Ran': 'Ranger', 'Sam': 'Samurai', 'Tou': 'Tourist', 'Val': 'Valkyrie',
             'Wiz': 'Wizard'}
XLOG_RACE = {'Hum': 'human', 'Elf': 'elf', 'Dwa': 'dwarf', 'Gno': 'gnome', 'Orc': 'orc'}


def hero_from_xlog(s):
    """'Val,Dwa,Fem,Law' (xlogfile role, race, gender0, align0) -> track(hero=...)"""
    f = (s.split(',') + [''] * 4)[:4]
    return {'role': XLOG_ROLE.get(f[0], f[0] or None), 'race': XLOG_RACE.get(f[1], f[1] or None),
            'gender': {'Mal': 'male', 'Fem': 'female'}.get(f[2]),
            'align': {'Law': 'lawful', 'Neu': 'neutral', 'Cha': 'chaotic'}.get(f[3])}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('--dumplog')
    ap.add_argument('--out')
    ap.add_argument('--print', choices=('summary', 'final', 'rows'), default='summary')
    ap.add_argument('--hero', help="xlog role,race,gender0,align0, e.g. 'Val,Dwa,Fem,Law' (curses games need it)")
    ap.add_argument('--version', help='xlog version, e.g. 3.4.3 (selects the 3.4.3 level tables and gold rule)')
    ap.add_argument('--wizard', action='store_true', help='wizard-mode game (engine scenarios)')
    a = ap.parse_args()
    tl = track(a.path, dumplog=a.dumplog, hero=hero_from_xlog(a.hero) if a.hero else None, version=a.version,
               wizard=a.wizard)
    if a.out:
        tl.write(a.out)
    if a.print == 'summary':
        s = dict(tl.summary)
        print(json.dumps(s, indent=1)[:20000])
    elif a.print == 'final':
        for it in tl.summary['final_inv'] or []:
            print(it)
    else:
        for r in tl.rows:
            print(json.dumps(r)[:400])


if __name__ == '__main__':
    sys.exit(main())
