"""Inizializzazione headless condivisa dagli strumenti e dai test.

Stessa init dei worker di training (`_init_worker` in neat_trainer): driver
video e audio dummy, pygame inizializzato e una finestra 1x1 (serve a
`convert()`/`convert_alpha()` degli sprite). Aggiunge anche la root del repo
a sys.path, perche' `settings.py` e' importato come modulo top-level.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def init_headless():
    """Prepara pygame headless; idempotente."""
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import pygame
    if not pygame.get_init():
        pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
