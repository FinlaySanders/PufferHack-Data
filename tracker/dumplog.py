"""NAO 3.6.x dumplog parser -> dict of end-of-game truth.

Sections (3.6.1..3.6.6): version line, 'Game began ..., ended ...', identity line, final map +
two status lines, 'Latest messages:', 'Inventory:' (class headers + 'x - item'), 'Contents of
the <container>:' blocks, '<name>'s attributes:' with Background/Basics(3.6.2+)/Final
Characteristics/Final Status/Final Attributes, 'Vanquished creatures:', genocide/extinct
lists, 'Voluntary challenges:', dungeon overview, and the closing score summary.
"""
import re

_SECTION_KEYS = ('Background', 'Basics', 'Final Characteristics', 'Final Status', 'Final Attributes')
_INV_CLASSES = ('Coins', 'Amulets', 'Weapons', 'Armor', 'Comestibles', 'Scrolls', 'Spellbooks', 'Potions',
                'Rings', 'Wands', 'Tools', 'Gems/Stones', 'Boulders/Statues', 'Iron balls', 'Chains',
                'Venoms', 'Strange objects')


def parse343(text):
    """NAO's 3.4.3 dump format (its own patch): identity line, map, 2 status lines, 'Your inventory', 'Final
    attributes' (no periods), 'Spells known in the end', 'Vanquished creatures', 'Voluntary challenges', 'Latest
    messages' and the closing summary; returns the keys parse() returns"""
    lines = text.splitlines()
    d = {'version_line': '', 'version': '3.4.3', 'inventory': [], 'containers': {}, 'attributes': {}, 'conduct': [],
         'vanquished': [], 'genocided': [], 'extinct': [], 'overview': []}
    first = next((ln for ln in lines if ln.strip()), '')
    d['identity'] = first.strip()
    m2 = re.match(r'(\S+), (\w+) (male|female|neuter)? ?(\w+(?:-\w+)?) (.+)$', d['identity'])
    if m2:
        d['name'], d['align'], d['gender'], d['race'], d['role'] = m2.groups()
    try:
        ii = lines.index('Your inventory')
    except ValueError:
        ii = None
    if ii is not None:
        k = ii - 1
        while k > 0 and not lines[k].strip():
            k -= 1
        d['status'] = [lines[k - 1], lines[k]]
    sec = None
    for ln in lines:
        st = ln.strip()
        if not ln.startswith(' ') and st:
            sec = st
            m = re.match(r'and (\d+) pieces? of gold, after (\d+) moves?\.', st)
            if m:
                d['gold'], d['moves'] = int(m.group(1)), int(m.group(2))
            m = re.match(r'You were level (\d+) with a maximum of (\d+) hit points? when you (.*)\.', st)
            if m:
                d['final_level'], d['final_maxhp'], d['how'] = int(m.group(1)), int(m.group(2)), m.group(3)
            continue
        if not st:
            continue
        if sec == 'Your inventory':
            m = re.match(r'(\S) - (.*)$', st)
            if m:
                d['inventory'].append({'letter': m.group(1), 'text': m.group(2), 'class': None})
        elif sec == 'Final attributes':
            if not st.endswith('.'):
                st = st + '.'
            d['attributes'].setdefault('Final Attributes', []).append(re.sub(r'\s+', ' ', st))
        elif sec == 'Voluntary challenges':
            d['conduct'].append(st)
        elif sec == 'Latest messages':
            d.setdefault('messages', []).append(st)
        elif sec == 'Vanquished creatures':
            d['vanquished'].append(st)
        elif sec and sec.startswith('Contents of '):
            d['containers'].setdefault(sec.rstrip(':')[12:], [[]])[0].append(st)
    return d


