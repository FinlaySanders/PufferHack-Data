"""State tracker tests: item grammar, prompt letter lists, synthetic tty streams for the
message rules, the trajectory writer, and spot checks on the local NAO games and the engine ground-truth corpus."""
import bz2
import gzip
import json
import os
import struct
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tracker import binding as c  # noqa: E402
from tracker import trajectory  # noqa: E402

REC = os.path.join(ROOT, 'tests/data/human/recordings/')
DUMP = os.path.join(ROOT, 'tests/data/human/dumplogs/')
T0 = 1600000000
OBJ = {x['otyp']: x for x in json.load(open(os.path.join(ROOT, 'nethack/objdata.json')))['objects']}


def ttyrec(chunks):
    out = b''
    for dt, data in chunks:
        out += struct.pack('<iiI', T0 + int(dt), int(round((dt - int(dt)) * 1e6)), len(data)) + data
    return out


def status(turn, ac=6, gold=0, hp=14, xl=1, title=b'Agent the Stripling', align=b'Lawful', hunger=b''):
    return (b'\x1b[23;1H%s            St:16 Dx:12 Co:18 In:9 Wi:10 Ch:7 %s\x1b[K'
            b'\x1b[24;1HDlvl:1 $:%d HP:%d(14) Pw:1(1) AC:%d Xp:%d/%d T:%d%s\x1b[K'
            % (title, align, gold, hp, ac, xl, 20 * (xl - 1), turn, b' ' + hunger if hunger else b''))


def game(pages, welcome=b'Hello Agent, welcome to NetHack!  You are a lawful female human Valkyrie.', title=b'Agent the Stripling'):
    """24x80 tty stream: the welcome line at turn 1, then one page per item: (message bytes, status kwargs)"""
    al = {k: v for k, v in (pages[0][1] if pages else {}).items() if k == 'align'}  # the status shows the hero's alignment from the start
    ch = [(0.0, b'\x1b[2J\x1b[H' + welcome + status(1, title=title, **al))]
    t = 1.0
    for i, (msg, kw) in enumerate(pages):
        kw = dict(kw)
        turn = kw.pop('turn', i + 2)
        ch.append((t, b'\x1b[H' + msg + b'\x1b[K' + status(turn, title=title, **kw)))
        t += 1.0
    ch.append((t + 1, b'\x1b[24;79H'))
    return ttyrec(ch)


def inv(tl):
    return {l: it['t'] for l, it in tl.tracker.inv.items()}


# ---------------------------------------------------------------- item grammar

def test_doname_roundtrip_and_fields():
    for t in ('a blessed rustproof +2 long sword named Excalibur (weapon in hand)', '2 uncursed food rations',
              'an uncursed thoroughly burnt +0 pair of leather gloves (being worn)', 'a wand of digging (0:5)',
              'a cursed potion called juice', 'a partly eaten lichen corpse', 'an uncursed bag of holding containing 3 items',
              'a scroll labeled FOO BAR (unpaid, 20 zorkmids)', '38 +0 ya (in quiver)', 'a magic lamp (lit)'):
        d = c.doname(t)
        assert d['render'] == d['strip'], t
    d = c.doname('an uncursed very rusty +1 pair of iron shoes (being worn)')['parse']
    assert (d['buc'], d['eros1'], d['spe'], d['base'], d['worn']) == ('uncursed', 2, 1, 'pair of iron shoes', ['worn'])
    d = c.doname('3 blessed +2 darts (at the ready)')['parse']
    assert (d['quan'], d['worn']) == (3, ['quiver'])
    assert c.doname('a ring of levitation (on left hand)')['parse']['worn'] == ['left_ring']


def test_plural_singular_follow_objnam():
    for s, p in (('dagger', 'daggers'), ('ya', 'ya'), ('knife', 'knives'), ('pair of boots', 'pair of boots'),
                 ('potion of water', 'potions of water'), ('fortune cookie', 'fortune cookies'), ('cream pie', 'cream pies'),
                 ('shuriken', 'shuriken'), ('lump of royal jelly', 'lumps of royal jelly'), ('ruby', 'rubies')):
        assert c.doname(s)['plural_text'] == p and c.doname(p)['singular_text'] == s


def test_appearance_groups_and_cut_rows():
    assert {OBJ[k]['name'] for k in c.doname('pair of jungle boots')['types']} >= {'speed boots', 'levitation boots'}
    assert [OBJ[k]['name'] for k in c.doname('agate stone')['types']] == ['agate']
    assert [c.doname(t)['cls'] for t in ('crested helmet', 'pink potion', 'gunyoki')] == ['[', '!', '%']
    assert c.complete_cut('uncursed +1 silver dragon scale mail (bei')[0] == 'uncursed +1 silver dragon scale mail (being worn)'
    assert c.complete_cut('cursed thoroughly burnt +0 pair of speed')[0] == 'cursed thoroughly burnt +0 pair of speed boots'


def test_prompt_letter_lists():
    assert c.expand_letters('$a-cfA-C or ?*') == (list('$abcfABC'), False)
    assert c.expand_letters('- ab or ?*') == (['a', 'b'], True)
    assert c.expand_letters('*') == ([], False)


# ---------------------------------------------------------------- synthetic streams

