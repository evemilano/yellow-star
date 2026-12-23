"""Vista del World: dallo stato e dagli eventi della simulazione al frame.

`WorldView` e' il renderer unico di Game e di GameEnv(render=True):
- `items(world)` traduce le entita' (rect, kind, variant) nel contratto del
  Renderer, scegliendo gli sprite dell'atlas (tier della nave, varianti AI e
  hit-flash) o i segnaposto della palette;
- `on_events(events, tick)` ascolta gli eventi del passo (src/sim/world.py):
  esplosioni (effetti del renderer, non piu' sprite della simulazione),
  particelle, shake, flash e telegraph;
- `step(world)` avanza effetti e sfondo di un passo di simulazione: con la
  pausa e l'hit-stop non viene chiamato e tutto resta fermo;
- `draw(target, world, overlay)` disegna sfondo, entita', scudi e campi,
  particelle, bloom e HUD (in `overlay`; l'HUD e' src/ui/hud.py).

Lo sfondo e' il gestore dei 7 biomi neon (src/parallax.py): in rotazione col
timer di ripiego, oppure fisso (`biome=`); segue l'evento `biome_change`
quando la simulazione lo emette (`on_biome_change`, `set_biome`).

Telegraph: `telegraph_start` apre una linea tratteggiata animata dal nemico
al bersaglio (piu' il lampeggio del nemico in `items`), disegnata come
primitiva del view: resta visibile con le particelle spente.

Lampeggi: un nemico o un boss in telegraph accende solo il contorno
(`<kind>_charge` sopra lo sprite), a 3 Hz, fisso con `reduced_flashes`; il
nucleo dei boss resta sempre leggibile.

Bomba e boss: la bomba e' un'onda che attraversa lo schermo e i bersagli
esplodono quando li raggiunge (nella simulazione sono gia' morti: fino ad
allora resta il loro fantasma); i boss hanno scintille sui colpi (grigie se
assorbiti), onda e rottami al cambio di fase e una morte in tre tempi. Lo
scafo si rovina con la vita (`boss_damage_stage`, varianti `d1`/`d2`
dell'atlas) e dalle ferite escono fumo e, senza flash ridotti, scintille.

Morte dei nemici: `_burst_target` rompe il bersaglio nei suoi pezzi
(src/gfx/shards.py, `Fx.shatter`), con scintille, scoppi secondari e spinta
diversi per tipo e causa; gli asteroidi danno roccia e polvere, senza fuoco.
Esplosioni e frammenti stanno sotto navi, missili e proiettili.

Effetti, sfondo e particelle hanno RNG propri (Fx, biomi): accenderli o
spegnerli non cambia la simulazione. Niente allocazioni per frame: scudo,
campo della bomba, velo del game over e icone sono pre-renderizzati, la nave
AI usa la variante `ai` dell'atlas invece di una tinta calcolata.
"""

import math

import pygame

from src import palette as pal
from src.gfx import LOGICAL_SIZE
from src.gfx.atlas import default_atlas
from src.gfx.bitmap_font import BitmapFont
from src.gfx import shards
from src.gfx.contrast import PlayfieldContrast, Underlay
from src.gfx.fx import Fx
from src.gfx.renderer import Renderer

C = pal.COLORS

SCROLL_SPEED = 1.5         # px per passo del primo piano dello sfondo
EXPLOSION_TICKS = 30        # durata di explosion_m (10 frame a 20 fps)
# Esplosione per taglia del bersaglio: kind -> sprite; animazione: sprite ->
# (passi per frame, numero di frame)
EXPLOSION_FOR = {
    "drone": "explosion_s", "weaver": "explosion_s", "diver": "explosion_s",
    "charger": "explosion_m", "gunner": "explosion_m", "bulwark": "explosion_l",
    "asteroid_s": "dust_s", "asteroid_m": "dust_m", "asteroid_l": "dust_m",
}
EXPLOSION_ANIM = {"dust_s": (3, 8), "dust_m": (3, 10),
                  "explosion_s": (3, 8), "explosion_m": (3, 10), "explosion_l": (4, 14)}
EXPLOSION_MAX_TICKS = max(f * n for f, n in EXPLOSION_ANIM.values())
ENEMY_HIT_FLASH_TICKS = 4   # lampo di un nemico o asteroide colpito e vivo
HIT_FLASH_TICKS = 8         # variante 'flash' della nave dopo un colpo
# Contorno di carica (telegraph): 10 passi acceso e 10 spento = 3 Hz
CHARGE_BLINK_TICKS = 10
# Onda della bomba: px per passo e ritardo massimo dell'esplosione
BOMB_WAVE_SPEED = 40
BOMB_WAVE_LIFE = 17
BOMB_DELAY_MAX = 12
# Spinta sui frammenti (px a passo) per causa: colpi e missili arrivano da
# sinistra, lo speronamento anche; la bomba spinge in fuori dal suo centro
SHARD_PUSH = {"bullet": 0.5, "missile": 1.3, "ram": 1.1}
SHARD_PUSH_BOMB = 1.6
SHARD_SHARE_BOMB = 0.5      # la bomba uccide a decine: meta' dei pezzi
# Tassello del laser dei boss (assets_src/projectiles.py)
LASER_TILE = 64
# Agonia di un boss: negli ultimi passi il contorno resta acceso
BOSS_GLOW_TICKS = 40
# Danni visibili dei boss: frazioni di vita a cui lo scafo passa a `d1` e `d2`.
# Terzi della barra (e soglie di fase di GLACIER e SKYHOLD); l'Eclipse cambia
# gia' aspetto a 0.66 e 0.33 con le fasi, quindi i danni cadono a meta' delle
# prime due e il giocatore vede cinque aspetti in fila
DAMAGE_STEPS = (0.66, 0.33)
DAMAGE_STEPS_FOR = {"eclipse": (0.83, 0.5)}
# Per stadio (0-2): passi tra due sbuffi di fumo e tra due spruzzi di
# scintille, su tutto il boss (il costo non cresce con le parti)
SMOKE_EVERY = (0, 5, 2)
SPARKS_EVERY = (0, 50, 18)
SMOKE_WISP = 24              # passi di fumo di fila dalla stessa ferita
SHIELD_RADIUS = 16
FIELD_RADIUS = 40

