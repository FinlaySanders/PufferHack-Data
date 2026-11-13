#!/usr/bin/env python3
# Dump per-frame top line, status lines and changed screens from NAO ttyrecs via
# NLE's libtmt converter. Output: one JSONL record per frame whose top line or
# status lines changed: {"t": ts, "top": str, "s1": str, "s2": str, "frame": i}
import bz2, json, re, sys, time
import numpy as np
from nle import _pyconverter as converter

def term_size(path):
    d = bz2.open(path).read() if path.endswith('.bz2') else open(path, 'rb').read()
    cup = re.findall(rb'\x1b\[(\d+);(\d+)H', d)
    r = max([int(a) for a, b in cup] + [24])
    c = max([int(b) for a, b in cup] + [80])
    return r, c


def frames(path, rows, cols, chunk=4096):
    c = converter.Converter(rows, cols, 1, rows, cols)
    c.load_ttyrec(path)
    chars = np.zeros((chunk, rows, cols), dtype=np.uint8)
    colors = np.zeros((chunk, rows, cols), dtype=np.int8)
    curs = np.zeros((chunk, 2), dtype=np.int16)
    ts = np.zeros((chunk,), dtype=np.int64)
    acts = np.zeros((chunk,), dtype=np.uint8)
    scores = np.zeros((chunk,), dtype=np.int32)
    while True:
        rem = c.convert(chars, colors, curs, ts, acts, scores)
        n = chunk - rem
        for i in range(n):
            yield ts[i], chars[i]
        if rem:
            break


def row(scr, r):
    return scr[r].tobytes().decode('latin-1').rstrip()


def layout(lines):
    # curses: row 0 border, message rows until the next border row; tty: row 0 is the message line
    if lines and lines[0].startswith('---'):
        msg = []
        for l in lines[1:]:
            if l.startswith('---') or (l.startswith('|---')):
                break
            msg.append(l[1:81].rstrip(' |') if l.startswith('|') else l)
        inv = [l[82:].lstrip('|').rstrip(' |') for l in lines if len(l) > 83 and l[81:83] in ('||', '|-', '-|')]
        return 'curses', msg, inv
    return 'tty', [lines[0]] if lines else [], []


def main():
    path, out = sys.argv[1], sys.argv[2]
    t0 = time.time()
    rows, cols = term_size(path)
    last = None
    nf = nrec = 0
    with open(out, 'w') as f:
        for i, (t, scr) in enumerate(frames(path, rows, cols)):
            nf += 1
            lines = [row(scr, r) for r in range(rows)]
            st = [l for l in lines if re.search(r'St:\S+\s+Dx:', l)]
            s2 = [l for l in lines if re.search(r'HP:-?\d+\(\d+\)\s+Pw:', l)]
            kind, msg, inv = layout(lines)
            cur = (tuple(msg), st[-1] if st else '', s2[-1] if s2 else '', tuple(inv))
            if cur != last:
                rec = {'frame': i, 't': int(t), 'ui': kind, 'msg': msg, 's1': cur[1], 's2': cur[2]}
                if last is None or cur[3] != last[3]:
                    rec['inv'] = inv
                f.write(json.dumps(rec) + '\n')
                nrec += 1
                last = cur
    print(json.dumps({'file': path, 'term': [rows, cols], 'frames': nf, 'records': nrec,
                      'sec': round(time.time() - t0, 2)}))


if __name__ == '__main__':
    main()
