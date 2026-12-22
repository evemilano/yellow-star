"""Missili del giocatore e pickup dei missili (solo rect, kind e variant)."""

import math
import pygame
from src.sim.sprites import SimSprite
from settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    MISSILE_SPEED, MISSILE_TURN_DEG, MISSILE_DAMAGE, MISSILE_LIFETIME,
    MISSILE_POWERUP_SPEED,
)
from src.dims import MISSILE, PICKUP

_TURN = math.radians(MISSILE_TURN_DEG)
_TWO_PI = 2 * math.pi
# Margine fuori schermo oltre cui il missile sparisce
_MARGIN = 24


class MissilePowerUp(SimSprite):
    """Pickup che da' un missile: entra da destra a una quota estratta con
    l'RNG del mondo, scorre a sinistra ed esce dallo schermo."""

    kind = "pickup_missile"
    ptype = "missile"

    def __init__(self, rng):
        super().__init__()
        self.rect = pygame.Rect(0, 0, *PICKUP)
        self.rect.center = (SCREEN_WIDTH + 15, rng.randint(30, SCREEN_HEIGHT - 30))
        self.speed = MISSILE_POWERUP_SPEED
        self._sub_x = 0.0  # resto sub-pixel del movimento (niente troncamento)
        self.variant = None

    def update(self, dt: float):
        mx = self._sub_x - self.speed * dt
        step = round(mx)
        self._sub_x = mx - step
        self.rect.x += step
        if self.rect.right < 0:
            self.kill()


class Missile(SimSprite):
    """Missile homing leggero e perforante.

    Parte verso destra e a ogni passo vira al massimo di MISSILE_TURN_DEG
    gradi verso il nemico piu' vicino davanti a se' che non ha ancora
    colpito. Ha MISSILE_DAMAGE punti di danno in tutto: il World
    (`World._score_ship`, con `World.damage_enemy`) toglie a ogni nemico attraversato i punti che gli
    servono (al massimo quelli rimasti) e lo segna in `hit`; con 0 punti il
    missile sparisce. Sparisce anche fuori schermo o dopo MISSILE_LIFETIME
    passi. Qui c'e' solo il movimento: collisioni e danni sono del World.
    """

    kind = "missile"

    def __init__(self, x: int, y: int, enemies: pygame.sprite.Group):
        super().__init__()
        self.rect = pygame.Rect(0, 0, *MISSILE)
        self.rect.center = (x, y)
        self.fx = float(x)
        self.fy = float(y)
        self.heading = 0.0          # radianti, 0 = destra
        self.speed = MISSILE_SPEED
        self.damage_left = MISSILE_DAMAGE
        self.age = 0
        self.enemies = enemies
        # Nemici gia' attraversati (non si colpiscono due volte)
        self.hit = []
        self.variant = None

    def _target(self):
        """Nemico vivo piu' vicino davanti (dx > -8) e non ancora colpito."""
        fx, fy = self.fx, self.fy
        best = None
        best_d = 0.0
        hit = self.hit
        for e in self.enemies:
            cx, cy = e.rect.center
            dx = cx - fx
            if dx < -8 or e in hit:
                continue
            d = dx * dx + (cy - fy) ** 2
            if best is None or d < best_d:
                best, best_d = e, d
        return best

    def update(self, dt: float):
        self.age += 1
        target = self._target()
        if target is not None:
            cx, cy = target.rect.center
            want = math.atan2(cy - self.fy, cx - self.fx)
            diff = (want - self.heading + math.pi) % _TWO_PI - math.pi
            turn = _TURN * dt
            if diff > turn:
                diff = turn
            elif diff < -turn:
                diff = -turn
            self.heading += diff
        step = self.speed * dt
        self.fx += math.cos(self.heading) * step
        self.fy += math.sin(self.heading) * step
        self.rect.center = (round(self.fx), round(self.fy))
        r = self.rect
        if (self.age >= MISSILE_LIFETIME or r.left > SCREEN_WIDTH + _MARGIN
                or r.right < -_MARGIN or r.bottom < -_MARGIN
                or r.top > SCREEN_HEIGHT + _MARGIN):
            self.kill()
