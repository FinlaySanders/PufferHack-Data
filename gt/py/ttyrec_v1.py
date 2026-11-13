# ttyrec_v1.py IN_V3 OUT_V1 [--chunk SEED]: an NLE ttyrec v3 (channel byte; 0 screen, 1 key, 2 score) as a classic NAO-style
# ttyrec v1 (screen bytes only), plus OUT_V1.idx: for each key, the number of v1 frames written before it (frame idx-1 is the
# screen the key was typed at). --chunk SEED re-splits every screen write at random byte offsets (pty reads cut anywhere,
# also inside escape sequences), the way termrec frames on a server look.
import bz2, random, struct, sys

src, dst = sys.argv[1], sys.argv[2]
rng = random.Random(int(sys.argv[4])) if len(sys.argv) > 4 and sys.argv[3] == '--chunk' else None
d = bz2.open(src).read()
out, idx = bytearray(), []
i = nframes = 0
while i + 13 <= len(d):
    sec, usec, n = struct.unpack('<III', d[i:i + 12])
    ch = d[i + 12]
    body = d[i + 13:i + 13 + n]
    i += 13 + n
    if ch == 1:
        idx.append(nframes)
    if ch != 0:
        continue
    parts = [body]
    if rng and len(body) > 1:
        cuts = sorted(rng.sample(range(1, len(body)), min(len(body) - 1, rng.randint(0, 3))))
        parts = [body[a:b] for a, b in zip([0] + cuts, cuts + [len(body)])]
    for p in parts:
        out += struct.pack('<III', sec, usec, len(p)) + p
        nframes += 1
with bz2.open(dst, 'wb') as f:
    f.write(bytes(out))
with open(dst + '.idx', 'w') as f:
    f.write('\n'.join(map(str, idx)) + '\n')
print('keys', len(idx), 'v1 frames', nframes)
