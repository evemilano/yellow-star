"""Il GameEnv attuale riproduce il golden registrato (tests/golden/golden_v1.json).

Rete di sicurezza del refactor del nucleo: deve restare verde bit per bit.
Se una modifica alle regole e' intenzionale, rigenerare con
`venv/Scripts/python.exe tools/record_golden.py --record`.
"""

import os

import pytest

from tools import record_golden


@pytest.mark.slow
def test_golden_matches():
    assert os.path.exists(record_golden.GOLDEN_PATH), "golden mancante: eseguire --record"
    errors = record_golden.check()
    assert not errors, "golden divergente:\n" + "\n".join(errors)
