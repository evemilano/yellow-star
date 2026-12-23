"""Effetti a schermo: particelle, frammenti, onde d'urto, shake e flash.

Hanno un proprio `random.Random`: non toccano il `random` globale ne' quello
della simulazione, quindi accenderli o spegnerli non cambia la partita.
Il tempo e' a tick (una chiamata di `update()` per passo di simulazione).

Le particelle invecchiano lungo una rampa della palette, dal tono caldo al
piu' scuro: finche' il tono e' emissivo vengono scritte anche nel buffer
emissivo e prendono il bloom.

I frammenti (`shatter`) sono i pezzi dei nemici distrutti: sprite gia' pronti
di src/gfx/shards.py, qui solo il volo. Li disegna il WorldView come item
(`shard_items`), sotto navi e proiettili. Al massimo `MAX_SHARDS` vivi: oltre
il tetto spariscono i piu' vecchi.
"""

import math
import random

import pygame

from src import palette as pal
from src.gfx import LOGICAL_SIZE
from src.gfx.shards import (COLD, DARK, DEBRIS, DEFAULT_DEBRIS, DYING, HOT, HOT_TICKS,
                            STEPS)

MAX_SHARDS = 120
SHARD_MARGIN = 24       # px oltre il bordo dopo cui un frammento e' perso


