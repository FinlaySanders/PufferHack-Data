"""State tracker tests: item grammar, prompt letter lists, synthetic tty streams for the message rules, and spot checks
on the local NAO games and the engine ground-truth corpus."""
import gzip
import json
import os
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tracker import doname as D  # noqa: E402
from tracker import props as P  # noqa: E402
from tracker.state import expand_letters, load, track  # noqa: E402

REC = '/puffertank/experiments/nld-nao-route-20261006/recordings/'
DUMP = '/puffertank/experiments/nld-nao-route-20261006/dumplogs/'
T0 = 1600000000


def ttyrec(chunks):
    out = b''
    for dt, data in chunks:
        out += struct.pack('<iiI', T0 + int(dt), int(round((dt - int(dt)) * 1e6)), len(data)) + data
    return out


def status(turn, ac=6, gold=0, hp=14):
    return (b'\x1b[23;1HAgent the Stripling            St:16 Dx:12 Co:18 In:9 Wi:10 Ch:7 Lawful\x1b[K'
            b'\x1b[24;1HDlvl:1 $:%d HP:%d(14) Pw:1(1) AC:%d Xp:1/0 T:%d\x1b[K' % (gold, hp, ac, turn))


def game(pages, welcome=b'Hello Agent, welcome to NetHack!  You are a lawful female human Valkyrie.'):
    """24x80 tty stream: the welcome line at turn 1, then one page per item: (message bytes, status kwargs)"""
    ch = [(0.0, b'\x1b[2J\x1b[H' + welcome + status(1))]
    t = 1.0
    for i, (msg, kw) in enumerate(pages):
        kw = dict(kw)
        turn = kw.pop('turn', i + 2)
        ch.append((t, b'\x1b[H' + msg + b'\x1b[K' + status(turn, **kw)))
        t += 1.0
    ch.append((t + 1, b'\x1b[24;79H'))
    return ttyrec(ch)


def inv(tl):
    tr = tl.tracker
    return {l: it['t'] for l, it in tr.inv.items()}


# ---------------------------------------------------------------- item grammar

def test_doname_roundtrip_and_fields():
    for t in ('a blessed rustproof +2 long sword named Excalibur (weapon in hand)', '2 uncursed food rations',
              'an uncursed thoroughly burnt +0 pair of leather gloves (being worn)', 'a wand of digging (0:5)',
              'a cursed potion called juice', 'a partly eaten lichen corpse', 'an uncursed bag of holding containing 3 items',
              'a scroll labeled FOO BAR (unpaid, 20 zorkmids)', '38 +0 ya (in quiver)', 'a magic lamp (lit)'):
        d = D.parse(t)
        assert D.render(d) == D.strip_article(t), t
    d = D.parse('an uncursed very rusty +1 pair of iron shoes (being worn)')
    assert (d['buc'], d['eros1'], d['spe'], d['base'], d['worn']) == ('uncursed', 2, 1, 'pair of iron shoes', ['worn'])
    d = D.parse('3 blessed +2 darts (at the ready)')
    assert (d['quan'], d['worn']) == (3, ['quiver'])
    assert D.parse('a ring of levitation (on left hand)')['worn'] == ['left_ring']


def test_plural_singular_follow_objnam():
    for s, p in (('dagger', 'daggers'), ('ya', 'ya'), ('knife', 'knives'), ('pair of boots', 'pair of boots'),
                 ('potion of water', 'potions of water'), ('fortune cookie', 'fortune cookies'), ('cream pie', 'cream pies'),
                 ('shuriken', 'shuriken'), ('lump of royal jelly', 'lumps of royal jelly'), ('ruby', 'rubies')):
        assert D.makeplural(s) == p and D.makesingular(p) == s


