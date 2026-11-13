#!/usr/bin/env python3
"""REVIEW_0 synthetic probes: each case is a tty stream (tests/test_state.py game()) whose true end state follows the
NetHack 3.6.6 source; prints the tracker's result next to the truth.  python -I eval/review0/probes.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import test_state as TS  # noqa: E402
from tracker.state import track  # noqa: E402


def st(turn, xl=1):
    return (b'\x1b[23;1HAgent the Stripling            St:16 Dx:12 Co:18 In:9 Wi:10 Ch:7 Lawful\x1b[K'
            b'\x1b[24;1HDlvl:1 $:0 HP:14(14) Pw:1(1) AC:6 Xp:%d/%d T:%d\x1b[K' % (xl, 20 * xl, turn))


def game_xl(pages):
    ch = [(0.0, b'\x1b[2J\x1b[HHello Agent, welcome to NetHack!  You are a lawful female human Valkyrie.' + st(1))]
    for i, (msg, kw) in enumerate(pages):
        ch.append((1.0 + i, b'\x1b[H' + msg + b'\x1b[K' + st(i + 2, **kw)))
    ch.append((len(pages) + 2.0, b'\x1b[24;79H'))
    return TS.ttyrec(ch)


def inv(tl, lets):
    return {l: (it['t'], it['q'], it['k']) for l, it in sorted(tl.tracker.inv.items()) if l in lets}


CASES = [
    ('R1 resolve_sel: unique eat candidate never settled', 'e: 1 apple, no pending',
     [(b'e - 2 apples.', {}), (b'What do you want to eat? [de or ?*]', {'turn': 3}), (b'This apple is delicious!', {'turn': 4}),
      (b'You finish eating the apple.', {'turn': 4})], 'de', True),
    ('R1 resolve_sel: unique thrown missile never settled', 'e: 2 knives',
     [(b'e - 3 knives.', {}), (b'f - 4 daggers.', {}), (b'What do you want to throw? [$a-f or ?*]', {'turn': 4}),
      (b'In what direction?', {'turn': 4}), (b'The knife misses the newt.', {'turn': 5})], 'ef', True),
    ('R2 wield prompt erases weapon-tools', 'f unicorn horn, g pick-axe kept',
     [(b'f - a unicorn horn.', {}), (b'g - a pick-axe.', {}), (b'What do you want to wield? [- abfg or ?*]', {'turn': 4}),
      (b'You are empty handed.', {'turn': 5})], 'fg', False),
    ('R3 #adjust swap', 'f dagger, g pink potion',
     [(b'f - a pink potion.', {}), (b'g - a dagger.', {}), (b'What do you want to adjust? [a-dfg or ?*]', {'turn': 4}),
      (b'Swapping: f - a dagger.', {'turn': 4})], 'fg', False),
    ('R3 #adjust move', 'f gone, z pink potion',
     [(b'f - a pink potion.', {}), (b'What do you want to adjust? [a-df or ?*]', {'turn': 4}),
      (b'Moving: z - a pink potion.', {'turn': 4})], 'fz', False),
    ('R3 #adjust split', 'f 3 darts, z 2 darts',
     [(b'f - 5 darts.', {}), (b'What do you want to adjust? [a-df or ?*]', {'turn': 4}),
      (b'Splitting: z - 2 darts.', {'turn': 4})], 'fz', False),
    ('R3 #adjust collect', 'f 7 darts, g gone',
     [(b'f - 5 darts.', {}), (b'g - 2 darts.', {}), (b'What do you want to adjust? [a-dfg or ?*]', {'turn': 4}),
      (b'Merging: f - 7 darts.', {'turn': 4})], 'fg', False),
    ('R3 #adjust swap learns a false identity', 'g ruby potion; disco empty',
     [(b'f - a ruby potion.', {}), (b'g - a potion of healing.', {}), (b'h - a ruby potion.', {}),
      (b'What do you want to adjust? [a-dfgh or ?*]', {'turn': 4}), (b'Swapping: f - a potion of healing.', {'turn': 4})],
     'fgh', True),
    ('R4 pick-up into quivered stack, equal count', 'e: 2 daggers',
     [(b'e - 2 +0 daggers (at the ready).', {}), (b'In what direction?', {'turn': 3}),
      (b'The dagger misses the newt.', {'turn': 4}), (b'e - a +0 dagger (at the ready).', {'turn': 5})], 'e', False),
    ('R4 pick-up into alternate-weapon stack', 'e: 2 daggers',
     [(b'e - a +0 dagger (alternate weapon; not wielded).', {}),
      (b'e - a +0 dagger (alternate weapon; not wielded).', {'turn': 5})], 'e', False),
    ('R6 water dip uses up the water', 'f: 1 potion of water',
     [(b'f - 2 uncursed potions of water.', {}), (b'g - a pink potion.', {}), (b'What do you want to dip? [a-dfg or ?*]', {'turn': 4}),
      (b'What do you want to dip the pink potion into? [f or ?*]', {'turn': 4}), (b'Your pink potion dilutes.', {'turn': 5})],
     'fg', False),
    ('R6 polymorph dip', 'f gone; h stays ruby ring; disco empty',
     [(b'f - a potion of polymorph.', {}), (b'g - a ruby ring.', {}), (b'h - a ruby ring.', {}),
      (b'What do you want to dip? [a-dfgh or ?*]', {'turn': 4}), (b'What do you want to dip the ruby ring into? [f or ?*]', {'turn': 4}),
      (b'g - a ring of conflict.', {'turn': 5})], 'fgh', True),
    ('R7 tin discarded', 'f: 2 tins',
     [(b'f - 3 tins.', {}), (b'What do you want to eat? [f or ?*]', {'turn': 3}), (b'It is not so easy to open this tin.', {'turn': 3}),
      (b'You succeed in opening the tin.', {'turn': 6}), (b'It smells like newt. Eat it? [yn] (n)', {'turn': 6}),
      (b'You discard the open tin.', {'turn': 6})], 'f', False),
    ('R7 tin given up', 'f: 3 tins',
     [(b'f - 3 tins.', {}), (b'What do you want to eat? [f or ?*]', {'turn': 3}), (b'It is not so easy to open this tin.', {'turn': 3}),
      (b'You give up your attempt to open the tin.', {'turn': 30})], 'f', False),
    ('R9 stale drink selection + prayer heal', 'disco empty',
     [(b'f - a pink potion.', {}), (b'What do you want to drink? [f or ?*]', {'turn': 4}), (b'This tastes like water.', {'turn': 5}),
      (b'You begin praying to Tyr.', {'turn': 6}), (b'You finish your prayer.', {'turn': 9}), (b'You feel much better.', {'turn': 9})],
     'f', True),
    ('R9 stale drink selection + cursed take-off', 'f: (uncursed?) pink potion, not cursed',
     [(b'f - 2 pink potions.', {}), (b'What do you want to drink? [f or ?*]', {'turn': 3}), (b'You feel a little sleepy.', {'turn': 4}),
      (b"You can't.  It is cursed.", {'turn': 5})], 'f', False),
    ('R10 kick direction + monster missile', 'e: 5 daggers',
     [(b'e - 5 +0 daggers (at the ready).', {}), (b'In what direction?', {'turn': 3}), (b'WHAMM!!', {'turn': 4}),
      (b'The hill orc throws a dagger!', {'turn': 4}), (b'The dagger misses the little dog.', {'turn': 4})], 'e', False),
    ('R11 polymorph drops beyond 3 frames', 'e boots and a weapon gone',
     [(b'e - a +0 pair of speed boots (being worn).', {}), (b'f - an uncursed +0 dwarvish iron helm (being worn).', {}),
      (b'g - an uncursed +0 pair of leather gloves (being worn).', {}), (b'You turn into a jackal!', {'turn': 5}),
      (b'You drop your gloves and weapon!', {'turn': 5}), (b'You can no longer hold your shield!', {'turn': 5}),
      (b'Your helmet falls to the floor!', {'turn': 5}), (b'Your boots are pushed off your feet!', {'turn': 5})], 'acefg', False),
    ('R12 bag of holding explosion', 'f and g gone',
     [(b'f - a bag of holding.', {}), (b'g - a wand of cancellation.', {}),
      (b'As you put a wand of cancellation inside, you are blasted by a magical explosion!', {})], 'fg', False),
    ('R12 cursed weapon welds', 'g wielded (cursed), a not wielded',
     [(b'g - a long sword.', {}), (b'What do you want to wield? [- abg or ?*]', {'turn': 3}),
      (b'The long sword welds itself to your hand!', {'turn': 4})], 'ag', False),
    ('R12 over-enchanted armor evaporates', 'c gone',
     [(b'Your small shield violently glows silver for a while, then evaporates.', {'turn': 4})], 'c', False),
    ('R12 over-enchanted weapon evaporates', 'a gone',
     [(b'Your long sword violently glows blue for a while and then evaporates.', {'turn': 4})], 'a', False),
    ('R12 poly forced weapon drop', 'a gone',
     [(b'You turn into a wolf!', {'turn': 4}), (b'You find you must drop your weapon!', {'turn': 4})], 'a', False),
    ('R13 blind pick-up then sight back', "f shows 'pink potion'",
     [(b'f - a potion.', {}), (b'You can see again.', {}), (b'You drop a pink potion.', {})], 'f', False),
    ('R13 bag empty message', 'C contents []',
     [(b'C - a bag.', {}), (b'You put a +0 dagger into your bag.', {}), (b'Your bag is empty.', {})], 'C', False),
    ('R13 hallucinating altar drop', 'f gone',
     [(b'f - a cursed pink potion.', {}), (b'There is a puce flash as a cursed pink potion hits the altar.', {})], 'f', False),
]


def main():
    for title, truth, pages, lets, show_disco in CASES:
        tl = track(TS.game(pages))
        print('== %s\n   truth:   %s\n   tracker: %s' % (title, truth, inv(tl, lets)))
        if 'bag' in title:
            print('   contents:', {l: it.get('in') for l, it in tl.tracker.inv.items() if l in lets})
        if show_disco:
            print('   disco:', tl.tracker.disco, ' pending:', len(tl.tracker.pending))
    tl = track(game_xl([(b'You feel cooler.', {}), (b'Welcome to experience level 2.', {'xl': 2})]))
    seen = [(r['turn'], sorted(r['props']['p'])) for r in tl.rows if 'props' in r]
    print('== R8 attrcurse then level-up (truth: no cold_res after T2)\n   tracker:', seen)
    tl = track(game_xl([(b'Welcome to experience level 7.', {'xl': 7}), (b'You are slowing down.', {'xl': 7}),
                        (b'You feel limber!', {'xl': 7}), (b'Welcome to experience level 8.', {'xl': 8})]))
    seen = [(r['turn'], sorted(r['props']['p'])) for r in tl.rows if 'props' in r]
    print('== R8 stoning HFast=0 then level-up (truth: no fast after T3)\n   tracker:', seen)


if __name__ == '__main__':
    main()
