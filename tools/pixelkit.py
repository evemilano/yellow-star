"""Kit di pixel art per la pipeline degli asset (solo sviluppo).

Uno sprite e' una griglia `grid[y][x]` di nomi di colore della palette
(`'cy3'`) o `None` per il trasparente. Tutte le primitive sono senza
antialias: ogni pixel e' un colore della palette, mai una miscela.

Contenuto:
- costruzione: `new`, `from_ascii` (formato ASCII + legenda di assets_src);
- primitive: `put`, `hline`, `vline`, `rect`, `line`, `disc`, `ring`,
  `ellipse`, `polygon`, `blit`;
- shading quantizzato su rampa con dithering a pattern (`bayer`, `shade`,
  `dither_fill`): il valore continuo diventa un tono della rampa, e il
  passaggio tra due toni usa la matrice di Bayer 4x4 (pattern fisso, niente
  rumore);
- trasformazioni: `outline`, `mirror_h`, `mirror_v`, `mirror_half_v`,
  `shift_tones`, `swap_ramps`, `silhouette`, `squash_rows`, `crop_canvas`;
- analisi: `orphans`, `bbox`, `colors_used`;
- conversione: `to_surface` (pygame), `emissive_only`.

`SpriteDef` descrive uno sprite completo per tools/build_assets.py.
"""

import os
import sys
from dataclasses import dataclass, field

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src import palette as pal  # noqa: E402

# Matrice di Bayer 4x4 normalizzata in [0, 1): soglia del dithering ordinato.
_BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def bayer(x, y):
    """Soglia di Bayer 4x4 per il pixel (x, y), in [0, 1)."""
    return (_BAYER4[y & 3][x & 3] + 0.5) / 16.0


# --------------------------------------------------------------------------
# Costruzione
# --------------------------------------------------------------------------

def new(w, h, color=None):
    return [[color] * w for _ in range(h)]


def size(grid):
    return (len(grid[0]) if grid else 0), len(grid)


def copy(grid):
    return [row[:] for row in grid]


def from_ascii(rows, legend, width=None):
    """Griglia da righe ASCII. `.` e spazio sono trasparenti.

    `legend` mappa un carattere a un nome di palette (o None). Le righe piu'
    corte di `width` vengono completate con trasparente; un carattere fuori
    legenda solleva KeyError con riga e colonna.
    """
    if isinstance(rows, str):
        rows = [r for r in rows.strip("\n").split("\n")]
    w = width or max(len(r) for r in rows)
    grid = new(w, len(rows))
    for y, row in enumerate(rows):
        if len(row) > w:
            raise ValueError(f"riga {y} lunga {len(row)} > {w}: {row!r}")
        for x, ch in enumerate(row):
            if ch in ". ":
                continue
            if ch not in legend:
                raise KeyError(f"carattere {ch!r} fuori legenda (riga {y}, col {x})")
            name = legend[ch]
            if name is not None and name not in pal.COLORS:
                raise KeyError(f"colore {name!r} non in palette")
            grid[y][x] = name
    return grid


# --------------------------------------------------------------------------
# Primitive
# --------------------------------------------------------------------------

def put(grid, x, y, c):
    if 0 <= y < len(grid) and 0 <= x < len(grid[0]):
        grid[y][x] = c


def hline(grid, x0, x1, y, c):
    for x in range(min(x0, x1), max(x0, x1) + 1):
        put(grid, x, y, c)


def vline(grid, x, y0, y1, c):
    for y in range(min(y0, y1), max(y0, y1) + 1):
        put(grid, x, y, c)


def rect(grid, x, y, w, h, c, fill=True):
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            if fill or yy in (y, y + h - 1) or xx in (x, x + w - 1):
                put(grid, xx, yy, c)


def line(grid, x0, y0, x1, y1, c):
    """Bresenham, senza antialias."""
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        put(grid, x0, y0, c)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def disc(grid, cx, cy, r, c):
    """Disco pieno (centro anche su mezzo pixel)."""
    r2 = r * r
    for y in range(int(cy - r) - 1, int(cy + r) + 2):
        for x in range(int(cx - r) - 1, int(cx + r) + 2):
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r2:
                put(grid, x, y, c)


