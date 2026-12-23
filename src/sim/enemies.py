"""Archetipi dei nemici dell'Endless: dati e comportamenti.

Sei archetipi (hitbox in src/dims.py, sprite `<kind>` e `<kind>:elite`
nell'atlas):

| kind | HP | punti | costo | movimento | fuoco |
|---|---|---|---|---|---|
| drone | 1 | 100 | 1 | rettilineo, in formazione | nessuno |
| weaver | 1 | 150 | 2 | sinusoide | colpo dritto |
| diver | 1 | 150 | 2 | diagonale, rimbalza sui bordi (attraversa le corsie) | nessuno |
| charger | 2 | 200 | 3 | entra seguendo la quota (ogni Charger in una corsia sua), sosta, telegraph 0.5 s, carica | nessuno |
| gunner | 3 | 300 | 4 | entra, sosta al 75% della larghezza (accanto agli altri Gunner della corsia), poi esce | mirato, telegrafato 0.5 s |
| bulwark | 6 | 500 | 7 | lento | ventaglio da 3; drop garantito |

Elite (`elite=True`): HP x2, fuoco x1/0.7 piu' rapido, variante `:elite`;
il Gunner elite spara tre colpi mirati a ventaglio e un colpo in piu', il
Bulwark elite un ventaglio da 5;
quota decisa dal director (rank, difficolta').

Tempo: `update(dt, now)` riceve i ms virtuali del tick; i telegraph e le
soste si contano in passi (`age`). Il caso (quota, primo colpo) arriva
dall'RNG del World al momento dello spawn. Il nemico chiede al World di
sparare (`World.enemy_fire`, che applica il tetto dei proiettili) e chi
mirare (`World.aimed_target`), e gli segnala i telegraph
(evento `telegraph_start`). Danni e uccisioni sono del World
(`World.damage_enemy`).
"""

import math
from collections import namedtuple

import pygame
from src.sim.sprites import SimSprite

from settings import SCREEN_WIDTH, SCREEN_HEIGHT, FPS
from src.dims import ENEMY

MS_PER_FRAME = 1000.0 / FPS

# Parametri di un archetipo. Velocita' in px per passo a rank 1; ritardi di
# fuoco in ms a Normal e rank 1; hold_x come frazione della larghezza
Archetype = namedtuple(
    "Archetype",
    "hp points cost speed fire_ms telegraph_ms guaranteed_drop",
)

ARCHETYPES = {
    "drone": Archetype(hp=1, points=100, cost=1, speed=1.7, fire_ms=0,
                       telegraph_ms=0, guaranteed_drop=False),
    "weaver": Archetype(hp=1, points=150, cost=2, speed=1.2, fire_ms=2000,
                        telegraph_ms=0, guaranteed_drop=False),
    "diver": Archetype(hp=1, points=150, cost=2, speed=2.0, fire_ms=0,
                       telegraph_ms=0, guaranteed_drop=False),
    "charger": Archetype(hp=2, points=200, cost=3, speed=1.5, fire_ms=0,
                         telegraph_ms=500, guaranteed_drop=False),
    "gunner": Archetype(hp=3, points=300, cost=4, speed=1.4, fire_ms=1500,
                        telegraph_ms=500, guaranteed_drop=False),
    "bulwark": Archetype(hp=6, points=500, cost=7, speed=0.55, fire_ms=2200,
                         telegraph_ms=0, guaranteed_drop=True),
}
KINDS = tuple(ARCHETYPES)

ELITE_HP_MULT = 2
ELITE_FIRE_MULT = 0.7          # i ritardi di fuoco dell'elite si moltiplicano per 0.7

# Comportamenti
WEAVER_AMPLITUDE = 26          # px
WEAVER_PERIOD = 140            # passi per un'oscillazione completa
DIVER_VY = 1.2                 # px per passo in verticale
DIVER_MARGIN = 10              # rimbalzo a questa distanza dai bordi
CHARGER_HOLD_X = 0.72          # frazione della larghezza dove si ferma
CHARGER_TRACK = 1.0            # px per passo con cui segue la quota della nave
CHARGER_AIM_TICKS = 20         # sosta seguendo la quota prima del telegraph
CHARGER_CHARGE_SPEED = 5.0     # px per passo durante la carica
CHARGER_LANE_GAP = 2           # px liberi in verticale tra due Charger
CHARGER_YIELD = 2.0            # px per passo con cui chi arriva dopo lascia la corsia
CHARGER_WAIT_TICKS = 40        # attesa massima di una corsia libera prima di mirare
GUNNER_HOLD_X = 0.75           # sosta al 75% della larghezza
GUNNER_SHOTS = 3               # colpi prima di andarsene (elite: +1)
GUNNER_LEAVE_SPEED = 1.0
GUNNER_HOLD_STEP = 28          # px tra due Gunner in sosta sulla stessa quota
GUNNER_HOLD_SLOTS = 4          # spostamenti massimi a sinistra (fino a ~57% della larghezza)
BULWARK_FAN = (-15, 0, 15)     # gradi attorno a 180
BULWARK_FAN_ELITE = (-26, -13, 0, 13, 26)
GUNNER_SPREAD_ELITE = (-10, 0, 10)   # colpo mirato dell'elite: tre a ventaglio

