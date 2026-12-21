"""Vista del World: dallo stato e dagli eventi della simulazione al frame.

`WorldView` e' il renderer unico di Game e di GameEnv(render=True):
- `items(world)` traduce le entita' (rect, kind, variant) nel contratto del
  Renderer, scegliendo gli sprite dell'atlas (tier della nave, varianti AI e
  hit-flash) o i segnaposto della palette;
- `on_events(events, tick)` ascolta gli eventi del passo (src/sim/world.py):
  esplosioni (effetti del renderer, non piu' sprite della simulazione),
  particelle, shake e flash;
- `step(world)` avanza effetti e sfondo di un passo di simulazione: con la
  pausa e l'hit-stop non viene chiamato e tutto resta fermo;
- `draw(target, world, overlay)` disegna sfondo City, entita', scudi e campi,
  particelle, bloom e HUD (in `overlay`).

Effetti, sfondo e particelle hanno RNG propri (Fx, CityBiome): accenderli o
spegnerli non cambia la simulazione. Niente allocazioni per frame: scudo,
campo della bomba, velo del game over e icone sono pre-renderizzati, la nave
AI usa la variante `ai` dell'atlas invece di una tinta calcolata.
"""

import pygame

from src import palette as pal
from src.gfx import LOGICAL_SIZE
from src.gfx.atlas import default_atlas
from src.gfx.bitmap_font import BitmapFont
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
    "asteroid_s": "explosion_s", "asteroid_m": "explosion_m", "asteroid_l": "explosion_m",
}
EXPLOSION_ANIM = {"explosion_s": (3, 8), "explosion_m": (3, 10), "explosion_l": (4, 14)}
EXPLOSION_MAX_TICKS = max(f * n for f, n in EXPLOSION_ANIM.values())
ENEMY_HIT_FLASH_TICKS = 4   # lampo di un nemico o asteroide colpito e vivo
HIT_FLASH_TICKS = 8         # variante 'flash' della nave dopo un colpo
SHIELD_RADIUS = 16
FIELD_RADIUS = 40

# Colori HUD per categoria di potenziamento
POWERUP_COLORS = {
    "engine": C["gr3"],
    "weapon": C["or3"],
    "shield": C["bl3"],
    "bomb": C["vi3"],
    "missile": C["or3"],
}


