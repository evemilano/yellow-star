"""Display a risoluzione logica 640x360 con pygame.SCALED e vsync.

Vedi docs/spikes/display_640x360.md:
- `prepare()` va chiamata prima di `pygame.init()`: imposta
  SDL_WINDOWS_DPI_AWARENESS=permonitorv2 (su un portatile al 125/150% un
  processo "unaware" vede un desktop ridotto e SDL sceglierebbe una scala
  diversa, con lo stretching del DWM sopra) e lo scaling nearest;
- `set_mode()` apre la finestra logica con SCALED (scala intera scelta da
  SDL: x2 a 720p, x3 a 1080p) e vsync; se il vsync non e' disponibile
  riprova senza;
- `toggle_fullscreen()` (F11) e' tollerante: col driver dummy SDL non lo
  supporta e l'errore viene ignorato. Tornando in finestra SDL lascia la
  finestra grande quanto il desktop: si ripristina la dimensione salvata
  prima del toggle (pygame._sdl2.video.Window).

Il trainer apre una finestra non scalata (TRAINER_SIZE) per la sua schermata
di statistiche a font di sistema; `set_mode()` riporta quella logica.
"""

import os

import pygame

from settings import SCREEN_WIDTH, SCREEN_HEIGHT, TITLE

LOGICAL_SIZE = (SCREEN_WIDTH, SCREEN_HEIGHT)
TRAINER_SIZE = (1280, 720)

_saved_window_size = None


def prepare():
    """Hint SDL da impostare prima di pygame.init() (non sovrascrive l'utente)."""
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "nearest")


def set_mode():
    """Finestra logica 640x360 con SCALED e vsync (vsync opzionale)."""
    flags = pygame.SCALED
    try:
        screen = pygame.display.set_mode(LOGICAL_SIZE, flags, vsync=1)
    except pygame.error:
        screen = pygame.display.set_mode(LOGICAL_SIZE, flags)
    pygame.display.set_caption(TITLE)
    return screen


def set_trainer_mode():
    """Finestra non scalata per la schermata del training (font di sistema)."""
    screen = pygame.display.set_mode(TRAINER_SIZE)
    pygame.display.set_caption(f"{TITLE} - AI training")
    return screen


def _window():
    try:
        from pygame._sdl2.video import Window
        return Window.from_display_module()
    except (ImportError, pygame.error, AttributeError):
        return None


def is_fullscreen():
    surf = pygame.display.get_surface()
    return bool(surf is not None and surf.get_flags() & pygame.FULLSCREEN)


def toggle_fullscreen():
    """F11: alterna schermo intero e finestra. Ritorna True se riuscito."""
    global _saved_window_size
    win = _window()
    going_full = not is_fullscreen()
    if going_full and win is not None:
        try:
            _saved_window_size = tuple(win.size)
        except pygame.error:
            _saved_window_size = None
    try:
        pygame.display.toggle_fullscreen()
    except pygame.error:
        return False  # driver dummy o piattaforma senza supporto
    if not going_full and win is not None and _saved_window_size:
        try:
            win.size = _saved_window_size
            win.position = pygame.WINDOWPOS_CENTERED
        except (pygame.error, AttributeError):
            pass
    return True


def present(screen, logical):
    """Copia (scalando a interi) la surface logica su uno schermo piu' grande."""
    if screen is logical:
        return
    if screen.get_size() == logical.get_size():
        screen.blit(logical, (0, 0))
    else:
        pygame.transform.scale(logical, screen.get_size(), screen)