def test_kit_pickup_drop_and_gold():
    tl = c.track(game([(b'e - 2 daggers.', {}), (b'e - a dagger.', {}), (b'You drop 2 daggers.', {}),
                       (b'$ - 12 gold pieces.', {'gold': 12})]))
    assert tl.header['hero'] == {'role': 'Valkyrie', 'race': 'human', 'gender': 'female', 'align': 'lawful'}
    i = inv(tl)
    assert i['a'] == '+1 long sword (weapon in hand)' and i['c'].startswith('uncursed +3 small shield')
    assert i['e'] == 'dagger' and tl.tracker.inv['e']['q'] == 1  # 2 picked up, 1 merged in, 2 dropped
    assert i['$'] == '12 gold pieces'
    assert tl.tracker.inv['a'].get('rk') == 1 and not tl.tracker.inv['e'].get('rk')  # u_init.c: the kit's proofing is known
    p = tl.tracker.props.rows_dict()
    assert p['cold_res'] == ['exper'] and p['stealth'] == ['exper']  # Valkyrie level 1, silent (attrib.c)


def test_class_complete_prompt_removes_and_adds():
    tl = c.track(game([(b'f - a pink potion.', {}), (b'g - a ruby potion.', {}),
                       (b'What do you want to drink? [gh or ?*]', {'turn': 4})]))
    i = inv(tl)
    assert 'f' not in i and i['g'] == 'ruby potion'
    assert tl.tracker.inv['h']['k'] == 'placeholder' and tl.tracker.inv['h']['c'] == '!'


def test_quaff_removes_single_candidate_and_call_names_type():
    tl = c.track(game([(b'f - a pink potion.', {}), (b'What do you want to drink? [f or ?*]', {'turn': 3}),
                       (b'You feel much better.', {'turn': 4})]))
    assert 'f' not in tl.tracker.inv
    assert tl.tracker.disco.get('pink potion') == 'potion of extra healing'


def test_zap_spends_a_shown_charge():
    tl = c.track(game([(b'f - a wand of digging (0:1).', {}), (b'What do you want to zap? [f or ?*]', {'turn': 3}),
                       (b'In what direction?', {'turn': 3}), (b'What do you want to zap? [f or ?*]', {'turn': 4}),
                       (b'In what direction?', {'turn': 4}), (b'What do you want to zap? [f or ?*]', {'turn': 5}),
                       (b'Nothing happens.', {'turn': 5})]))
    assert inv(tl)['f'] == 'wand of digging (0:0)'  # zap.c zappable: one a zap, none below 0
    tl = c.track(game([(b'g - an expensive camera (0:3).', {}), (b'What do you want to use or apply? [g or ?*]', {'turn': 3}),
                       (b'In what direction?', {'turn': 3}), (b'What do you want to zap? [h or ?*]', {'turn': 5}),
                       (b'x - 2 darts.', {'turn': 6})]))
    assert inv(tl)['g'] == 'expensive camera (0:2)' and 'x' in inv(tl)  # a cancelled prompt prints nothing: no charge


def test_zap_letter_not_shown():
    """tty does not echo getobj's answer: the wands that can be the one are flagged uc, one alone that fits is spent"""
    wands = [(b'f - a wand of digging (0:4).', {}), (b'g - a wand of death (0:5).', {}), (b'h - a wand of light (0:3).', {})]
    tl = c.track(game(wands + [(b'What do you want to zap? [fgh or ?*]', {'turn': 3}), (b'In what direction?', {'turn': 3}),
                               (b'You hear some noises in the distance.', {'turn': 3})]))
    i = tl.tracker.inv
    assert i['f'].get('uc') and i['g'].get('uc') and not i['h'].get('uc')  # light is NODIR (zap.c dozap)
    assert not i['f'].get('u')  # the rest of the wand is as shown
    for shown in (b'The death ray bounces!', b'You kill the newt!'):  # zap.c buzz names the ray; digging kills nothing
        tl = c.track(game(wands + [(b'What do you want to zap? [fgh or ?*]', {'turn': 3}), (b'In what direction?', {'turn': 3}),
                                   (shown, {'turn': 3})]))
        assert inv(tl)['g'] == 'wand of death (0:4)' and not tl.tracker.inv['f'].get('uc')
    tl = c.track(game(wands[:1] + [(b's - a wand of striking (0:3).', {}), (b'What do you want to zap? [fs or ?*]', {'turn': 3}),
                                   (b'In what direction?', {'turn': 3}), (b'The wand misses the newt.', {'turn': 3})]))
    assert inv(tl)['s'] == 'wand of striking (0:2)' and inv(tl)['f'] == 'wand of digging (0:4)'  # zap.c bhitm
    tl = c.track(game(wands + [(b'd - a wand of death (0:2).', {}), (b'What do you want to zap? [dfgh or ?*]', {'turn': 3}),
                               (b'In what direction?', {'turn': 3}), (b'The death ray bounces!', {'turn': 3})]))
    i = tl.tracker.inv
    assert i['d'].get('uc') and i['g'].get('uc') and not i['f'].get('uc')  # two can be the one: the digging is not
    tl = c.track(game(wands[::2] + [(b'What do you want to zap? [fh or ?*]', {'turn': 3}), (b'In what direction?', {'turn': 3})]))
    assert inv(tl)['f'] == 'wand of digging (0:3)'
    tl = c.track(game(wands[1:2] + [(b'What do you want to write with? [- g or ?*]', {'turn': 3}),
                                    (b'You write in the dust with your fingertip.', {'turn': 3})]))
    assert inv(tl)['g'] == 'wand of death (0:5)' and not tl.tracker.inv['g'].get('uc')  # engrave.c: the fingers
    tl = c.track(game(wands[1:2] + [(b'What do you want to write with? [- g or ?*]', {'turn': 3}),
                                    (b'Do you want to add to the current engraving? [ynq] (y)', {'turn': 3}),
                                    (b'You add to the writing in the dust with your fingertip.', {'turn': 3})]))
    assert inv(tl)['g'] == 'wand of death (0:5)' and not tl.tracker.inv['g'].get('uc')


