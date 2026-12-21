"""Effetti in sprite: esplosioni S (24 px), M (48) e L (96).

Un solo generatore procedurale e deterministico (`random.Random` con seme
fisso per taglia), con i parametri scalati sul canvas:
- palla di fuoco irregolare: raggio che cresce con easing, bordo deformato
  da lobi casuali, calore che decresce dal centro e nel tempo, quantizzato
  sulla rampa del fuoco con dithering di Bayer; la L ha anche 3 scoppi
  secondari sfalsati nel tempo, cosi' non e' una M ingrandita;
- fumo viola-neutro: dal terzo finale il centro si svuota e il fuoco
  diventa un anello di fumo che si dirada a pattern;
- anello d'urto: sottile, giallo -> arancio -> viola, piu' largo e piu'
  lungo nelle taglie grandi;
- detriti: schegge di scafo 1-3 px (grigio con il bordo incandescente) che
  volano via rallentando, e scintille calde che si spengono prima.

Misure e frame in assets_src/archetypes.py (`EXPLOSIONS`).
"""

import math
import random

from assets_src import archetypes as A
from tools import pixelkit as pk

FIRE = ["rd1", "rd2", "or2", "or3", "ye3", "ye4"]
SMOKE = ["n2", "vi0", "vi1", "n4"]


def _fireball(g, cx, cy, r, heat, hollow, smoke_fade, p, lobes):
    """Palla di fuoco (o anello di fumo) di raggio `r` centrata in (cx, cy)."""
    size = len(g)
    x0, x1 = max(0, int(cx - r * 1.4) - 1), min(size, int(cx + r * 1.4) + 2)
    y0, y1 = max(0, int(cy - r * 1.4) - 1), min(size, int(cy + r * 1.4) + 2)
    for y in range(y0, y1):
        for x in range(x0, x1):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            d = math.hypot(dx, dy)
            a = math.atan2(dy, dx)
            rr = r * (1 + sum(amp * math.cos(k * (a - ph)) for ph, amp, k in lobes) / 2.2)
            if d > rr or rr <= 0:
                continue
            t = d / rr
            if t < hollow:
                continue
            v = (1 - t) * heat + 0.35 * heat
            if heat < 0.45 or t > 0.82 - 0.3 * p:
                density = 0.35 + (1 - t) * 1.4 - smoke_fade
                if density > pk.bayer(x, y):
                    if heat > 0.15 and t - hollow < 0.12 and pk.bayer(x + 1, y) < 0.55:
                        g[y][x] = "rd2" if heat > 0.3 else "rd1"   # braci
                    elif g[y][x] is None or g[y][x] in SMOKE:
                        g[y][x] = pk.quantize(0.3 + 0.7 * (1 - t) * (1 - 0.6 * p), SMOKE, x, y)
                continue
            g[y][x] = pk.quantize(v, FIRE, x, y)


def _explosion_frames(size, n_frames, seed, secondary=0):
    rng = random.Random(seed)
    k = size / 48.0                       # scala rispetto alla M
    c = size / 2
    lobes = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.06, 0.16), rng.randint(3, 6))
             for _ in range(6)]
    n_debris = int(6 + 10 * k)
    debris = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.55, 1.0),
               rng.choice((1, 1, 2, 2, 3) if k > 1 else (1, 2)), rng.random() < 0.45)
              for _ in range(n_debris)]
    subs = [(c + math.cos(a) * size * 0.2, c + math.sin(a) * size * 0.2, rng.uniform(0.15, 0.35),
             [(rng.uniform(0, 2 * math.pi), rng.uniform(0.05, 0.15), rng.randint(3, 5))
              for _ in range(4)])
            for a in [rng.uniform(0, 2 * math.pi) for _ in range(secondary)]]
    frames = []
    for f in range(n_frames):
        p = f / (n_frames - 1)
        g = pk.new(size, size)
        ease = 1 - (1 - p) ** 2.2
        r = (4.0 + 15.0 * ease) * k
        heat = max(0.0, 1.15 - 1.25 * p)
        hollow = max(0.0, (p - 0.4) * 1.1)
        smoke_fade = 0.62 * max(0.0, (p - 0.6) / 0.4)
        _fireball(g, c, c, r, heat, hollow, smoke_fade, p, lobes)
        # scoppi secondari: partono in ritardo e durano meno
        for sx, sy, delay, sl in subs:
            q = (p - delay) / (1 - delay)
            if 0 <= q < 0.85:
                se = 1 - (1 - q) ** 2
                _fireball(g, sx, sy, (3 + 9 * se) * k * 0.8, max(0.0, 1.1 - 1.3 * q),
                          max(0.0, (q - 0.45) * 1.2), 0.6 * max(0.0, (q - 0.6) / 0.4), q, sl)
        # anello d'urto: sottile, si allarga e cambia colore
        ring_frames = max(3, int(4 * min(k, 1.6)))
        if 1 <= f <= ring_frames:
            q = (f - 1) / max(1, ring_frames - 1)
            rs = min(c - 1.0, (6 + 21 * q) * k)
            tone = ("ye4", "ye3", "or3", "or2", "vi2", "vi1")[min(5, int(q * 5.99))]
            for y in range(size):
                for x in range(size):
                    d = math.hypot(x + 0.5 - c, y + 0.5 - c)
                    if rs - 0.8 * max(1, k) < d <= rs and (q < 0.4 or (x + y) % 2 == 0):
                        g[y][x] = tone
        # detriti e scintille
        if f >= 1:
            for ang, speed, sz, hull in debris:
                dist = (5 + speed * 20 * (1 - (1 - p) ** 1.6)) * k
                px = int(c + math.cos(ang) * dist)
                py = int(c + math.sin(ang) * dist)
                if hull:
                    # scheggia di scafo con il bordo incandescente
                    if p < 0.92:
                        pk.rect(g, px, py, sz, sz, "n4" if p > 0.3 else "n5")
                        pk.put(g, px, py, "or3" if p < 0.5 else "rd2")
                elif p < 0.7:
                    tone = "ye4" if p < 0.25 else ("or3" if p < 0.5 else "rd2")
                    pk.rect(g, px, py, max(1, sz - 1), max(1, sz - 1), tone)
        frames.append(g)
    return frames


_SEEDS = {"explosion_s": 11, "explosion_m": 7, "explosion_l": 23}
_SECONDARY = {"explosion_s": 0, "explosion_m": 1, "explosion_l": 3}


def sprites():
    out = []
    for name, spec in A.EXPLOSIONS.items():
        out.append(pk.SpriteDef(
            name=name,
            frames=_explosion_frames(spec["canvas"][0], spec["frames"], _SEEDS[name],
                                     _SECONDARY[name]),
            hitbox=(0, 0),
            outline=False,
            fps=spec["fps"],
            allow_orphans=True,
            group="fx",
        ))
    return out
