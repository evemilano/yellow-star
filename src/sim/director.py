"""Direttori del contenuto: cosa compare, quando e quanto e' difficile.

`EndlessDirector` (modalita' Endless, quella del training):
- **rank** che sale a tempo, +1 ogni RANK_SECONDS (25 s), da 1; il rank (non
  il punteggio) scala velocita' dei nemici, cadenza di fuoco, velocita' dei
  proiettili, budget e frequenza delle ondate. Oltre RANK_SOFT_CAP (30) quei
  parametri restano fermi e cresce solo la quota di elite;
- **ondate** a budget di minaccia: ogni ondata spende `wave_budget(rank)`
  punti di costo (ARCHETYPES[kind].cost) in al massimo GROUPS_PER_WAVE (3)
  gruppi, ognuno di un archetipo sbloccato dal rank (UNLOCK_RANK, pesi che
  col rank favoriscono Gunner e Charger, massimo per gruppo che cresce) e
  disposto con una formazione di src/sim/patterns.py (line, column, vee,
  stagger, pincer);
- **elite**: quota da 0 al rank 3 a +3% per rank fino al 30, poi +1% per
  rank fino a ELITE_MAX (piu' `elite_bonus` della difficolta');
- **campi di asteroidi** (hazard): ogni 28-40 s una pioggia di asteroidi di
  5 s (niente gocciolamento continuo); durante il campo le ondate valgono
  meta' budget;
- **pickup missili** ogni 10 s costanti;
- tetti: velocita' delle minacce (reazione >= 0.5 s, src/sim/enemies.py
  SPEED_CAP), proiettili nemici in volo (ENEMY_BULLET_CAP, nel World);
- eventi `level_up` (nuovo rank) e `biome_change` (ogni 2 rank).

Il director usa solo l'RNG del World e il tick: stesso seed, stessa
partita. Il freeze della bomba lv3+ sospende ondate e campi (gli spawn in
coda slittano), non i pickup missili.

Per compatibilita' con chi leggeva il vecchio LevelManager (HUD, trainer,
golden) espone `level` (= rank), `levelup_timer` e `update(dt, fps)`.
"""

import math

from settings import FPS, SCREEN_HEIGHT, ENEMY_BULLET_SPEED, MISSILE_POWERUP_INTERVAL
from src.missile import MissilePowerUp
from src.upgrades import MAX_UPGRADE_LEVEL
from src.sim import patterns
from src.sim.enemies import ARCHETYPES, SPEED_CAP

RANK_SECONDS = 25
RANK_TICKS = RANK_SECONDS * FPS
RANK_SOFT_CAP = 30
BIOME_RANKS = 2          # cambio di bioma ogni 2 rank
BIOME_COUNT = 7          # 6 biomi + Space (src/parallax.py, M7)

# Archetipi: rank di sblocco, peso nell'estrazione, massimo per gruppo e
# formazioni ammesse
UNLOCK_RANK = {"drone": 1, "weaver": 1, "diver": 1, "charger": 2, "gunner": 1, "bulwark": 3}
WEIGHT = {"drone": 5, "weaver": 4, "diver": 3, "charger": 3, "gunner": 1.2, "bulwark": 1}
# Crescita del peso per rank oltre lo sblocco (fino a RANK_SOFT_CAP): col rank
# aumentano le minacce che mirano e caricano
WEIGHT_PER_RANK = {"drone": 0.0, "weaver": 0.2, "diver": 0.2, "charger": 0.3,
                   "gunner": 0.7, "bulwark": 0.2}
GROUP_MAX = {"drone": 6, "weaver": 4, "diver": 4, "charger": 2, "gunner": 2, "bulwark": 1}
# Il massimo per gruppo cresce di 1 ogni tanti rank oltre lo sblocco (0: fisso)
GROUP_GROWTH_RANKS = {"drone": 0, "weaver": 5, "diver": 5, "charger": 4, "gunner": 4, "bulwark": 6}
FORMATIONS_FOR = {
    "drone": ("line", "column", "vee", "stagger"),
    "weaver": ("column", "stagger", "line"),
    "diver": ("pincer", "stagger", "column"),
    "charger": ("stagger", "line"),
    "gunner": ("line", "column"),
    "bulwark": ("line",),
}

