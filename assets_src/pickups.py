"""Pickup del potenziamento: capsula 16x16, hitbox 12x12, 4 frame.

Procedurale con le primitive di pixelkit: guscio scuro, anello ciano con un
segmento acceso che gira (4 posizioni), nucleo a rombo giallo che pulsa.
Variante `:missile`: giallo -> arancio, ciano -> blu (anello in un tono
"amico", diverso da quello del potenziamento).
"""

import math

from tools import pixelkit as pk

_CX, _CY = 8.0, 8.0


def _frame(i):
    g = pk.new(16, 16)
    # guscio
    pk.disc(g, _CX, _CY, 7.0, "n2")
    pk.ring(g, _CX, _CY, 7.0, 5.6, "cy2")
    # segmento acceso dell'anello: arco di 90 gradi che ruota
    a0 = i * math.pi / 2 - math.pi / 4
    for y in range(16):
        for x in range(16):
            dx, dy = x + 0.5 - _CX, y + 0.5 - _CY
            d = math.hypot(dx, dy)
            if 5.6 < d <= 7.0:
                a = (math.atan2(dy, dx) - a0) % (2 * math.pi)
                if a < math.pi / 2:
                    g[y][x] = "cy4" if a < math.pi / 4 else "cy3"
    # nucleo a rombo: luce dall'alto a sinistra, quantizzata sulla rampa gialla
    r = 3.6 if i % 2 == 0 else 3.1
    tones = ["ye1", "ye2", "ye3", "ye4"]
    for y in range(16):
        for x in range(16):
            dx, dy = x + 0.5 - _CX, y + 0.5 - _CY
            if abs(dx) + abs(dy) <= r:
                v = 0.85 - (dx + dy) / (2.2 * r)
                g[y][x] = pk.quantize(v, tones, x, y)
    # riflesso sul guscio
    pk.put(g, 4, 4, "n5")
    pk.put(g, 5, 3, "n4")
    return g


def sprites():
    return [
        pk.SpriteDef(
            name="pickup_power",
            frames=[_frame(i) for i in range(4)],
            hitbox=(12, 12),
            fps=8,
            # anello blu, non rosso: rosso/arancio/magenta sono i colori di
            # cio' che fa male, un pickup in quei toni sembra una mina
            swaps={"missile": {"ye": "or", "cy": "bl"}},
        ),
    ]
