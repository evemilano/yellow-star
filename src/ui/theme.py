"""Tema neon dell'interfaccia: colori della palette, font bitmap e pannelli.

Colori solo dalla palette master (src/palette.py): testo freddo chiaro
(n7), secondario (n6), attenuato (n5/n4), focus ciano (cy3), accento
giallo (ye3), esiti verde/rosso. I pannelli sono rettangoli scuri
semitrasparenti con bordo di 1 px e tacche agli angoli, alla maniera delle
insegne al neon della City; il focus accende il bordo in ciano con un
secondo contorno piu' scuro (alone finto, senza bloom: il testo resta nitido).

Le surface semitrasparenti si preparano una volta per dimensione e colore
(cache): disegnare un pannello non alloca a ogni frame.
"""

import pygame

from src import palette as pal

C = pal.COLORS

TEXT = C["n7"]
MUTED = C["n6"]
DIM = C["n5"]
FAINT = C["n4"]
LINE = C["n3"]
PANEL = C["n1"]
SHADOW = C["n0"]
FOCUS = C["cy3"]
FOCUS_DARK = C["cy1"]
ACCENT = C["ye3"]
ACCENT_DARK = C["ye1"]
GOOD = C["gr3"]
BAD = C["rd3"]
WARN = C["or3"]
INFO = C["bl3"]
MAGENTA = C["mg3"]

PANEL_ALPHA = 214
VEIL_ALPHA = 150

# Lastre dell'HUD: normali (velo sotto gli sprite) e ad alto contrasto
PLATE_ALPHA = 158
PLATE_ALPHA_HIGH = 240

_fonts = {}
_alpha_cache = {}


def font(name="small"):
    """Font bitmap dell'atlas: 'small' (5x7) o 'big' (display 8x8)."""
    f = _fonts.get(name)
    if f is None:
        from src.gfx.atlas import default_atlas
        from src.gfx.bitmap_font import BitmapFont
        f = BitmapFont(default_atlas(), "display" if name == "big" else "small")
        _fonts[name] = f
    return f


def small():
    return font("small")


def big():
    return font("big")


def _alpha_surface(size, rgb, alpha):
    key = (size, rgb, alpha)
    s = _alpha_cache.get(key)
    if s is None:
        if len(_alpha_cache) > 256:
            _alpha_cache.clear()
        s = pygame.Surface(size, pygame.SRCALPHA)
        s.fill((*rgb, alpha))
        _alpha_cache[key] = s
    return s


def fill_alpha(surface, rect, rgb=PANEL, alpha=PANEL_ALPHA):
    """Riempie `rect` con un colore semitrasparente (surface in cache)."""
    rect = pygame.Rect(rect)
    if rect.width <= 0 or rect.height <= 0:
        return
    surface.blit(_alpha_surface(rect.size, tuple(rgb), alpha), rect.topleft)


def veil(surface, alpha=VEIL_ALPHA):
    """Velo scuro su tutta la surface (dialoghi, pausa)."""
    fill_alpha(surface, surface.get_rect(), SHADOW, alpha)


def frame(surface, rect, color=LINE, corners=None):
    """Bordo di 1 px con tacche di 3 px agli angoli (colore `corners`)."""
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, color, rect, 1)
    if corners is not None:
        x0, y0, x1, y1 = rect.left, rect.top, rect.right - 1, rect.bottom - 1
        for (x, y, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            pygame.draw.line(surface, corners, (x, y), (x + 3 * dx, y))
            pygame.draw.line(surface, corners, (x, y), (x, y + 3 * dy))


def panel(surface, rect, focused=False, accent=None, alpha=PANEL_ALPHA):
    """Pannello neon: fondo scuro, bordo, tacche; acceso se `focused`."""
    rect = pygame.Rect(rect)
    fill_alpha(surface, rect, PANEL, alpha)
    if focused:
        pygame.draw.rect(surface, FOCUS_DARK, rect.inflate(2, 2), 1)
        frame(surface, rect, FOCUS, corners=TEXT)
    else:
        frame(surface, rect, LINE, corners=accent or DIM)


def plate(surface, rect, high_contrast=False):
    """Lastra dell'HUD: fondo n0 e tacche agli angoli; quasi opaca e con il
    bordo intero ad alto contrasto. Senza allocazioni (fondo in cache)."""
    rect = pygame.Rect(rect)
    if high_contrast:
        fill_alpha(surface, rect, SHADOW, PLATE_ALPHA_HIGH)
        frame(surface, rect, DIM, corners=TEXT)
        return
    fill_alpha(surface, rect, SHADOW, PLATE_ALPHA)
    x0, y0, x1, y1 = rect.left, rect.top, rect.right - 1, rect.bottom - 1
    for x, y, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        surface.fill(FAINT, (min(x, x + 3 * dx), y, 4, 1))
        surface.fill(FAINT, (x, min(y, y + 3 * dy), 1, 4))


def glow_line(surface, x0, x1, y, color=FOCUS, dark=FOCUS_DARK):
    """Linea orizzontale con alone scuro sopra e sotto (separatori)."""
    pygame.draw.line(surface, dark, (x0, y - 1), (x1, y - 1))
    pygame.draw.line(surface, dark, (x0, y + 1), (x1, y + 1))
    pygame.draw.line(surface, color, (x0, y), (x1, y))