# Ondate
FIRST_WAVE_TICK = 60
WAVE_BUDGET_BASE = 5.0
WAVE_BUDGET_PER_RANK = 3.0
WAVE_GAP_BASE = 130          # tick tra due ondate a rank 1
WAVE_GAP_PER_RANK = 5
WAVE_GAP_MIN = 45
GROUPS_PER_WAVE = 3
GROUP_DELAY = 45             # tick tra un gruppo e il successivo dell'ondata
HAZARD_WAVE_FACTOR = 0.5

# Scala col rank (fino a RANK_SOFT_CAP)
SPEED_PER_RANK = 0.03
FIRE_PER_RANK = 0.18
BULLET_SPEED_PER_RANK = 0.035
BULLET_SPEED_CAP = SPEED_CAP

# Elite: da ELITE_START_RANK, +ELITE_PER_RANK fino al rank 30, poi
# +ELITE_PER_RANK_LATE a rank (solo la quota di elite cresce)
ELITE_START_RANK = 3
ELITE_PER_RANK = 0.03
ELITE_PER_RANK_LATE = 0.01
ELITE_MAX = 0.9

# Campi di asteroidi
HAZARD_FIRST_TICK = 15 * FPS
HAZARD_GAP_RANGE = (28 * FPS, 40 * FPS)
HAZARD_TICKS = 5 * FPS
HAZARD_SPAWN_BASE = 26       # tick tra due asteroidi del campo a rank 1
HAZARD_SPAWN_MIN = 14
HAZARD_SIZES = (("s", 0.45), ("m", 0.35), ("l", 0.20))
HAZARD_SPEED = (0.9, 1.6)
HAZARD_DRIFT = 0.25


def _weighted(rng, items):
    """Estrazione pesata da [(valore, peso)] con un solo rng.random()."""
    total = sum(w for _v, w in items)
    r = rng.random() * total
    for v, w in items:
        r -= w
        if r < 0:
            return v
    return items[-1][0]