def parse(text):
    if not text.startswith('Unix NetHack') and 'Your inventory' in text and 'Final attributes' in text:
        return parse343(text)
    lines = text.splitlines()
    d = {'version_line': lines[0] if lines else ''}
    m = re.search(r'Version (\d+\.\d+\.\d+)', d['version_line'])
    d['version'] = m.group(1) if m else None
    i = 0
    n = len(lines)
    while i < n:
        s = lines[i]
        m = re.match(r'Game began (\S+ \S+), ended (\S+ \S+)\.', s)
        if m:
            d['began'], d['ended'] = m.group(1), m.group(2)
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            d['identity'] = lines[j].strip() if j < n else ''
            m2 = re.match(r'(\S+), (\w+) (male|female|neuter)? ?(\w+(?:-\w+)?) (.+)$', d['identity'])
            if m2:
                d['name'], d['align'], d['gender'], d['race'], d['role'] = m2.groups()
            i = j + 1
            break
        i += 1
    # final map + status: the two lines before 'Latest messages:' (after blank)
    try:
        lm = lines.index('Latest messages:')
    except ValueError:
        lm = None
    if lm is not None:
        k = lm - 1
        while k > 0 and not lines[k].strip():
            k -= 1
        d['status'] = [lines[k - 1], lines[k]]
        d['final_map'] = lines[i:k - 1]
        msgs = []
        k = lm + 1
        while k < n and lines[k].startswith(' '):
            msgs.append(lines[k][1:])
            k += 1
        d['messages'] = msgs
    d['inventory'] = []
    d['containers'] = {}
    d['attributes'] = {}
    d['vanquished'] = []
    d['genocided'] = []
    d['extinct'] = []
    d['conduct'] = []
    d['overview'] = []
    k = 0
    while k < n:
        s = lines[k]
        if s == 'Inventory:':
            cls = None
            k += 1
            while k < n and (lines[k].startswith(' ') or not lines[k].strip()):
                t = lines[k]
                if not t.strip():
                    if k + 1 < n and not lines[k + 1].startswith(' '):
                        break
                    k += 1
                    continue
                if t.startswith('  '):
                    m = re.match(r'\s+(\S) - (.*)$', t)
                    if m:
                        d['inventory'].append({'letter': m.group(1), 'text': m.group(2), 'class': cls})
                else:
                    cls = re.sub(r"\s+\('.+'\)$", '', t.strip())
                k += 1
            continue
        m = re.match(r'Contents of (.+):$', s)
        if m:
            items = []
            k += 1
            if k + 1 < n and not lines[k].strip() and lines[k + 1].strip() and not lines[k + 1].startswith(' '):
                # 3.6.0/3.6.1: a blank line, then the items unindented, up to a blank line or the next section
                k += 1
                while k < n and lines[k].strip() and not re.match(r"Contents of .+:$|.+'s attributes:$", lines[k]):
                    items.append(lines[k].strip())
                    k += 1
            else:
                while k < n and lines[k].startswith('  '):
                    items.append(lines[k].strip())
                    k += 1
            d['containers'].setdefault(m.group(1), []).append(items)
            continue
        if s.rstrip(':') in _SECTION_KEYS and s.endswith(':'):
            key = s[:-1]
            items = []
            k += 1
            while k < n and lines[k].startswith(' '):
                items.append(lines[k].strip())
                k += 1
            d['attributes'][key] = items
            continue
        if s == 'Vanquished creatures:':
            k += 1
            while k < n and lines[k].strip() and not re.match(r'\d+ creatures? vanquished', lines[k].strip()):
                d['vanquished'].append(lines[k].strip())
                k += 1
            if k < n:
                d['vanquished_total'] = lines[k].strip()
            continue
        if s in ('Genocided or extinct species:', 'Genocided species:', 'Extinct species:'):
            k += 1
            while k < n and lines[k].startswith(' '):
                t = lines[k].strip()
                (d['extinct'] if t.endswith('(extinct)') or s == 'Extinct species:' else d['genocided']).append(t)
                k += 1
            continue
        if s == 'Voluntary challenges:':
            k += 1
            while k < n and lines[k].startswith(' '):
                d['conduct'].append(lines[k].strip())
                k += 1
            continue
        if s.startswith('The Dungeons of Doom') or s == 'The Elemental Planes:':
            while k < n and lines[k].strip() and not lines[k].startswith(('Farvel', 'Goodbye', 'Fare thee well', 'Sayonara', 'Aloha')):
                d['overview'].append(lines[k])
                k += 1
            continue
        m = re.match(r'(You went to your reward|You died|You quit|You escaped|You were killed|You turned to stone|Your body was|You .*?) with (\d+) points?,', s)
        if m and 'summary' not in d:
            d['summary'] = lines[k:]
            d['points_line'] = s
        m = re.match(r'and (\d+) pieces? of gold, after (\d+) moves?\.', s.strip())
        if m:
            d['gold'], d['moves'] = int(m.group(1)), int(m.group(2))
        m = re.match(r'You were level (\d+) with a maximum of (\d+) hit points? when you (.*)\.', s)
        if m:
            d['final_level'], d['final_maxhp'], d['how'] = int(m.group(1)), int(m.group(2)), m.group(3)
        k += 1
    return d


def intrinsics(d):
    """Final Attributes lines -> normalised phrases ('fire resistant', 'saw invisible', ...);
    numbers are kept (e.g. 'a moderate defense bonus (+9)')."""
    out = []
    for s in d.get('attributes', {}).get('Final Attributes', []):
        s = re.sub(r'^You (were|had|are|have|would have) ', '', s.rstrip('.'))
        s = re.sub(r'^You ', '', s)
        out.append(s)
    return out


def characteristics(d):
    """Final Characteristics -> {'strength': '18/10', ...} plus limits/peaks when shown."""
    out = {}
    for s in d.get('attributes', {}).get('Final Characteristics', []):
        m = re.match(r'Your (\w+) was (\S+)(?: \((.*)\))?\.', s)
        if m:
            out[m.group(1)] = {'value': m.group(2), 'note': m.group(3)}
    return out


def load(path):
    with open(path, encoding='latin-1') as f:
        return parse(f.read())
