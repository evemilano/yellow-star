"""Pickup: capsula 16x16, hitbox 12x12, 4 frame di pulsazione.

Un pickup per tipo (`pickup_<tipo>`, tipi e colori in
assets_src/archetypes.py `PICKUPS`): guscio scuro, anello con un segmento
acceso che gira (4 posizioni) e un simbolo 7x7 al centro, con l'ombra n0
che lo stacca dal guscio. La pulsazione accende e spegne di un tono il
simbolo e l'anello a frame alterni.

Simboli: arma = fulmine, motore = doppia freccia, scudo = stemma,
bomba = bomba con la miccia, missile = razzo. Nessuno usa le rampe del
pericolo (magenta, rosso): un pickup in quei toni sembra una mina.

`pickup_power` (con la variante `:missile`) e' l'alias del vertical slice
A1: il pickup dell'arma.
"""

import math

from assets_src import archetypes as A
from tools import pixelkit as pk

_CX, _CY = 8.0, 8.0

GLYPHS = {
    "weapon": """
....##.
...##..
..##...
.#####.
...##..
..##...
.##....
""",
    "engine": """
.......
##.##..
.##.##.
..##.##
.##.##.
##.##..
.......
""",
    "shield": """
.#####.
#######
#######
#######
.#####.
..###..
...#...
""",
    "bomb": """
....#.#
...#...
.###...
#####..
#####..
#####..
.###...
""",
    "missile": """
.......
##.....
.####..
.######
.####..
##.....
.......
""",
}


def _glyph(name):
    rows = GLYPHS[name].strip("\n").split("\n")
    return {(x, y) for y, r in enumerate(rows) for x, ch in enumerate(r) if ch == "#"}


def _frame(kind, i):
    spec = A.PICKUPS[kind]
    ramp, ring = spec["ramp"], spec["ring"]
    lit = i % 2 == 0
    g = pk.new(16, 16)
    pk.disc(g, _CX, _CY, 7.0, "n2")
    pk.disc(g, _CX, _CY, 5.4, "n1")
    pk.ring(g, _CX, _CY, 7.0, 5.6, f"{ring}2")
    # segmento acceso dell'anello: arco di 90 gradi che ruota
    a0 = i * math.pi / 2 - math.pi / 4
    for y in range(16):
        for x in range(16):
            dx, dy = x + 0.5 - _CX, y + 0.5 - _CY
            if 5.6 < math.hypot(dx, dy) <= 7.0:
                a = (math.atan2(dy, dx) - a0) % (2 * math.pi)
                if a < math.pi / 2:
                    g[y][x] = f"{ring}4" if a < math.pi / 4 else f"{ring}3"
    # simbolo: ombra n0 a (+1, +1), corpo tono 3, luce tono 4 in alto
    glyph = _glyph(kind)
    ox, oy = 4, 4
    for (x, y) in glyph:
        pk.put(g, ox + x + 1, oy + y + 1, "n0")
    for (x, y) in glyph:
        top = (x, y - 1) not in glyph
        if lit:
            c = f"{ramp}4" if top else f"{ramp}3"
        else:
            c = f"{ramp}3" if top else f"{ramp}2"
        pk.put(g, ox + x, oy + y, c)
    # riflesso sul guscio
    pk.put(g, 4, 3, "n5")
    pk.put(g, 3, 4, "n4")
    return g


def sprites():
    out = []
    for kind in A.PICKUPS:
        out.append(pk.SpriteDef(
            name=f"pickup_{kind}",
            frames=[_frame(kind, i) for i in range(A.PICKUP["frames"])],
            hitbox=A.PICKUP["hitbox"],
            fps=8,
            group="pickup",
        ))
    out.append(pk.SpriteDef(
        name="pickup_power",
        frames=[_frame("weapon", i) for i in range(A.PICKUP["frames"])],
        hitbox=A.PICKUP["hitbox"],
        fps=8,
        # anello blu, non rosso: rosso/arancio/magenta sono i colori di
        # cio' che fa male
        swaps={"missile": {"ye": "or", "cy": "bl"}},
        group="pickup",
    ))
    return out