def ring(grid, cx, cy, r_out, r_in, c):
    for y in range(int(cy - r_out) - 1, int(cy + r_out) + 2):
        for x in range(int(cx - r_out) - 1, int(cx + r_out) + 2):
            d2 = (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2
            if r_in * r_in < d2 <= r_out * r_out:
                put(grid, x, y, c)


def ellipse(grid, cx, cy, rx, ry, c):
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0:
                put(grid, x, y, c)


def polygon(grid, pts, c):
    """Riempimento a scanline (regola pari-dispari, campione al centro pixel)."""
    h = len(grid)
    ys = [p[1] for p in pts]
    for y in range(max(0, int(min(ys))), min(h, int(max(ys)) + 1)):
        yc = y + 0.5
        xs = []
        n = len(pts)
        for i in range(n):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
            if (y0 <= yc < y1) or (y1 <= yc < y0):
                xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for a, b in zip(xs[::2], xs[1::2]):
            for x in range(int(round(a)), int(round(b))):
                put(grid, x, y, c)


def blit(dst, src, x, y):
    """Copia i pixel opachi di `src` in `dst` alla posizione (x, y)."""
    for yy, row in enumerate(src):
        for xx, c in enumerate(row):
            if c is not None:
                put(dst, x + xx, y + yy, c)


# --------------------------------------------------------------------------
# Shading quantizzato e dithering
# --------------------------------------------------------------------------

def quantize(value, tones, x, y, dither=True):
    """Valore continuo in [0, 1] -> uno dei `tones` (lista dal scuro al chiaro).

    Con `dither` il resto tra due toni decide col pattern di Bayer, cosi' le
    sfumature diventano trame regolari invece di bande o rumore.
    """
    n = len(tones)
    v = max(0.0, min(1.0, value)) * (n - 1)
    i = int(v)
    if i >= n - 1:
        return tones[-1]
    frac = v - i
    if dither:
        return tones[i + 1] if frac > bayer(x, y) else tones[i]
    return tones[i + 1] if frac >= 0.5 else tones[i]


def shade(grid, mask, tones, fn, dither=True):
    """Ricolora i pixel di `mask` (insieme di (x, y)) con `fn(x, y)` in [0, 1]."""
    for (x, y) in mask:
        grid[y][x] = quantize(fn(x, y), tones, x, y, dither)


def dither_fill(grid, x, y, w, h, c, density):
    """Riempie un rettangolo con `c` a densita' `density` (pattern di Bayer)."""
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            if density > bayer(xx, yy):
                put(grid, xx, yy, c)


def mask_of(grid, pred=None):
    """Insieme dei pixel opachi (o di quelli che soddisfano `pred(c)`)."""
    out = set()
    for y, row in enumerate(grid):
        for x, c in enumerate(row):
            if c is not None and (pred is None or pred(c)):
                out.add((x, y))
    return out


# --------------------------------------------------------------------------
# Trasformazioni
# --------------------------------------------------------------------------

_N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
_N8 = _N4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))


def outline(grid, color="n0", diagonal=False):
    """Bordo di 1 pixel attorno alla sagoma, dentro il canvas."""
    w, h = size(grid)
    out = copy(grid)
    nb = _N8 if diagonal else _N4
    for y in range(h):
        for x in range(w):
            if grid[y][x] is not None:
                continue
            for dx, dy in nb:
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and 0 <= yy < h and grid[yy][xx] is not None:
                    out[y][x] = color
                    break
    return out


def mirror_h(grid):
    return [row[::-1] for row in grid]


def mirror_v(grid):
    return [row[:] for row in grid[::-1]]


def mirror_half_v(top, shade_delta=0):
    """Specchia la meta' alta in basso; la copia ha i toni spostati di delta.

    Con la luce dall'alto la meta' bassa va scurita (`shade_delta=-1`); i
    colori emissivi non si spostano.
    """
    bottom = mirror_v(top)
    if shade_delta:
        bottom = shift_tones(bottom, shade_delta, keep_emissive=True)
    return [row[:] for row in top] + bottom


def shift_tones(grid, delta, region=None, keep_emissive=False):
    """Sposta di `delta` toni i pixel (di `region`, se data)."""
    out = copy(grid)
    for y, row in enumerate(grid):
        for x, c in enumerate(row):
            if c is None or (region is not None and (x, y) not in region):
                continue
            if keep_emissive and pal.is_emissive(c):
                continue
            out[y][x] = pal.shift(c, delta)
    return out


