"""Regression tests for the fixes listed in eval/FIXES.md: one or more per fix, on the 9 local NAO recordings and the tty
samples (data/samples), the engine ground truth (data/corpus, data/var_disclose) and source-true synthetic streams
(tests/test_state.py game(); the expected states follow the cited NetHack 3.6.6 source). Frame numbers are settled
frames of tracker.frames.process."""
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixlib as L  # noqa: E402
from test_state import game  # noqa: E402
from tracker import doname as D  # noqa: E402
from tracker.state import track  # noqa: E402

PR = L.REC + 'PR-2020-10-24.03:48:31.ttyrec.bz2'
STELLA = L.REC + 'StellaSchnella-2021-03-10.19:07:40.ttyrec.bz2'
TOU = L.REC + 'TouGDQ-2021-02-16.20:32:28.ttyrec.bz2'
VALK15 = L.REC + 'ValkGDQ-2021-01-15.00:56:59.ttyrec.bz2'
VALK26 = L.REC + 'ValkGDQ-2021-01-26.21:31:34.ttyrec.bz2'
WIZ = L.REC + 'WizGDQ-2021-01-31.03:40:51.ttyrec.bz2'
DAVET = L.SAMPLES + 'DaveT-2021-12-17.02:35:48.ttyrec.bz2'
CAYMAN = L.SAMPLES + 'caymanjim-2020-02-20.18:52:50.ttyrec.bz2'
SPIRI = L.SAMPLES + 'spiridion-2018-10-31.22:29:22.ttyrec.bz2'


def _need(p):
    if not os.path.exists(p):
        pytest.skip('data not present: ' + p)
    return p


_CACHE = {}


def at(path, frames, **kw):
    """tracker snapshots at frames (one tracking run per recording and frame set)"""
    key = (path, tuple(sorted(frames)), tuple(sorted(kw.items())))
    if key not in _CACHE:
        _CACHE[key] = L.states(_need(path), frames, **kw)
    return _CACHE[key]


def gt(tier, name, frames):
    """tracker snapshots and the engine truth on a corpus game"""
    p = _need(L.CORPUS + tier + '/' + name + '.nao.ttyrec.bz2')
    st, tl = at(p, frames, wizard=(tier == 'late'))
    tru = L.truth_at(name, tier, frames)
    return st, tl, {f: {i['let']: (D.strip_article(i['text']), i['quan']) for i in tru[f]['inv']} for f in frames}, tru


def text(st, f, l):
    v = st[f]['inv'].get(l)
    return v and v[0]


def quan(st, f, l):
    v = st[f]['inv'].get(l)
    return v and v[1]


# ------------------------------------------------------------------ known bugs 1-6 (REPORT.md section 5 / open issues)

def test_k1_dip_candidate_list_is_a_subset():
    """'What do you want to dip X into? [fkG or ?*]' then '?': the 3-potion list must not remove the other 40+ letters
    (state.py _candidate_list; was 44 letters dropped)"""
    st, _ = at(PR, [2938, 2939])
    assert len(st[2939]['inv']) == len(st[2938]['inv']) >= 40
    assert text(st, 2939, 'e') == 'pick-axe' and 'Magicbane' in text(st, 2939, 'a')


def test_k1_empty_bracket_question_list_is_a_subset():
    """'What do you want to write on? [*]' then '?': with no candidates the list shows the excluded items (getobj
    altlets), 7 of 55 here (PR F2958-2959)"""
    st, _ = at(PR, [2958, 2959])
    assert set(st[2959]['inv']) == set(st[2958]['inv']) and len(st[2959]['inv']) > 40


def test_k1_class_inventory_menu_is_a_subset():
    """DaveT T2806: the `I` class menu ('What type of object do you want an inventory of?') then a weapons-only list"""
    st, _ = at(DAVET, [1999, 2001, 2004])
    assert set(st[2001]['inv']) == set(st[1999]['inv']) == set(st[2004]['inv'])
    assert len(st[2004]['inv']) >= 25


def test_k1_worn_only_display_is_a_subset():
    """'[' (doprarm) lists only worn armor: StellaSchnella F11698 shows U and h of 40+ items"""
    st, _ = at(STELLA, [11697, 11698])
    assert set(st[11698]['inv']) == set(st[11697]['inv']) and len(st[11698]['inv']) > 30


