"""Missili del giocatore e pickup dei missili (solo rect, kind e variant)."""

import pygame
from settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    MISSILE_SPEED, MISSILE_KILL_COUNT,
    MISSILE_POWERUP_SPEED,
)
from src.dims import MISSILE, PICKUP


class MissilePowerUp(pygame.sprite.Sprite):
    """Power-up raccoglibile che dà un missile al giocatore.

    Entra da destra a una quota estratta con l'RNG del mondo e scorre a
    sinistra; esce dallo schermo e sparisce.
    """

    kind = "pickup_missile"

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


class Missile(pygame.sprite.Sprite):
    """Missile lanciato dal giocatore: vola verso destra e distrugge fino a
    MISSILE_KILL_COUNT nemici che tocca."""

    kind = "missile"

    def __init__(self, x: int, y: int, enemies: pygame.sprite.Group):
        super().__init__()
        self.rect = pygame.Rect(0, 0, *MISSILE)
        self.rect.center = (x, y)
        self.speed = MISSILE_SPEED
        self._sub_x = 0.0  # resto sub-pixel del movimento (niente troncamento)
        self.kills_left = MISSILE_KILL_COUNT
        self.enemies = enemies
        self.total_kills = 0
        self.kill_positions: list[tuple[int, int, str]] = []
        self.variant = None

    def update(self, dt: float):
        mx = self._sub_x + self.speed * dt
        step = round(mx)
        self._sub_x = mx - step
        self.rect.x += step

        # Collisione con i nemici
        if self.kills_left > 0:
            hit_list = pygame.sprite.spritecollide(self, self.enemies, False)
            for enemy in hit_list:
                if self.kills_left <= 0:
                    break
                self.kill_positions.append((enemy.rect.centerx, enemy.rect.centery, enemy.kind))
                enemy.kill()
                self.kills_left -= 1
                self.total_kills += 1

        # Il missile esaurito o fuori schermo esce dal gruppo qui: il World
        # legge total_kills/kill_positions da uno snapshot del gruppo preso
        # prima di update(), così le kill di quest'ultimo passo contano comunque
        if self.kills_left <= 0 or self.rect.left > SCREEN_WIDTH:
            self.kill()