def test_unseen_changes_flag_only_their_fields():
    """an unechoed use may have taken one of each candidate (invent.c useup): only the counts, between bounds; "Some of
    your" is 2 to all but one of the stack (zap.c destroy_item); rndcurse touches only BUC (sit.c)"""
    tl = c.track(game([(b'f - 2 pink potions.', {}), (b'g - a ruby potion.', {}), (b'What do you want to drink? [fg or ?*]', {'turn': 4}),
                       (b'This tastes like water.', {'turn': 5})]))
    i = tl.tracker.inv
    assert i['f'].get('uq') == [1, 2] and i['g'].get('uq') == [0, 1] and not (i['f'].get('ua') or i['f'].get('ub'))
    tl = c.track(game([(b'f - 5 pink potions.', {}), (b'Some of your pink potions boil and explode!', {'turn': 4})]))
    assert tl.tracker.inv['f']['q'] == 3 and tl.tracker.inv['f'].get('uq') == [1, 3]
    tl = c.track(game([(b'f - 2 cursed pink potions.', {}), (b'g - a dagger.', {}), (b'You feel as if you need some help.', {'turn': 4})]))
    i = tl.tracker.inv
    assert i['g'].get('ub') and not i['f'].get('ub') and not (i['g'].get('ua') or i['g'].get('uq'))


def test_yummy_fruit_names_the_eaten_stack():
    tl = c.track(game([(b'z - 2 slime molds.', {}), (b'What do you want to eat? [dz or ?*]', {'turn': 3}),
                       (b'My, this is a yummy slime mold!', {'turn': 4})]))
    assert inv(tl)['z'] == 'slime mold' and inv(tl)['d'] == 'uncursed food ration'


def test_wear_ac_gives_enchantment():
    tl = c.track(game([(b'f - a pair of jungle boots.', {}), (b'What do you want to wear? [f or ?*]', {'turn': 3}),
                       (b'You finish your dressing maneuver.', {'turn': 5, 'ac': 3})]))
    it = tl.tracker.inv['f']
    assert it['t'] == '+2 pair of jungle boots (being worn)' and it['w'] == ['boots'] and it['k'] == 'ac-inferred'


def test_throw_is_resolved_and_thrown_item_returns():
    tl = c.track(game([(b'What do you want to throw? [$ab or ?*]', {}), (b'In what direction?', {'turn': 2}),
                       (b'The dagger misses the newt.', {'turn': 3}), (b'b - a +0 dagger (alternate weapon; not wielded).', {})]))
    assert tl.tracker.inv['b']['t'] == '+0 dagger (alternate weapon; not wielded)'


def test_corpse_intrinsic_and_level_loss():
    tl = c.track(game([(b'You feel a strange mental acuity.', {}), (b'Your senses fail!', {})]))
    seen = [r['props']['p'] for r in tl.rows if 'props' in r]
    assert any('telepat' in p for p in seen) and 'telepat' not in tl.tracker.props.rows_dict()


def test_level_and_points_kept_while_polymorphed(tmp_path):
    """HD: in place of Xp: leaves u.ulevel and u.uexp as they were; the status line shows them again when the form ends"""
    hd = (b'\x1b[23;1HAgent the wererat            St:16 Dx:12 Co:18 In:9 Wi:10 Ch:7 Lawful\x1b[K'
          b'\x1b[24;1HDlvl:1 $:0 HP:12(12) Pw:1(1) AC:6 HD:2 T:101\x1b[K')
    ch = [(0.0, b'\x1b[2J\x1b[H' + b'Hello Agent, welcome to NetHack!  You are a lawful female human Valkyrie.' + status(1)),
          (1.0, b'\x1b[HYou feel more experienced.\x1b[K' + status(100, xl=6)),
          (2.0, b'\x1b[HYou turn into a wererat!\x1b[K' + hd),
          (3.0, b'\x1b[24;79H')]
    d = tmp_path / 'g'
    d.mkdir()
    (d / 's.ttyrec.bz2').write_bytes(bz2.compress(ttyrec(ch)))
    (d / 'game.json').write_text(json.dumps({'id': 'test/g', 'version': '3.6.6', 'sessions': ['s.ttyrec.bz2']}))
    out = str(tmp_path / 'g.jsonl.gz')
    subprocess.run([os.path.join(ROOT, 'build/phtrack'), str(d), out, 'test'], capture_output=True, text=True, check=True)
    it = trajectory.read(out)
    next(it)
    last = [st for _, st in it][-1]
    s = last['stats']
    assert last['turn'] == 101 and s.get('xl') == 6 and s.get('exp') == 100 and 'wererat' in json.dumps(last.get('props'))


def test_meal_conducts_with_the_item_unseen():
    """eat.c doeat counts the conducts before the first bite: a floor meal whose first bite reveals a hider (the reveal speaks
    before "You stop eating"), and a meal whose letter never shows (rotten food) when every candidate breaks the same conducts"""
    tl = c.track(game([(b'There is a food ration here; eat it? [ynq] (n)', {'turn': 10}),
                       (b'A garter snake was hidden under an iguana corpse!', {'turn': 10}), (b'The garter snake bites!', {'turn': 10}),
                       (b'You stop eating the food ration.', {'turn': 10}),
                       (b'f - a tripe ration.', {'turn': 20}), (b'g - 2 tripe rations.', {'turn': 21}),
                       (b'What do you want to eat? [fg or ?*]', {'turn': 30}), (b'Blecch!  Rotten food!', {'turn': 30})]))
    cd = tl.tracker.conduct
    assert cd['ate'] == 2 and cd['unvegan'] == 1 and cd['unvegetarian'] == 1