def test_k1_star_list_is_a_full_listing():
    """'*' at a getobj prompt lists the whole inventory (2 pages here): it resyncs like `i`"""
    g = L.game(_need(STELLA))
    st, _ = at(STELLA, [1568])
    listed = {x['letter'] for w in g.windows if w['f'] in (1567, 1568) for x in w['items']
              if 'letter' in x and x['letter'] != '-'}
    assert set(st[1568]['inv']) == listed


def test_k2_later_page_of_a_titled_menu():
    """PR F2261 is page 2 of 'Pick up what?' (the title is on page 1 only): floor items are not the inventory"""
    st, _ = at(PR, [2260, 2261])
    assert st[2261]['inv'] == st[2260]['inv']
    assert text(st, 2261, 'c') == '2 wands of polymorph (0:5)'


def test_k3_score_at_the_last_column():
    """status line 1 ends at column 79: 'S:24' is the whole score (ch_g000000 T15); 'S:5' for a true 58 is cut and
    must read as unknown, never as the previous 8 (ch_g000681 T31)"""
    p = _need(L.CORPUS + 'mid/ch_g000000.nao.ttyrec.bz2')
    tl = track(p)
    r = next(r for r in tl.rows if r['turn'] == 15)
    assert r['stats'].get('score') == 24
    tl = track(_need(L.CORPUS + 'mid/ch_g000681.nao.ttyrec.bz2'))
    r = {r['turn']: r for r in tl.rows}
    assert r[30]['stats'].get('score') == 8 and r[31]['stats'].get('score') is None


def test_k4_speed_timeout():
    """'You feel yourself slowing down.' (timeout.c:595) ends the potion's speed (s531_0000 T426)"""
    st, _, _, tru = gt('late', 's531_0000', [3292, 3293])
    assert st[3292]['timed'].get('fast') == 'msg'
    assert 'fast' not in st[3293]['timed']
    fast = tru[3293]['props'].get('fast')
    assert fast is None or not fast['active'] or fast['intrinsic']
    tl = track(game([(b'You are suddenly moving much faster.', {}), (b'You feel yourself slowing down.', {})]))
    assert 'fast' not in tl.tracker.props.timed


def test_k5_floor_meals_counted():
    """floor meals ('There is a X here; eat it?' answered y) break the food conduct like inventory meals; a resumed meal
    is not counted again (eat.c doeat)"""
    for n in ('ch_g000009', 'ch_g000051', 'ch_g000220'):
        p = _need(L.CORPUS + 'mid/' + n + '.nao.ttyrec.bz2')
        tl = track(p)
        with gzip.open(L.CORPUS + 'mid/' + n + '.state.jsonl.gz', 'rt') as f:
            for ln in f:
                last = ln
        assert tl.tracker.conduct['ate'] == json.loads(last)['conduct']['food'], n


def test_k5_wizard_kit_optional_letters():
    """the Wizard kit's random potions, scrolls and books (u_init.c) get optional placeholders: turn-1 letters match"""
    for n in ('tr_g053382', 'tr_g077432', 'tr_g113235'):
        tl = track(_need(L.CORPUS + 'early/' + n + '.nao.ttyrec.bz2'))
        with gzip.open(L.CORPUS + 'early/' + n + '.state.jsonl.gz', 'rt') as f:
            f.readline()
            s = json.loads(f.readline())
        assert {x['l'] for x in tl.rows[0]['inv']} == {i['let'] for i in s['inv']}, n


def test_k6_nle_object_numbering():
    """objdata.json otyp is the MAIL-on numbering; nle_otyp and tracker/nle_objects.json are NLE's"""
    o = D.objdata()['objects']
    assert [x['nle_otyp'] for x in o if x['nle_otyp'] is not None] == list(range(453))
    mail = [x for x in o if x['nle_otyp'] is None]
    assert len(mail) == 1 and mail[0]['name'] == 'mail'
    assert D.nle_otyp('scroll of blank paper') == 339 and D.obj_lookup('scroll of blank paper')['otyp'] == 340
    assert D.nle_otyp('potion of water') == 297 and D.nle_otyp('pink potion') is None
    nm = json.load(open(os.path.join(L.ROOT, 'tracker/nle_objects.json')))
    assert nm['by_name']['spellbook of dig'] == 340 and nm['num_objects'] == 453
    try:
        from nle import nethack as N
    except Exception:
        return
    for x in o:
        if x['nle_otyp'] is not None and x['name']:
            assert N.objdescr.from_idx(x['nle_otyp']).oc_name == x['name']


