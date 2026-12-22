"""Asteroide distruttibile: solo rect, kind, variant e HP.

Taglie s/m/l (hitbox in src/dims.py, HP in settings.ASTEROID_HP: 2/4/8).
Assorbe i proiettili (ognuno toglie 1 HP), il grande distrutto si divide in
due piccoli (World._destroy_asteroid), la bomba li distrugge sempre. Li fa
comparire il director a "campi" (src/sim/director.py).
"""

import pygame
from src.sim.sprites import SimSprite
from settings import SCREEN_WIDTH, SCREEN_HEIGHT, ASTEROID_HP
from src.dims import ASTEROID

# Margine oltre il bordo superiore/inferiore entro cui l'asteroide resta vivo
_MARGIN = 40


class Asteroid(SimSprite):
    """Asteroide di taglia `size` con centro (x, y) e velocita' (vx, vy).

    `variant` e' estetico (forma della roccia, da un contatore del mondo,
    senza consumare RNG). Posizione in float, rect arrotondato.
    """

    def __init__(self, size, x, y, vx, vy=0.0, variant=0):
        super().__init__()
        self.size = size
        self.kind = f"asteroid_{size}"
        self.variant = variant
        self.hp = ASTEROID_HP[size]
        self.rect = pygame.Rect(0, 0, *ASTEROID[size])
        self.fx = float(x)
        self.fy = float(y)
        self.vx = vx
        self.vy = vy
        self.rect.center = (round(self.fx), round(self.fy))
        # Ultimo tick in cui ha preso un colpo (solo estetico: lampo)
        self.hit_tick = -100

    def update(self, dt: float):
        self.fx += self.vx * dt
        self.fy += self.vy * dt
        self.rect.center = (round(self.fx), round(self.fy))
        r = self.rect
        if (r.right < 0 or r.left > SCREEN_WIDTH + 80
                or r.bottom < -_MARGIN or r.top > SCREEN_HEIGHT + _MARGIN):
            self.kill()