def test_lycanthropy_species_from_the_nearest_were(tmp_path):
    tl = c.track(game([(b'You hit the wererat!', {'turn': 100}), (b'You feel feverish.', {'turn': 100}),
                       (b'You turn into a werewolf!', {'turn': 160}), (b'You feel purified.', {'turn': 200})]))
    seen = [r['props'].get('lycanthropy') for r in tl.rows if 'props' in r]
    assert 'wererat' in seen and 'werewolf' in seen and seen[-1] is None
    # the ledger's view (the trajectory's lycn): a prayer that can succeed (timeout 300 - 120 <= 200, no anger) cures it,
    # its message unseen
    d = tmp_path / 'g'
    d.mkdir()
    (d / 's.ttyrec.bz2').write_bytes(bz2.compress(game([(b'The werejackal bites!', {'turn': 100}), (b'You feel feverish.', {'turn': 100}),
                                                        (b'You see here a newt corpse.', {'turn': 110}), (b'You begin praying to Anhur.', {'turn': 120}),
                                                        (b'You see here a newt corpse.', {'turn': 130})])))
    (d / 'game.json').write_text(json.dumps({'id': 'test/g', 'version': '3.6.6', 'sessions': ['s.ttyrec.bz2']}))
    out = str(tmp_path / 'g.jsonl.gz')
    subprocess.run([os.path.join(ROOT, 'build/phtrack'), str(d), out, 'test'], capture_output=True, text=True, check=True)
    it = trajectory.read(out)
    next(it)
    lycn = [(st.get('turn'), st.get('lycn')) for _, st in it]
    assert (110, 'werejackal') in lycn and all(v is None for t, v in lycn if t >= 121), lycn


