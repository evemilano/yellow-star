"""Power-up droppato dai nemici — 4 categorie di potenziamento."""

import pygame
from src.sim.sprites import SimSprite
from settings import SCREEN_HEIGHT, POWERUP_SPEED
from src.dims import PICKUP

# Categorie, nell'ordine dell'estrazione (rng.choice)
PTYPES = ("engine", "weapon", "shield", "bomb")


class PowerUp(SimSprite):
    """Power-up droppato da un nemico distrutto (solo rect, kind e variant)."""

    def __init__(self, x: int, y: int, ptype: str | None = None, rng=None):
        super().__init__()
        if ptype is None:
            ptype = rng.choice(PTYPES)
        self.ptype = ptype
        self.kind = f"pickup_{ptype}"
        self.variant = None
        self.rect = pygame.Rect(0, 0, *PICKUP)
        self.rect.center = (x, y)
        self.speed = POWERUP_SPEED
        self._sub_x = 0.0  # resto sub-pixel del movimento (niente troncamento)

    def update(self, dt: float):
        mx = self._sub_x - self.speed * dt
        step = round(mx)
        self._sub_x = mx - step
        self.rect.x += step
        # Clamp solo verticale: in orizzontale il power-up esce a sinistra e
        # sparisce come MissilePowerUp
        if self.rect.top < 0:
            self.rect.top = 0
        elif self.rect.bottom > SCREEN_HEIGHT:
            self.rect.bottom = SCREEN_HEIGHT
        if self.rect.right < 0:
            self.kill()