def test_appearance_groups_and_cut_rows():
    assert {t['name'] for t in D.types_for('pair of jungle boots')} >= {'speed boots', 'levitation boots'}
    assert [t['name'] for t in D.types_for('agate stone')] == ['agate']
    assert D.classify('crested helmet') == '[' and D.classify('pink potion') == '!' and D.classify('gunyoki') == '%'
    assert D.complete_cut('uncursed +1 silver dragon scale mail (bei')[0] == 'uncursed +1 silver dragon scale mail (being worn)'
    assert D.complete_cut('cursed thoroughly burnt +0 pair of speed')[0] == 'cursed thoroughly burnt +0 pair of speed boots'


def test_prompt_letter_lists():
    assert expand_letters('$a-cfA-C or ?*') == (list('$abcfABC'), False)
    assert expand_letters('- ab or ?*') == (['a', 'b'], True)
    assert expand_letters('*') == ([], False)


# ---------------------------------------------------------------- synthetic streams

def test_kit_pickup_drop_and_gold():
    tl = track(game([(b'e - 2 daggers.', {}), (b'e - a dagger.', {}), (b'You drop 2 daggers.', {}),
                     (b'$ - 12 gold pieces.', {'gold': 12})]))
    assert tl.header['hero'] == {'role': 'Valkyrie', 'race': 'human', 'align': 'lawful', 'gender': 'female'}
    i = inv(tl)
    assert i['a'] == '+1 long sword (weapon in hand)' and i['c'].startswith('uncursed +3 small shield')
    assert i['e'] == 'dagger' and tl.tracker.inv['e']['q'] == 1  # 2 picked up, 1 merged in, 2 dropped
    assert i['$'] == '12 gold pieces'
    p = tl.tracker.props.rows_dict()
    assert p['cold_res'] == ['exper'] and p['stealth'] == ['exper']  # Valkyrie level 1, silent (attrib.c)


def test_class_complete_prompt_removes_and_adds():
    tl = track(game([(b'f - a pink potion.', {}), (b'g - a ruby potion.', {}),
                     (b'What do you want to drink? [gh or ?*]', {'turn': 4})]))
    i = inv(tl)
    assert 'f' not in i and i['g'] == 'ruby potion'
    assert tl.tracker.inv['h']['k'] == 'placeholder' and tl.tracker.inv['h']['c'] == '!'


def test_quaff_removes_single_candidate_and_call_names_type():
    tl = track(game([(b'f - a pink potion.', {}), (b'What do you want to drink? [f or ?*]', {'turn': 3}),
                     (b'You feel much better.', {'turn': 4})]))
    assert 'f' not in tl.tracker.inv
    assert tl.tracker.disco.get('pink potion', (None,))[0] == 'potion of extra healing'


def test_wear_ac_gives_enchantment():
    tl = track(game([(b'f - a pair of jungle boots.', {}), (b'What do you want to wear? [f or ?*]', {'turn': 3}),
                     (b'You finish your dressing maneuver.', {'turn': 5, 'ac': 3})]))
    it = tl.tracker.inv['f']
    assert it['t'] == '+2 pair of jungle boots (being worn)' and it['w'] == ['boots'] and it['k'] == 'ac-inferred'


def test_throw_is_resolved_and_thrown_item_returns():
    tl = track(game([(b'What do you want to throw? [$ab or ?*]', {}), (b'In what direction?', {'turn': 2}),
                     (b'The dagger misses the newt.', {'turn': 3}), (b'b - a +0 dagger (alternate weapon; not wielded).', {})]))
    assert tl.tracker.inv['b']['t'] == '+0 dagger (alternate weapon; not wielded)'


def test_corpse_intrinsic_and_level_loss():
    tl = track(game([(b'You feel a strange mental acuity.', {}), (b'Your senses fail!', {})]))
    seen = [r['props']['p'] for r in tl.rows if 'props' in r]
    assert any('telepat' in p for p in seen) and 'telepat' not in tl.tracker.props.rows_dict()


def test_timeline_roundtrip(tmp_path):
    tl = track(game([(b'e - 2 daggers.', {}), (b'You see here a newt corpse.', {})]))
    out = str(tmp_path / 'x.jsonl.gz')
    tl.write(out)
    h, rows, s = load(out)
    assert h['interface'] == 'tty' and s['final_turn'] == rows[-1]['turn']
    assert all('inv' in r for r in rows) and rows[-1]['inv'] == rows[1]['inv']


