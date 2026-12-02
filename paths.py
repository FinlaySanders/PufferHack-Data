# paths.py: where things are. A setting comes from the environment, else from local.env at the repository root (NAME=VALUE
# lines, not in git), else its default:
#   PHDATA      the data root, nothing under it is in git: data/games/ (ingest.py), tracked/ (track.py) (default: this checkout)
#   PUFFERHACK  a built PufferHack checkout (build/dat), for library.py
#   PH_TOOLS    where the built engine tool build_ckpts is (default: engine/)
#   PH_CORPORA  where PufferHack's key-log corpora are (pufferhack-corpus-*.tar.gz, verify/corpora/fetch.sh), for groundtruth/
import os, sys
REPO = os.path.dirname(os.path.abspath(__file__))
_f = f'{REPO}/local.env'
_local = dict(l.strip().split('=', 1) for l in open(_f) if '=' in l and l[0] != '#') if os.path.exists(_f) else {}


def _get(k, d=''):
    return os.environ.get(k) or _local.get(k) or d


DATA = _get('PHDATA', REPO)
GAMES = f'{DATA}/data/games'
OUT = f'{DATA}/tracked'
PH = _get('PUFFERHACK')
TOOLS = _get('PH_TOOLS', f'{REPO}/engine')
CORPORA = _get('PH_CORPORA')


def usage(script, code=0):
    """print a script's header comment, its usage, and exit"""
    for ln in open(script):
        if not ln.startswith('#'):
            break
        print(ln[2:].rstrip())
    sys.exit(code)


def want_help():
    return any(a in ('-h', '--help') for a in sys.argv[1:])
