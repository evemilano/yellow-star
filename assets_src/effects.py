"""Effetti in sprite: esplosione M (48x48, 10 frame, 20 fps).

Procedurale e deterministica (`random.Random` con seme fisso):
- palla di fuoco irregolare: raggio che cresce con easing, bordo deformato da
  lobi casuali, calore che decresce dal centro e nel tempo, quantizzato sulla
  rampa del fuoco con dithering di Bayer;
- dal frame 4 il centro si svuota e il fuoco diventa fumo viola-neutro, che
  si dirada col pattern (la soglia di Bayer sale frame per frame);
- onda d'urto sottile nei primi frame e detriti 1-2 px che volano via.
"""

import math
import random

from tools import pixelkit as pk

SIZE = 48
N_FRAMES = 10
_C = SIZE / 2

FIRE = ["rd1", "rd2", "or2", "or3", "ye3", "ye4"]
SMOKE = ["n2", "vi0", "vi1", "n4"]


def _explosion_frames(seed=7):
    rng = random.Random(seed)
    lobes = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.06, 0.16), rng.randint(3, 6))
             for _ in range(6)]
    debris = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.7, 1.0), rng.choice((1, 2)))
              for _ in range(12)]
    frames = []
    for f in range(N_FRAMES):
        p = f / (N_FRAMES - 1)
        g = pk.new(SIZE, SIZE)
        ease = 1 - (1 - p) ** 2.2
        r = 4.0 + 15.0 * ease
        heat = max(0.0, 1.15 - 1.25 * p)
        hollow = max(0.0, (p - 0.4) * 1.1)  # frazione di raggio svuotata
        smoke_fade = 0.62 * max(0.0, (p - 0.6) / 0.4)
        for y in range(SIZE):
            for x in range(SIZE):
                dx, dy = x + 0.5 - _C, y + 0.5 - _C
                d = math.hypot(dx, dy)
                a = math.atan2(dy, dx)
                rr = r * (1 + sum(amp * math.cos(k * (a - ph)) for ph, amp, k in lobes) / 2.2)
                if d > rr:
                    continue
                t = d / rr
                if t < hollow:
                    continue
                v = (1 - t) * heat + 0.35 * heat
                if heat < 0.45 or t > 0.82 - 0.3 * p:
                    # bordo e fasi tarde: fumo che si dirada a pattern
                    density = 0.35 + (1 - t) * 1.4 - smoke_fade
                    if density > pk.bayer(x, y):
                        if heat > 0.15 and t - hollow < 0.12 and pk.bayer(x + 1, y) < 0.55:
                            # braci sul bordo interno dell'anello di fumo
                            g[y][x] = "rd2" if heat > 0.3 else "rd1"
                        else:
                            g[y][x] = pk.quantize(0.3 + 0.7 * (1 - t) * (1 - 0.6 * p),
                                                  SMOKE, x, y)
                    continue
                g[y][x] = pk.quantize(v, FIRE, x, y)
        # onda d'urto nei primi frame
        if 1 <= f <= 4:
            rs = 6 + f * 5.2
            tone = ("ye4", "ye3", "or3", "or2")[f - 1]
            for y in range(SIZE):
                for x in range(SIZE):
                    d = math.hypot(x + 0.5 - _C, y + 0.5 - _C)
                    if rs - 0.8 < d <= rs and (f < 3 or (x + y) % 2 == 0):
                        g[y][x] = tone
        # detriti
        if f >= 1:
            for ang, speed, sz in debris:
                dist = 5 + speed * 20 * (1 - (1 - p) ** 1.6)
                px = int(_C + math.cos(ang) * dist)
                py = int(_C + math.sin(ang) * dist)
                tone = "ye4" if p < 0.3 else ("or3" if p < 0.6 else "rd2")
                if p < 0.95:
                    pk.rect(g, px, py, sz, sz, tone)
        frames.append(g)
    return frames


def sprites():
    return [
        pk.SpriteDef(
            name="explosion_m",
            frames=_explosion_frames(),
            hitbox=(0, 0),
            outline=False,
            fps=20,
            allow_orphans=True,
        ),
    ]