# ------------------------------------------------------------------ REVIEW_0 R1-R13

def test_r1_single_candidate_settles():
    """'This apple is delicious!' with one candidate settles the eat; one matching missile settles the throw"""
    tl = track(game([(b'e - 2 apples.', {}), (b'What do you want to eat? [de or ?*]', {'turn': 3}),
                     (b'This apple is delicious!', {'turn': 4}), (b'You finish eating the apple.', {'turn': 4})]))
    assert tl.tracker.inv['e']['q'] == 1 and not tl.tracker.pending
    tl = track(game([(b'e - 3 knives.', {}), (b'f - 4 daggers.', {}), (b'What do you want to throw? [$a-f or ?*]', {'turn': 4}),
                     (b'In what direction?', {'turn': 4}), (b'The knife misses the newt.', {'turn': 5})]))
    assert tl.tracker.inv['e']['q'] == 2 and tl.tracker.inv['f']['q'] == 4
    st, tl, tru, _ = gt('mid', 'ch_g000638', [11088])
    assert len(tl.tracker.pending) <= 2  # was 71 pending uses at F11087


def test_r2_wield_keeps_weapon_tools():
    """wield lists weapon-tools (wield.c wield_objs; invent.c:1531): pick-axes and unicorn horns are not wiped"""
    st, _ = at(PR, [1074])
    assert text(st, 1074, 'e') == 'pick-axe'
    st, _ = at(SPIRI, [420, 422])
    assert text(st, 420, 'z') == '+0 pick-axe (weapon in hand)'
    assert text(st, 422, 'z') == '+0 pick-axe (alternate weapon; not wielded)'
    st, _ = at(VALK15, [5565])
    assert text(st, 5565, 'g') == 'pick-axe (weapon in hand)'
    tl = track(game([(b'f - a unicorn horn.', {}), (b'g - a pick-axe.', {}),
                     (b'What do you want to wield? [- abfg or ?*]', {'turn': 4}), (b'You are empty handed.', {'turn': 5})]))
    assert tl.tracker.inv['f']['t'] == 'unicorn horn' and tl.tracker.inv['g']['t'] == 'pick-axe'


def test_r3_adjust():
    """#adjust (invent.c doorganize): Swapping moves the displaced stack to the source letter (caymanjim F1063), Moving
    frees it, Splitting keeps the rest, Merging removes the merged stacks; no identity is learned"""
    st, _ = at(CAYMAN, [1062, 1063])
    assert text(st, 1062, 'w') == text(st, 1063, 'W') == 'potion called sinv/booze/sick/juice4'
    assert text(st, 1063, 'w') == 'dagger named S'
    cases = [([b'f - a pink potion.', b'g - a dagger.', b'What do you want to adjust? [a-dfg or ?*]',
               b'Swapping: f - a dagger.'], {'f': 'dagger', 'g': 'pink potion'}),
             ([b'f - a pink potion.', b'What do you want to adjust? [a-df or ?*]', b'Moving: z - a pink potion.'],
              {'f': None, 'z': 'pink potion'}),
             ([b'f - 5 darts.', b'What do you want to adjust? [a-df or ?*]', b'Splitting: z - 2 darts.'],
              {'f': '3 darts', 'z': '2 darts'}),
             ([b'f - 5 darts.', b'g - 2 darts.', b'What do you want to adjust? [a-dfg or ?*]', b'Merging: f - 7 darts.'],
              {'f': '7 darts', 'g': None}),
             ([b'f - a ruby potion.', b'g - a potion of healing.', b'h - a ruby potion.',
               b'What do you want to adjust? [a-dfgh or ?*]', b'Swapping: f - a potion of healing.'],
              {'f': 'potion of healing', 'g': 'ruby potion', 'h': 'ruby potion'})]
    for msgs, want in cases:
        tl = track(game([(m, {'turn': 2 + i}) for i, m in enumerate(msgs)]))
        got = {l: (tl.tracker.inv[l]['t'] if l in tl.tracker.inv else None) for l in want}
        assert got == want and not tl.tracker.disco


