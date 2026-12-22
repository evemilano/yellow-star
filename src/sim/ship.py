"""Stato di una nave del World: Player, armi proprie, timer e contatori."""

from settings import SCREEN_HEIGHT, PLAYER_LIVES, AI_MISSILE_INTERVAL
from src.player import Player
from src.sim.sprites import SimGroup

# Posizioni di partenza (px logici): nave 0 (umano o rete in training) e
# nave 1 (AI in coop)
SHIP_START_CENTERS = (
    (50, SCREEN_HEIGHT // 2),
    (50, SCREEN_HEIGHT // 2 + 40),
)


class Ship:
    """Una nave della simulazione.

    Possiede il Player, i propri proiettili e missili, il campo protettivo
    della bomba lv5 (`bomb_field_until`, in tick) e i contatori statistici
    letti dalla fitness (`_compute_fitness`) e dal reward di GameEnv.

    `pulse_inputs` dice come leggere missile e bomba:
    - False (rete): azioni "tenute", il missile parte con l'output alto al
      massimo uno ogni AI_MISSILE_INTERVAL ms, la bomba scatta sul fronte di
      salita (valore del passo precedente in `prev_bomb`);
    - True (tastiera): ogni True e' gia' un keydown, quindi niente intervallo
      e niente fronte di salita (regola storica dell'umano in Game).
    """

    def __init__(self, index, start_center=None, pulse_inputs=False):
        self.index = index
        # Bit della nave nelle maschere degli sprite (_near_mask, _hit_mask)
        self.bit = 1 << index
        if start_center is None:
            start_center = SHIP_START_CENTERS[min(index, len(SHIP_START_CENTERS) - 1)]
        self.start_center = start_center
        self.pulse_inputs = pulse_inputs
        self.missile_interval = 0 if pulse_inputs else AI_MISSILE_INTERVAL

        self.player = Player()
        self.bullets = SimGroup()
        self.missiles = SimGroup()
        self.reset()

    def reset(self, lives=PLAYER_LIVES):
        """Stato di inizio partita; `lives` dalla difficolta' del World."""
        p = self.player
        p.lives = lives
        p.missiles = 0
        p.invincible = False
        p.invincible_timer = 0
        p.visible = True
        p.blink_timer = 0
        p.reset_position(self.start_center)
        p.upgrades.reset()
        p.shield_hp = 0
        p.shield_just_broke = False
        p.bombs = 0
        # Sparo disponibile da subito: con last_shot = 0 e tempo virtuale 0 i
        # primi shoot_delay ms avrebbero cooldown pieno
        p.last_shot = -p.upgrades.shoot_delay

        self.bullets.empty()
        self.missiles.empty()

        # Eliminata (vite finite): non agisce piu' fino al reset
        self.eliminated = False
        # Bomba lv10: campo protettivo di questa nave (frame)
        self.bomb_field_until = 0
        # Missile tenuto: prossimo lancio consentito (ms virtuali)
        self.next_missile_at = 0
        # Bomba sul fronte di salita: valore dell'azione al passo precedente
        self.prev_bomb = False

        # Contatori statistici (fitness e dashboard)
        self.lives_lost = 0
        self.powerups_collected = 0
        self.missiles_collected = 0
        self.enemies_killed = 0       # a proiettile
        self.missile_kills = 0        # nemici uccisi dai missili
        self.bomb_kills = 0           # nemici distrutti dalle bombe
        self.ram_kills = 0            # nemici distrutti speronandoli
        self.asteroids_destroyed = 0  # asteroidi distrutti (proiettili e bombe)
        self.shield_hits = 0
        self.shield_breaks = 0
        self.idle_frames = 0          # passi in cui il rect non si e' spostato
        self.dodges = 0               # usciti dopo un near-miss senza colpire
        self.shots_fired = 0
        self.shots_hit = 0
        self.near_misses = 0          # sprite arrivati entro NEAR_MISS_DIST px (uno per sprite)
        # Saldo netto dei passi in cui la nave si avvicina (+1) o si allontana
        # (-1) dal power-up piu' vicino: oscillare non accumula nulla
        self.powerup_approach_frames = 0
        self.missiles_fired = 0
        self.bombs_used = 0

        # Valori dell'ultimo passo (reward di GameEnv, reazioni di Game)
        self.approach_delta = 0
        self.shot_this_frame = False
        # Pickup dell'ultimo passo: 'missile' o il ptype del potenziamento
        self.step_pickups = []
        # Solo estetico (renderer): direzione verticale dell'ultimo passo,
        # per il banking dello sprite; non entra nelle regole
        self.last_vertical = 0

    @property
    def total_kills(self):
        """Nemici uccisi con qualsiasi arma (proiettili, missili, bomba);
        gli speronamenti non contano."""
        return self.enemies_killed + self.missile_kills + self.bomb_kills

    @property
    def total_upgrade_levels(self):
        return sum(self.player.upgrades.levels.values())
