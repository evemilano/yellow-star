"""Nave del giocatore (o della rete): solo rect e stato, niente immagini.

La hitbox e' fissa (src/dims.py SHIP, 22x10): non cresce piu' col livello
weapon. Il tempo arriva dal mondo (`now`, ms virtuali del tick): le entita'
non leggono orologi propri.
"""

import pygame
from src.sim.sprites import SimSprite
from settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT,
    PLAYER_SPEED, PLAYER_SHOOT_DELAY, PLAYER_LIVES,
)
from src.bullet import Bullet
from src.dims import SHIP, MUZZLE_DX, MISSILE_DX
from src.missile import Missile
from src.upgrades import UpgradeManager, MAX_UPGRADE_LEVEL

_SCREEN_RECT = pygame.Rect(0, 0, SCREEN_WIDTH, SCREEN_HEIGHT)


def weapon_tier(level: int) -> int:
    """Tier estetico dell'arma (1-6) dal livello weapon: 1 + livello, al
    massimo 6 (i livelli 6-10 della campagna aggiungono i pod, view.py).

    Lo usano renderer (sprite della nave ship_t1..t6, proiettili) e audio
    (shoot_t1..t6). Uguale a assets_src/archetypes.py tier_for_weapon.
    """
    return 1 + max(0, min(MAX_UPGRADE_LEVEL, level))


class Player(SimSprite):
    kind = "ship"

    def __init__(self):
        super().__init__()
        self.rect = pygame.Rect(0, 0, *SHIP)
        self.rect.center = (50, SCREEN_HEIGHT // 2)
        # Resto sub-pixel del movimento (|resto| <= 0.5): posizione reale =
        # rect + resto, quindi il rect resta la posizione di riferimento e
        # clamp e riposizionamenti esterni non lo sfasano
        self._sub_x = 0.0
        self._sub_y = 0.0
        self.speed = PLAYER_SPEED
        self.last_shot = 0
        self.shoot_delay = PLAYER_SHOOT_DELAY
        self.lives = PLAYER_LIVES
        self.missiles = 0  # missili bonus raccolti
        self.invincible = False
        self.invincible_timer = 0
        self.visible = True
        self.blink_timer = 0

        # Potenziamenti
        self.upgrades = UpgradeManager()
        self.shield_hp = 0
        self.bombs = 0

        # Rottura scudo nell'ultimo colpo (contatori e suono differenziato)
        self.shield_just_broke = False

    @property
    def tier(self) -> int:
        """Tier estetico dell'arma (weapon_tier del livello weapon)."""
        return weapon_tier(self.upgrades.levels["weapon"])

    def reset_position(self, center: tuple[int, int]):
        """Riposiziona la nave (reset, restart) e azzera il resto sub-pixel."""
        self.rect.center = center
        self._sub_x = 0.0
        self._sub_y = 0.0

    def move(self, dx: float, dy: float, dt: float):
        """Sposta la nave di (dx, dy) * dt px e la tiene dentro lo schermo.

        Unica implementazione del movimento delle navi, chiamata solo da
        World._apply_actions. Lo spostamento non viene troncato: il rect
        avanza di round() e la frazione resta in _sub_x/_sub_y, quindi la
        velocità media è esattamente player_speed anche quando non è intera
        (livelli engine).
        """
        mx = dx * dt + self._sub_x
        my = dy * dt + self._sub_y
        sx = round(mx)
        sy = round(my)
        self._sub_x = mx - sx
        self._sub_y = my - sy
        self.rect.x += sx
        self.rect.y += sy
        self.rect.clamp_ip(_SCREEN_RECT)

    def shoot(self, bullet_group: pygame.sprite.Group, now: int) -> bool:
        """Raffica se il cooldown e' scaduto: proiettili da rect.right + MUZZLE_DX."""
        delay = self.upgrades.shoot_delay
        if now - self.last_shot >= delay:
            self.last_shot = now
            x = self.rect.right + MUZZLE_DX
            cy = self.rect.centery
            tier = self.tier
            for offset_y, vy, damage in self.upgrades.shots:
                bullet_group.add(Bullet(x, cy + offset_y, tier, vy, damage))
            return True
        return False

    def shoot_missile(self, missile_group: pygame.sprite.Group,
                      enemies: pygame.sprite.Group) -> bool:
        """Lancia un missile se ne ha almeno uno. Ritorna True se lanciato."""
        if self.missiles <= 0:
            return False
        self.missiles -= 1
        missile = Missile(self.rect.right + MISSILE_DX, self.rect.centery, enemies)
        missile_group.add(missile)
        return True

    def use_bomb(self) -> bool:
        """Usa una bomba se disponibile. Ritorna True se usata."""
        if self.bombs <= 0:
            return False
        self.bombs -= 1
        return True

    def collect_powerup(self, ptype: str) -> bool:
        """Raccoglie un power-up e aggiorna i livelli.

        Ritorna False se la traccia era gia' al massimo (il World da' punti
        al posto del livello); scudo e bomba si ricaricano di 1 comunque.
        """
        upgraded = self.upgrades.upgrade(ptype)
        if ptype == "shield":
            # Un punto scudo in piu' (fino al massimo del livello)
            self.shield_hp = min(self.shield_hp + 1, self.upgrades.shield_max)
        elif ptype == "bomb":
            # Aggiunge 1 bomba (fino al max)
            self.bombs = min(self.bombs + 1, self.upgrades.max_bombs)
        return upgraded

    def hit(self, now: int) -> bool:
        """Chiamato quando il giocatore viene colpito.
        Ritorna True se il giocatore è ancora vivo.
        Setta self.shield_just_broke = True se lo scudo si rompe (hp -> 0)."""
        if self.invincible:
            return True
        self.shield_just_broke = False
        # Lo scudo assorbe il colpo prima delle vite
        if self.shield_hp > 0:
            self.shield_hp -= 1
            if self.shield_hp == 0:
                self.shield_just_broke = True
            self.invincible = True
            self.invincible_timer = now
            self.blink_timer = 0
            return True
        self.lives -= 1
        if self.lives <= 0:
            return False
        self.invincible = True
        self.invincible_timer = now
        self.blink_timer = 0
        return True