class EndlessDirector:
    """Rank, ondate, campi di asteroidi e pickup missili dell'Endless."""

    def __init__(self, world):
        self.world = world
        self.reset()

    def reset(self):
        self.rank = 1
        self.biome = 0
        self.levelup_timer = 0.0
        self.next_wave = FIRST_WAVE_TICK
        self.waves = 0
        self.pending = []            # [tick, kind, y, side, elite]
        self.next_hazard = HAZARD_FIRST_TICK
        self.hazard_until = 0
        self.next_hazard_spawn = 0
        self.hazards = 0
        self._cache()

    # ── compatibilita' col vecchio LevelManager ──

    @property
    def level(self):
        """Il rank (HUD, osservazione, trainer leggono `level`)."""
        return self.rank

    def update(self, dt, fps):
        """Timer del messaggio LEVEL UP (secondi, letto dall'HUD di Game)."""
        if self.levelup_timer > 0:
            self.levelup_timer -= dt / fps

    # ── parametri del rank ──

    weapon_cap = MAX_UPGRADE_LEVEL
    hp_mult = 1.0           # vita dei nemici: cresce solo negli stage della campagna

    def _cache(self):
        r = min(self.rank, RANK_SOFT_CAP) - 1
        diff = self.world.difficulty
        self.speed_mult = 1.0 + SPEED_PER_RANK * r
        self.fire_mult = (1.0 + FIRE_PER_RANK * r) * diff.fire_rate
        self.bullet_speed = min(BULLET_SPEED_CAP,
                                ENEMY_BULLET_SPEED * diff.bullet_speed * (1.0 + BULLET_SPEED_PER_RANK * r))
        self.wave_budget = WAVE_BUDGET_BASE + WAVE_BUDGET_PER_RANK * r
        self.wave_gap = max(WAVE_GAP_MIN, int(WAVE_GAP_BASE - WAVE_GAP_PER_RANK * r))
        self.hazard_spawn = max(HAZARD_SPAWN_MIN, HAZARD_SPAWN_BASE - r)
        elite = 0.0
        if self.rank >= ELITE_START_RANK:
            elite = ELITE_PER_RANK * (min(self.rank, RANK_SOFT_CAP) - ELITE_START_RANK + 1)
        if self.rank > RANK_SOFT_CAP:
            elite += ELITE_PER_RANK_LATE * (self.rank - RANK_SOFT_CAP)
        self.elite_chance = min(ELITE_MAX, elite + diff.elite_bonus)
        rr = min(self.rank, RANK_SOFT_CAP)
        self.unlocked = [(k, WEIGHT[k] + WEIGHT_PER_RANK[k] * (rr - UNLOCK_RANK[k]))
                         for k in ARCHETYPES if rr >= UNLOCK_RANK[k]]
        self.group_max = {k: GROUP_MAX[k] + ((rr - UNLOCK_RANK[k]) // GROUP_GROWTH_RANKS[k]
                                             if GROUP_GROWTH_RANKS[k] and rr >= UNLOCK_RANK[k] else 0)
                          for k in ARCHETYPES}

    @property
    def hazard_active(self):
        return self.world.tick < self.hazard_until

    # ── passo ──

    def step(self, frozen):
        """Spawn del tick corrente (dopo l'update delle entita')."""
        world = self.world
        tick = world.tick

        rank = 1 + tick // RANK_TICKS
        if rank != self.rank:
            self.rank = rank
            self.levelup_timer = 2.5
            self._cache()
            world.emit(('level_up', None, None, None, {'level': rank, 'rank': rank}))
            biome = (rank - 1) // BIOME_RANKS
            if biome != self.biome:
                self.biome = biome
                world.emit(('biome_change', None, None, None,
                            {'biome': biome % BIOME_COUNT, 'rank': rank}))

        # Pickup missili a cadenza costante (anche durante il freeze)
        if tick % MISSILE_POWERUP_INTERVAL == 0:
            world.powerups.add(MissilePowerUp(world.rng))

        if frozen:
            # Freeze della bomba: tutto cio' che e' in programma slitta
            for p in self.pending:
                p[0] += 1
            self.next_wave += 1
            self.next_hazard += 1
            if self.hazard_until > tick:
                self.hazard_until += 1
                self.next_hazard_spawn += 1
            return

        if tick >= self.next_hazard:
            self._start_hazard(tick)
        if tick < self.hazard_until and tick >= self.next_hazard_spawn:
            self.next_hazard_spawn = tick + self.hazard_spawn
            self._spawn_asteroid()

        if tick >= self.next_wave:
            self.next_wave = tick + self.wave_gap
            self._plan_wave(tick)

        if self.pending:
            due = [p for p in self.pending if p[0] <= tick]
            if due:
                self.pending = [p for p in self.pending if p[0] > tick]
                for _t, kind, y, side, elite in due:
                    world.spawn_enemy(kind, y, side=side, elite=elite)

    # ── ondate ──

    def _plan_wave(self, tick):
        rng = self.world.rng
        budget = self.wave_budget * (HAZARD_WAVE_FACTOR if self.hazard_active else 1.0)
        self.waves += 1
        for group in range(GROUPS_PER_WAVE):
            options = [(k, w) for k, w in self.unlocked if ARCHETYPES[k].cost <= budget]
            if not options:
                break
            kind = _weighted(rng, options)
            cost = ARCHETYPES[kind].cost
            n_max = min(self.group_max[kind], int(budget // cost))
            n = rng.randint(max(1, (n_max + 1) // 2), n_max)
            form = rng.choice(FORMATIONS_FOR[kind])
            half = int(math.ceil(patterns.formation_height(form, n)))
            lo = patterns.Y_MARGIN + half
            hi = SCREEN_HEIGHT - patterns.Y_MARGIN - half
            y = rng.randint(lo, hi) if hi > lo else SCREEN_HEIGHT // 2
            offset = group * GROUP_DELAY
            elite_chance = self.elite_chance
            for slot in patterns.formation(form, n, y):
                elite = elite_chance > 0 and rng.random() < elite_chance
                self.pending.append([tick + offset + slot.delay, kind, slot.y, slot.side, elite])
            budget -= n * cost

    # ── campi di asteroidi ──

    def _start_hazard(self, tick):
        rng = self.world.rng
        self.hazards += 1
        self.hazard_until = tick + HAZARD_TICKS
        self.next_hazard_spawn = tick
        self.next_hazard = tick + HAZARD_TICKS + rng.randint(*HAZARD_GAP_RANGE)
        self.world.emit(('hazard_start', None, None, None, {'ticks': HAZARD_TICKS}))

    def _spawn_asteroid(self):
        world = self.world
        rng = world.rng
        size = _weighted(rng, HAZARD_SIZES)
        y = rng.randint(20, SCREEN_HEIGHT - 20)
        vx = -rng.uniform(*HAZARD_SPEED) * self.speed_mult
        vy = rng.uniform(-HAZARD_DRIFT, HAZARD_DRIFT)
        world.spawn_asteroid(size, None, y, vx, vy)
