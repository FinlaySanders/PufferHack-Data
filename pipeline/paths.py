# paths.py: where things are. A setting comes from the environment, else from local.env at the repository root (NAME=VALUE
# lines, not in git), else its default:
#   PHDATA        the data root, nothing under it is in git: data/ (recordings, dumps, xlogfiles), out/ (tracked games),
#                 scratch/, logs/ (default: this checkout)
#   PUFFERHACK    a built PufferHack checkout (build/dat)
#   PH_TOOLS      where the engine tools build_dump and build_ckpts are (default: library/)
#   NLE_SRC       an NLE source checkout for nle.dataset.populate_db, when nle is not installed
#   TRACKER_ROOT  another checkout to take the tracker from (to track with an older version)
# Importing it puts the tracker and the script directories on sys.path.
import os, sys
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_f = f'{REPO}/local.env'
_local = dict(l.strip().split('=', 1) for l in open(_f) if '=' in l and l[0] != '#') if os.path.exists(_f) else {}


def _get(k, d=''):
    return os.environ.get(k) or _local.get(k) or d


DATA = _get('PHDATA', REPO)
PH = _get('PUFFERHACK')
TOOLS = _get('PH_TOOLS', f'{REPO}/library')
TRACKER = _get('TRACKER_ROOT', REPO)
sys.path[:0] = [p for p in (TRACKER, f'{REPO}/pipeline', f'{REPO}/library', f'{REPO}/check', _get('NLE_SRC')) if p]