def test_alignment_record_from_kills_growls_and_meals(tmp_path):
    """the ledger's record (ledger.c lg_piety): a pet killed is -15 and its worth, once even when the thunder follows; a growl
    is setmangry's -1 only with the hero's blow on that monster in the turn; a Monk's "You feel guilty." -1; the prompt and
    the "gets angry!" of one monster charge once; a kill's turn holds it"""
    def records(pages, **kw):
        d = tmp_path / str(len(list(tmp_path.iterdir())))
        d.mkdir()
        (d / 's.ttyrec.bz2').write_bytes(bz2.compress(game(pages, **kw)))
        (d / 'game.json').write_text(json.dumps({'id': 'test/g', 'version': '3.6.6', 'sessions': ['s.ttyrec.bz2']}))
        subprocess.run([os.path.join(ROOT, 'build/phtrack'), str(d), str(d / 'g.jsonl.gz'), 'test'], capture_output=True, text=True, check=True)
        it = trajectory.read(str(d / 'g.jsonl.gz'))
        next(it)
        return {st.get('turn'): st.get('record') for _, st in it}
    sam = b'Hello Agent, welcome to NetHack!  You are a lawful male human Samurai.'
    r = records([(b'You swap places with your kitten.', {}), (b'You kill the poor kitten!', {'turn': 50}), (b'You see here a newt corpse.', {'turn': 60})])
    assert r[50] == -5 and r[60] == -5
    r = records([(b'Hachi yelps!', {}), (b'You kill poor Hachi!', {'turn': 30}), (b'You hear the rumble of distant thunder...', {'turn': 30}),
                 (b'You see here a newt corpse.', {'turn': 31})], welcome=sam)
    assert r[31] == -5
    r = records([(b'Hachi yelps!', {}), (b'You hear the rumble of distant thunder...', {'turn': 30}), (b'You see here a newt corpse.', {'turn': 31})], welcome=sam)
    assert r[31] == -5
    r = records([(b'In what direction?', {'turn': 20}), (b'The pony neighs!  The dagger hits the pony.', {'turn': 20}), (b'You see here a newt corpse.', {'turn': 30}),
                 (b'The pony neighs!', {'turn': 40}), (b'You see here a newt corpse.', {'turn': 41})])
    assert r[20] == 9 and r[30] == 9 and r[41] == 9
    monk = b'Hello Agent, welcome to NetHack!  You are a lawful male human Monk.'
    r = records([(b'You feel guilty.', {'turn': 20}), (b'You feel guilty.', {'turn': 21}), (b'You see here a newt corpse.', {'turn': 30})], welcome=monk)
    assert r[21] == 8
    r = records([(b'You feel guilty.', {'turn': 20}), (b'You see here a newt corpse.', {'turn': 30})])  # read.c: a confused scroll of punishment
    assert r[30] == 10
    r = records([(b'Really attack the watchman? [yn] (n)', {'turn': 30}), (b'The watchman gets angry!', {'turn': 30}),
                 (b'The watch captain gets angry!', {'turn': 30}), (b'You see here a newt corpse.', {'turn': 31})])
    assert r[30] == 8
    # a prompt no blow follows was declined; one a blow follows with no anger said is the -1 (a silent species); two of one species
    # angered are two; a bystander that exclaims or flees is one more, but not one told after the hero's next blow (the victim)
    r = records([(b'Really attack the dwarf? [yn] (n)', {'turn': 30}), (b'You see here a newt corpse.', {'turn': 31}),
                 (b'Really attack the dwarf? [yn] (n)', {'turn': 35}), (b'You hit the dwarf!', {'turn': 35}), (b'You see here a newt corpse.', {'turn': 36}),
                 (b'The gnome lord gets angry!', {'turn': 40}), (b'The gnome lord gets angry!', {'turn': 40}), (b'"Gasp!"', {'turn': 40}),
                 (b'The dwarf gets angry!', {'turn': 50}), (b'The gnome turns to flee.', {'turn': 50}), (b'You see here a newt corpse.', {'turn': 51}),
                 (b'The dwarf gets angry!  The dagger hits the dwarf.', {'turn': 60}), (b'You hit the dwarf!  The dwarf turns to flee.', {'turn': 60}),
                 (b'You see here a newt corpse.', {'turn': 61})])
    assert r[31] == 10 and r[36] == 9 and r[40] == 6 and r[51] == 4 and r[61] == 3
    # an unseen peaceful: "It growls!" with the hero's blow on it
    r = records([(b'In what direction?', {'turn': 20}), (b'It growls!  The dagger hits it.', {'turn': 20}), (b'You see here a newt corpse.', {'turn': 21})])
    assert r[21] == 9
    # a species that cannot growl: a chaotic's first blow on a homunculus (coaligned, alignment -7) takes it as peaceful (-1), its kill
    # a peaceful's worth (-21); a lawful's homunculus is a hostile's +7 (the cap 10)
    cha = {'align': b'Chaotic'}
    r = records([(b'In what direction?', {'turn': 20, **cha}), (b'The dart hits the homunculus.', {'turn': 20, **cha}),
                 (b'In what direction?', {'turn': 21, **cha}), (b'The dart hits the homunculus.', {'turn': 21, **cha}),
                 (b'You kill the homunculus!', {'turn': 22, **cha}), (b'You see here a newt corpse.', {'turn': 23, **cha})],
                welcome=b'Hello Agent, welcome to NetHack!  You are a chaotic male orcish Barbarian.')
    assert r[21] == 9 and r[23] == -12
    r = records([(b'In what direction?', {'turn': 20}), (b'The dart hits the homunculus.', {'turn': 20}), (b'You kill the homunculus!', {'turn': 22}), (b'You see here a newt corpse.', {'turn': 23})])
    assert r[23] == 10
    # a kill hidden behind --More--: the experience points rise (xl 2 = 20 points) with no kill message, the victim the monster
    # the hero's blow landed on last (a lawful's dwarf +4, the cap 10)
    r = records([(b'You feel guilty.', {'turn': 2}), (b'You feel guilty.', {'turn': 3}), (b'You feel guilty.', {'turn': 4}),
                 (b'In what direction?', {'turn': 20}), (b'The dagger hits the dwarf.', {'turn': 20}), (b'You see here a newt corpse.', {'turn': 21, 'xl': 2}), (b'You see here a newt corpse.', {'turn': 22, 'xl': 2})], welcome=monk)
    assert r[4] == 7 and r[21] == 10
    r = records([(b'You feel guilty.', {'turn': 2}), (b'You feel guilty.', {'turn': 3}), (b'You feel guilty.', {'turn': 4}),
                 (b'In what direction?', {'turn': 20}), (b'The dagger hits the dwarf.', {'turn': 20}), (b'You feel more experienced.', {'turn': 21, 'xl': 2}), (b'You see here a newt corpse.', {'turn': 22, 'xl': 2})], welcome=monk)
    assert r[22] == 7
    # a kill that life saving undid moves nothing (mon.c xkilled); a lawful's nameless answer to a vault guard and a shop robbed
    # are -1 each (vault.c, shk.c)
    r = records([(b'You feel guilty.', {'turn': 2}), (b'You feel guilty.', {'turn': 3}), (b'You feel guilty.', {'turn': 4}),
                 (b'You kill the dwarf!  But wait...', {'turn': 20}), (b"The dwarf's medallion begins to glow!", {'turn': 20}), (b'You see here a newt corpse.', {'turn': 21}),
                 (b'"Hello stranger, who are you?" -', {'turn': 30}), (b'"Hello stranger, who are you?" -', {'turn': 30}), (b'You see here a newt corpse.', {'turn': 31}),
                 (b'You stole 8 zorkmids worth of merchandise.', {'turn': 40}), (b'You see here a newt corpse.', {'turn': 41})], welcome=monk)
    assert r[21] == 7 and r[31] == 6 and r[41] == 5


