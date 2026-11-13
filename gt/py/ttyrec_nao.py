# ttyrec_nao.py IN_V3 OUT_V1 [--seed S] [--chunk] [--anim P] [--t0 EPOCH] [--raw]: an engine-written NLE ttyrec v3
# (channel byte: 0 screen, 1 key, 2 score) as a NAO-style ttyrec v1 (screen bytes only, 12-byte headers) with human-like
# timing, so the tracker's settled-frame decoder (tracker/ttyrec.py, gap >= 5 ms) yields one frame per input wait.
#   ONLCR: every LF becomes CR LF, as the server's pty line discipline does (NetHack never clears OPOST/ONLCR,
#          sys/share/unixtty.c setftty; topl_putsym writes a bare '\n' and assumes column 0 after it, topl.c:347-368).
#          NLE writes the game's bytes to its ttyrec and its own terminal without that step. --raw keeps them as written.
#   timing: before each key a think gap (lognormal, median 0.3 s, clipped 0.03-60 s),
#           records of one output burst 0.05-0.5 ms apart
#   --chunk  re-split screen writes at random byte offsets (pty reads cut anywhere, also inside escape sequences)
#   --anim P insert a 6-60 ms pause before a record of a burst with probability P (delay_output animations, network
#            stalls): the decoder then also yields mid-burst frames, as on real servers
# OUT_V1.idx: one line per key, the number of v1 records written before that key (the screen the key was typed at is
# the state after record idx-1; the settled frame with rec == idx-1), then a last line nrec=N (all records).
import bz2, math, random, struct, sys


def convert(src, dst, seed=0, chunk=False, anim=0.0, t0=1600000000.0, raw=False):
    rng = random.Random(seed)
    d = bz2.open(src).read()
    out, idx = bytearray(), []
    t = t0
    nrec = i = 0
    burst = 0
    while i + 13 <= len(d):
        n = struct.unpack_from('<I', d, i + 8)[0]
        ch = d[i + 12]
        body = d[i + 13:i + 13 + n]
        i += 13 + n
        if ch == 1:
            idx.append(nrec)
            t += min(60.0, max(0.03, math.exp(rng.gauss(math.log(0.3), 1.0))))
            burst = 0
            continue
        if ch != 0 or not body:
            continue
        if not raw:
            body = body.replace(b'\n', b'\r\n')
        parts = [body]
        if chunk and len(body) > 1:
            cuts = sorted(rng.sample(range(1, len(body)), min(len(body) - 1, rng.randint(0, 3))))
            parts = [body[a:b] for a, b in zip([0] + cuts, cuts + [len(body)])]
        for p in parts:
            if burst and anim and rng.random() < anim:
                t += rng.uniform(0.006, 0.06)
            else:
                t += rng.uniform(0.00005, 0.0005)
            burst += 1
            s = int(t)
            out += struct.pack('<iiI', s, int((t - s) * 1e6), len(p)) + p
            nrec += 1
    with bz2.open(dst, 'wb', compresslevel=9) as f:
        f.write(bytes(out))
    with open(dst + '.idx', 'w') as f:
        f.write(''.join('%d\n' % x for x in idx) + 'nrec=%d\n' % nrec)
    return len(idx), nrec


if __name__ == '__main__':
    a = sys.argv[1:]
    src, dst = a[0], a[1]
    opt = dict(seed=0, chunk=False, anim=0.0, t0=1600000000.0, raw=False)
    j = 2
    while j < len(a):
        if a[j] == '--chunk':
            opt['chunk'] = True
        elif a[j] == '--raw':
            opt['raw'] = True
        elif a[j] == '--seed':
            opt['seed'] = int(a[j + 1]); j += 1
        elif a[j] == '--anim':
            opt['anim'] = float(a[j + 1]); j += 1
        elif a[j] == '--t0':
            opt['t0'] = float(a[j + 1]); j += 1
        j += 1
    nk, nr = convert(src, dst, **opt)
    print('keys', nk, 'v1 records', nr)
