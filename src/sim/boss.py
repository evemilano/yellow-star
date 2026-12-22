"""Motore dei boss della campagna (M6): parti, fasi, attacchi, danni.

Un `Boss` e' guidato dai dati di `src/content/bosses.py` (BossDef). Non e'
uno sprite: le sue parti (`BossPart`, scafo, punto debole, cannoni o
segmenti) stanno nel gruppo `world.enemies`, cosi' proiettili, missili
homing, speronamento, bomba e osservazione le trattano come nemici. Ogni
danno a una parte arriva da `World.damage_enemy`, che lo delega a
`Boss.damage` (danno unico, come per i nemici):
- proiettile e missile: danno x armatura della parte nella fase (0 =
  assorbe); la vita e' condivisa da tutte le parti;
- bomba: danno limitato a BOMB_FRACTION della vita massima, una volta per
  bomba (non per parte);
- speronamento: nessun danno al boss (la nave prende il colpo);
- un colpo non salta una fase: la vita si ferma sulla soglia, la fase
  cambia (evento `boss_phase`) e il boss resta invulnerabile SHIFT_TICKS
  passi.

Ciclo di vita (`state`): enter (entra da destra, invulnerabile) -> fight ->
shift (cambio di fase) -> ... -> dying (esplosioni a catena) -> dead;
oppure escape se il combattimento supera TIMEOUT_TICKS (niente softlock: il
boss se ne va e lo stage finisce lo stesso, senza premio). Dopo ENRAGE_TICKS
(120 s) di combattimento il boss si infuria: cadenza e velocita' crescono.

Attacchi: telegraph mai sotto 0.5 s (`telegraph_ticks` degli archetipi, con
il moltiplicatore della difficolta'), segnalato con `telegraph_start` dai
cannoni verso il bersaglio e con le parti che lampeggiano; i laser hanno un
avviso visibile (`BossLaser` in stato warn) per tutto il telegraph.

Tutto e' deterministico: il tempo e' l'eta' in passi, il caso (schegge della
pioggia) usa solo `world.rng`; i proiettili passano da `World.enemy_fire`
(tetto ENEMY_BULLET_CAP), i gregari da `World.spawn_enemy`.

Eventi (contratto della campagna): boss_hit {boss, hp, hp_max} (anche
`blocked` per i colpi assorbiti), boss_phase {boss, phase} (con `enrage`
all'infuriarsi), boss_death {boss} (con `escaped` se se ne va); boss_spawn e
boss_warning li emette lo StageDirector.
"""

import math

import pygame

from settings import SCREEN_WIDTH, SCREEN_HEIGHT, FPS
from src.content.bosses import HP_MULT
from src.dims import BOSS, BOSS_LASER_H
from src.sim import patterns
from src.sim.sprites import SimSprite
from src.sim.enemies import SPEED_CAP, telegraph_ticks

MS_PER_FRAME = 1000.0 / FPS

POINTS_PER_HP = 10            # punti per ogni punto di danno inflitto
BOMB_FRACTION = 0.04          # danno della bomba: 4% della vita massima
ENTER_SPEED = 1.6             # px per passo durante l'ingresso
SHIFT_TICKS = 50              # invulnerabilita' al cambio di fase
FIRST_ATTACK_TICKS = 40       # pausa tra fine ingresso e primo attacco
ENRAGE_TICKS = 120 * FPS      # infuriato dopo 120 s di combattimento
TIMEOUT_TICKS = 200 * FPS     # dopo 200 s il boss se ne va (niente softlock)
ENRAGE_COOLDOWN = 0.5         # pause tra attacchi x0.5 da infuriato
ENRAGE_GAP = 0.7              # passi tra raffiche x0.7
ENRAGE_SPEED = 1.15           # proiettili x1.15
DYING_TICKS = 100             # esplosioni a catena prima di sparire
DYING_BLAST_EVERY = 9
MINION_CAP = 8                # gregari in vita oltre cui l'attacco minions salta
DASH_SPEED = 5.0              # px per passo della carica
DASH_RETURN = 2.5
DASH_MIN_X = 110              # la carica si ferma qui
AIMED_SPREAD_MIN = 6.0        # gradi tra due colpi mirati dello stesso cannone
Y_MARGIN = 6


def _armor(spec, phase):
    return spec[min(phase, len(spec) - 1)]