def test_prayer_outcomes_inferred_when_hidden(tmp_path):
    """the ledger's Luck, anger and prayer timeout (ledger.c lg_luck, lg_piety) when the agents' ESC at --More-- hides a prayer's
    outcome: "shimmering light" is a success; "You finish your prayer." with no outcome message after it, or the status line
    still Weak (or HP still low) two turns on, a failure: too soon when Luck, record and anger allow nothing else (Luck -3,
    anger +1), the smiting's timeout either way, or when the god's words need more anger than too naughty gives; a visible
    outcome counts once; a pet lost in a trap is anger +1 and -15"""
    def piety(pages, **kw):
        d = tmp_path / str(len(list(tmp_path.iterdir())))
        d.mkdir()
        (d / 's.ttyrec.bz2').write_bytes(bz2.compress(game(pages, **kw)))
        (d / 'game.json').write_text(json.dumps({'id': 'test/g', 'version': '3.6.6', 'sessions': ['s.ttyrec.bz2']}))
        subprocess.run([os.path.join(ROOT, 'build/phtrack'), str(d), str(d / 'g.jsonl.gz'), 'test'], capture_output=True, text=True, check=True)
        it = trajectory.read(str(d / 'g.jsonl.gz'))
        next(it)
        return {st.get('turn'): (st.get('luck'), st.get('anger'), st.get('prayer'), st.get('record'), st.get('devotion')) for _, st in it}
    weak = {'hunger': b'Weak'}
    look = b'You see here a newt corpse.'
    # the success message hidden: the shimmering light says it
    r = piety([(b'You begin praying to Tyr.', {'turn': 400, **weak}), (b'You are surrounded by a shimmering light.', {'turn': 400, **weak}), (look, {'turn': 405})])
    assert r[405] == (0, 0, 0, 10, False)
    # the failure's message hidden: "You finish your prayer." alone, Luck 0, record 10, no anger and a counted timeout over 200:
    # too soon; an inferred outcome leaves the timeout (the truth is a draw)
    r = piety([(b'You begin praying to Tyr.', {'turn': 50, **weak}), (b'You finish your prayer.', {'turn': 50, **weak}), (look, {'turn': 55, **weak})])
    assert r[55] == (-3, 1, 246, 10, False)
    # the outcome seen: counted once
    r = piety([(b'You begin praying to Tyr.', {'turn': 50, **weak}), (b'You finish your prayer.', {'turn': 53, **weak}),
               (b'You feel that Tyr is displeased.', {'turn': 53, **weak}), (look, {'turn': 55, **weak})])
    assert r[55] == (-3, 1, 297, 10, False)
    # everything hidden (a frame's messages come before its status line: the hero was Weak on the frames before the prayer): the
    # status line two turns on, still Weak = failed, Not hungry with no meal = fixed
    r = piety([(look, {'turn': 49, **weak}), (b'You begin praying to Tyr.', {'turn': 50, **weak}), (look, {'turn': 53, **weak}), (look, {'turn': 55, **weak})])
    assert r[55] == (-3, 1, 246, 10, False)
    r = piety([(look, {'turn': 399, **weak}), (b'You begin praying to Tyr.', {'turn': 400, **weak}), (look, {'turn': 403}), (look, {'turn': 405})])
    assert r[405] == (0, 0, 0, 10, False)
    # low HP (2 of 14) still low = failed; a second failure while angry and over 100 turns later is the smiting alone
    r = piety([(look, {'turn': 49, 'hp': 2}), (b'You begin praying to Tyr.', {'turn': 50, 'hp': 2}), (look, {'turn': 53, 'hp': 2}), (look, {'turn': 55, 'hp': 3}),
               (b'You begin praying to Tyr.', {'turn': 600, 'hp': 2}), (b'You finish your prayer.', {'turn': 600, 'hp': 2}), (look, {'turn': 605, 'hp': 2})])
    assert r[55] == (-3, 1, 246, 10, False) and r[605] == (-1, 1, 0, 10, False)
    # the same second failure with words too naughty cannot reach (pray.c angrygods: maxanger 3 x 1 + 1 / 3 = 3 cannot draw
    # "Thou hast angered me.", which needs 5): too soon
    r = piety([(look, {'turn': 49, 'hp': 2}), (b'You begin praying to Tyr.', {'turn': 50, 'hp': 2}), (look, {'turn': 53, 'hp': 2}), (look, {'turn': 55, 'hp': 3}),
               (b'You begin praying to Tyr.', {'turn': 600, 'hp': 2}), (b'The voice of Tyr booms out: "Thou hast angered me."', {'turn': 600, 'hp': 2}), (look, {'turn': 605, 'hp': 2})])
    assert r[605][:2] == (-4, 2)
    # at the opposite god's altar the record counts negated (pray.c can_pray) and the counted timeout had run out: too naughty
    r = piety([(b'You begin praying to Loki.', {'turn': 400, **weak}), (b'You finish your prayer.', {'turn': 400, **weak}), (look, {'turn': 405, **weak})])
    assert r[405] == (0, 0, 0, 10, False)
    # a pet lost in a trap; a priest's reward stands until a god is angry
    r = piety([(b'"Thou hast been rewarded for thy devotion."', {'turn': 100}), (look, {'turn': 101}),
               (b'You feel guilty about losing your pet like this.', {'turn': 200}), (look, {'turn': 201})])
    assert r[101] == (0, 0, 200, 10, True) and r[201] == (0, 1, 100, -5, True)


def test_pets_followed_from_messages():
    pets = lambda tl: [r['pet'] for r in tl.rows if 'pet' in r]
    tl = c.track(game([(b'You swap places with your kitten.', {}), (b'You see here a newt corpse.', {'turn': 90}),
                       (b'You hit the kitten!', {'turn': 91}), (b'You kill the poor kitten!', {'turn': 92})]))
    ps = pets(tl)
    assert ps[0] == [{'species': None, 'name': None, 'seen': 1, 'sure': False}]  # a Valkyrie's starting pet: the game's coin
    assert ps[1] == [{'species': 'kitten', 'name': None, 'seen': 2, 'sure': True}] and ps[-1] == []
    tl = c.track(game([(b'Hachi yelps!', {}), (b'You swap places with your little dog.', {'turn': 5}), (b'You swap places with your dog.', {'turn': 9})],
                      welcome=b'Hello Agent, welcome to NetHack!  You are a lawful male human Samurai.'))
    ps = pets(tl)
    assert ps[0] == [{'species': 'little dog', 'name': None, 'seen': 1, 'sure': False}]
    assert ps[1] == [{'species': 'little dog', 'name': 'Hachi', 'seen': 2, 'sure': True}]
    assert ps[-1] == [{'species': 'dog', 'name': 'Hachi', 'seen': 9, 'sure': True}]  # grown up, the same pet
    tl = c.track(game([(b'You swap places with your kitten.', {}), (b'You hear the rumble of distant thunder...', {'turn': 3})]))
    assert pets(tl)[-1] == []
    tl = c.track(game([(b'The little dog picks up a gold piece.', {}), (b'You see here a newt corpse.', {'turn': 400})]))
    ps = pets(tl)  # an early "The little dog" names the unconfirmed starting pet's species; unconfirmed, it is dropped after the window
    assert ps[1] == [{'species': 'little dog', 'name': None, 'seen': 1, 'sure': False}] and ps[-1] == []