class WorldView:
    """Renderer, effetti e HUD di un World (vedi docstring del modulo)."""

    def __init__(self, atlas=None, bloom=True, shake=True, flash=True,
                 particles=True, background=True, seed=0):
        self.atlas = atlas or default_atlas()
        self.renderer = Renderer(self.atlas, bloom=bloom)
        self.fx = Fx(seed)
        self.fx.shake_enabled = shake
        self.fx.flash_enabled = flash
        self.particles = particles
        self.city = None
        if background:
            from src.gfx.city import CityBiome
            self.city = CityBiome(seed).build().prepare()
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
        self.reset()

    @property
    def bloom(self):
        return self.renderer.bloom.enabled

    @bloom.setter
    def bloom(self, value):
        self.renderer.bloom.enabled = bool(value)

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

    def reset(self):
        """Nuova partita: niente esplosioni, particelle, shake o flash."""
        self.explosions = []     # [x, y, tick di inizio, sprite]
        self.hit_flash = {}      # indice nave -> tick di fine
        self.scroll = 0.0
        self.tick = 0
        self.fx.particles.clear()
        self.fx.trauma = 0.0
        self.fx.flash_t = 0

    # ── eventi ──

    def on_events(self, events, tick):
        """Effetti degli eventi di un passo (lista World.events)."""
        fx = self.fx
        parts = self.particles
        for etype, x, y, ship, data in events:
            if etype == 'enemy_killed':
                cause = data['cause']
                self.explosions.append([x, y, tick, EXPLOSION_FOR.get(data['kind'], "explosion_m")])
                if parts:
                    n = 10 if cause == 'bomb' else 18
                    fx.burst(x, y, n, ramp="or", speed=(0.6, 2.6))
                    fx.burst(x, y, 5, ramp="ye", speed=(0.3, 1.2), size=2)
                fx.shake(0.35 if cause == 'ram' else 0.1)
            elif etype == 'asteroid_destroyed':
                self.explosions.append([x, y, tick, EXPLOSION_FOR.get(data['kind'], "explosion_m")])
                if parts:
                    fx.burst(x, y, 12, ramp="vi", speed=(0.5, 2.0))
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
                fx.flash("vi4", frames=10, strength=0.55)
                if parts:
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
                # Linea del telegraph: puntini rossi fermi dal nemico verso il
                # bersaglio (Gunner) o lungo la corsia (Charger), per la durata
                if parts:
                    tx, ty = data['tx'], data['ty']
                    life = max(6, data['ticks'])
                    dx, dy = tx - x, ty - y
                    n = max(4, min(24, int((dx * dx + dy * dy) ** 0.5) // 14))
                    for i in range(1, n + 1):
                        t = i / n
                        fx.burst(x + dx * t, y + dy * t, 1, ramp="rd", speed=(0.0, 0.0), size=2,
                                 life=(life, life), drag=1.0)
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

    def idle_step(self):
        """Avanza solo gli effetti gia' in corso, a mondo fermo (game over):
        esplosioni e particelle finiscono, lo sfondo resta fermo."""
        self.tick += 1
        self.fx.update()

    def step(self, world):
        """Avanza effetti e sfondo di un passo (dopo World.step)."""
        self.tick += 1
        self.on_events(world.events, self.tick)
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
        self.fx.update()
        t = self.tick
        if self.explosions and t - self.explosions[0][2] >= EXPLOSION_MAX_TICKS:
            self.explosions = [e for e in self.explosions if t - e[2] < EXPLOSION_MAX_TICKS]

    # ── scena ──

    def items(self, world):
        """Item (kind, rect, variant, frame) della scena, dal fondo.

        Kind della simulazione = chiavi dell'atlas: archetipi (`drone`...
        `bulwark`, variante `elite`), asteroidi `asteroid_<taglia>` piu' la
        forma (0-2), pickup `pickup_<tipo>`. Un nemico in telegraph lampeggia
        (variante `flash` a passi alterni), un nemico o un asteroide appena
        colpito mostra `flash` per ENEMY_HIT_FLASH_TICKS passi.
        """
        out = []
        app = out.append
        wtick = world.tick
        tick = self.tick
        for a in world.asteroids:
            # l'atlas ha 3 forme per taglia (asteroid_m0..2)
            v = "flash" if wtick - a.hit_tick < ENEMY_HIT_FLASH_TICKS else None
            app((f"{a.kind}{a.variant % 3}", a.rect, v, None))
        for p in world.powerups:
            app((p.kind, p.rect, None, None))
        for e in world.enemies:
            v = e.variant
            if wtick - e.hit_tick < ENEMY_HIT_FLASH_TICKS or (e.telegraphing and (tick // 4) % 2 == 0):
                v = "flash"
            app((e.kind, e.rect, v, None))
        for ship in world.ships:
            for m in ship.missiles:
                app(("missile", m.rect, None, None))
            for b in ship.bullets:
                app(("bullet_player", b.rect, f"t{b.tier}", None))
        for b in world.enemy_bullets:
            app(("bullet_enemy", b.rect, None, None))
        for ship in world.ships:
            p = ship.player
            if ship.eliminated or not p.visible:
                continue
            variant = "ai" if ship.index > 0 else None
            if self.hit_flash.get(ship.index, -1) > tick:
                variant = "flash"
            frame = 1 if ship.last_vertical < 0 else (2 if ship.last_vertical > 0 else 0)
            app((self.ship_kinds[p.tier], p.rect, variant, frame))
        for x, y, start, kind in self.explosions:
            age = tick - start
            per, n = EXPLOSION_ANIM[kind]
            if 0 <= age < per * n:
                app((kind, (x, y, 0, 0), None, age // per))
        return out

    def _draw_extra(self, target, emissive, offset):
        """Scudi e campi della bomba (dopo gli item, prima di bloom e HUD)."""
        world = self._world
        ox, oy = offset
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

    def draw(self, target, world, overlay=None):
        """Frame completo del mondo su `target` (surface logica 640x360)."""
        self._world = world
        self.renderer.draw(target, self.items(world), background=self.city,
                           scroll=self.scroll, fx=self.fx, tick=self.tick,
                           overlay=overlay, extra=self._draw_extra)

    # ── HUD ──

    def draw_hud(self, target, world, hi_score=None):
        """HUD in inglese: score, vite, scudo, missili, bombe, livello, upgrade."""
        big, small = self.big, self.small
        shadow = C["n0"]
        ship = world.ships[0]
        p = ship.player
        up = p.upgrades
        small.render_to(target, (8, 6), "SCORE", C["cy3"], shadow=shadow)
        big.render_to(target, (8, 15), f"{world.score:07d}", C["n7"], shadow=shadow)
        if hi_score is not None:
            small.render_to(target, (632, 6), "HI-SCORE", C["ye3"], shadow=shadow, align="right")
            big.render_to(target, (632, 15), f"{max(hi_score, world.score):07d}", C["n7"],
                          shadow=shadow, align="right")
        level = world.level_manager.level
        big.render_to(target, (320, 6), f"LEVEL {level}", C["ye3"], shadow=shadow, align="center")

        # Vite e scudo
        for i in range(max(0, p.lives)):
            target.blit(self._life, (8 + i * 16, 27))
        smax = up.shield_max
        if smax > 0:
            for i in range(smax):
                c = C["bl3"] if i < p.shield_hp else C["n3"]
                target.fill(shadow, (8 + i * 7, 37, 6, 4))
                target.fill(c, (8 + i * 7, 37, 5, 3))

        # Livelli dei potenziamenti, sotto il livello
        x = 320 - 2 * 46 + 4
        for label, key in (("ENG", "engine"), ("WPN", "weapon"), ("SHD", "shield"), ("BMB", "bomb")):
            lv = up.levels[key]
            col = POWERUP_COLORS[key] if lv > 0 else C["n4"]
            small.render_to(target, (x, 18), f"{label}{lv}", col, shadow=shadow)
            x += 46

        # Missili e bombe in basso a sinistra, con il tasto
        small.render_to(target, (8, 348), f"MISSILES {p.missiles} [M]   BOMBS {p.bombs} [B]",
                        C["n6"], shadow=shadow)

        # Nave AI in coop
        if len(world.ships) > 1:
            ai = world.ships[1]
            if not ai.eliminated:
                small.render_to(target, (632, 348), "AI", C["gr3"], shadow=shadow, align="right")
                for i in range(max(0, ai.player.lives)):
                    target.blit(self._life_ai, (612 - (i + 1) * 16, 347))
