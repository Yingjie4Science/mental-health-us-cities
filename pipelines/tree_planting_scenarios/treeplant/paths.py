"""Shared-drive location: INVEST_SHARED_DRIVE from the environment or from a `.Renviron` file.

`.Renviron` is searched in the current folder and its parents (the project keeps it in the repo root,
git-ignored). Config paths may use ${INVEST_SHARED_DRIVE}.
"""
import os


def _from_renviron(start=None):
    d = os.path.abspath(start or os.getcwd())
    while True:
        f = os.path.join(d, '.Renviron')
        if os.path.isfile(f):
            with open(f, encoding='utf-8') as fh:
                for line in fh:
                    line = line.strip()
                    if line.startswith('INVEST_SHARED_DRIVE') and '=' in line:
                        v = line.split('=', 1)[1].strip().strip('"').strip("'")
                        if v:
                            return v
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def expand(path):
    """Expand ${INVEST_SHARED_DRIVE} (and other environment variables) in a path."""
    if '${INVEST_SHARED_DRIVE}' in path or '$INVEST_SHARED_DRIVE' in path:
        if not os.environ.get('INVEST_SHARED_DRIVE'):
            v = _from_renviron()
            if not v:
                raise SystemExit("INVEST_SHARED_DRIVE is not set: set the environment variable or add it to "
                                 ".Renviron (see .Renviron.example), or pass --data-dir")
            os.environ['INVEST_SHARED_DRIVE'] = v
    return os.path.expandvars(path)