def test_r4_pickup_into_quiver_and_alternate():
    """a pick-up merging into the quiver or alternate weapon prints the suffix and the count picked up (objnam.c:1207,
    1213; invent.c:908)"""
    tl = track(game([(b'e - 2 +0 daggers (at the ready).', {}), (b'In what direction?', {'turn': 3}),
                     (b'The dagger misses the newt.', {'turn': 4}), (b'e - a +0 dagger (at the ready).', {'turn': 5})]))
    assert tl.tracker.inv['e']['q'] == 2
    tl = track(game([(b'e - a +0 dagger (alternate weapon; not wielded).', {}),
                     (b'e - a +0 dagger (alternate weapon; not wielded).', {'turn': 5})]))
    assert tl.tracker.inv['e']['q'] == 2


def test_r5_picked_back_resolves_one_throw():
    """ch_g000051 F3160 'k - a crude dagger.': only the newest pending throw from k is settled (truth 4, was 1)"""
    st, _, tru, _ = gt('mid', 'ch_g000051', [3160])
    assert quan(st, 3160, 'k') == tru[3160]['k'][1] == 4


def test_r6_no_identity_from_letter_reuse():
    """a new name at a letter is learned only during identification and only for an appearance that can be that type
    (ch_g000008 runed dagger, ch_g000107 brown potion, ch_g000436 scroll labeled STRC PRST SKRZ KRK were wrong)"""
    for n, ap in (('ch_g000008', 'runed dagger'), ('ch_g000107', 'brown potion'),
                  ('ch_g000436', 'scroll labeled STRC PRST SKRZ KRK')):
        tl = track(_need(L.CORPUS + 'mid/' + n + '.nao.ttyrec.bz2'))
        assert ap not in tl.tracker.disco, (n, tl.tracker.disco.get(ap))
    tl = track(game([(b'f - a potion of polymorph.', {}), (b'g - a ruby ring.', {}), (b'h - a ruby ring.', {}),
                     (b'What do you want to dip? [a-dfgh or ?*]', {'turn': 4}),
                     (b'What do you want to dip the ruby ring into? [f or ?*]', {'turn': 4}),
                     (b'g - a ring of conflict.', {'turn': 5})]))
    assert not tl.tracker.disco and tl.tracker.inv['h']['t'] == 'ruby ring' and 'f' not in tl.tracker.inv


def test_r7_tins():
    """a tin is used up once, when eaten or discarded (eat.c use_up_tin), never at the eat answer; a floor tin never
    touches the inventory (ValkGDQ-01-26 F260 removed the bag, TouGDQ F147 a dart, F3112 a food ration)"""
    st, _ = at(VALK26, [259, 261])
    assert text(st, 261, 'w') == text(st, 259, 'w') == 'bag'
    st, _ = at(TOU, [146, 148, 3111, 3113])
    assert quan(st, 148, 'a') == quan(st, 146, 'a') == 31
    assert quan(st, 3113, 's') == quan(st, 3111, 's') == 5
    tl = track(game([(b'f - 3 tins.', {}), (b'What do you want to eat? [f or ?*]', {'turn': 3}),
                     (b'It is not so easy to open this tin.', {'turn': 3}), (b'You succeed in opening the tin.', {'turn': 6}),
                     (b'It smells like newt. Eat it? [yn] (n)', {'turn': 6}), (b'You discard the open tin.', {'turn': 6})]))
    assert tl.tracker.inv['f']['q'] == 2 and tl.tracker.conduct['ate'] == 0
    tl = track(game([(b'f - 3 tins.', {}), (b'What do you want to eat? [f or ?*]', {'turn': 3}),
                     (b'It is not so easy to open this tin.', {'turn': 3}),
                     (b'You give up your attempt to open the tin.', {'turn': 30})]))
    assert tl.tracker.inv['f']['q'] == 3


def test_r8_identification_rules():
    """text-less candidates stay possible; identification messages count only right after the answer (bo_g000525,
    ch_g000265, ch_g000220 were wrong); a stale selection is not marked cursed"""
    for tier, n, ap in (('early', 'bo_g000525', 'cyan potion'), ('mid', 'ch_g000265', 'purple-red potion'),
                        ('mid', 'ch_g000220', 'golden potion')):
        tl = track(_need(L.CORPUS + tier + '/' + n + '.nao.ttyrec.bz2'))
        assert tl.tracker.disco.get(ap, (None,))[0] != 'potion of extra healing', n
    tl = track(game([(b'f - a pink potion.', {}), (b'What do you want to drink? [f or ?*]', {'turn': 4}),
                     (b'This tastes like water.', {'turn': 5}), (b'You begin praying to Tyr.', {'turn': 6}),
                     (b'You finish your prayer.', {'turn': 9}), (b'You feel much better.', {'turn': 9})]))
    assert not tl.tracker.disco
    tl = track(game([(b'f - 2 pink potions.', {}), (b'What do you want to drink? [f or ?*]', {'turn': 3}),
                     (b'You feel a little sleepy.', {'turn': 4}), (b"You can't.  It is cursed.", {'turn': 5})]))
    assert 'cursed' not in tl.tracker.inv['f']['t']


