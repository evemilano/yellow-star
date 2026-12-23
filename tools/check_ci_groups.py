"""Controlla che ogni tests/test_*.py sia in un gruppo di .github/workflows/ci.yml.

I test in CI sono divisi in gruppi scritti a mano: un file nuovo dimenticato
non girerebbe mai. Esce con 1 se ne manca uno.
"""

import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def missing():
    with open(os.path.join(ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8") as f:
        listed = set(re.findall(r"tests/(test_\w+\.py)(?!::)", f.read()))
    files = {os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "tests", "test_*.py"))}
    return sorted(files - listed), sorted(listed - files)


if __name__ == "__main__":
    lost, stale = missing()
    print(f"senza gruppo: {lost or '-'}; inesistenti: {stale or '-'}")
    sys.exit(bool(lost or stale))