def test_role_from_status_title():
    for title, role in ((b'StellaSchnella the Evoker', 'Wizard'), (b'Agent the Stripling', 'Valkyrie'), (b'Aoei the Acolyte', 'Priest')):
        assert c.track(game([(b'You see here a newt corpse.', {})], welcome=b'', title=title)).header['hero']['role'] == role


def test_trajectory_roundtrip(tmp_path):
    """a bundle through build/phtrack and back through tracker/trajectory.py"""
    d = tmp_path / 'g'
    d.mkdir()
    (d / 's.ttyrec.bz2').write_bytes(bz2.compress(game([(b'e - 2 daggers.', {}), (b'You see here a newt corpse.', {}),
                                                        (b'You drop 2 daggers.', {})])))
    (d / 'game.json').write_text(json.dumps({'id': 'test/g', 'version': '3.6.6', 'sessions': ['s.ttyrec.bz2']}))
    out = str(tmp_path / 'g.jsonl.gz')
    q = json.loads(subprocess.run([os.path.join(ROOT, 'build/phtrack'), str(d), out, 'test'], capture_output=True, text=True,
                                  check=True).stdout)
    assert q['id'] == 'test/g' and q['steps'] > 0
    it = trajectory.read(out)
    head = next(it)
    steps = [st for _, st in it]
    assert head['id'] == 'test/g' and head['tracker'] == 'test' and len(steps) == q['steps']
    inv = [{x['l']: x for x in st.get('inv') or ()} for st in steps]
    assert any(i.get('e', {}).get('q') == 2 for i in inv) and 'e' not in inv[-1]


@pytest.mark.parametrize('welcome,buc', [(b'Hello Agent, welcome to NetHack!  You are a lawful female human Valkyrie.', None),
                                         (b'Hello Agent, welcome to NetHack!  You are a neutral female human Priestess.', 'uncursed')])
def test_priest_sees_every_buc(tmp_path, welcome, buc):
    """objnam.c doname_base: a priest's listing shows every item's BUC, so one without the word is uncursed"""
    d = tmp_path / 'g'
    d.mkdir()
    (d / 's.ttyrec.bz2').write_bytes(bz2.compress(game([(b'e - a clay ring.', {})], welcome=welcome)))
    (d / 'game.json').write_text(json.dumps({'id': 'test/g', 'version': '3.6.6', 'sessions': ['s.ttyrec.bz2']}))
    out = str(tmp_path / 'g.jsonl.gz')
    subprocess.run([os.path.join(ROOT, 'build/phtrack'), str(d), out, 'test'], capture_output=True, text=True, check=True)
    it = trajectory.read(out)
    next(it)
    last = {x['l']: x for x in [st for _, st in it][-1]['inv']}
    assert last['e'].get('buc') == buc


# ---------------------------------------------------------------- local NAO games and the ground truth corpus

def _need(p):
    assert os.path.exists(p), p
    return p


@pytest.mark.parametrize('name,dump,hero', [('StellaSchnella-2021-03-10.19:07:40', 'StellaSchnella-1615403260.nh366.txt',
                                             ('Wizard', 'elf', 'chaotic')),
                                            ('WizGDQ-2021-01-31.03:40:51', 'WizGDQ-1612064451.nh366.txt', ('Wizard', 'elf', 'chaotic'))])
def test_curses_game_matches_dumplog(name, dump, hero):
    # the hero from the dump's identity line, as a curses recording has no welcome line to give it
    tl = c.track(_need(REC + name + '.ttyrec.bz2'), dumplog=_need(DUMP + dump), hero=dict(zip(('role', 'race', 'align'), hero)))
    rc = tl.summary['reconcile']
    inv_ = rc['inventory']
    assert rc['complete'] and rc['status']['equal'] == rc['status']['fields']
    assert inv_['both'] == inv_['dumplog_items'] and not inv_['missing']
    assert inv_['type'].get('mismatch', 0) == 0 and inv_['quan_equal'] >= inv_['both'] - 1
    assert inv_['buc_equal'] == inv_['buc_shown'] and inv_['worn_equal'] >= inv_['both'] - 1
    w = rc['conduct']['wishes']
    assert abs(w[0] - w[1]) <= 1
    assert len(rc['props']['with_identities']['missed']) <= 1 and len(rc['props']['with_identities']['extra']) <= 1


def test_tty_game_matches_dumplog():
    tl = c.bundle(_need(os.path.join(ROOT, 'fixtures/nao/KyivKyiv/1699814784/')))
    inv_ = tl.summary['reconcile']['inventory']
    # the end state is the tracker's own, not the identified disclosure list (eval/FIXES.md, REVIEW_1 finding 1)
    assert inv_['both'] == inv_['dumplog_items'] == inv_['tracker_items']
    assert not inv_['type'].get('mismatch') and sum(inv_['type'].values()) == inv_['both']


def test_ground_truth_game_with_inventory_checks():
    d = os.path.join(ROOT, 'tests/data/corpus_inv/mid')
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
    got, _ = c.states(os.path.join(d, name + '.nao.ttyrec.bz2'), frames)
    tot = [0, 0, 0]
    for s in states:
        tr = got[s['frame']]['inv']
        for it in s['inv']:
            k = tr.get(it['let'])
            tot[0] += 1
            tot[1] += k is not None
            tot[2] += k is not None and k[0] == c.doname(it['text'])['strip']
    assert tot[1] / tot[0] > 0.99 and tot[2] / tot[0] > 0.85