def test_r9_monster_inventory_window():
    """'The water nymph's possessions:' (display_minventory, a probe) is not the hero's inventory (s109_0005)"""
    st, _, tru, _ = gt('late', 's109_0005', [1398, 1403])
    assert text(st, 1403, 'a') == tru[1403]['a'][0] == '+1 dagger'


def test_r10_dip_uses_up_the_potion_dipped_into():
    """PR F2940 '4 potions of water glow with a light blue aura': one holy water is used up (potion.c dodip poof); the
    F2948 '?' list shows k - a potion of holy water"""
    st, _ = at(PR, [2940, 2948])
    assert (text(st, 2940, 'k'), quan(st, 2940, 'k')) == ('potion of holy water', 1)
    assert text(st, 2940, 'G') == text(st, 2948, 'G') == '4 potions of holy water'
    tl = track(game([(b'f - 2 uncursed potions of water.', {}), (b'g - a pink potion.', {}),
                     (b'What do you want to dip? [a-dfg or ?*]', {'turn': 4}),
                     (b'What do you want to dip the pink potion into? [fg or ?*]', {'turn': 4}),
                     (b'Your pink potion dilutes.', {'turn': 5})]))  # dip-into lists every potion (potion.c beverages)
    assert tl.tracker.inv['f']['q'] == 1 and tl.tracker.inv['g']['t'] == 'diluted pink potion'


def test_r11_intrinsics():
    """'You feel momentarily weakened.' proves magic resistance (mcastu.c:446-450), not sustain ability (WizGDQ F10268);
    level gains re-grant only the levels gained (attrib.c adjabil)"""
    st, _ = at(WIZ, [10268])
    assert 'fixed_abil' not in st[10268]['props'] and 'antimagic' in st[10268]['props']
    sys.path.insert(0, os.path.join(L.ROOT, 'eval', 'review0'))
    import probes as PB
    tl = track(PB.game_xl([(b'You feel cooler.', {}), (b'Welcome to experience level 2.', {'xl': 2})]))
    assert 'cold_res' not in tl.tracker.props.rows_dict()
    tl = track(PB.game_xl([(b'Welcome to experience level 7.', {'xl': 7}), (b'You are slowing down.', {'xl': 7}),
                           (b'You feel limber!', {'xl': 7}), (b'Welcome to experience level 8.', {'xl': 8})]))
    assert 'fast' not in tl.tracker.props.rows_dict()


def test_r12_theft_takes_the_stack_with_that_count():
    """ch_g000852 F7023 'The water nymph stole 3 smoky potions.': b (3) goes, not T (1)"""
    st, _, tru, _ = gt('mid', 'ch_g000852', [7022, 7023])
    assert 'b' not in st[7023]['inv'] and 'b' not in tru[7023]
    assert text(st, 7023, 'T') == tru[7023]['T'][0] == 'smoky potion'


def test_r13_silent_curse_and_amnesia():
    """rndcurse (WizGDQ F6741 'You feel as if you need some help.') and forget_objects flag what may have changed"""
    st, _ = at(WIZ, [6740, 6741])
    assert all(v[4] for l, v in st[6741]['inv'].items() if l != '$')
    tl = track(game([(b'f - a potion of healing.', {}), (b'g - a dagger.', {}), (b'Who was that Maud person anyway?', {})]))
    assert tl.tracker.inv['f'].get('u') and not tl.tracker.inv['g'].get('u')