class BossPart(SimSprite):
    """Parte di un boss nel gruppo dei nemici (rect, kind, variant).

    Ha l'interfaccia minima dei nemici letta dal World e dal renderer:
    `hp` (la vita condivisa del boss: 0 quando muore, cosi' i proiettili
    passano), `hit_tick`, `telegraphing`, `elite`, `points`. Il movimento e'
    del boss (`update` del gruppo non fa niente).
    """

    elite = False
    guaranteed_drop = False
    points = 0
    state = "boss"

    def __init__(self, boss, pdef, kind):
        super().__init__()
        self.boss = boss
        self.pdef = pdef
        self.role = pdef.role
        self.kind = kind
        self.variant = boss.variant
        self.rect = pygame.Rect(0, 0, *BOSS[kind])
        self.hit_tick = -100
        self.fx = 0.0
        self.fy = 0.0

    @property
    def hp(self):
        return self.boss.hp

    @property
    def max_hp(self):
        return self.boss.hp_max

    @property
    def telegraphing(self):
        return self.boss.telegraphing

    @property
    def armor(self):
        return self.boss.armor_of(self)

    def update(self, dt, now):
        pass


class BossLaser(SimSprite):
    """Raggio orizzontale di un boss: avviso (`warn`) e poi attivo.

    Va dal bordo sinistro al cannone, alla quota agganciata all'inizio del
    telegraph. Colpisce la nave solo da attivo (World._collide_ship).
    """

    kind = "boss_laser"

    def __init__(self, x_right, y, on_tick, off_tick):
        super().__init__()
        x_right = max(8, int(x_right))
        self.rect = pygame.Rect(0, 0, x_right, BOSS_LASER_H)
        self.rect.midright = (x_right, int(y))
        # Solo disegno: il filo dell'avviso
        self.warn_rect = pygame.Rect(0, 0, x_right, 2)
        self.warn_rect.midright = self.rect.midright
        self.on_tick = on_tick
        self.off_tick = off_tick
        self.active = False
        self.variant = "warn"

    def tick(self, world_tick):
        self.active = self.on_tick <= world_tick < self.off_tick
        self.variant = None if self.active else "warn"
        if world_tick >= self.off_tick:
            self.kill()


