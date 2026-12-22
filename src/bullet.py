"""Proiettile della nave: solo rect, kind e variant (lo disegna il renderer)."""

import pygame
from src.sim.sprites import SimSprite
from settings import SCREEN_WIDTH, BULLET_SPEED
from src.dims import PLAYER_BULLET


class Bullet(SimSprite):
    """Proiettile del giocatore: vola a destra a BULLET_SPEED px per passo.

    `tier` e' il tier estetico dell'arma (1-6) al momento dello sparo: lo
    legge solo il renderer.
    """

    kind = "bullet_player"

    def __init__(self, x: int, y: int, tier: int = 1):
        super().__init__()
        self.rect = pygame.Rect(0, 0, *PLAYER_BULLET)
        self.rect.center = (x, y)
        self.speed = BULLET_SPEED
        self._sub_x = 0.0  # resto sub-pixel del movimento (niente troncamento)
        self.tier = tier
        self.variant = None

    def update(self, dt: float):
        mx = self._sub_x + self.speed * dt
        step = round(mx)
        self._sub_x = mx - step
        self.rect.x += step
        if self.rect.left > SCREEN_WIDTH:
            self.kill()
