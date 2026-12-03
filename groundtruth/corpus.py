# groundtruth/corpus.py [N [START [ROOT]]]: games with exact ground truth for scoreboard.py's engine tier. The first N logs (default 60) of
# PufferHack's trained-policy key-log corpus (PH_CORPORA/pufferhack-corpus-trained.tar.gz, paths.py) are played again on PufferHack by
# groundtruth/replay.c, with an inventory or spell-menu view every 25 keys between commands, as human players look at theirs.
# Each becomes a tracker bundle under PHDATA/groundtruth/GAME/: game.json, the recording in NAO's format (the engine's NLE
# ttyrec less its key and score records, each key's output one burst 0.1 ms apart and the keys 200 ms apart, records of at
# most 4095 bytes, every line feed with a carriage return as a terminal delivers it), and truth.txt.gz, the hero's truth
# the last time in each turn that the game waited for a command (replay.c), each 'K KEY TURN TIME' line with the
# recording's time (microseconds) of the screen the truth belongs to. The agents answer --More-- with ESC, which stops the rest of the turn's messages: the engine records
# those as a player answering every --More-- would have seen them (replay.c), each dismissal timed as a key.
# START and ROOT take another slice of the corpus into another directory: nethack/tools/build_discovery.py learns the
# tracker's discovery rules from logs 60-1559 in PHDATA/groundtruth_rules (1,500 games), apart from the 200 the scoreboard
# measures: these 60 and logs 1560-1699 (`corpus.py 140 1560`).
import os, re, sys, bz2, json, zlib, struct, hashlib, tarfile, subprocess, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths

ROOT = sys.argv[3] if len(sys.argv) > 3 else f'{paths.DATA}/groundtruth'
BIN = f'{paths.REPO}/build/replay'
CORPUS = f'{paths.CORPORA}/pufferhack-corpus-trained.tar.gz'
INV = 25
T0 = 1600000000
LF = re.compile(rb'(?<!\r)\n')


def build():
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(f'{paths.REPO}/groundtruth/replay.c'):
        subprocess.check_call(['gcc', '-O2', '-Wall', '-Wno-unused-function', '-Wno-format-truncation', f'-I{paths.PH}/include',
                               f'-I{paths.PH}/src/third_party/fcontext/include', f'-I{paths.PH}/verify/src', '-o', BIN,
                               f'{paths.REPO}/groundtruth/replay.c', f'-L{paths.PH}/build', '-lpufferhack',
                               f'-Wl,-rpath,{paths.PH}/build', '-lz'])


def nao(src, dst):
    """NLE ttyrec v3 (sec, usec, len, channel) -> NAO's (sec, usec, len): output records only, retimed. Returns the
    recording's length in seconds and, for every offset in src where a record ends, the time of the last output by then"""
    data, i, t, out = open(src, 'rb').read(), 0, 0, [struct.pack('<iiI', T0, 0, 8) + b'\x1b[?1049h']  # as NAO's: the game on
    # the alternate screen, where the tracker reads the terminal's size; t counts 0.1 ms
    cr, shown, at = False, T0 * 1000000, {}
    stamp = lambda: (T0 + t // 10000, t % 10000 * 100)
    while i + 13 <= len(data):
        _, _, n, ch = struct.unpack('<iiIB', data[i:i + 13])
        body, i = data[i + 13:i + 13 + n], i + 13 + n
        if ch in (1, 3):  # a key, or the dismissal of a --More-- the engine showed (replay.c)
            t += 2000
        elif ch == 0:
            # the game writes a bare line feed; NAO's recordings hold what the terminal was sent
            body = LF.sub(b'\r\n', (b'\r' if cr else b' ') + body)[1:]
            cr = body[-1:] == b'\r'
            for k in range(0, len(body), 4095):
                t += 1
                out.append(struct.pack('<iiI', *stamp(), len(body[k:k + 4095])) + body[k:k + 4095])
                shown = stamp()[0] * 1000000 + stamp()[1]
        at[i] = shown
    dur = t // 10000
    t += 2000
    out.append(struct.pack('<iiI', *stamp(), 8) + b'\x1b[?1049l')
    with bz2.open(dst, 'wb') as f:
        f.write(b''.join(out))
    return dur, at


def one(member):
    name = os.path.basename(member)[:-5]
    out = f'{ROOT}/{name}'
    os.makedirs(f'{out}/work', exist_ok=True)
    if os.path.exists(f'{out}/game.json'):
        return name
    subprocess.run([BIN, f'{ROOT}/keys/{member}', f'{paths.PH}/build/dat', f'{out}/work', out, str(INV)], check=True,
                   capture_output=True)
    sess = time.strftime('%Y-%m-%d.%H:%M:%S', time.gmtime(T0)) + '.ttyrec.bz2'
    dur, at = nao(f'{out}/nle.ttyrec', f'{out}/{sess}')
    os.remove(f'{out}/nle.ttyrec')
    truth = zlib.decompress(open(f'{out}/truth.txt.gz', 'rb').read(), 47)
    keys = re.findall(rb'^K \d+ (\d+) \d+$', truth, re.M)
    truth = re.sub(rb'^(K \d+ \d+) (\d+)$', lambda m: b'%s %d' % (m[1], at[int(m[2])]), truth, flags=re.M)
    hero = re.search(rb'^hero (.*)$', truth, re.M)[1].decode().split()
    turns, done = int(keys[-1]) if keys else 0, int(truth.rsplit(b'\nE ', 1)[1].split()[0])
    with open(f'{out}/truth.txt.gz', 'wb') as f:
        z = zlib.compressobj(1, wbits=31)
        f.write(z.compress(truth) + z.flush())
    role, race, gender, align0, align = hero
    gid = int(hashlib.sha1(name.encode()).hexdigest()[:13], 16)
    game = {'version': '3.6.6', 'role': role, 'race': race, 'gender': gender, 'gender0': gender, 'align': align,
            'align0': align0, 'name': 'Agent', 'death': 'died' if done else 'quit', 'turns': turns, 'starttime': T0,
            'endtime': T0 + dur + 1, 'source': 'engine', 'id': f'engine/trained/{name}', 'gameid': gid,
            'sessions': [sess]}
    json.dump(game, open(f'{out}/game.json', 'w'))
    return name


if __name__ == '__main__':
    if paths.want_help():
        paths.usage(__file__, 0)
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    build()
    os.makedirs(f'{ROOT}/keys', exist_ok=True)
    with tarfile.open(CORPUS) as tf:
        members = sorted(m for m in tf.getnames() if m.endswith('.keys'))[start:start + n]
        for m in members:
            if not os.path.exists(f'{ROOT}/keys/{m}'):
                tf.extract(m, f'{ROOT}/keys')
    with ThreadPoolExecutor((os.cpu_count() or 8) - 4) as ex:
        print(len(list(ex.map(one, members))), 'games in', ROOT)
