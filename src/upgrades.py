"""Tracce di potenziamento: 4 categorie a 5 livelli (0-5).

Ogni livello e' visibile (HUD, sprite della nave per l'arma) e cambia
davvero qualcosa:
- motore: velocita' +8% a livello, +40% al massimo;
- arma: proiettili per raffica 1-2-2-3-3-4 (ventaglio piu' largo) e cadenza
  250 -> 180 ms; il tier
  della nave (ship_t1..t6) e' 1 + livello;
- scudo: punti scudo 0-1-1-2-2-3 e invincibilita' dopo il colpo da 2 a 3 s;
- bomba: bombe trasportabili 0-1-1-1-2-2 (drop a peso dimezzato); dal 3 freeze degli spawn, dal 4
  punti doppi, al 5 campo protettivo. La bomba distrugge sempre nemici,
  proiettili nemici e asteroidi.
"""

from settings import PLAYER_SPEED, PLAYER_SHOOT_DELAY, PLAYER_INVINCIBLE_TIME

MAX_UPGRADE_LEVEL = 5
CATEGORIES = ("engine", "weapon", "shield", "bomb")

ENGINE_STEP = 0.08                                 # +8% di velocita' a livello
WEAPON_BULLETS = (1, 2, 2, 3, 3, 4)                # proiettili per raffica
WEAPON_DELAY = (250, 240, 225, 210, 195, 180)      # ms tra due raffiche
SHIELD_POINTS = (0, 1, 1, 2, 2, 3)
BOMB_CAPACITY = (0, 1, 1, 1, 2, 2)
# Peso base delle categorie nell'estrazione del drop (la bomba e' piu' rara)
DROP_WEIGHT = {"engine": 1.0, "weapon": 1.0, "shield": 1.0, "bomb": 0.5}

# Offset Y (px logici) dei proiettili di una raffica, per numero di colpi
_BULLET_OFFSETS = {
    1: [0],
    2: [-5, 5],
    3: [-9, 0, 9],
    4: [-13, -5, 5, 13],
}

assert WEAPON_DELAY[0] == PLAYER_SHOOT_DELAY


class UpgradeManager:
    """Tiene traccia dei livelli di potenziamento e calcola i parametri."""

    def __init__(self):
        self.levels = {c: 0 for c in CATEGORIES}

    def upgrade(self, category: str) -> bool:
        """Incrementa il livello di una categoria. False se era gia' al massimo."""
        if category in self.levels and self.levels[category] < MAX_UPGRADE_LEVEL:
            self.levels[category] += 1
            return True
        return False

    def downgrade(self, category: str) -> bool:
        """Toglie un livello (alla morte, l'arma). False se era a 0."""
        if self.levels.get(category, 0) > 0:
            self.levels[category] -= 1
            return True
        return False

    def is_maxed(self, category: str) -> bool:
        return self.levels[category] >= MAX_UPGRADE_LEVEL

    def reset(self):
        """Reset a livello 0 per tutte le categorie."""
        for key in self.levels:
            self.levels[key] = 0

    # ── Engine ──

    @property
    def speed_multiplier(self) -> float:
        """Moltiplicatore velocità: da 1.0 (lv0) a 1.4 (lv5)."""
        return 1.0 + self.levels["engine"] * ENGINE_STEP

    @property
    def player_speed(self) -> float:
        return PLAYER_SPEED * self.speed_multiplier

    # ── Weapon ──

    @property
    def bullet_count(self) -> int:
        """Numero di proiettili sparati contemporaneamente."""
        return WEAPON_BULLETS[self.levels["weapon"]]

    @property
    def shoot_delay(self) -> int:
        """Delay tra un colpo e l'altro in ms (mai peggiore salendo)."""
        return WEAPON_DELAY[self.levels["weapon"]]

    def get_bullet_offsets(self) -> list[int]:
        """Offset Y in px logici dei proiettili (rispetto al centro della nave)."""
        return _BULLET_OFFSETS[self.bullet_count]

    # ── Shield ──

    @property
    def shield_max(self) -> int:
        """Punti scudo massimi al livello attuale."""
        return SHIELD_POINTS[self.levels["shield"]]

    @property
    def invincible_time(self) -> int:
        """Durata invincibilità post-danno in ms: 2000 + 200 per livello."""
        return PLAYER_INVINCIBLE_TIME + self.levels["shield"] * 200

    # ── Bomb ──

    @property
    def max_bombs(self) -> int:
        """Numero massimo di bombe trasportabili."""
        return BOMB_CAPACITY[self.levels["bomb"]]

    @property
    def bomb_freeze_spawn(self) -> bool:
        return self.levels["bomb"] >= 3

    @property
    def bomb_double_score(self) -> bool:
        return self.levels["bomb"] >= 4

    @property
    def bomb_shield_field(self) -> bool:
        return self.levels["bomb"] >= 5
