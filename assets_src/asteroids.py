"""Asteroidi neon: 4 taglie x 3 forme, 8 frame di rotazione, rim viola.

Chiavi `asteroid_<taglia><forma>` (es. `asteroid_m1`), misure in
assets_src/archetypes.py. Ogni forma e' un profilo polare con lobi casuali
(seme fisso per taglia e forma) e crateri in coordinate polari: ruotando
l'angolo di 45 gradi a frame si ridisegna la roccia, mentre la luce resta
ferma (in alto a sinistra). Ombreggiatura a sfera quantizzata sui neutri
senza dithering; il bordo in ombra (in basso a destra) prende il rim viola
del controluce neon, emissivo solo sulle taglie grandi. I crateri hanno la
parete in luce in basso a destra e quella in ombra in alto a sinistra.

Gli asteroidi sono neutri: non usano i colori del pericolo (magenta,
rosso) ne' quelli amici (ciano, giallo).
"""

import math
import random

from assets_src import archetypes as A
from tools import pixelkit as pk

TONES = ("n1", "n2", "n3", "n4", "n5")
_L = (-0.55, -0.65, 0.52)  # luce: in alto a sinistra e verso l'osservatore
_LN = math.sqrt(sum(c * c for c in _L))
_L = tuple(c / _LN for c in _L)


def _shape(size, form):
    rng = random.Random(1000 + 31 * form + {"s": 0, "m": 1, "l": 2, "xl": 3}[size])
    cw, _ = A.ASTEROIDS[size]["canvas"]
    hb, _ = A.ASTEROIDS[size]["hitbox"]
    r_max = cw / 2 - 1.2            # spazio per l'outline
    r_min = hb / 2 + 0.6            # la hitbox resta dentro la roccia
    lobes = [(rng.randint(2, 5), rng.uniform(0, 2 * math.pi), rng.uniform(0.05, 0.13))
             for _ in range(3 + form)]
    # cratere: (angolo, distanza relativa, raggio relativo)
    craters = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.15, 0.6), rng.uniform(0.14, 0.26))
               for _ in range({"s": 1, "m": 2, "l": 3, "xl": 5}[size])]
    amp = sum(a for _, _, a in lobes)
    base = (r_max + r_min) / 2
    scale = min((r_max - base) / max(1e-6, base * amp), 1.0)
    return lobes, craters, base, scale


def _frame(size, form, f):
    cw, ch = A.ASTEROIDS[size]["canvas"]
    lobes, craters, base, scale = _shape(size, form)
    rot = f * 2 * math.pi / A.ASTEROID_FRAMES
    cx, cy = cw / 2, ch / 2

    def radius(a):
        return base * (1 + scale * sum(amp * math.cos(k * (a - rot) + ph)
                                       for k, ph, amp in lobes))

    big = size in ("l", "xl")
    g = pk.new(cw, ch)
    for y in range(ch):
        for x in range(cw):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            d = math.hypot(dx, dy)
            a = math.atan2(dy, dx)
            r = radius(a)
            if d > r:
                continue
            q = d / r
            nz = math.sqrt(max(0.0, 1 - q * q))
            nx, ny = dx / r, dy / r
            v = nx * _L[0] + ny * _L[1] + nz * _L[2]
            tone = (v + 0.25) / 1.25
            # crateri: conca scura, parete in luce sul lato opposto alla luce
            for ca, cd, cr in craters:
                ccx = cx + math.cos(ca + rot) * cd * base
                ccy = cy + math.sin(ca + rot) * cd * base
                rr = cr * base
                ex, ey = x + 0.5 - ccx, y + 0.5 - ccy
                e = math.hypot(ex, ey)
                if e <= rr:
                    side = (ex * _L[0] + ey * _L[1]) / max(0.5, rr)
                    tone += -0.22 + (0.3 if side < -0.45 and e > rr * 0.55 else 0.0)
            idx = max(0, min(len(TONES) - 1, int(tone * len(TONES))))
            g[y][x] = TONES[idx]
            # rim viola sul bordo in ombra
            if q > 0.78 and nx * _L[0] + ny * _L[1] < -0.35:
                g[y][x] = "vi3" if (big and q > 0.9 and nx * _L[0] + ny * _L[1] < -0.6) else "vi2"
            elif q > 0.86 and nx * _L[0] + ny * _L[1] < -0.1:
                g[y][x] = "vi1"
    return g


def sprites():
    out = []
    for size, spec in A.ASTEROIDS.items():
        for form in range(A.ASTEROID_SHAPES):
            out.append(pk.SpriteDef(
                name=f"asteroid_{size}{form}",
                frames=[_frame(size, form, f) for f in range(A.ASTEROID_FRAMES)],
                hitbox=spec["hitbox"],
                flash=True,
                fps=spec["fps"],
                group="asteroid",
            ))
    return out
