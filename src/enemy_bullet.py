"""Proiettile sparato dalle astronavi nemiche (solo rect, kind e variant)."""

import math
import pygame
from src.sim.sprites import SimSprite
from settings import SCREEN_WIDTH, SCREEN_HEIGHT, ENEMY_BULLET_SPEED
from src.dims import ENEMY_BULLET


class EnemyBullet(SimSprite):
    """Proiettile nemico: si muove in linea retta con l'angolo di sparo.

    `speed` (px per passo) la decide il World: base per difficolta' e rank,
    con il tetto di velocita' del director.
    """

    kind = "bullet_enemy"

    def __init__(self, x: int, y: int, angle_deg: float = 180.0,
                 speed: float = ENEMY_BULLET_SPEED):
        super().__init__()
        self.rect = pygame.Rect(0, 0, *ENEMY_BULLET)
        self.rect.center = (x, y)
        self.variant = None

        rad = math.radians(angle_deg)
        self.vx = math.cos(rad) * speed
        self.vy = math.sin(rad) * speed
        # Resto sub-pixel su entrambi gli assi: il colpo segue davvero
        # l'angolo e la velocità (vx, vy)
        self._sub_x = 0.0
        self._sub_y = 0.0

    def update(self, dt: float):
        mx = self._sub_x + self.vx * dt
        my = self._sub_y + self.vy * dt
        sx = round(mx)
        sy = round(my)
        self._sub_x = mx - sx
        self._sub_y = my - sy
        self.rect.x += sx
        self.rect.y += sy

        if (self.rect.right < 0 or self.rect.left > SCREEN_WIDTH
                or self.rect.bottom < 0 or self.rect.top > SCREEN_HEIGHT):
            self.kill()