def swap_ramps(grid, mapping):
    """Palette swap: {rampa_da: rampa_a}, tono conservato."""
    return [[None if c is None else pal.swap(c, mapping) for c in row]
            for row in grid]


def silhouette(grid, color, keep=None):
    """Sagoma piena di `color` (i colori in `keep` restano come sono)."""
    keep = keep or ()
    return [[None if c is None else (c if c in keep else color) for c in row]
            for row in grid]


def squash_rows(grid, drop, toward="down"):
    """Toglie le righe `drop` e ricompatta verso il basso o verso l'alto.

    Serve allo scorcio delle ali nel banking: le righe tolte vengono
    rimpiazzate da righe trasparenti sul lato opposto, il canvas non cambia.
    """
    w, h = size(grid)
    kept = [row[:] for y, row in enumerate(grid) if y not in set(drop)]
    pad = [[None] * w for _ in range(h - len(kept))]
    return pad + kept if toward == "down" else kept + pad


def crop_canvas(grid, w, h, ox=0, oy=0):
    out = new(w, h)
    blit(out, grid, ox, oy)
    return out


# --------------------------------------------------------------------------
# Analisi
# --------------------------------------------------------------------------

def orphans(grid):
    """Pixel opachi senza nessun vicino opaco (8-connessi)."""
    w, h = size(grid)
    res = []
    for y in range(h):
        for x in range(w):
            if grid[y][x] is None:
                continue
            if not any(0 <= x + dx < w and 0 <= y + dy < h
                       and grid[y + dy][x + dx] is not None
                       for dx, dy in _N8):
                res.append((x, y))
    return res


def bbox(grid):
    pts = mask_of(grid)
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def colors_used(grid):
    return {c for row in grid for c in row if c is not None}


# --------------------------------------------------------------------------
# Conversione
# --------------------------------------------------------------------------

def to_surface(grid, only=None):
    """Surface SRCALPHA (senza convert: funziona anche senza display).

    `only(c)`, se dato, filtra i colori da scrivere (pagina emissiva).
    """
    import pygame

    w, h = size(grid)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    for y, row in enumerate(grid):
        for x, c in enumerate(row):
            if c is not None and (only is None or only(c)):
                surf.set_at((x, y), (*pal.COLORS[c], 255))
    return surf


def emissive_only(grid, pred=None):
    pred = pred or pal.is_emissive
    return [[c if c is not None and pred(c) else None for c in row]
            for row in grid]


# --------------------------------------------------------------------------
# Definizione di sprite per la pipeline
# --------------------------------------------------------------------------

@dataclass
class SpriteDef:
    """Uno sprite con i suoi frame e i metadati per l'atlas.

    - `frames`: griglie della stessa dimensione (il canvas);
    - `hitbox`: (w, h) centrata sul canvas, come la usa il renderer;
    - `outline`: aggiunge il bordo n0 a ogni frame in build;
    - `flash`: genera la variante `:flash` (sagoma chiara per il colpo);
    - `swaps`: {variante: {rampa_da: rampa_a}} per le varianti di palette;
    - `fps`: velocita' dell'animazione automatica (0 = frame scelto dal mondo);
    - `anchors`: punti nominati in coordinate canvas (es. attacco fiamma);
    - `attach`: sprite disegnati insieme a questo: lista di dict
      {"sprite", "anchor", "behind"}, animati a tempo dal renderer;
    - `allow_orphans`: lo sprite puo' avere pixel isolati (scintille, font);
    - `emissive_colors`: se dato, sostituisce `palette.EMISSIVE` per questo
      sprite (es. il logo: solo il rim ciano brilla, altrimenti le grandi
      campiture gialle saturano il bloom).
    """
    name: str
    frames: list
    hitbox: tuple
    outline: bool = True
    flash: bool = False
    swaps: dict = field(default_factory=dict)
    fps: float = 0.0
    anchors: dict = field(default_factory=dict)
    attach: list = field(default_factory=list)
    allow_orphans: bool = False
    group: str = "sprite"
    emissive_colors: frozenset = None

    @property
    def size(self):
        return size(self.frames[0])

    def is_emissive(self, c):
        if self.emissive_colors is not None:
            return c in self.emissive_colors
        return pal.is_emissive(c)