# Tetti di velocita' (tempo di reazione >= 0.5 s): una minaccia non percorre
# piu' di REACTION_DIST px in 0.5 s. La carica del Charger ha il suo tetto
# perche' e' preceduta dal telegraph
REACTION_DIST = 120
SPEED_CAP = REACTION_DIST / (0.5 * FPS)        # 4.0 px per passo
CHARGE_SPEED_CAP = 6.0
MIN_TELEGRAPH_TICKS = int(math.ceil(500 / MS_PER_FRAME))   # 30 passi = 0.5 s


def telegraph_ticks(ms, mult=1.0):
    """Passi di un telegraph: mai sotto 0.5 s."""
    return max(MIN_TELEGRAPH_TICKS, int(math.ceil(ms * mult / MS_PER_FRAME)))


class Enemy(SimSprite):
    """Nemico di un archetipo; vedi la docstring del modulo.

    Args:
        world: il World (fuoco, bersaglio, eventi)
        kind: archetipo (chiave di ARCHETYPES)
        y: quota del centro allo spawn
        now: ms virtuali dello spawn
        rng: RNG del World (ritardo del primo colpo)
        elite: modificatore elite
        side: +1/-1 (Diver: verso iniziale in verticale)
        speed_mult: moltiplicatore di velocita' del rank (tetto SPEED_CAP)
        fire_mult: moltiplicatore di cadenza (rank x difficolta')
        hp_mult: moltiplicatore dei punti vita (stage della campagna, 1 nell'Endless)
        telegraph_mult: moltiplicatore dei telegraph (difficolta')
        x: ascissa del centro (default: appena fuori dal bordo destro)
    """

    # Un nemico normale non e' la parte di un boss (src/sim/boss.py BossPart):
    # World.damage_enemy delega al boss solo se e' valorizzato
    boss = None

    def __init__(self, world, kind, y, now, rng, elite=False, side=1,
                 speed_mult=1.0, fire_mult=1.0, telegraph_mult=1.0, x=None,
                 hp_mult=1.0):
        super().__init__()
        spec = ARCHETYPES[kind]
        self.world = world
        self.kind = kind
        self.elite = elite
        self.variant = "elite" if elite else None
        self.points = spec.points
        self.max_hp = max(1, int(spec.hp * hp_mult + 0.5)) * (ELITE_HP_MULT if elite else 1)
        self.hp = self.max_hp
        self.guaranteed_drop = spec.guaranteed_drop
        w, h = ENEMY[kind]
        self.rect = pygame.Rect(0, 0, w, h)
        self.fx = float(SCREEN_WIDTH + w // 2 + 2 if x is None else x)
        self.fy = float(y)
        self.rect.center = (round(self.fx), round(self.fy))
        self.speed = min(SPEED_CAP, spec.speed * speed_mult)
        self.side = 1 if side >= 0 else -1
        self.age = 0
        self.state = "enter"
        self.state_until = 0              # age a cui finisce sosta/telegraph
        # Telegraph in corso (letti dal renderer): fine (age) e punto mirato
        self.telegraph_until = -1
        self.aim_point = None
        # Ultimo tick del World in cui ha preso un colpo (lampo, solo estetico)
        self.hit_tick = -100

        fire_ms = spec.fire_ms
        if fire_ms:
            if elite:
                fire_ms *= ELITE_FIRE_MULT
            self.fire_delay = fire_ms / fire_mult
            # Primo colpo sfalsato: niente muri di proiettili simultanei
            self.next_fire = now + rng.randint(400, 1200)
        else:
            self.fire_delay = 0
            self.next_fire = 0
        self.telegraph = telegraph_ticks(spec.telegraph_ms, telegraph_mult) if spec.telegraph_ms else 0
        self.shots_left = GUNNER_SHOTS + (1 if elite else 0)

        # Comportamento dell'archetipo
        self._behave = getattr(self, "_" + kind)
        if kind == "weaver":
            margin = WEAVER_AMPLITUDE + h // 2 + 2
            self.y0 = max(margin, min(SCREEN_HEIGHT - margin, self.fy))
            self.fy = self.y0
            self.rect.centery = round(self.fy)
        elif kind == "charger":
            self._yield_side = 0          # verso in cui sta lasciando la corsia
            self.hold_x = SCREEN_WIDTH * CHARGER_HOLD_X
            self.charge_speed = min(CHARGE_SPEED_CAP, CHARGER_CHARGE_SPEED * speed_mult)
        elif kind == "gunner":
            self.hold_x = SCREEN_WIDTH * GUNNER_HOLD_X

    # ── utilita' ──

    @property
    def telegraphing(self):
        return self.age < self.telegraph_until

    def _place(self):
        self.rect.center = (round(self.fx), round(self.fy))

    def _on_screen(self):
        return self.rect.right <= SCREEN_WIDTH and self.rect.left >= 0

    def _start_telegraph(self, tx, ty):
        self.telegraph_until = self.age + self.telegraph
        self.aim_point = (tx, ty)
        cx, cy = self.rect.center
        self.world.emit(('telegraph_start', cx, cy, None,
                         {'kind': self.kind, 'tx': tx, 'ty': ty, 'ticks': self.telegraph}))

    def _target_y(self):
        target = self.world.aimed_target(self.rect.centerx, self.rect.centery)
        return self.fy if target is None else target.rect.centery

    # ── comportamenti ──

    def _drone(self, dt, now):
        self.fx -= self.speed * dt

    def _weaver(self, dt, now):
        self.fx -= self.speed * dt
        self.fy = self.y0 + WEAVER_AMPLITUDE * math.sin(self.age * (2 * math.pi / WEAVER_PERIOD))
        if self.fire_delay and now >= self.next_fire and self._on_screen():
            self.next_fire = now + self.fire_delay
            self.world.enemy_fire(self.rect.left, self.rect.centery, 180.0)

    def _diver(self, dt, now):
        self.fx -= self.speed * dt
        self.fy += DIVER_VY * self.side * dt
        half = self.rect.height / 2
        if self.fy - half < DIVER_MARGIN:
            self.fy = DIVER_MARGIN + half
            self.side = 1
        elif self.fy + half > SCREEN_HEIGHT - DIVER_MARGIN:
            self.fy = SCREEN_HEIGHT - DIVER_MARGIN - half
            self.side = -1

    def _lane_rivals(self):
        """Quote degli altri Charger da cui tenersi lontano: (tutte, con precedenza).

        Ha la precedenza chi e' entrato prima (ordine del gruppo) o ha gia'
        agganciato la quota. Un Charger che carica ed e' gia' passato oltre
        non conta piu'.
        """
        rivals = []
        senior = []
        older = True
        locked = self.state in ("telegraph", "charge")
        for e in self.world.enemies:
            if e is self:
                older = False
            elif e.kind == "charger" and e.boss is None:
                state = e.state
                if state == "charge" and e.rect.right < self.rect.left:
                    continue
                rivals.append(e.fy)
                if (older and not locked) or state in ("telegraph", "charge"):
                    senior.append(e.fy)
        return rivals, senior

    def _track(self, dt):
        """Segue la quota della nave senza entrare nella corsia di un altro Charger.

        Due Charger che inseguono la stessa nave finivano uno sopra l'altro e
        sembravano uno solo: ora tra i due restano sempre CHARGER_LANE_GAP px,
        chi e' dietro si affianca. Se due sono gia' sulla stessa corsia
        (entrati alla stessa quota) si sposta chi e' arrivato dopo. Ritorna
        True se la corsia e' libera. Deterministico, senza RNG.
        """
        fy = self.fy
        half = self.rect.height / 2
        lo, hi = half, SCREEN_HEIGHT - half
        gap = self.rect.height + CHARGER_LANE_GAP
        rivals, senior = self._lane_rivals()

        blocking = [y for y in senior if abs(y - fy) < gap]
        if blocking:
            side = self._yield_side
            if side == 0:
                # Dal lato in cui si trova gia'; a pari quota verso il centro
                y = min(blocking, key=lambda v: abs(v - fy))
                side = 1 if fy > y or (fy == y and fy < SCREEN_HEIGHT / 2) else -1
            target = fy + side * CHARGER_YIELD * dt
            if target < lo or target > hi or any(
                    abs(y - fy) >= gap > abs(y - target) for y in senior):
                side = -side        # bordo o altra corsia occupata: dall'altra parte
                target = fy + side * CHARGER_YIELD * dt
            self._yield_side = side
            self.fy = max(lo, min(hi, target))
            return False

        self._yield_side = 0
        dy = max(lo, min(hi, self._target_y())) - fy
        step = CHARGER_TRACK * dt
        dy = max(-step, min(step, dy))
        target = fy + dy
        for y in rivals:
            # Mai piu' vicino di `gap` a un altro (chi e' gia' piu' vicino
            # senza precedenza aspetta che l'altro si sposti)
            if abs(y - target) < gap and abs(y - target) < abs(y - fy):
                return True
        self.fy = target
        return True

    def _charger(self, dt, now):
        state = self.state
        if state == "enter":
            self.fx -= self.speed * dt
            self._track(dt)
            if self.fx <= self.hold_x:
                self.state = "aim"
                self.state_until = self.age + CHARGER_AIM_TICKS
        elif state == "aim":
            free = self._track(dt)
            if self.age >= self.state_until and (
                    free or self.age >= self.state_until + CHARGER_WAIT_TICKS):
                # Quota agganciata: telegraph lungo la corsia, poi carica
                self.state = "telegraph"
                self._start_telegraph(0, self.rect.centery)
        elif state == "telegraph":
            if not self.telegraphing:
                self.state = "charge"
        else:
            self.fx -= self.charge_speed * dt

    def _gunner_hold_x(self):
        """Ascissa di sosta libera: piu' a sinistra se il posto e' occupato.

        Due Gunner sulla stessa quota (formazione column, o ondate diverse)
        si fermerebbero uno sopra l'altro e sembrerebbero uno solo: chi
        arriva dopo si ferma accanto, GUNNER_HOLD_STEP px piu' a sinistra,
        al massimo GUNNER_HOLD_SLOTS volte. Deterministico (ordine del gruppo).
        """
        w, h = self.rect.size
        cy = self.fy
        x = SCREEN_WIDTH * GUNNER_HOLD_X
        others = [e for e in self.world.enemies
                  if e is not self and e.kind == "gunner" and e.state == "hold"
                  and abs(e.fy - cy) < h]
        for _ in range(GUNNER_HOLD_SLOTS):
            if not any(abs(e.fx - x) < w for e in others):
                break
            x -= GUNNER_HOLD_STEP
        return x

    def _gunner(self, dt, now):
        state = self.state
        if state == "enter":
            self.fx -= self.speed * dt
            if self.fx <= self.hold_x:
                hold = self._gunner_hold_x()
                if self.fx <= hold:
                    self.fx = hold
                    self.state = "hold"
                else:
                    # Posto occupato: prosegue fino a quello libero
                    self.hold_x = hold
        elif state == "hold":
            if self.telegraph_until >= 0 and self.aim_point is not None and not self.telegraphing:
                # Fine del telegraph: colpo sulla mira agganciata
                tx, ty = self.aim_point
                x, y = self.rect.left, self.rect.centery
                angle = math.degrees(math.atan2(ty - y, tx - x))
                for a in (GUNNER_SPREAD_ELITE if self.elite else (0,)):
                    self.world.enemy_fire(x, y, angle + a)
                self.aim_point = None
                self.shots_left -= 1
                self.next_fire = now + self.fire_delay
                if self.shots_left <= 0:
                    self.state = "leave"
            elif self.aim_point is None and now >= self.next_fire:
                target = self.world.aimed_target(self.rect.left, self.rect.centery)
                if target is not None:
                    self._start_telegraph(*target.rect.center)
        else:
            self.fx -= GUNNER_LEAVE_SPEED * dt

    def _bulwark(self, dt, now):
        self.fx -= self.speed * dt
        if now >= self.next_fire and self._on_screen():
            self.next_fire = now + self.fire_delay
            x, y = self.rect.left, self.rect.centery
            for a in (BULWARK_FAN_ELITE if self.elite else BULWARK_FAN):
                self.world.enemy_fire(x, y, 180.0 + a)

    def update(self, dt: float, now: int):
        self.age += 1
        self._behave(dt, now)
        self._place()
        r = self.rect
        if r.right < 0 or r.bottom < -40 or r.top > SCREEN_HEIGHT + 40:
            self.kill()
