# gtload.py: per-key ground truth from a gt_replay_msg GT file: K lines (key, moves, misc, cursor, menu), the P lines
# (message-window putstr calls made during that key's step; Q = not displayed, the window was stopped by ESC at --More--), V bl / V msg / V i (blstats, message buffer, inventory strings).
# keys[i] is the state after key i (i = -1: after nle_start), shown on screen at input wait i + 1.
import bz2


def load(path):
    keys = {}
    cur = None
    bl, msg, inv = None, '', []
    op = bz2.open(path, 'rt', errors='replace') if path.endswith('.bz2') else open(path, errors='replace')
    with op as f:
        for line in f:
            if line.startswith('K '):
                if cur is not None:
                    cur.update(bl=bl, msg=msg, inv=list(inv))
                p = line.split()
                i = int(p[1])
                kv = dict(x.split('=', 1) for x in p[3:])
                cur = {'i': i, 'key': int(p[2]), 'moves': int(kv['moves']), 'misc': tuple(int(x) for x in kv['misc'].split(',')),
                       'cur': tuple(int(x) for x in kv['cur'].split(',')), 'menu': int(kv.get('menu', 0)), 'P': []}
                keys[i] = cur
                msg = ''
            elif cur is None:
                continue
            elif line.startswith('P ') or line.startswith('Q '):
                a, _, txt = line[2:].rstrip('\n').partition(' ')
                (cur['P'] if line[0] == 'P' else cur.setdefault('Q', [])).append((int(a), txt))
            elif line.startswith('V bl '):
                bl = [int(x) for x in line.split()[2:]]
            elif line.startswith('V msg '):
                msg = line[6:].rstrip('\n')
            elif line.startswith('V inv'):
                inv = []
            elif line.startswith('V i '):
                p = line.rstrip('\n').split(' ', 5)
                inv.append((p[2], int(p[3]), p[5] if len(p) > 5 else ''))
    if cur is not None:
        cur.update(bl=bl, msg=msg, inv=list(inv))
    return keys
