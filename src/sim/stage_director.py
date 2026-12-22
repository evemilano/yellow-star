"""Director della campagna: uno stage scriptato, il suo boss e i checkpoint.

`StageDirector` ha la stessa interfaccia dell'EndlessDirector letta dal
World e dalle entita' (`speed_mult`, `fire_mult`, `bullet_speed`,
`pending`, `rank`/`level`, `levelup_timer`, `update(dt, fps)`,
`step(frozen)`, `reset()`), ma il contenuto viene dal copione dello stage
(src/content/stages.py) invece che da un budget a rank:

    waves    il tempo di copione avanza di un passo per tick (fermo mentre
             un boss di meta' stage e' in gioco) e gli eventi in scadenza
             partono: ondate in formazione (patterns.py), campi di asteroidi,
             potenziamenti, boss di meta' stage (con il suo avviso);
    outro    finito il copione, si aspetta che lo schermo si svuoti (al
             massimo OUTRO_MAX_TICKS);
    warning  evento boss_warning (checkpoint "boss"), WARNING_TICKS di
             avviso, poi boss_spawn: il boss entra e `world.boss` lo espone;
    boss     combattimento (src/sim/boss.py);
    clear    morto (o fuggito) il boss, CLEAR_TICKS di esplosioni, poi
             stage_clear {stage, bonus, no_miss} (e campaign_victory dopo
             l'ultimo stage): `world.cleared` diventa True.

Il pickup dei missili arriva ogni MISSILE_POWERUP_INTERVAL come nell'Endless.
La curva di difficolta' e' quella dello stage (speed, fire, bullet, elite)
moltiplicata per la difficolta' del World. Tutto il caso (quote libere delle
ondate, elite, asteroidi) usa world.rng.

`Loadout`: lo stato della nave che passa da uno stage al successivo e ai
checkpoint (vite, punteggio, potenziamenti, missili, bombe, scudo).
"""

from dataclasses import dataclass, field

from settings import (FPS, SCREEN_HEIGHT, SCREEN_WIDTH, ENEMY_BULLET_SPEED,
                      MISSILE_POWERUP_INTERVAL)
from src.content.bosses import BOSSES
from src.content.stages import Drop, Field, MidBoss, Wave, get_stage, STAGE_COUNT
from src.missile import MissilePowerUp
from src.powerup import PowerUp
from src.sim import patterns
from src.sim.boss import Boss
from src.sim.director import _weighted
from src.sim.enemies import SPEED_CAP
from src.upgrades import CATEGORIES

WARNING_TICKS = 3 * FPS          # avviso prima dell'ingresso del boss
OUTRO_MAX_TICKS = 8 * FPS        # attesa massima che lo schermo si svuoti
CLEAR_TICKS = 3 * FPS            # dopo la morte del boss, prima di stage_clear
CLEAR_BONUS = 2000               # premio di fine stage x numero dello stage
NO_MISS_BONUS = 5000             # premio senza vite perse x numero dello stage
ELITE_MAX = 0.9
SECTIONS = ("start", "boss")     # checkpoint: inizio stage, prima del boss


@dataclass
class Loadout:
    """Nave e punteggio da portare in un nuovo World della campagna.

    `lives`, `bombs` e `shield` a None valgono rispettivamente le vite della
    difficolta', le bombe e lo scudo pieni.
    """

    score: int = 0
    lives: int | None = None
    levels: dict = field(default_factory=dict)
    missiles: int = 0
    bombs: int | None = None
    shield: int | None = None
    extra_lives: int = 0
    missed: bool = False        # vita gia' persa nello stage (niente no-miss)

    @classmethod
    def from_world(cls, world, index=0):
        p = world.ships[index].player
        return cls(score=world.score, lives=p.lives, levels=dict(p.upgrades.levels),
                   missiles=p.missiles, bombs=p.bombs, shield=p.shield_hp,
                   extra_lives=world.extra_lives,
                   missed=world.ships[index].lives_lost > 0 or getattr(world, "_missed", False))

    @classmethod
    def for_stage(cls, number):
        """Partenza dalla selezione dello stage `number` (start_loadout)."""
        lo = dict(get_stage(number).start_loadout)
        missiles = lo.pop("missiles", 0)
        return cls(levels={k: int(v) for k, v in lo.items() if k in CATEGORIES},
                   missiles=missiles)

    def copy(self, **changes):
        data = dict(self.__dict__)
        data["levels"] = dict(self.levels)
        data.update(changes)
        return Loadout(**data)

    def apply(self, world, index=0):
        """Applica il loadout alla nave `index` e al punteggio del World."""
        from src.sim.world import extra_life_threshold
        from settings import LIVES_CAP
        ship = world.ships[index]
        p = ship.player
        up = p.upgrades
        for k in CATEGORIES:
            up.levels[k] = max(0, min(up.caps[k], int(self.levels.get(k, 0))))
        if self.lives is not None:
            p.lives = max(1, min(LIVES_CAP, int(self.lives)))
        p.missiles = max(0, int(self.missiles))
        p.bombs = up.max_bombs if self.bombs is None else max(0, min(up.max_bombs, int(self.bombs)))
        p.shield_hp = up.shield_max if self.shield is None else \
            max(0, min(up.shield_max, int(self.shield)))
        p.last_shot = -up.shoot_delay
        world.score = max(0, int(self.score))
        world.extra_lives = max(0, int(self.extra_lives))
        world.next_extra_life = extra_life_threshold(world.extra_lives)
        world._missed = bool(self.missed)


