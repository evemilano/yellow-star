"""Configurazione comune dei test: pygame headless come i worker di training.

Driver video e audio dummy, pygame.init() e set_mode((1, 1)) prima di
importare qualunque modulo del gioco; la root del repo va in sys.path perche'
`settings.py` e' importato come modulo top-level.
"""

import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools._headless import init_headless  # noqa: E402

init_headless()