# Telegraph (linea del view, non particelle): tratti di TELEGRAPH_DASH px
# ogni TELEGRAPH_PERIOD, che avanzano di TELEGRAPH_SPEED px a passo verso il
# bersaglio; la linea parte a TELEGRAPH_GAP px dal nemico; dall'ultimo terzo
# (TELEGRAPH_HOT) lampeggia piu' chiara; mirino di TELEGRAPH_RETICLE px.
TELEGRAPH_DASH = 4
TELEGRAPH_PERIOD = 8
TELEGRAPH_SPEED = 1
TELEGRAPH_GAP = 8
TELEGRAPH_HOT = 0.66
TELEGRAPH_RETICLE = 9


def boss_damage_stage(boss):
    """Stadio di danno di un boss (0 intatto, 1, 2) dalla sola frazione di
    vita; in agonia vale l'ultimo."""
    hp_max = getattr(boss, "hp_max", 0)
    if hp_max <= 0:
        return 0
    left = boss.hp / hp_max
    steps = DAMAGE_STEPS_FOR.get(getattr(boss, "frame", None), DAMAGE_STEPS)
    return sum(left <= t for t in steps)


def part_damage_stage(part, stage):
    """Stadio di una parte: i segmenti pari del serpent restano indietro di
    uno, cosi' il corpo non e' una fila di ferite uguali."""
    if stage and getattr(part.pdef, "segment", 0) % 2 == 0 and part.role == "turret":
        return stage - 1
    return stage


class Telegraph:
    """Un telegraph in corso (evento `telegraph_start`), in tick del view."""

    __slots__ = ("x", "y", "tx", "ty", "start", "ticks", "end", "kind")

    def __init__(self, x, y, tx, ty, start, ticks, kind=None):
        self.x, self.y, self.tx, self.ty = x, y, tx, ty
        self.start, self.ticks, self.end = start, ticks, start + ticks
        self.kind = kind


# Colori HUD per categoria di potenziamento
POWERUP_COLORS = {
    "engine": C["gr3"],
    "weapon": C["or3"],
    "shield": C["bl3"],
    "bomb": C["vi3"],
    "missile": C["or3"],
}


# Pod della nave: scostamento dal centro (dx, +-dy) e livello dell'arma da
# cui compaiono (stesse quote delle ali in src/upgrades.py WEAPON_SHOTS)
POD_SPOTS = ((-2, 18, 6), (-10, 26, 10))