class StageDirector:
    """Copione, boss e checkpoint di uno stage (vedi docstring del modulo)."""

    def __init__(self, world, stage=1, section="start"):
        if section not in SECTIONS:
            raise ValueError(f"checkpoint sconosciuto: {section!r}")
        self.world = world
        self.number = int(stage)
        self.stage = get_stage(self.number)
        self.section = section
        self.reset()

    # ── compatibilita' con l'EndlessDirector ──

    @property
    def level(self):
        """Numero dello stage (HUD e trainer leggono `level`)."""
        return self.number

    def update(self, dt, fps):
        if self.levelup_timer > 0:
            self.levelup_timer -= dt / fps

    # ── stato ──

    def reset(self):
        stage = self.stage
        self.rank = self.number
        self.levelup_timer = 0.0
        self.pending = []            # [tick, kind, y, side, elite, x]
        self.events = stage.events
        self.cursor = 0
        self.script_tick = 0
        self.length_ticks = int(stage.length * FPS)
        self.hazard_until = 0
        self.next_hazard_spawn = 0
        self.field = None
        self.hazards = 0
        self.waves = 0
        self.boss = None             # boss in gioco (di meta' stage o finale)
        self.warn = None             # (chiave, tick dell'ingresso, finale)
        self.warned = False
        self.bosses = []             # boss gia' affrontati (chiave, esito)
        self.outro_until = 0
        self.clear_at = 0
        self.checkpoint = self.section
        if self.section == "boss":
            self.phase = "warning"
            self.script_tick = self.length_ticks
            self.cursor = len(self.events)
            self.warn = (stage.boss, WARNING_TICKS, True)
        else:
            self.phase = "waves"
        self._cache()

    def _cache(self):
        s = self.stage
        diff = self.world.difficulty
        self.speed_mult = s.speed
        self.hp_mult = s.hp
        self.weapon_cap = s.weapon_cap
        self.fire_mult = s.fire * diff.fire_rate
        self.bullet_speed = min(SPEED_CAP, ENEMY_BULLET_SPEED * diff.bullet_speed * s.bullet)
        self.elite_chance = min(ELITE_MAX, s.elite + diff.elite_bonus)

    @property
    def hazard_active(self):
        return self.world.tick < self.hazard_until

    @property
    def progress(self):
        """Avanzamento del copione 0..1 (barra dell'HUD); None durante il boss."""
        if self.phase in ("waves", "outro"):
            return min(1.0, self.script_tick / max(1, self.length_ticks))
        return None

    @property
    def final_stage(self):
        return self.number >= STAGE_COUNT

    def queue_enemy(self, delay, kind, y, side=1, elite=False, x=None):
        """Nemico in coda tra `delay` passi (gregari dei boss)."""
        self.pending.append([self.world.tick + delay, kind, y, side, elite, x])

    def skip_to_boss(self):
        """Salta al boss dello stage (test, giro delle scene, checkpoint)."""
        world = self.world
        if self.phase in ("warning", "boss", "clear", "done"):
            return          # il boss dello stage e' gia' in arrivo o affrontato
        for e in [e for e in world.enemies if e.boss is None]:
            e.kill()
        self.pending.clear()
        self.cursor = len(self.events)
        self.script_tick = self.length_ticks
        if self.boss is not None and not self.boss.stage_end:
            for p in self.boss.parts:
                p.kill()
            self.boss = None
            world.boss = None
        self.phase = "warning"
        self.warned = False
        self.warn = (self.stage.boss, world.tick + WARNING_TICKS, True)

    # ── passo ──

    def step(self, frozen):
        world = self.world
        tick = world.tick

        if self.phase != "done" and tick % MISSILE_POWERUP_INTERVAL == 0:
            world.powerups.add(MissilePowerUp(world.rng))

        # Il boss agisce anche durante il freeze della bomba (ferma gli spawn)
        boss = self.boss
        if boss is not None:
            boss.update()
            if boss.finished:
                self._boss_done(boss)

        if frozen:
            for p in self.pending:
                p[0] += 1
            if self.hazard_until > tick:
                self.hazard_until += 1
                self.next_hazard_spawn += 1
            if self.warn is not None:
                self.warn = (self.warn[0], self.warn[1] + 1, self.warn[2])
            return

        phase = self.phase
        if phase == "waves":
            if self.boss is None and self.warn is None:
                self.script_tick += 1
                self._run_script()
                if self.cursor >= len(self.events) and self.script_tick >= self.length_ticks:
                    self.phase = "outro"
                    self.outro_until = tick + OUTRO_MAX_TICKS
        elif phase == "outro":
            if tick >= self.outro_until or not any(e.boss is None for e in world.enemies):
                self.phase = "warning"
                self.warn = (self.stage.boss, tick + WARNING_TICKS, True)
                self.warned = False
        elif phase == "clear":
            if tick >= self.clear_at:
                self._stage_clear()

        if self.warn is not None:
            key, at, final = self.warn
            if not self.warned:
                self.warned = True
                if final:
                    self.checkpoint = "boss"
                world.emit(("boss_warning", None, None, None,
                            {"boss": key, "final": final, "ticks": max(0, at - tick)}))
            if tick >= at:
                self._spawn_boss(key, final)

        if tick < self.hazard_until and tick >= self.next_hazard_spawn:
            self.next_hazard_spawn = tick + self.field.gap
            self._spawn_asteroid()

        if self.pending:
            due = [p for p in self.pending if p[0] <= tick]
            if due:
                self.pending = [p for p in self.pending if p[0] > tick]
                for _t, kind, y, side, elite, x in due:
                    world.spawn_enemy(kind, y, side=side, elite=elite, x=x)

    # ── copione ──

    def _run_script(self):
        events = self.events
        st = self.script_tick
        while self.cursor < len(events) and int(events[self.cursor].t * FPS) <= st:
            ev = events[self.cursor]
            self.cursor += 1
            if isinstance(ev, Wave):
                self._plan_wave(ev)
            elif isinstance(ev, Field):
                self._start_field(ev)
            elif isinstance(ev, Drop):
                y = int(ev.y * SCREEN_HEIGHT)
                self.world.powerups.add(PowerUp(SCREEN_WIDTH + 10, y, ev.ptype))
            elif isinstance(ev, MidBoss):
                self.warn = (ev.boss, self.world.tick + WARNING_TICKS, False)
                self.warned = False
                return

    def _plan_wave(self, wave):
        world = self.world
        rng = world.rng
        tick = world.tick
        self.waves += 1
        form = wave.formation
        n = wave.count
        half = int(patterns.formation_height(form, n) + 0.999)
        lo = patterns.Y_MARGIN + half
        hi = SCREEN_HEIGHT - patterns.Y_MARGIN - half
        if wave.y is None:
            y = rng.randint(lo, hi) if hi > lo else SCREEN_HEIGHT // 2
        else:
            y = max(lo, min(hi, int(wave.y * SCREEN_HEIGHT))) if hi > lo else SCREEN_HEIGHT // 2
        chance = self.elite_chance
        for slot in patterns.formation(form, n, y):
            elite = wave.elite or (chance > 0 and rng.random() < chance)
            self.pending.append([tick + slot.delay, wave.kind, slot.y, slot.side, elite, None])

    def _start_field(self, spec):
        tick = self.world.tick
        self.field = spec
        self.hazards += 1
        ticks = int(spec.seconds * FPS)
        self.hazard_until = tick + ticks
        self.next_hazard_spawn = tick
        self.world.emit(("hazard_start", None, None, None, {"ticks": ticks}))

    def _spawn_asteroid(self):
        world = self.world
        rng = world.rng
        spec = self.field
        size = _weighted(rng, spec.sizes)
        y = rng.randint(20, SCREEN_HEIGHT - 20)
        vx = -rng.uniform(*spec.speed) * self.speed_mult
        vy = rng.uniform(-0.25, 0.25)
        world.spawn_asteroid(size, None, y, vx, vy)

    # ── boss ──

    def _spawn_boss(self, key, final):
        world = self.world
        self.warn = None
        boss = Boss(world, BOSSES[key])
        boss.stage_end = final
        self.boss = boss
        world.boss = boss
        self.phase = "boss" if final else self.phase
        world.emit(("boss_spawn", int(boss.x), int(boss.y), None,
                    {"boss": key, "hp_max": boss.hp_max, "final": final,
                     "name": boss.name}))

    def _boss_done(self, boss):
        world = self.world
        self.bosses.append((boss.key, boss.result))
        self.boss = None
        world.boss = None
        if boss.stage_end:
            self.phase = "clear"
            self.clear_at = world.tick + CLEAR_TICKS

    def _stage_clear(self):
        world = self.world
        self.phase = "done"
        ship = world.ships[0]
        no_miss = ship.lives_lost == 0 and not getattr(world, "_missed", False)
        bonus = CLEAR_BONUS * self.number + (NO_MISS_BONUS * self.number if no_miss else 0)
        world.add_score(bonus)
        world.cleared = True
        world.emit(("stage_clear", None, None, None,
                    {"stage": self.number, "bonus": bonus, "no_miss": no_miss,
                     "boss": self.bosses[-1][1] if self.bosses else None}))
        if self.final_stage:
            world.emit(("campaign_victory", None, None, None, {}))
