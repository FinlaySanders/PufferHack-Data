# kl_options.py IN OUT TOKENS: copy a key log with its OPTIONS line edited: each token (e.g. !time, symset:DECgraphics)
# replaces any option of the same name (3.6 rejects a boolean given twice in a config file)
import sys, re
src, dst, toks = sys.argv[1], sys.argv[2], [t for t in sys.argv[3].split(',') if t]
def name(t):
    t = t.split(':')[0].split('=')[0]
    return t[1:] if t.startswith('!') else t[2:] if t.startswith('no') and t not in ('nudist',) else t
out = []
for line in open(src):
    if line.startswith('R OPTIONS='):
        opts = line[len('R OPTIONS='):].rstrip('\n')
        parts = opts.split(',')
        merged = []
        for p in parts:  # disclose's value holds spaces, never commas
            if merged and not re.match(r'^!?[A-Za-z_]', p):
                merged[-1] += ',' + p
            else:
                merged.append(p)
        drop = {name(t) for t in toks}
        merged = [p for p in merged if name(p) not in drop] + toks
        line = 'R OPTIONS=' + ','.join(merged) + '\n'
    out.append(line)
open(dst, 'w').writelines(out)
