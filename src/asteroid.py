"""Asteroide (ostacolo da schivare): solo rect, kind e variant."""

import pygame
from settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    ASTEROID_SPEED_MIN, ASTEROID_SPEED_MAX,
    ASTEROID_SIZE_MIN, ASTEROID_SIZE_MAX,
)
from src.dims import asteroid_class


class Asteroid(pygame.sprite.Sprite):
    """Asteroide: raggio, quota e velocita' estratti con l'RNG del mondo.

    Il raggio sceglie la classe di taglia (kind e hitbox fissa, src/dims.py).
    `variant` e' estetico (forma della roccia) e arriva da un contatore del
    mondo, senza consumare RNG.
    """

    def __init__(self, rng, speed_min=None, speed_max=None,
                 size_min=None, size_max=None, variant=0):
        super().__init__()
        sz_min = size_min if size_min is not None else ASTEROID_SIZE_MIN
        sz_max = size_max if size_max is not None else ASTEROID_SIZE_MAX
        self.radius = rng.randint(sz_min, sz_max)
        self.kind, size = asteroid_class(self.radius)
        self.variant = variant
        self.rect = pygame.Rect(0, 0, *size)
        self.rect.center = (
            SCREEN_WIDTH + self.radius * 2,
            rng.randint(self.radius, SCREEN_HEIGHT - self.radius),
        )
        smin = speed_min if speed_min is not None else ASTEROID_SPEED_MIN
        smax = speed_max if speed_max is not None else ASTEROID_SPEED_MAX
        self.speed = rng.uniform(smin, smax)
        self._sub_x = 0.0  # resto sub-pixel del movimento (niente troncamento)

    def update(self, dt: float):
        mx = self._sub_x - self.speed * dt
        step = round(mx)
        self._sub_x = mx - step
        self.rect.x += step
        if self.rect.right < 0:
            self.kill()
