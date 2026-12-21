"""Effetti a schermo: particelle, shake e flash.

Hanno un proprio `random.Random`: non toccano il `random` globale ne' quello
della simulazione, quindi accenderli o spegnerli non cambia la partita.
Il tempo e' a tick (una chiamata di `update()` per passo di simulazione).

Le particelle invecchiano lungo una rampa della palette, dal tono caldo al
piu' scuro: finche' il tono e' emissivo vengono scritte anche nel buffer
emissivo e prendono il bloom.
"""

import math
import random

import pygame

from src import palette as pal


class Fx:
    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        # particella: [x, y, vx, vy, eta', vita, drag, gravita', lato, toni]
        self.particles = []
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
              size=1, drag=0.93, gravity=0.0, hot=4):
        """Esplosione di `n` particelle radiali da (x, y)."""
        rng = self.rng
        tones = self._tones(ramp, hot)
        room = self.max_particles - len(self.particles)
        for _ in range(max(0, min(n, room))):
            a = rng.uniform(0, 2 * math.pi)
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
