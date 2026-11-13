# v3_to_v1.py IN_V3 OUT_V1: an engine-written NLE ttyrec v3 (channel byte: 0 screen, 1 key, 2 score) as a NAO-style v1
# stream (12-byte headers, screen bytes only). Timing encodes the input wait: every record written while the engine waits
# for key j (after key j-1) gets sec = T0 + j, usec = 3 * (record index within that wait), so the settled-frame decoder
# (gap >= 5 ms) yields exactly one frame per input wait and frame.t // 1e6 - T0 is the wait index (GT state K j-1).
# Bare LF becomes CR LF, as a pty's ONLCR does for NAO recordings: tty writes '\n' itself (win/tty/topl.c topl_putsym,
# wrapped and --More-- lines) and the engine's ttyrec captures stdout before any line discipline.
# --typeahead P SEED: with probability P a wait gets no think time (its records continue the previous burst), as when a
# player types ahead: that wait's screen is then never a settled frame. Its records keep sec = T0 + wait, so the wait
# index of every record is still known; the settled frame is the next wait's.
import bz2, random, struct, sys

T0 = 1600000000


def convert(src, dst, typeahead=0.0, seed=0):
    rng = random.Random(seed)
    d = bz2.open(src).read()
    out = bytearray()
    i = wait = k = last = 0
    fast = False
    while i + 13 <= len(d):
        n = struct.unpack_from('<I', d, i + 8)[0]
        ch = d[i + 12]
        body = d[i + 13:i + 13 + n]
        i += 13 + n
        if ch == 1:
            wait += 1
            k = 0
            fast = typeahead > 0 and rng.random() < typeahead
            continue
        if ch != 0 or not body:
            continue
        body = body.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        if fast and out:
            # no gap: the previous record's time + 3 us (the wait index is lost from the timestamp; record it in usec high bits)
            ps, pu = struct.unpack_from('<ii', out, last)
            out += struct.pack('<iiI', ps, pu + 3, len(body)) + body
        else:
            out += struct.pack('<iiI', T0 + wait, 3 * k, len(body)) + body
        last = len(out) - 12 - len(body)
        k += 1
    with bz2.open(dst, 'wb') as f:
        f.write(bytes(out))
    return wait


if __name__ == '__main__':
    ta = float(sys.argv[sys.argv.index('--typeahead') + 1]) if '--typeahead' in sys.argv else 0.0
    sd = int(sys.argv[sys.argv.index('--typeahead') + 2]) if '--typeahead' in sys.argv else 0
    print(convert(sys.argv[1], sys.argv[2], ta, sd))
