"""Astronave nemica: solo rect, kind (archetipo) e variant."""

import math
import pygame
from settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    ENEMY_SPEED_MIN, ENEMY_SPEED_MAX,
    ENEMY_BURST_ANGLES,
)
from src.dims import ENEMY, enemy_archetype
from src.enemy_bullet import EnemyBullet


class Enemy(pygame.sprite.Sprite):
    """Nemico che entra da destra e scorre a sinistra, sparando secondo il tipo.

    Quota, velocita' e ritardo del primo colpo si estraggono con l'RNG del
    mondo (`rng`); il tempo arriva dal mondo (`now`, ms virtuali del tick).
    L'archetipo (kind) dipende per ora dallo shoot_type (src/dims.py);
    `variant` e' estetico, da un contatore del mondo.
    """

    def __init__(self, rng, now, speed_min=None, speed_max=None,
                 shoot_type="none", shoot_delay=2000,
                 enemy_bullets=None, aim=None, variant=0):
        super().__init__()
        self.kind = enemy_archetype(shoot_type)
        self.variant = variant
        w, h = ENEMY[self.kind]
        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.center = (SCREEN_WIDTH + w, rng.randint(h, SCREEN_HEIGHT - h))
        smin = speed_min if speed_min is not None else ENEMY_SPEED_MIN
        smax = speed_max if speed_max is not None else ENEMY_SPEED_MAX
        self.speed = rng.uniform(smin, smax)
        # Resto sub-pixel del movimento: il rect avanza di round(), quindi la
        # velocità effettiva è self.speed, non int(speed)
        self._sub_x = 0.0

        # Stato sparo
        self.shoot_type = shoot_type
        self.shoot_delay = shoot_delay
        self.enemy_bullets = enemy_bullets
        # Callable (x, y) -> sprite da colpire (World.aimed_target: la nave viva
        # piu' vicina), valutata a ogni sparo 'aimed'; None: sparo dritto
        self.aim = aim
        # Stagger iniziale per evitare muri di proiettili simultanei
        self.last_shot = now + rng.randint(500, 1500)

    def _fire(self):
        """Genera proiettili in base al tipo di shooter."""
        if self.enemy_bullets is None:
            return

        cx, cy = self.rect.left, self.rect.centery

        if self.shoot_type == "basic" or self.shoot_type == "fast":
            self.enemy_bullets.add(EnemyBullet(cx, cy, 180))

        elif self.shoot_type == "aimed":
            target = self.aim(cx, cy) if self.aim is not None else None
            if target is not None:
                dx = target.rect.centerx - cx
                dy = target.rect.centery - cy
                angle = math.degrees(math.atan2(dy, dx))
            else:
                angle = 180
            self.enemy_bullets.add(EnemyBullet(cx, cy, angle))

        elif self.shoot_type == "burst":
            for a_offset in ENEMY_BURST_ANGLES:
                self.enemy_bullets.add(EnemyBullet(cx, cy, 180 + a_offset))

    def update(self, dt: float, now: int):
        mx = self._sub_x - self.speed * dt
        step = round(mx)
        self._sub_x = mx - step
        self.rect.x += step
        if self.rect.right < 0:
            self.kill()
            return

        # Spara solo se il nemico è visibile sullo schermo
        if self.shoot_type != "none" and self.rect.right <= SCREEN_WIDTH:
            if now - self.last_shot >= self.shoot_delay:
                self.last_shot = now
                self._fire()