# ---------------------------------------------------------------- local NAO games and the ground truth corpus

def _need(p):
    if not os.path.exists(p):
        pytest.skip('local data not present: ' + p)
    return p


@pytest.mark.parametrize('name,dump', [('StellaSchnella-2021-03-10.19:07:40', 'StellaSchnella-1615403260.nh366.txt'),
                                       ('WizGDQ-2021-01-31.03:40:51', 'WizGDQ-1612064451.nh366.txt')])
def test_curses_game_matches_dumplog(name, dump):
    from tracker import dumplog as DL
    from tracker.state import RACE_ADJ, ROLE_NAMES
    dl = DL.load(_need(DUMP + dump))
    hero = {'role': ROLE_NAMES.get(dl['role']), 'race': RACE_ADJ.get(dl['race']), 'align': dl['align'].lower()}
    tl = track(_need(REC + name + '.ttyrec.bz2'), dumplog=DUMP + dump, hero=hero)
    rc = tl.summary['reconcile']
    inv_ = rc['inventory']
    assert rc['complete'] and rc['status']['equal'] == rc['status']['fields']
    assert inv_['both'] == inv_['dumplog_items'] and not inv_['missing']
    assert inv_['type'].get('mismatch', 0) == 0 and inv_['quan_equal'] >= inv_['both'] - 1
    assert inv_['buc_equal'] == inv_['buc_shown'] and inv_['worn_equal'] >= inv_['both'] - 1
    w = rc['conduct']['wishes']
    assert abs(w[0] - w[1]) <= 1
    assert len(rc['props']['with_identities']['missed']) <= 1 and len(rc['props']['with_identities']['extra']) <= 1


def test_role_from_status_title():
    from tracker.state import role_from_title
    assert role_from_title('StellaSchnella the Evoker') == 'Wizard'
    assert role_from_title('Agent the Stripling') == 'Valkyrie' and role_from_title('Aoei the Acoly') == 'Priest'


def test_tty_sample_matches_dumplog():
    S = os.path.join(ROOT, 'data/samples/')
    tl = track(_need(S + 'caymanjim-2020-02-20.18:52:50.ttyrec.bz2'), dumplog=_need(S + 'caymanjim-1582224770.nh364.txt'))
    inv_ = tl.summary['reconcile']['inventory']
    # the end state is the tracker's own, not the identified disclosure list (eval/FIXES.md, REVIEW_1 finding 1)
    assert inv_['both'] == inv_['dumplog_items'] == inv_['tracker_items']
    assert not inv_['type'].get('mismatch') and sum(inv_['type'].values()) == inv_['both']


def test_ground_truth_game_with_inventory_checks():
    d = os.path.join(ROOT, 'data/corpus_inv/mid')
    name = 'ch_g000009'
    _need(os.path.join(d, name + '.state.jsonl.gz'))
    states = []
    with gzip.open(os.path.join(d, name + '.state.jsonl.gz'), 'rt') as f:
        f.readline()
        for ln in f:
            s = json.loads(ln)
            if s['wait'] == 'cmd':
                states.append(s)
    frames = [s['frame'] for s in states]
    tot = [0, 0, 0]
    pos = [0]

    def on_frame(f0, f1, tr):
        i = pos[0]
        while i < len(frames) and frames[i] < f0:
            i += 1
        while i < len(frames) and frames[i] <= f1:
            for it in states[i]['inv']:
                k = tr.inv.get(it['let'])
                tot[0] += 1
                tot[1] += k is not None
                tot[2] += k is not None and k.get('t') == D.strip_article(it['text'])
            i += 1
        pos[0] = i
    track(os.path.join(d, name + '.nao.ttyrec.bz2'), on_frame=on_frame)
    assert tot[1] / tot[0] > 0.99 and tot[2] / tot[0] > 0.85
