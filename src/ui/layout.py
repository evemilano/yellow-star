"""Layout su griglia di 8 px: niente coordinate assolute sparse nelle scene.

Le scene descrivono le posizioni in celle (`g(n)` = n * 8 px) a partire
dalle regioni fisse dello schermo logico 640x360:

- `SCREEN`: tutto lo schermo; `SAFE`: margine di una cella su ogni lato;
- `HEADER`: fascia del titolo (righe 1-4); `FOOTER`: barra dei comandi
  (ultime 3 righe); `BODY`: il resto, dove stanno pannelli e liste.

Gli helper ritornano pygame.Rect allineati alla griglia.
"""

import pygame

GRID = 8
W, H = 640, 360
COLS, ROWS = W // GRID, H // GRID   # 80 x 45


def g(n):
    """n celle in pixel."""
    return int(n * GRID)


def cell_rect(col, row, cols, rows):
    """Rect in celle (colonna, riga, larghezza, altezza)."""
    return pygame.Rect(g(col), g(row), g(cols), g(rows))


SCREEN = pygame.Rect(0, 0, W, H)
SAFE = SCREEN.inflate(-g(2), -g(2))
HEADER = cell_rect(1, 1, COLS - 2, 4)
FOOTER = cell_rect(1, ROWS - 3, COLS - 2, 2)
BODY = cell_rect(1, 6, COLS - 2, ROWS - 10)


def centered(cols, rows, row=None):
    """Rect di cols x rows celle centrato in orizzontale (e in verticale se row e' None)."""
    w, h = g(cols), g(rows)
    x = (W - w) // 2 // GRID * GRID
    y = (H - h) // 2 // GRID * GRID if row is None else g(row)
    return pygame.Rect(x, y, w, h)


def stack(rect, count, row_h, gap=0):
    """`count` righe alte `row_h` px impilate dall'alto di `rect`."""
    rect = pygame.Rect(rect)
    return [pygame.Rect(rect.x, rect.y + i * (row_h + gap), rect.width, row_h)
            for i in range(count)]


def columns(rect, weights, gap=GRID):
    """Divide `rect` in colonne proporzionali ai pesi, separate da `gap`."""
    rect = pygame.Rect(rect)
    total = sum(weights)
    avail = rect.width - gap * (len(weights) - 1)
    out = []
    x = rect.x
    for i, w in enumerate(weights):
        cw = avail * w // total if i < len(weights) - 1 else rect.right - x
        out.append(pygame.Rect(x, rect.y, cw, rect.height))
        x += cw + gap
    return out


def inset(rect, cells=1):
    """`rect` ristretto di `cells` celle per lato."""
    return pygame.Rect(rect).inflate(-g(cells) * 2, -g(cells) * 2)