class Fx:
    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        # particella: [x, y, vx, vy, eta', vita, drag, gravita', lato, toni]
        self.particles = []
        # onda d'urto: [x, y, raggio, velocita', eta', vita, spessore, toni]
        self.rings = []
        # frammento: [x, y, vx, vy, eta', vita, volo (Debris),
        # passi per scatto (col segno del verso), fase, sprite, variante]
        self.shards = []
        self.debris = {}        # tabella di shards.install (la da' il WorldView)
        self.trauma = 0.0
        self.shake_max = 6.0
        self.flash_color = (0, 0, 0)
        self.flash_t = 0
        self.flash_len = 1
        self.flash_strength = 0.0
        self.shake_enabled = True
        self.flash_enabled = True
        self.max_particles = 600
        self._offset = (0, 0)
        self._tones_cache = {}

    # ------------------------------------------------------------------
    def _tones(self, ramp, hot=4):
        key = (ramp, hot)
        t = self._tones_cache.get(key)
        if t is None:
            names = [f"{ramp}{i}" for i in range(hot, -1, -1)]
            t = [(pal.COLORS[n], pal.is_emissive(n)) for n in names]
            self._tones_cache[key] = t
        return t

    def burst(self, x, y, n=16, ramp="or", speed=(0.6, 2.8), life=(14, 32),
              size=1, drag=0.93, gravity=0.0, hot=4, angle=0.0, spread=math.pi):
        """Esplosione di `n` particelle da (x, y): radiale, o in un cono di
        semiapertura `spread` attorno ad `angle` (radianti, y in basso)."""
        rng = self.rng
        tones = self._tones(ramp, hot)
        room = self.max_particles - len(self.particles)
        for _ in range(max(0, min(n, room))):
            a = angle + rng.uniform(-spread, spread)
            s = rng.uniform(*speed)
            lf = rng.randint(*life)
            self.particles.append([float(x), float(y), math.cos(a) * s, math.sin(a) * s,
                                   0, lf, drag, gravity, size, tones])

    def trail(self, x, y, ramp="ye", vx=-1.5, spread=0.3, life=(6, 12)):
        """Una particella di scia (motore, proiettili)."""
        if len(self.particles) >= self.max_particles:
            return
        rng = self.rng
        self.particles.append([float(x), float(y), vx + rng.uniform(-spread, spread),
                               rng.uniform(-spread, spread), 0, rng.randint(*life),
                               0.97, 0.0, 1, self._tones(ramp, 3)])

    def ring(self, x, y, ramp="or", speed=4.0, life=20, width=2, hot=4, radius=4.0):
        """Onda d'urto: cerchio che si allarga di `speed` px a passo e si
        assottiglia e scurisce lungo la rampa."""
        self.rings.append([float(x), float(y), float(radius), speed, 0, max(1, life),
                           width, self._tones(ramp, hot)])

    def shatter(self, x, y, kind, elite=False, push=(0.0, 0.0), share=1.0):
        """Rompe un bersaglio di tipo `kind` nei suoi pezzi.

        Ogni pezzo parte da dove stava nello sprite e si allontana dal centro
        col carattere del tipo (`DEBRIS`); `push` e' la spinta della causa,
        `share` la quota di pezzi (i primi: i piu' riconoscibili).
        """
        pieces = self.debris.get((kind, elite)) or self.debris.get((kind, False))
        if not pieces:
            return
        rng = self.rng
        d = DEBRIS.get(kind, DEFAULT_DEBRIS)
        n = max(1, math.ceil(len(pieces) * share))
        for name, variant, dx, dy in pieces[:n]:
            a = math.atan2(dy, dx) + rng.uniform(-d.spread, d.spread)
            s = d.speed * rng.uniform(0.7, 1.25)
            self.shards.append([
                float(x + dx), float(y + dy),
                math.cos(a) * s + (d.push[0] + push[0]) * rng.uniform(0.8, 1.15),
                math.sin(a) * s + d.push[1] + push[1],
                0, rng.randint(*d.life), d,
                rng.randint(*d.spin) * rng.choice((-1, 1)),
                rng.uniform(0, 2 * math.pi), name, variant])
        if len(self.shards) > MAX_SHARDS:
            del self.shards[:len(self.shards) - MAX_SHARDS]

    def shard_items(self, cold=False):
        """Item (kind, rect, variante, frame) dei frammenti, posizioni intere.

        `cold`: senza lo stadio incandescente, il cui bordo arancio in alto
        contrasto sembrerebbe il contorno di un nemico vivo."""
        out = []
        for x, y, _vx, _vy, age, life, d, spin, phase, name, variant in self.shards:
            if age < HOT_TICKS and not cold:
                stage = HOT
            elif age * 10 < life * 6:
                stage = COLD
            else:
                stage = DARK if age * 100 < life * 85 else DYING
            if d.sway:
                x += d.sway * (math.sin(phase + age * 0.13) - math.sin(phase))
            step = int(age / spin) % STEPS
            out.append((name, (round(x), round(y), 0, 0), variant, stage * STEPS + step))
        return out

    def clear(self):
        """Toglie ogni effetto in corso (nuova partita)."""
        self.particles.clear()
        self.shards.clear()
        self.rings.clear()
        self.trauma = 0.0
        self.flash_t = 0
        self._offset = (0, 0)

    def shake(self, amount):
        """Aggiunge trauma (0..1): l'ampiezza e' proporzionale al quadrato."""
        self.trauma = min(1.0, self.trauma + amount)

    def flash(self, color="n7", frames=6, strength=0.5):
        self.flash_color = pal.COLORS.get(color, color) if isinstance(color, str) else color
        self.flash_t = frames
        self.flash_len = max(1, frames)
        self.flash_strength = strength

    # ------------------------------------------------------------------
    def update(self):
        alive = []
        for p in self.particles:
            p[4] += 1
            if p[4] >= p[5]:
                continue
            p[2] *= p[6]
            p[3] = p[3] * p[6] + p[7]
            p[0] += p[2]
            p[1] += p[3]
            alive.append(p)
        self.particles = alive
        if self.shards:
            w, h = LOGICAL_SIZE[0] + SHARD_MARGIN, LOGICAL_SIZE[1] + SHARD_MARGIN
            live = []
            for p in self.shards:
                p[4] += 1
                d = p[6]
                p[2] *= d.drag
                p[3] = p[3] * d.drag + d.gravity
                p[0] += p[2]
                p[1] += p[3]
                if p[4] < p[5] and -SHARD_MARGIN < p[0] < w and -SHARD_MARGIN < p[1] < h:
                    live.append(p)
            self.shards = live
        if self.rings:
            for g in self.rings:
                g[4] += 1
                g[2] += g[3]
            self.rings = [g for g in self.rings if g[4] < g[5]]
        if self.trauma > 0 and self.shake_enabled:
            amp = self.shake_max * self.trauma * self.trauma
            self._offset = (round(self.rng.uniform(-amp, amp)),
                            round(self.rng.uniform(-amp, amp)))
        else:
            self._offset = (0, 0)
        self.trauma = max(0.0, self.trauma - 0.035)
        if self.flash_t > 0:
            self.flash_t -= 1

    def offset(self):
        return self._offset if self.shake_enabled else (0, 0)

    def draw(self, target, emissive=None, offset=(0, 0)):
        ox, oy = offset
        fill = target.fill
        efill = emissive.fill if emissive is not None else None
        for x, y, r, _s, age, lf, width, tones in self.rings:
            rgb, emit = tones[min(len(tones) - 1, age * len(tones) // lf)]
            w = max(1, round(width * (1 - age / lf)))
            c = (int(x) + ox, int(y) + oy)
            pygame.draw.circle(target, rgb, c, int(r), w)
            if emit and emissive is not None:
                pygame.draw.circle(emissive, rgb, c, int(r), w)
        for x, y, _vx, _vy, age, lf, _d, _g, sz, tones in self.particles:
            rgb, emit = tones[min(len(tones) - 1, age * len(tones) // lf)]
            r = (int(x) + ox, int(y) + oy, sz, sz)
            fill(rgb, r)
            if emit and efill is not None:
                efill(rgb, r)

    def draw_flash(self, target):
        if self.flash_t <= 0 or not self.flash_enabled:
            return
        k = self.flash_strength * self.flash_t / self.flash_len
        c = tuple(int(v * k) for v in self.flash_color)
        target.fill(c, special_flags=pygame.BLEND_ADD)