class WorldView:
    """Renderer, effetti e HUD di un World (vedi docstring del modulo)."""

    def __init__(self, atlas=None, bloom=True, shake=True, flash=True,
                 particles=True, background=True, seed=0, biome=None):
        self.atlas = atlas or default_atlas()
        self.renderer = Renderer(self.atlas, bloom=bloom)
        self.reduced_flashes = False   # opzione "Reduced flashes" (App)
        self.fx = Fx(seed)
        self.fx.shake_enabled = shake
        self.fx.flash_enabled = flash
        self.fx.debris = shards.install(self.atlas)
        self.particles = particles
        # Sfondo: biomi in rotazione (biome=None) o fisso su un bioma
        self.background = None
        if background:
            from src.parallax import BiomeBackground
            self.background = BiomeBackground(seed, biome=biome)
        self._contrast = None          # opzione "High contrast" (src/gfx/contrast.py)
        self._underlay = Underlay()
        self.small = BitmapFont(self.atlas, "small")
        self.big = BitmapFont(self.atlas, "display")
        self.ship_kinds = {t: (f"ship_t{t}" if f"ship_t{t}" in self.atlas else "ship_t1")
                           for t in range(1, 7)}
        self._life = self.atlas.get("hud_life").frames[0]
        self._life_ai = self.atlas.get("hud_life", "ai").frames[0]
        self._shield_rings = [self._ring(SHIELD_RADIUS, C["bl3"], 70 + 45 * i) for i in range(4)]
        self._field = self._ring(FIELD_RADIUS, C["vi3"], 110, fill_alpha=26)
        self.veil = pygame.Surface(LOGICAL_SIZE, pygame.SRCALPHA)
        self.veil.fill((0, 0, 0, 150))
        self._looks = {}         # (kind, fase, stadio, tono) -> variante del boss
        self.reset()

    @property
    def bloom(self):
        return self.renderer.bloom.enabled

    @bloom.setter
    def bloom(self, value):
        self.renderer.bloom.enabled = bool(value)

    @property
    def high_contrast(self):
        return self.renderer.outlines is not None

    @high_contrast.setter
    def high_contrast(self, value):
        if value and self._contrast is None:
            self._contrast = PlayfieldContrast(self.atlas)
        self.renderer.outlines = self._contrast.outlines if value else None

    @staticmethod
    def _ring(radius, rgb, alpha, fill_alpha=0):
        size = radius * 2 + 4
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        if fill_alpha:
            pygame.draw.circle(s, (*rgb, fill_alpha), (c, c), radius)
        pygame.draw.circle(s, (*rgb, alpha), (c, c), radius, 1)
        pygame.draw.circle(s, (*rgb, alpha // 3), (c, c), radius - 2, 1)
        return s

    def reset(self, biome=None):
        """Nuova partita: niente esplosioni, particelle, shake o flash.
        `biome`: sfondo fisso dello stage (campagna)."""
        self.explosions = []     # [x, y, tick di inizio, sprite]
        self.hit_flash = {}      # indice nave -> tick di fine
        self.telegraphs = []     # Telegraph attivi (evento telegraph_start)
        self.scroll = 0.0
        self.tick = 0
        self.ghosts = []         # vittime della bomba: [kind, rect, variante, fine]
        self.blasts = []         # scoppi in ritardo: [tick, x, y, kind, elite, spinta]
        self.boss_hits = {}      # parte del boss -> tick dell'ultimo colpo valido
        self.dying = None        # boss in agonia (rect dello scafo)
        self._damage = (None, 0)  # (boss, stadio di danno) dell'ultimo passo
        self._world = None
        self.fx.clear()
        if self.background is not None:
            self.background.restart(biome)

    # ── eventi ──

    def on_events(self, events, tick):
        """Effetti degli eventi di un passo (lista World.events)."""
        fx = self.fx
        parts = self.particles
        bomb = next(((e[1], e[2]) for e in events if e[0] == 'bomb_used'), None)
        for etype, x, y, ship, data in events:
            if etype == 'enemy_killed':
                cause = data['cause']
                if data['kind'].startswith("boss_"):
                    self._boss_blast(x, y, tick)
                    continue
                if bomb is not None and cause == 'bomb':
                    self._bomb_victim(bomb, x, y, tick, data['kind'], data['kind'],
                                      "elite" if data['elite'] else None)
                    continue
                self._burst_target(x, y, tick, data['kind'], data['elite'], cause)
            elif etype == 'asteroid_destroyed':
                if bomb is not None and data.get('cause') == 'bomb':
                    self._bomb_victim(bomb, x, y, tick, data['kind'], f"{data['kind']}0",
                                      None)
                    continue
                self._burst_target(x, y, tick, data['kind'], False, data.get('cause'))
            elif etype == 'asteroid_hit':
                if parts:
                    fx.burst(x, y, 4, ramp="vi", speed=(0.4, 1.4), life=(6, 12))
            elif etype == 'shot_fired':
                # Lampo di bocca piu' ricco col tier dell'arma
                tier = data['tier']
                if parts and tier >= 2:
                    fx.burst(x + 3, y, tier, ramp="ye", speed=(0.3, 0.6 + 0.25 * tier),
                             life=(3, 5 + tier))
            elif etype == 'missile_fired':
                if parts:
                    fx.burst(x, y, 8, ramp="or", speed=(0.4, 1.6), life=(6, 14))
            elif etype == 'bomb_used':
                fx.shake(0.7)
                fx.flash("vi4", frames=8, strength=0.25)
                if parts:
                    fx.ring(x, y, "vi", speed=BOMB_WAVE_SPEED, life=BOMB_WAVE_LIFE, width=5)
                    fx.ring(x, y, "cy", speed=BOMB_WAVE_SPEED * 0.8, life=BOMB_WAVE_LIFE - 3,
                            width=2, hot=3)
                    fx.burst(x, y, 40, ramp="vi", speed=(2.0, 6.0), life=(14, 26), size=2)
            elif etype == 'shield_hit':
                self.hit_flash[ship] = tick + HIT_FLASH_TICKS // 2
                fx.shake(0.2)
                if parts:
                    fx.burst(x, y, 10, ramp="bl", speed=(0.8, 2.2))
            elif etype == 'shield_break':
                self.hit_flash[ship] = tick + HIT_FLASH_TICKS
                fx.shake(0.35)
                fx.flash("bl3", frames=6, strength=0.3)
                if parts:
                    fx.burst(x, y, 26, ramp="bl", speed=(1.2, 3.4), life=(12, 22))
            elif etype == 'ship_hit':
                self.hit_flash[ship] = tick + HIT_FLASH_TICKS
                fx.shake(0.6)
                fx.flash("rd3", frames=8, strength=0.45)
                if parts:
                    fx.burst(x, y, 22, ramp="cy" if ship == 0 else "gr", speed=(0.8, 3.0))
            elif etype == 'telegraph_start':
                # Linea del telegraph: primitiva del view, indipendente dalle
                # particelle (sempre visibile, anche con particles=False)
                self.telegraphs.append(Telegraph(x, y, data['tx'], data['ty'], tick,
                                                 max(1, data['ticks']), data.get('kind')))
            elif etype == 'enemy_hit':
                if parts:
                    fx.burst(x, y, 3, ramp="ye", speed=(0.3, 1.0), life=(4, 8))
            elif etype == 'extra_life':
                fx.flash("gr3", frames=8, strength=0.25)
                if parts:
                    fx.burst(x, y, 20, ramp="gr", speed=(0.6, 2.2), life=(10, 20))
            elif etype == 'weapon_down':
                if parts:
                    fx.burst(x, y, 10, ramp="or", speed=(0.4, 1.4), life=(8, 14))
            elif etype == 'hazard_start':
                fx.flash("vi2", frames=6, strength=0.15)
            elif etype in ('ship_eliminated', 'game_over'):
                self.explosions.append([x, y, tick, "explosion_l"])
                fx.shake(1.0)
                fx.flash("n7", frames=12, strength=0.5)
                if parts:
                    fx.burst(x, y, 50, ramp="or", speed=(0.8, 4.0), life=(18, 36), size=2)
            elif etype == 'pickup_collected':
                if parts:
                    ramp = {"engine": "gr", "weapon": "or", "shield": "bl",
                            "bomb": "vi"}.get(data['ptype'], "ye")
                    fx.burst(x, y, 12, ramp=ramp, speed=(0.5, 1.8), life=(8, 16))
            elif etype == 'level_up':
                fx.flash("ye3", frames=10, strength=0.25)
            elif etype == 'boss_hit':
                self._boss_hit(x, y, ship, data, tick)
            elif etype == 'boss_spawn':
                fx.shake(0.4)
            elif etype == 'boss_phase':
                fx.shake(0.6)
                fx.flash("rd3" if data.get('enrage') else "or3", frames=8, strength=0.2)
                if parts:
                    ramp = "rd" if data.get('enrage') else "or"
                    fx.ring(x, y, ramp, speed=7.0, life=30, width=4)
                    if not data.get('enrage'):
                        # rottami dello scafo: toni scuri, non si confondono coi colpi
                        fx.burst(x, y, 24, ramp="n", hot=5, speed=(1.0, 4.0), life=(24, 44),
                                 size=2, gravity=0.04)
                        fx.burst(x, y, 24, ramp="or", speed=(1.0, 3.6), life=(14, 28))
            elif etype == 'boss_death' and not data.get('escaped'):
                # Primo tempo: colpo di grazia (poi gli scoppi dell'agonia e,
                # quando il boss sparisce, `_boss_finale`)
                fx.shake(0.7)
                fx.flash("n7", frames=10, strength=0.35)
                if parts:
                    fx.ring(x, y, "ye", speed=6.0, life=26, width=3)
                    fx.burst(x, y, 40, ramp="or", speed=(1.0, 4.5), life=(16, 34))

    # ── morte dei nemici ──

    def _burst_target(self, x, y, tick, kind, elite, cause):
        """Morte di un nemico o asteroide: scoppio, frammenti e scintille."""
        d = shards.DEBRIS.get(kind, shards.DEFAULT_DEBRIS)
        fx = self.fx
        rng = fx.rng
        self.explosions.append([x, y, tick, EXPLOSION_FOR.get(kind, "explosion_m")])
        # scoppi secondari sfalsati: di piu' sui pesanti e sugli elite
        for i in range(d.pops + (1 if elite else 0)):
            r = 9 + 3 * d.pops
            self.explosions.append([x + rng.randint(-r, r), y + rng.randint(-r, r),
                                    tick + 5 + 5 * i + rng.randint(0, 4), "explosion_s"])
        fx.shake(max(0.35, d.shake) if cause == 'ram' else d.shake)
        if self.particles:
            self._debris(x, y, kind, elite, (SHARD_PUSH.get(cause, 0.0), 0.0), 1.0)

    def _debris(self, x, y, kind, elite, push, share):
        """Particelle di una morte: frammenti, scintille, anello degli elite."""
        fx = self.fx
        fx.shatter(x, y, kind, elite, push, share)
        for n, ramp, speed, life, size in shards.DEBRIS.get(kind, shards.DEFAULT_DEBRIS).sparks:
            fx.burst(x, y, math.ceil(n * share), ramp=ramp, speed=speed, life=life, size=size)
        if elite:
            fx.ring(x, y, "or", speed=2.2, life=14, width=2)

    # ── bomba ──

    def _bomb_victim(self, bomb, x, y, tick, kind, sprite, variant):
        """Bersaglio della bomba: esplode quando l'onda lo raggiunge."""
        dist = math.hypot(x - bomb[0], y - bomb[1])
        at = tick + min(BOMB_DELAY_MAX, int(dist / BOMB_WAVE_SPEED))
        self.explosions.append([x, y, at, EXPLOSION_FOR.get(kind, "explosion_m")])
        if at > tick:
            self.ghosts.append([sprite, (x, y, 0, 0), variant, at])
        k = SHARD_PUSH_BOMB / max(1.0, dist)
        push = ((x - bomb[0]) * k, (y - bomb[1]) * k)
        self.blasts.append([at, x, y, kind, variant == "elite", push])

    def _run_blasts(self):
        """Particelle degli scoppi arrivati al loro tick, fantasmi scaduti."""
        tick = self.tick
        if self.blasts:
            for at, x, y, kind, elite, push in self.blasts:
                if at <= tick and self.particles:
                    self._debris(x, y, kind, elite, push, SHARD_SHARE_BOMB)
            self.blasts = [b for b in self.blasts if b[0] > tick]
        if self.ghosts:
            self.ghosts = [g for g in self.ghosts if g[3] > tick]

    # ── boss ──

    def _boss_hit(self, x, y, ship, data, tick):
        """Colpo su un boss: scintille sul lato colpito della parte, grigie e
        senza lampo se l'armatura lo assorbe.

        L'evento da' il centro della parte: il punto d'impatto e' il suo
        bordo sinistro alla quota della nave che spara.
        """
        world = self._world
        boss = getattr(world, "boss", None) if world is not None else None
        part = None
        if boss is not None:
            part = next((p for p in boss.parts if p.rect.center == (x, y)), None)
        blocked = data.get('blocked')
        if part is not None:
            if not blocked:
                self.boss_hits[part] = tick
            r = part.rect
            x = r.left + 2
            if ship is not None and ship < len(world.ships):
                y = max(r.top + 2, min(r.bottom - 2, world.ships[ship].player.rect.centery))
        if self.particles:
            if blocked:
                self.fx.burst(x, y, 4, ramp="n", hot=6, speed=(0.8, 2.0), life=(5, 10),
                              angle=math.pi, spread=0.9)
            else:
                self.fx.burst(x, y, 7, ramp="ye", speed=(0.8, 2.8), life=(6, 14),
                              angle=math.pi, spread=0.8)

    def _boss_blast(self, x, y, tick):
        """Uno scoppio dell'agonia, sparso attorno alla parte."""
        fx = self.fx
        x += fx.rng.randint(-18, 18)
        y += fx.rng.randint(-14, 14)
        self.explosions.append([x, y, tick, "explosion_m"])
        fx.shake(0.15)
        if self.particles:
            fx.burst(x, y, 12, ramp="or", speed=(0.6, 2.8))
            fx.burst(x, y, 4, ramp="n", hot=5, speed=(0.8, 2.6), life=(20, 36), size=2,
                     gravity=0.04)

    def _boss_finale(self, rect, tick):
        """Il boss sparisce: esplosione grande, doppia onda e rottami."""
        fx = self.fx
        x, y = rect.center
        for dx, dy, wait in ((0, 0, 0), (-rect.w // 3, -rect.h // 4, 4),
                             (rect.w // 3, rect.h // 4, 8)):
            self.explosions.append([x + dx, y + dy, tick + wait, "explosion_l"])
        fx.shake(1.0)
        fx.flash("ye4", frames=12, strength=0.35)
        if self.particles:
            fx.ring(x, y, "ye", speed=12.0, life=34, width=6)
            fx.ring(x, y, "or", speed=7.0, life=40, width=3)
            fx.burst(x, y, 60, ramp="or", speed=(1.0, 5.5), life=(20, 44), size=2)
            fx.burst(x, y, 36, ramp="n", hot=5, speed=(0.8, 4.0), life=(34, 64), size=3,
                     gravity=0.05)

    def _follow_boss(self, world):
        """Riconosce la fine dell'agonia (il World toglie il boss)."""
        boss = getattr(world, "boss", None)
        if boss is not None:
            if not boss.alive:
                self.dying = boss.hull.rect.copy()
        elif self.dying is not None:
            self._boss_finale(self.dying, self.tick)
            self.dying = None
            self.boss_hits.clear()
        elif self.boss_hits:
            self.boss_hits.clear()

    def _boss_kind(self, boss, part):
        """Kind dell'atlas di una parte: i segmenti del serpent (`_turret` con
        `segment`) usano `boss_serpent_segment`, l'ultimo `boss_serpent_tail`."""
        kind = part.kind
        seg = getattr(part.pdef, "segment", 0)
        if seg and part.role == "turret" and kind.startswith("boss_serpent"):
            last = max(getattr(p.pdef, "segment", 0) for p in boss.parts)
            alt = "boss_serpent_tail" if seg == last else "boss_serpent_segment"
            if alt in self.atlas.sprites:
                return alt
        return kind

    def _boss_look(self, kind, phase, stage, mods):
        """Variante `<fase>_<danno>_<tono>` piu' vicina tra quelle dell'atlas.

        `mods`: toni in ordine di preferenza (`flash`, `enrage`, `mk2`); si
        rinuncia per ultimo al tono, prima alla fase e prima ancora al danno
        (uno stadio alla volta: nuclei e cannoni non ne hanno).
        """
        key = (kind, phase, stage, mods)
        if key not in self._looks:
            sprites = self.atlas.sprites
            names = ("_".join(n for n in (ph, f"d{d}" if d else None, mod) if n)
                     for mod in (*mods, None)
                     for ph in ((f"phase{phase + 1}", None) if phase > 0 else (None,))
                     for d in range(stage, -1, -1))
            self._looks[key] = next((n for n in names if n and f"{kind}:{n}" in sprites), None)
        return self._looks[key]

    def _boss_sprite(self, boss, part, flash):
        """(kind, variante) dello sprite di una parte del boss nell'atlas.

        Variante: fase (`phase2`/`phase3`), stadio di danno (`d1`/`d2`) e
        tono (`flash`, `enrage` o la palette dell'incontro, `mk2`), combinati
        come nei nomi dell'atlas (`phase2_d1_flash`); vedi `_boss_look`.
        """
        kind = self._boss_kind(boss, part)
        stage = part_damage_stage(part, boss_damage_stage(boss))
        mods = tuple(m for m in ("flash" if flash else ("enrage" if boss.enraged else None),
                                 part.variant) if m)
        return kind, self._boss_look(kind, boss.phase, stage, mods)

    def _boss_vents(self, boss, stage, since=1):
        """Punti (x, y) a schermo delle ferite che fumano (ancore
        `smoke<stadio>_<i>` dello sprite), aperte dallo stadio `since` in poi."""
        out = []
        for part in boss.parts:
            spr = self.atlas.sprites.get(self._boss_kind(boss, part))
            if spr is None:
                continue
            top = part_damage_stage(part, stage)
            for name, (ax, ay) in spr.anchors.items():
                if name.startswith("smoke") and since <= int(name[5]) <= top:
                    out.append((part.rect.centerx - spr.half[0] + ax,
                                part.rect.centery - spr.half[1] + ay))
        return out

    def _boss_wear(self, world):
        """Fumo e scintille dalle ferite, schegge quando se ne apre una."""
        boss = getattr(world, "boss", None)
        if boss is None:
            self._damage = (None, 0)
            return
        stage = boss_damage_stage(boss)
        seen, before = self._damage
        self._damage = (boss, stage)
        if not stage or not self.particles:
            return
        fx = self.fx
        if seen is boss and stage > before:
            for x, y in self._boss_vents(boss, stage, stage):
                fx.burst(x, y, 7, ramp="n", hot=5, speed=(0.6, 2.4), life=(20, 36), size=2,
                         gravity=0.04)
                fx.burst(x, y, 6, ramp="or", speed=(0.5, 2.0), life=(10, 20))
        smoke = self.tick % SMOKE_EVERY[stage] == 0
        sparks = not self.reduced_flashes and self.tick % SPARKS_EVERY[stage] == 0
        if not (smoke or sparks):
            return
        vents = self._boss_vents(boss, stage)
        if not vents:
            return
        if smoke:
            # una ferita alla volta: gli sbuffi si toccano e fanno un pennacchio
            # grigio, non emissivo, che sale e resta indietro
            x, y = vents[(self.tick // SMOKE_WISP) % len(vents)]
            fx.burst(x + fx.rng.randint(-1, 1), y, 1, ramp="n", hot=5, speed=(0.55, 0.8),
                     life=(26, 34 + 12 * stage), size=1 + stage, drag=0.99, gravity=-0.012,
                     angle=-0.6, spread=0.22)
        if sparks:
            x, y = fx.rng.choice(vents)
            fx.burst(x, y, 2 + stage, ramp="or", speed=(0.4, 1.4), life=(6, 14), gravity=0.05)

    # ── sfondo ──

    def set_biome(self, name, fade=True):
        """Porta lo sfondo sul bioma `name` (dissolvenza) e lo tiene fisso."""
        if self.background is not None:
            self.background.fixed(name, fade=fade)

    def on_biome_change(self, events):
        """Eventi `biome_change` del passo (data['biome']): dal primo in poi lo
        sfondo segue la simulazione (fisso) e il timer di ripiego si spegne."""
        for etype, _x, _y, _ship, data in events:
            if etype == 'biome_change':
                biome = data['biome']
                if isinstance(biome, int):
                    # la simulazione da' l'indice del bioma (director.BIOME_COUNT)
                    from src.gfx import biomes
                    biome = biomes.NAMES[biome % len(biomes.NAMES)]
                self.set_biome(biome)

    def idle_step(self):
        """Avanza solo gli effetti gia' in corso, a mondo fermo (game over):
        esplosioni e particelle finiscono, lo sfondo resta fermo."""
        self.tick += 1
        self._run_blasts()
        self.fx.update()
        if self.telegraphs:
            self.telegraphs = [g for g in self.telegraphs if self.tick < g.end]

    def step(self, world):
        """Avanza effetti e sfondo di un passo (dopo World.step)."""
        self.tick += 1
        self._world = world
        self.on_events(world.events, self.tick)
        self._follow_boss(world)
        self._boss_wear(world)
        self._run_blasts()
        if self.background is not None:
            self.on_biome_change(world.events)
            self.background.update()
        self.scroll += SCROLL_SPEED
        if self.particles:
            fx = self.fx
            if world.tick % 2 == 0:
                for ship in world.ships:
                    if ship.eliminated or not ship.player.visible:
                        continue
                    r = ship.player.rect
                    fx.trail(r.left - 4, r.centery, ramp="or" if ship.index == 0 else "gr")
            if world.tick % 3 == 0:
                for ship in world.ships:
                    for m in ship.missiles:
                        fx.trail(m.rect.left, m.rect.centery, ramp="or", vx=-0.8)
            for laser in getattr(world, "boss_hazards", ()):
                if laser.active and world.tick % 2 == 0:
                    # scintille alla bocca e lungo il raggio
                    r = laser.rect
                    fx.burst(r.right, r.centery, 2, ramp="rd", speed=(0.8, 2.4), life=(6, 14),
                             angle=math.pi, spread=1.2)
                    edge = r.top if world.tick % 4 else r.bottom
                    fx.burst(fx.rng.randint(0, r.right), edge, 1, ramp="mg", hot=3,
                             speed=(0.3, 1.0), life=(6, 12))
        self.fx.update()
        t = self.tick
        if self.explosions and t - self.explosions[0][2] >= EXPLOSION_MAX_TICKS:
            self.explosions = [e for e in self.explosions if t - e[2] < EXPLOSION_MAX_TICKS]
        if self.telegraphs:
            # attacco del boss annullato (bomba, cambio di fase, morte): la sua
            # linea sparisce, non arriva piu' nessun colpo
            boss = getattr(world, "boss", None)
            aiming = boss is not None and boss.telegraphing
            self.telegraphs = [g for g in self.telegraphs if t < g.end
                               and (aiming or not (g.kind or "").startswith("boss_"))]

    # ── scena ──

    def items(self, world):
        """Item (kind, rect, variant, frame) della scena, dal fondo.

        Kind della simulazione = chiavi dell'atlas: archetipi (`drone`...
        `bulwark`, variante `elite`), asteroidi `asteroid_<taglia>` piu' la
        forma (0-2), pickup `pickup_<tipo>`, boss della campagna
        `boss_<telaio>` con le parti `_core`/`_turret` (variante della palette
        dell'incontro), laser `boss_laser` a tasselli (`warn` in avviso). Un
        nemico in telegraph ha il contorno acceso (`<kind>_charge`), un nemico
        o un asteroide appena colpito mostra `flash` per
        ENEMY_HIT_FLASH_TICKS passi. I colpi nemici sono in `top_items`.
        """
        out = []
        app = out.append
        wtick = world.tick
        tick = self.tick
        reduced = self.reduced_flashes
        charge_on = reduced or (tick // CHARGE_BLINK_TICKS) % 2 == 0
        for a in world.asteroids:
            # l'atlas ha 3 forme per taglia (asteroid_m0..2)
            v = "flash" if wtick - a.hit_tick < ENEMY_HIT_FLASH_TICKS else None
            app((f"{a.kind}{a.variant % 3}", a.rect, v, None))
        for p in world.powerups:
            app((p.kind, p.rect, None, None))
        # Boss della campagna (world.boss): parti nell'ordine di disegno (scafo
        # sotto), variante della palette dell'incontro (`mk2`), `flash` dopo un
        # colpo che fa danno (mai coi flash ridotti: bastano le scintille),
        # contorno acceso su scafo e cannoni in telegraph e a fine agonia
        boss = getattr(world, "boss", None)
        if boss is not None:
            dying = not boss.alive
            if dying:
                charge = boss.state_until - boss.age <= BOSS_GLOW_TICKS
            else:
                charge = boss.telegraphing and charge_on
            core_open = getattr(boss, "core_open", True)
            for part in boss.parts:
                if part.role == "core" and not core_open:
                    # nucleo chiuso (fortress): resta l'alloggiamento scuro dello scafo
                    continue
                flash = (not reduced
                         and tick - self.boss_hits.get(part, -100) < ENEMY_HIT_FLASH_TICKS)
                kind, v = self._boss_sprite(boss, part, flash)
                app((kind, part.rect, v, None))
                if charge and part.role != "core":
                    ring = f"{kind}_charge"
                    if ring in self.atlas.sprites:
                        look = self._boss_look(
                            ring, boss.phase, part_damage_stage(part, boss_damage_stage(boss)), ())
                        app((ring, part.rect, look, None))
        for e in world.enemies:
            if e.boss is not None:
                continue
            v = e.variant
            if wtick - e.hit_tick < ENEMY_HIT_FLASH_TICKS:
                v = "flash"
            app((e.kind, e.rect, v, None))
            if e.telegraphing and charge_on:
                app((f"{e.kind}_charge", e.rect, None, None))
        for kind, rect, v, _end in self.ghosts:
            app((kind, rect, v, None))
        # Esplosioni e frammenti sotto le navi e i loro colpi; l'orientamento
        # dello scoppio viene da posizione e tick (stabile per tutta la durata)
        for x, y, start, kind in self.explosions:
            age = tick - start
            per, n = EXPLOSION_ANIM[kind]
            if 0 <= age < per * n:
                app((kind, (x, y, 0, 0), shards.FLIPS[int(x * 7 + y * 5 + start * 3) & 3],
                     age // per))
        out.extend(self.fx.shard_items(cold=self.high_contrast))
        for ship in world.ships:
            for m in ship.missiles:
                app(("missile", m.rect, None, None))
            for b in ship.bullets:
                app((b.kind, b.rect, f"t{b.tier}", None))
        # Laser dei boss: tasselli dal cannone fino oltre il bordo sinistro
        # (margine per lo shake), `warn` durante l'avviso
        for laser in getattr(world, "boss_hazards", ()):
            r = laser.rect
            x, cy = r.right - LASER_TILE // 2, r.centery
            while x > -LASER_TILE:
                app((laser.kind, (x, cy, 0, 0), laser.variant, None))
                x -= LASER_TILE
            if laser.active:
                app(("boss_laser_muzzle", (r.right, cy, 0, 0), None, None))
        for ship in world.ships:
            p = ship.player
            if ship.eliminated or not p.visible:
                continue
            variant = "ai" if ship.index > 0 else None
            if self.hit_flash.get(ship.index, -1) > tick:
                variant = "flash"
            frame = 1 if ship.last_vertical < 0 else (2 if ship.last_vertical > 0 else 0)
            app((self.ship_kinds[p.tier], p.rect, variant, frame))
            # Arma 6-10 (campagna): i pod da cui partono le ali di fuoco
            for dx, dy, dmin in POD_SPOTS:
                if p.upgrades.levels["weapon"] >= dmin:
                    cx, cy = p.rect.centerx + dx, p.rect.centery
                    app(("ship_pod", (cx, cy - dy, 0, 0), None, None))
                    app(("ship_pod", (cx, cy + dy, 0, 0), None, None))
        return out

    def top_items(self, world):
        """Colpi nemici, sopra navi, esplosioni e particelle: il pericolo non
        e' mai coperto. Variante `boss` per quelli dei boss."""
        return [("bullet_enemy", b.rect, b.variant, None) for b in world.enemy_bullets]

    # ── telegraph ──

    def _live_telegraphs(self, world):
        """Telegraph da disegnare: (origine x, y, Telegraph).

        Per gli archetipi l'origine segue il nemico che sta mirando (stessa
        mira `aim_point`, `telegraphing` acceso); se il nemico e' morto o ha
        gia' sparato la linea sparisce subito. Gli altri emettitori (boss)
        restano col punto di emissione fino alla fine della durata.
        """
        out = []
        tick = self.tick
        for g in self.telegraphs:
            if tick >= g.end:
                continue
            if g.kind in EXPLOSION_FOR:
                src = None
                for e in world.enemies:
                    if (e.kind == g.kind and getattr(e, "telegraphing", False)
                            and getattr(e, "aim_point", None) == (g.tx, g.ty)):
                        src = e.rect.center
                        break
                if src is None:
                    continue
                out.append((src[0], src[1], g))
            else:
                out.append((g.x, g.y, g))
        return out

    def _draw_telegraphs(self, target, emissive, offset, world):
        """Linea tratteggiata che scorre verso il bersaglio, piu' accesa e
        lampeggiante nell'ultimo terzo, e mirino che si stringe sul
        bersaglio (solo per i colpi mirati: la carica del Charger va lungo la
        corsia fino al bordo sinistro)."""
        ox, oy = offset
        tick = self.tick
        line = pygame.draw.line
        base, dash_c, hot_c = C["rd1"], C["rd3"], C["rd4"]
        for sx, sy, g in self._live_telegraphs(world):
            x0, y0 = sx + ox, sy + oy
            x1, y1 = g.tx + ox, g.ty + oy
            dx, dy = x1 - x0, y1 - y0
            dist = (dx * dx + dy * dy) ** 0.5
            if dist < 1:
                continue
            ux, uy = dx / dist, dy / dist
            frac = (tick - g.start) / g.ticks          # 0 -> 1 durante il telegraph
            late = frac >= TELEGRAPH_HOT
            col = hot_c if late and (tick // 2) % 2 == 0 else dash_c
            # filo scuro continuo: si legge anche sopra gli sfondi chiari
            start = TELEGRAPH_GAP
            if dist > start:
                line(target, base, (x0 + ux * start, y0 + uy * start), (x1, y1))
            # tratti che scorrono dal nemico al bersaglio
            s = start + (tick * TELEGRAPH_SPEED) % TELEGRAPH_PERIOD
            while s < dist:
                e = min(dist, s + TELEGRAPH_DASH)
                a = (round(x0 + ux * s), round(y0 + uy * s))
                b = (round(x0 + ux * e), round(y0 + uy * e))
                line(target, col, a, b)
                if emissive is not None:
                    line(emissive, col, a, b)
                s += TELEGRAPH_PERIOD
            if g.tx > 0:
                # mirino: quattro angoli che si stringono sul bersaglio
                r = round(TELEGRAPH_RETICLE * (1.0 - 0.6 * min(1.0, frac)))
                cx, cy = round(x1), round(y1)
                for sx_, sy_ in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    px, py = cx + sx_ * r, cy + sy_ * r
                    line(target, col, (px, py), (px - sx_ * 2, py))
                    line(target, col, (px, py), (px, py - sy_ * 2))
                    if emissive is not None:
                        line(emissive, col, (px, py), (px - sx_ * 2, py))
                        line(emissive, col, (px, py), (px, py - sy_ * 2))

    def _draw_extra(self, target, emissive, offset):
        """Telegraph, scudi e campi della bomba (dopo gli item, prima di bloom
        e HUD)."""
        world = self._world
        ox, oy = offset
        if self.telegraphs:
            self._draw_telegraphs(target, emissive, offset, world)
        for ship in world.ships:
            p = ship.player
            if ship.eliminated or not p.visible:
                continue
            cx, cy = p.rect.centerx + ox, p.rect.centery + oy
            if p.shield_hp > 0:
                smax = max(1, p.upgrades.shield_max)
                ring = self._shield_rings[min(3, (4 * p.shield_hp) // (smax + 1))]
                pos = (cx - ring.get_width() // 2, cy - ring.get_height() // 2)
                target.blit(ring, pos)
                if emissive is not None:
                    emissive.blit(ring, pos)
            if world.tick < ship.bomb_field_until:
                f = self._field
                target.blit(f, (cx - f.get_width() // 2, cy - f.get_height() // 2))

    def draw(self, target, world, overlay=None, under=None):
        """Frame completo del mondo su `target` (surface logica 640x360).

        `under(target)`: disegnato tra lo sfondo e gli sprite (lastre
        dell'HUD: non coprono mai nemici e colpi).
        """
        self._world = world
        backdrop = self._underlay.setup(self.background, under,
                                        self._contrast if self.high_contrast else None)
        self.renderer.draw(target, self.items(world), background=backdrop,
                           scroll=self.scroll, fx=self.fx, tick=self.tick,
                           overlay=overlay, extra=self._draw_extra,
                           top=self.top_items(world))

    # ── HUD ──

    def draw_hud(self, target, world, hi_score=None):
        """HUD essenziale del World: delega a src/ui/hud.py (HudState).

        La partita costruisce il suo HudState completo (pickup, toast, REC,
        glifi dei tasti) in src/game.py; qui resta l'HUD di GameEnv con render.
        """
        from src.ui.hud import draw_world_hud
        draw_world_hud(target, world, hi_score)