def test_vomiting_and_wounded_legs_timed_by_their_messages():
    # the countdown's text bounds the time left (5 turns at "incredibly sick" + slack), so a hidden "You vomit!" cannot pin it
    tl = c.track(game([(b'You are feeling mildly nauseated.', {'turn': 10}), (b'You feel incredibly sick.', {'turn': 19}),
                       (b'You see here a newt corpse.', {'turn': 24}), (b'You see here a newt corpse.', {'turn': 30})]))
    seen = [(r['turn'], r['props']['p'].get('vomiting')) for r in tl.rows if 'props' in r]  # a row per change
    assert (10, ['timed']) in seen and (30, None) in seen and not any(v is None for t, v in seen if 10 < t < 27), seen
    tl = c.track(game([(b'You are about to vomit.', {'turn': 10}), (b'You vomit!', {'turn': 12})]))
    assert 'vomiting' not in tl.tracker.props.rows_dict()
    tl = c.track(game([(b'A bear trap closes on your foot!', {'turn': 10}), (b'Your legs feel better.', {'turn': 20})]))
    seen = [r['props']['p'].get('wounded_legs') for r in tl.rows if 'props' in r]
    assert ['timed'] in seen and 'wounded_legs' not in tl.tracker.props.rows_dict()
    tl = c.track(game([(b'KAABLAMM!!!  You triggered a land mine!', {'turn': 10}), (b'You see here a newt corpse.', {'turn': 80}),
                       (b'You see here a newt corpse.', {'turn': 100})]))
    seen = [(r['turn'], r['props']['p'].get('wounded_legs')) for r in tl.rows if 'props' in r]
    assert (10, ['timed']) in seen and (100, None) in seen and not any(v is None for t, v in seen if 10 < t <= 80), seen


def test_discoveries_the_map_shows():
    # scene.c: a monster reading an unidentified scroll in view vanishes (teleportation) or gets company (create monster, unless
    # a Call prompt says no created monster was seen); the hero reading one lands far away (teleportation)
    def page(t, msg, turn, draw):
        return (t, b'\x1b[H' + msg + b'\x1b[K' + status(turn) + draw + b'\x1b[11;41H')
    def run(pages):
        welcome = b'Hello Agent, welcome to NetHack!  You are a lawful female human Valkyrie.'
        return c.track(ttyrec([(0.0, b'\x1b[2J\x1b[H' + welcome + status(1))] + pages + [(10.0, b'\x1b[24;79H')])).tracker.disco
    see = b'You see here a newt corpse.'
    d = run([page(1.0, see, 2, b'\x1b[11;41H@G'), page(2.0, b'The gnome lord reads a scroll labeled ZELGO MER!', 3, b'\x1b[11;42H.'),
             page(3.0, see, 4, b'')])
    assert d.get('scroll labeled ZELGO MER') == 'scroll of teleportation'
    d = run([page(1.0, see, 2, b'\x1b[11;41H@G'), page(2.0, b'The gnome lord reads a scroll labeled FOOBIE BLETCH!', 3, b'\x1b[12;43Hd'),
             page(3.0, see, 4, b'')])
    assert d.get('scroll labeled FOOBIE BLETCH') == 'scroll of create monster'
    d = run([page(1.0, see, 2, b'\x1b[11;41H@G'), page(2.0, b'The gnome lord reads a scroll labeled FOOBIE BLETCH!', 3, b'\x1b[12;43Hd'),
             page(3.0, b'Call a scroll labeled FOOBIE BLETCH:', 4, b'')])
    assert 'scroll labeled FOOBIE BLETCH' not in d
    d = run([page(1.0, b'f - a scroll labeled ELAM EBOW.', 2, b'\x1b[11;41H@'), (2.0, b'\x1b[HWhat do you want to read? [f or ?*]\x1b[K' + status(3)),
             (3.0, b'\x1b[HAs you read the scroll, it disappears.\x1b[K' + status(4) + b'\x1b[11;41H.\x1b[11;61H@\x1b[11;61H'),
             (4.0, b'\x1b[H' + see + b'\x1b[K' + status(6) + b'\x1b[11;61H')])
    assert d.get('scroll labeled ELAM EBOW') == 'scroll of teleportation'


def test_monster_uses_the_messages_settle():
    # ident.c self_zap, read_check (muse.c) and the vapors of a potion heard to shatter (potion.c potionbreathe: obj->dknown)
    def run(msgs):
        welcome = b'Hello Agent, welcome to NetHack!  You are a lawful female human Valkyrie.'
        pages = [(1.0 + k, b'\x1b[H' + m + b'\x1b[K' + status(2 + k)) for k, m in enumerate(msgs)]
        return c.track(ttyrec([(0.0, b'\x1b[2J\x1b[H' + welcome + status(1))] + pages + [(99.0, b'\x1b[24;79H')])).tracker.disco
    see = b'You see here a newt corpse.'
    assert run([b'The water nymph zaps herself with a steel wand!', see]).get('steel wand') == 'wand of teleportation'
    assert run([b'The leprechaun zaps himself with a tin wand!--More--', b'The leprechaun is suddenly moving faster.', see]).get('tin wand') == 'wand of speed monster'
    d = run([b'The hill orc reads a scroll labeled FOOBIE BLETCH!--More--', b'Call a scroll labeled FOOBIE BLETCH:', see,
             b'The hill orc reads a scroll labeled READ ME!', see])
    assert d.get('scroll labeled READ ME') == 'scroll of teleportation' and 'scroll labeled FOOBIE BLETCH' not in d
    d = run([b'You hear something shatter!', b'You smell a peculiar odor...--More--', b"For an instant you couldn't see yourself!", see])
    assert 'potion of invisibility' not in d