class Boss:
    """Un boss in gioco (vedi la docstring del modulo).

    Attributi letti da HUD e renderer: `name`, `hp`, `hp_max`, `phases`
    (soglie in frazione di vita, le tacche della barra), `phase`, `state`,
    `enraged`, `parts` (in ordine di disegno: scafo per primo).
    """

    def __init__(self, world, bdef):
        self.world = world
        self.defn = bdef
        self.key = bdef.key
        self.name = bdef.name
        self.frame = bdef.frame
        self.variant = bdef.variant
        self.final = bdef.final        # il finale della campagna (Eclipse)
        self.stage_end = True          # False: boss di meta' stage (StageDirector)
        diff = world.difficulty
        self.hp_max = max(1, int(round(bdef.hp * HP_MULT.get(diff.name, 1.0))))
        self.hp = self.hp_max
        self.phases = tuple(bdef.thresholds)
        # Vita a cui finisce ogni fase (la vita non scende sotto in un colpo)
        self._bounds = tuple(int(t * self.hp_max) for t in self.phases)
        self.phase = 0
        self.state = "enter"
        self.age = 0
        self.fight_age = 0
        self.state_until = 0
        self.enraged = False
        self.result = None            # 'killed' o 'escaped' alla fine
        self.last_bomb_tick = -1
        self.hits = 0

        # Posizione dello scafo (centro, float)
        hw, hh = BOSS[f"boss_{self.frame}"]
        self.half = (hw // 2, hh // 2)
        self.home_x = SCREEN_WIDTH * bdef.home_x
        self.x = float(SCREEN_WIDTH + hw // 2 + 8)
        self.y = float(SCREEN_HEIGHT // 2)
        self._base_y = self.y
        self._trail = []              # serpent: posizioni passate della testa

        # Parti: ordine di disegno (scafo prima) e ordine delle collisioni
        # nel gruppo (punto debole e cannoni prima dello scafo: un proiettile
        # sul punto debole non deve fermarsi sullo scafo dietro)
        self.parts = []
        for pdef in bdef.parts:
            kind = f"boss_{self.frame}" if pdef.role == "hull" else f"boss_{self.frame}_{pdef.role}"
            self.parts.append(BossPart(self, pdef, kind))
        self.hull = self.parts[0]
        self.core = next((p for p in self.parts if p.role == "core"), self.hull)
        self.guns = [p for p in self.parts if p.pdef.gun] or [self.core]
        self._place_parts()
        order = sorted(self.parts, key=lambda p: {"core": 0, "turret": 1}.get(p.role, 2))
        for p in order:
            world.enemies.add(p)

        # Attacco in corso
        self.attack = None
        self.attack_i = 0
        self.attack_phase = "idle"    # idle, tele, exec
        self.next_attack = 0
        self.tele_until = 0
        self.volley = 0
        self.next_volley = 0
        self.beam_until = 0
        self.aim = (0, 0)
        self.lasers = []
        self.dash = None              # stato della carica: 'out' o 'back'
        self.dash_y = 0.0
        self.core_open = True

    # ── stato ──

    @property
    def phase_marks(self):
        """Alias di `phases` (nome letto dalla barra dell'HUD)."""
        return self.phases

    @property
    def telegraphing(self):
        return self.attack_phase == "tele"

    @property
    def vulnerable(self):
        return self.state == "fight"

    @property
    def finished(self):
        return self.state == "dead"

    @property
    def alive(self):
        return self.state not in ("dying", "dead")

    def armor_of(self, part):
        if part.role == "core" and self.defn.phases[self.phase].core_cycle and not self.core_open:
            return 0
        return _armor(part.pdef.armor, self.phase)

    def _diff(self):
        return self.world.difficulty

    def _ticks(self, ms):
        return max(1, int(math.ceil(ms / MS_PER_FRAME)))

    # ── danni ──

    def damage(self, part, amount, cause, ship=None):
        """Danno a una parte (da World.damage_enemy). True se il boss muore."""
        world = self.world
        if not self.alive or self.hp <= 0:
            return False
        idx = ship.index if ship is not None else None
        x, y = part.rect.center
        if cause == "ram":
            return False
        if cause == "bomb":
            if self.last_bomb_tick == world.tick:
                return False
            self.last_bomb_tick = world.tick
            dmg = max(1, int(self.hp_max * BOMB_FRACTION)) if self.vulnerable else 0
        else:
            dmg = amount * part.armor if self.vulnerable else 0
        part.hit_tick = world.tick
        if dmg <= 0:
            world.emit(("boss_hit", x, y, idx, {"boss": self.key, "hp": self.hp,
                                                 "hp_max": self.hp_max, "blocked": True}))
            return False
        floor = self._bounds[self.phase] if self.phase < len(self._bounds) else 0
        new_hp = max(floor, self.hp - dmg)
        dealt = self.hp - new_hp
        self.hp = new_hp
        self.hits += 1
        if dealt > 0:
            world.add_score(dealt * POINTS_PER_HP)
        world.emit(("boss_hit", x, y, idx, {"boss": self.key, "hp": self.hp,
                                             "hp_max": self.hp_max}))
        if self.hp <= 0:
            self._die(ship)
            return True
        if self.phase < len(self._bounds) and self.hp <= self._bounds[self.phase]:
            self._enter_phase(self.phase + 1)
        return False

    def defeat(self, ship=None):
        """Distrugge subito il boss (test, giro delle scene e screenshot)."""
        if self.alive:
            self._die(ship)

    def on_bomb(self):
        """Bomba della nave: i laser si spengono e l'attacco in corso si annulla."""
        self._clear_lasers()
        if self.attack is not None and self.attack.kind != "dash":
            self._end_attack()

    # ── fasi e fine ──

    def _enter_phase(self, phase):
        self.phase = phase
        self.state = "shift"
        self.state_until = self.age + SHIFT_TICKS
        self._clear_lasers()
        self._end_attack(cooldown=False)
        self.attack_i = 0
        self.core_open = True
        x, y = self.core.rect.center
        self.world.emit(("boss_phase", x, y, None, {"boss": self.key, "phase": phase}))

    def _die(self, ship=None):
        world = self.world
        self.hp = 0
        self.state = "dying"
        self.result = "killed"
        self.state_until = self.age + DYING_TICKS
        self._clear_lasers()
        self.attack = None
        self.attack_phase = "idle"
        for p in self.parts:
            p.kill()
        world.enemy_bullets.empty()
        world.add_score(self.defn.points)
        x, y = self.core.rect.center
        world.emit(("boss_death", x, y, ship.index if ship is not None else None,
                    {"boss": self.key, "points": self.defn.points}))

    def _escape(self):
        self.state = "escape"
        self.result = "escaped"
        self._clear_lasers()
        self.attack = None
        self.attack_phase = "idle"

    def _clear_lasers(self):
        for laser in self.lasers:
            laser.kill()
        self.lasers = []

    # ── passo ──

    def update(self):
        """Un passo del boss (lo chiama lo StageDirector, dopo le entita')."""
        self.age += 1
        world = self.world
        state = self.state
        if state == "enter":
            self.x -= ENTER_SPEED
            if self.x <= self.home_x:
                self.x = self.home_x
                self.state = "fight"
                self.next_attack = self.age + FIRST_ATTACK_TICKS
        elif state in ("fight", "shift"):
            self.fight_age += 1
            if state == "shift" and self.age >= self.state_until:
                self.state = "fight"
                self.next_attack = self.age + FIRST_ATTACK_TICKS // 2
            if not self.enraged and self.fight_age >= ENRAGE_TICKS:
                self.enraged = True
                x, y = self.core.rect.center
                world.emit(("boss_phase", x, y, None,
                            {"boss": self.key, "phase": self.phase, "enrage": True}))
            if self.fight_age >= TIMEOUT_TICKS:
                self._escape()
            else:
                self._move()
                self._core_cycle()
                if self.state == "fight":
                    self._run_attack()
        elif state == "escape":
            self.x += ENTER_SPEED * 1.5
            if self.x - self.half[0] > SCREEN_WIDTH + 60:
                for p in self.parts:
                    p.kill()
                self.state = "dead"
                world.emit(("boss_death", int(self.x), int(self.y), None,
                            {"boss": self.key, "points": 0, "escaped": True}))
        elif state == "dying":
            k = self.state_until - self.age
            if k % DYING_BLAST_EVERY == 0 and k > 0:
                # Esplosioni a catena sulle parti (solo eventi per gli effetti)
                part = self.parts[(k // DYING_BLAST_EVERY) % len(self.parts)]
                x, y = part.rect.center
                world.emit(("enemy_killed", x, y, None,
                            {"cause": "bomb", "kind": part.kind, "elite": False, "points": 0}))
            if self.age >= self.state_until:
                self.state = "dead"
        for laser in list(self.lasers):
            laser.tick(world.tick)
            if not laser.alive():
                self.lasers.remove(laser)
        if self.state != "dead":
            self._place_parts()

    # ── movimento ──

    def _target_center(self):
        t = self.world.aimed_target(int(self.x), int(self.y))
        if t is None:
            return (60, SCREEN_HEIGHT // 2)
        return t.rect.center

    def _clamp_y(self, y):
        hh = self.half[1]
        if self.frame == "serpent":
            hh = 12
        return max(hh + Y_MARGIN, min(SCREEN_HEIGHT - hh - Y_MARGIN, y))

    def _move(self):
        ph = self.defn.phases[self.phase]
        t = self.fight_age
        boost = 1.3 if self.enraged else 1.0
        if self.dash is not None:
            self._move_dash()
            return
        move = ph.move
        cy = SCREEN_HEIGHT / 2
        if move == "hover":
            ty = cy + ph.amp * math.sin(2 * math.pi * t * boost / ph.period)
            self.y += max(-2.0, min(2.0, ty - self.y))
            self.x += max(-1.0, min(1.0, self.home_x - self.x))
        elif move == "track":
            _tx, ty = self._target_center()
            step = ph.speed * boost
            self.y += max(-step, min(step, ty - self.y))
            self.x += max(-1.0, min(1.0, self.home_x - self.x))
        elif move == "figure8":
            w = 2 * math.pi * t * boost / ph.period
            ty = cy + ph.amp * math.sin(w)
            tx = self.home_x + 40 * math.sin(2 * w)
            self.y += max(-2.5, min(2.5, ty - self.y))
            self.x += max(-2.0, min(2.0, tx - self.x))
        elif move == "orbit":
            ty = cy + ph.amp * math.sin(2 * math.pi * t * boost / ph.period)
            self.y += max(-1.5, min(1.5, ty - self.y))
            self.x += max(-1.0, min(1.0, self.home_x - self.x))
        elif move == "serpent":
            w = 2 * math.pi * t * boost / ph.period
            ty = cy + ph.amp * math.sin(w * 1.7)
            tx = self.home_x + 70 * math.sin(w)
            self.y += max(-3.0, min(3.0, ty - self.y))
            self.x += max(-3.0, min(3.0, tx - self.x))
        else:   # anchor
            self.x += max(-1.0, min(1.0, self.home_x - self.x))
        self.y = self._clamp_y(self.y)

    def _move_dash(self):
        if self.dash == "out":
            self.x -= DASH_SPEED
            self.y += max(-2.0, min(2.0, self.dash_y - self.y))
            if self.x <= DASH_MIN_X:
                self.dash = "back"
        else:
            self.x += DASH_RETURN
            if self.x >= self.home_x:
                self.x = self.home_x
                self.dash = None
                self._end_attack()

    def _core_cycle(self):
        ph = self.defn.phases[self.phase]
        if not ph.core_cycle:
            self.core_open = True
            return
        open_t, closed_t = ph.core_cycle
        self.core_open = (self.fight_age % (open_t + closed_t)) < open_t

    def _place_parts(self):
        x, y = self.x, self.y
        frame = self.frame
        if frame == "serpent":
            self._trail.append((x, y))
            keep = self.defn.segment_gap * (len(self.parts) + 1)
            if len(self._trail) > keep:
                del self._trail[:len(self._trail) - keep]
        for p in self.parts:
            pd = p.pdef
            if pd.segment:
                lag = pd.segment * self.defn.segment_gap
                trail = self._trail
                # segmenti sulla scia della testa (all'ingresso: in fila a destra)
                px, py = trail[-1 - lag] if len(trail) > lag else (x + lag * ENTER_SPEED, y)
            elif pd.orbit_r:
                a = math.radians(pd.orbit_a0 + self.fight_age * (1.4 if self.enraged else 1.0))
                px = x + pd.orbit_r * math.cos(a)
                py = y + pd.orbit_r * math.sin(a)
            else:
                px, py = x + pd.dx, y + pd.dy
            p.fx, p.fy = px, py
            p.rect.center = (round(px), round(py))

    # ── attacchi ──

    def _end_attack(self, cooldown=True):
        a = self.attack
        self.attack = None
        self.attack_phase = "idle"
        if cooldown and a is not None:
            ms = a.cooldown_ms / (self._diff().fire_rate * self.world.director.stage.boss_rate)
            if self.enraged:
                ms *= ENRAGE_COOLDOWN
            self.next_attack = self.age + self._ticks(ms)

    def _run_attack(self):
        if self.attack is None:
            if self.age < self.next_attack:
                return
            attacks = self.defn.phases[self.phase].attacks
            if not attacks:
                return
            self._start_attack(attacks[self.attack_i % len(attacks)])
            self.attack_i += 1
            return
        a = self.attack
        if self.attack_phase == "tele":
            if self.age < self.tele_until:
                return
            self.attack_phase = "exec"
            self.volley = 0
            self.next_volley = self.age
        if self.attack_phase == "beam":
            # la pausa parte quando i raggi si spengono
            if self.world.tick >= self.beam_until:
                self._end_attack()
            return
        if a.kind == "dash":
            if self.dash is None and self.volley == 0:
                self.volley = 1
                self.dash = "out"
            return
        if a.kind == "laser":
            self.attack_phase = "beam"
            self.beam_until = max((l.off_tick for l in self.lasers), default=self.world.tick)
            return
        if self.age >= self.next_volley:
            self._fire(a, self.volley)
            self.volley += 1
            gap = a.gap * (ENRAGE_GAP if self.enraged else 1.0)
            self.next_volley = self.age + max(1, int(gap))
            volleys = 1 if a.kind == "minions" else a.volleys
            if self.volley >= volleys:
                self._end_attack()

    def _start_attack(self, a):
        world = self.world
        self.attack = a
        self.attack_phase = "tele"
        tele = telegraph_ticks(a.telegraph_ms, self._diff().telegraph)
        self.tele_until = self.age + tele
        tx, ty = self._target_center()
        self.aim = (tx, ty)
        emit = world.emit
        if a.kind == "laser":
            x_right = min(g.rect.left for g in self.guns)
            on = world.tick + tele
            off = on + self._ticks(a.beam_ms)
            for k in range(a.count):
                # primo raggio sulla nave, poi alternati sopra e sotto
                off_y = ((k + 1) // 2) * a.spacing * (1 if k % 2 else -1)
                y = max(BOSS_LASER_H, min(SCREEN_HEIGHT - BOSS_LASER_H, ty + off_y))
                laser = BossLaser(x_right, y, on, off)
                self.lasers.append(laser)
                world.boss_hazards.add(laser)
                emit(("telegraph_start", x_right, int(y), None,
                      {"kind": "boss_laser", "tx": 0, "ty": int(y), "ticks": tele}))
        elif a.kind == "dash":
            self.dash_y = float(self._clamp_y(ty))
            emit(("telegraph_start", self.hull.rect.left, int(self.dash_y), None,
                  {"kind": self.hull.kind, "tx": 0, "ty": int(self.dash_y), "ticks": tele}))
        elif a.kind in ("aimed", "fan"):
            for g in self._guns_for(a):
                gx, gy = g.rect.midleft
                if a.kind == "aimed" or a.aimed:
                    emit(("telegraph_start", gx, gy, None,
                          {"kind": g.kind, "tx": tx, "ty": ty, "ticks": tele}))
                else:
                    emit(("telegraph_start", gx, gy, None,
                          {"kind": g.kind, "tx": max(0, gx - 90), "ty": gy, "ticks": tele}))
        else:
            # spiral, rain, minions: lampeggio delle parti (telegraphing) e
            # un segnale dal punto debole
            cx, cy = self.core.rect.center
            emit(("telegraph_start", cx, cy, None,
                  {"kind": self.core.kind, "tx": cx - 40, "ty": cy, "ticks": tele}))

    def _guns_for(self, a):
        """Cannoni che sparano l'attacco `a` (uno ogni `a.stride`)."""
        return self.guns[::max(1, a.stride)]

    def _bullet_speed(self, a):
        s = self.world.director.bullet_speed * a.speed * (ENRAGE_SPEED if self.enraged else 1.0)
        return min(SPEED_CAP, s)

    def _fire(self, a, k):
        world = self.world
        speed = self._bullet_speed(a)
        fire = world.enemy_fire
        kind = a.kind
        if kind == "aimed":
            tx, ty = self._target_center()
            spread = max(AIMED_SPREAD_MIN, a.arc / max(1, a.count - 1)) if a.count > 1 else 0
            for g in self._guns_for(a):
                gx, gy = g.rect.midleft
                base = math.degrees(math.atan2(ty - gy, tx - gx))
                for j in range(a.count):
                    off = (j - (a.count - 1) / 2) * spread
                    fire(gx, gy, base + off, speed=speed, variant="boss")
        elif kind == "fan":
            for g in self._guns_for(a):
                gx, gy = g.rect.midleft
                if a.aimed:
                    tx, ty = self._target_center()
                    base = math.degrees(math.atan2(ty - gy, tx - gx))
                else:
                    base = 180.0
                base += a.spin * k
                step = a.arc / max(1, a.count - 1)
                for j in range(a.count):
                    fire(gx, gy, base - a.arc / 2 + j * step, speed=speed, variant="boss")
        elif kind == "spiral":
            cx, cy = self.core.rect.center
            for j in range(a.count):
                fire(cx, cy, 180.0 + a.spin * k + j * 360.0 / a.count, speed=speed,
                     variant="boss")
        elif kind == "rain":
            rng = world.rng
            for _ in range(a.count):
                x = rng.randint(40, SCREEN_WIDTH - 140)
                fire(x, 2, 90.0 + rng.uniform(-14.0, 14.0), speed=speed * 0.8, variant="boss")
        elif kind == "minions":
            minions = sum(1 for e in world.enemies if e.boss is None)
            if minions >= MINION_CAP:
                return
            cy = int(self.y)
            form = a.formation
            half = int(math.ceil(patterns.formation_height(form, a.count)))
            cy = max(patterns.Y_MARGIN + half, min(SCREEN_HEIGHT - patterns.Y_MARGIN - half, cy))
            x = self.hull.rect.left - 10
            if form == "pincer":
                x = None    # dai bordi, come nell'Endless
            for slot in patterns.formation(form, a.count, cy):
                world.director.queue_enemy(slot.delay, a.minion, slot.y, slot.side, False, x)
