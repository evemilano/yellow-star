"""Logo "YELLOW STAR" e icona dell'applicazione (16, 32, 48, 256).

Logo: lettere disegnate a mano su una griglia a tratti verticali di 2 e
orizzontali di 1, ingrandite x3 a blocchi. Riempimento "chrome synthwave"
quantizzato sulla rampa gialla (sopra) e arancio (sotto) con un taglio
orizzontale scuro, rim ciano emissivo, outline n0 e ombra viola sfalsata.

Icona: stella a cinque punte su una piastrella scura con bordo ciano,
shading dalla luce in alto a sinistra. 16/32/48 sono disegnate alla propria
risoluzione; 256 e' la 32 ingrandita x8 (pixel netti).
"""

import math

from tools import pixelkit as pk

LETTERS = {
    "Y": """
##....##
##....##
.##..##.
..####..
...##...
...##...
...##...
...##...
...##...
""",
    "E": """
#######
##.....
##.....
##.....
######.
##.....
##.....
##.....
#######
""",
    "L": """
##.....
##.....
##.....
##.....
##.....
##.....
##.....
##.....
#######
""",
    "O": """
.######.
##....##
##....##
##....##
##....##
##....##
##....##
##....##
.######.
""",
    "W": """
##......##
##......##
##......##
##..##..##
##..##..##
##..##..##
##.####.##
.###..###.
.##....##.
""",
    "S": """
.######.
##....##
##......
##......
.######.
......##
......##
##....##
.######.
""",
    "T": """
########
...##...
...##...
...##...
...##...
...##...
...##...
...##...
...##...
""",
    "A": """
.######.
##....##
##....##
##....##
########
##....##
##....##
##....##
##....##
""",
    "R": """
#######.
##....##
##....##
##....##
#######.
##..##..
##...##.
##....##
##....##
""",
}

SCALE = 3
TEXT = "YELLOW STAR"
_GAP = 1      # colonne (in celle della griglia) tra lettere
_SPACE = 4    # larghezza dello spazio
_PAD = 4      # margine in pixel attorno (outline, rim, ombra)


def _mask(ch):
    rows = LETTERS[ch].strip("\n").split("\n")
    return [[c == "#" for c in r] for r in rows]


def _logo():
    masks = [None if ch == " " else _mask(ch) for ch in TEXT]
    wcells = sum((_SPACE if m is None else len(m[0])) for m in masks) + _GAP * (len(masks) - 1)
    hcells = 9
    w = wcells * SCALE + 2 * _PAD + 2
    h = hcells * SCALE + 2 * _PAD + 2
    fill = pk.new(w, h)
    cx = _PAD
    lh = hcells * SCALE
    split = int(lh * 0.56)
    for m in masks:
        if m is None:
            cx += (_SPACE + _GAP) * SCALE
            continue
        for gy, row in enumerate(m):
            for gx, on in enumerate(row):
                if not on:
                    continue
                for sy in range(SCALE):
                    for sx in range(SCALE):
                        x = cx + gx * SCALE + sx
                        ly = gy * SCALE + sy
                        y = _PAD + ly
                        if ly == split or ly == split + 2:
                            c = "n1" if ly == split else "or1"
                        elif ly < split:
                            v = 1.0 - ly / split
                            c = pk.quantize(0.25 + 0.75 * v, ["ye2", "ye3", "ye4"], x, y)
                        else:
                            v = (ly - split) / (lh - split)
                            c = pk.quantize(0.15 + 0.85 * v, ["or1", "or2", "or3", "ye3"], x, y)
                        fill[y][x] = c
        cx += (len(m[0]) + _GAP) * SCALE
    # rim ciano emissivo, poi outline scuro
    g = pk.outline(fill, "cy3")
    g = pk.outline(g, "n0", diagonal=True)
    # ombra viola sfalsata (+2, +2) sotto tutto
    out = pk.new(w, h)
    for y in range(h):
        for x in range(w):
            if g[y][x] is not None and x + 2 < w and y + 2 < h:
                out[y + 2][x + 2] = "vi1"
    pk.blit(out, g, 0, 0)
    return out


def _star_points(cx, cy, r_out, r_in, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def icon(size):
    """Griglia dell'icona a `size` (16, 32 o 48)."""
    g = pk.new(size, size)
    # piastrella scura con angoli smussati e bordo ciano
    cut = max(1, size // 8)
    pk.rect(g, 0, 0, size, size, "n1")
    for i in range(cut):
        for j in range(cut - i):
            for (x, y) in ((j, i), (size - 1 - j, i), (j, size - 1 - i), (size - 1 - j, size - 1 - i)):
                g[y][x] = None
    for y in range(size):
        for x in range(size):
            if g[y][x] is None:
                continue
            edge = any(not (0 <= x + dx < size and 0 <= y + dy < size) or g[y + dy][x + dx] is None
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if edge:
                g[y][x] = "cy3" if size >= 32 else "cy2"
    # stella
    c = size / 2
    r_out = size * (0.47 if size <= 16 else 0.42)
    pts = _star_points(c, c + size * 0.03, r_out, r_out * 0.46)
    star = pk.new(size, size)
    pk.polygon(star, pts, "ye3")
    tones = ["or2", "or3", "ye3", "ye4"]
    for (x, y) in pk.mask_of(star):
        dx, dy = (x + 0.5 - c) / r_out, (y + 0.5 - c) / r_out
        v = 0.62 - 0.55 * (dx + dy) - 0.25 * math.hypot(dx, dy)
        star[y][x] = pk.quantize(v, tones, x, y, dither=size >= 32)
    star = pk.outline(star, "n0")
    pk.blit(g, star, 0, 0)
    return g


def icons():
    """{lato: griglia}; 256 e' la 32 ingrandita x8 a blocchi."""
    out = {s: icon(s) for s in (16, 32, 48)}
    big = pk.new(256, 256)
    for y, row in enumerate(out[32]):
        for x, c in enumerate(row):
            if c is not None:
                pk.rect(big, x * 8, y * 8, 8, 8, c)
    out[256] = big
    return out


def sprites():
    return [
        # niente bloom sul logo: con le campiture gialle e anche col solo rim
        # ciano l'alone a 1/4 copre i tratti di 6 px e il logo diventa bianco
        # (verificato sull'anteprima); il rim ciano basta a staccarlo dal fondo
        pk.SpriteDef(name="logo", frames=[_logo()], hitbox=(0, 0), outline=False,
                     group="ui", emissive_colors=frozenset()),
    ]