def test_minor_catalogue_effects():
    """R14/R15: weld, over-enchantment, forced weapon drop, 'and weapon', 'Your bag is empty.', hallucinated altar"""
    cases = [([(b'g - a long sword.', {}), (b'What do you want to wield? [- abg or ?*]', {'turn': 3}),
               (b'The long sword welds itself to your hand!', {'turn': 4})], lambda tr: 'weapon' in tr.inv['g']['w']
              and 'weapon' not in tr.inv['a']['w'] and tr.inv['g']['t'].startswith('cursed')),
             ([(b'Your small shield violently glows silver for a while, then evaporates.', {'turn': 4})],
              lambda tr: 'c' not in tr.inv),
             ([(b'You turn into a wolf!', {'turn': 4}), (b'You find you must drop your weapon!', {'turn': 4})],
              lambda tr: 'a' not in tr.inv),
             ([(b'e - a +0 pair of speed boots (being worn).', {}), (b'You turn into a jackal!', {'turn': 5}),
               (b'You drop your gloves and weapon!', {'turn': 5}), (b'You can no longer hold your shield!', {'turn': 5}),
               (b'Your helmet falls to the floor!', {'turn': 5}), (b'Your boots are pushed off your feet!', {'turn': 5})],
              lambda tr: 'e' not in tr.inv and 'a' not in tr.inv),
             ([(b'C - a bag.', {}), (b'You put a +0 dagger into your bag.', {}), (b'Your bag is empty.', {})],
              lambda tr: tr.inv['C'].get('in') == []),
             ([(b'f - a cursed pink potion.', {}), (b'There is a puce flash as a cursed pink potion hits the altar.', {})],
              lambda tr: 'f' not in tr.inv)]
    for pages, ok in cases:
        assert ok(track(game(pages)).tracker), pages


# ------------------------------------------------------------------ REVIEW_1 findings 1-2 (end of game)

def test_end_disclosure_is_not_the_state():
    """caymanjim: 'Do you want to see what you had when you died?' then the identified list; the scored end state is
    the tracker's own (22 same, 8 appearance, 4 called), the list is kept apart as final_identified"""
    tl = track(_need(CAYMAN), dumplog=_need(L.SAMPLES + 'caymanjim-1582224770.nh364.txt'))
    inv_ = tl.summary['reconcile']['inventory']
    assert inv_['both'] == inv_['dumplog_items'] == inv_['tracker_items'] == 34
    assert inv_['type'] == {'same': 22, 'appearance': 8, 'called': 4}
    assert len(tl.summary['final_identified']) == 34 and tl.summary['end_f'] is not None


def test_end_echoed_disclosure_answer():
    """3.4.3 and 3.6.0 echo the answer ('... [ynq] (n) n', a typed message that never reached the prompt rule): the
    end is taken from 'You die...' and nothing changes after it (tmrykr f=1927, MonMon f=2100)"""
    for n in ('tmrykr-2011-01-01.11:40:05', 'MonMon-2018-05-31.12:19:02'):
        seen = []

        def on_frame(f0, f1, tr):
            if tr.end_f is not None:
                seen.append(json.dumps(tr.inv_rows()) + json.dumps(tr.props.rows_dict(), sort_keys=True))
        tl = track(L.game(_need(L.SAMPLES + n + '.ttyrec.bz2')), on_frame=on_frame)
        assert tl.summary['end_f'] is not None and len(set(seen)) == 1, n


def test_end_disclosure_ground_truth_variant():
    """data/var_disclose: the same games replayed with the disclosure prompted: the final inventory equals the one of
    the game without disclosure"""
    d = os.path.join(L.ROOT, 'data/var_disclose')
    names = sorted(os.path.basename(p)[:-4] for p in __import__('glob').glob(d + '/*/*.res'))
    if not names:
        pytest.skip('data/var_disclose not built')
    names = [n for n in names if n in ('bo_g000003', 'bo_g000573', 'ch_g000000', 'ch_g000012', 'ch_g000483')]
    for n in names:
        tier = 'mid' if n.startswith('ch') else 'early'
        a = track(os.path.join(d, tier, n + '.nao.ttyrec.bz2'))
        b = track(os.path.join(L.CORPUS, tier, n + '.nao.ttyrec.bz2'))
        assert a.summary['final_inv'] == b.summary['final_inv'], n
        assert a.summary['end_f'] is not None and a.summary['final_identified'], n


def test_end_attributes_are_not_properties():
    """StellaSchnella: the final attributes window (2 pages) is kept as final_attributes; properties stop changing at
    the first end message"""
    seen = []
    p = _need(STELLA)

    def on_frame(f0, f1, tr):
        if tr.end_f is not None:
            seen.append(json.dumps(tr.props.rows_dict(), sort_keys=True))
    tl = track(L.game(p), on_frame=on_frame)
    assert tl.summary['end_f'] is not None and tl.summary['final_attributes']
    assert len(set(seen)) == 1
