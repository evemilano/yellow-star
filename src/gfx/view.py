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

Effetti, sfondo e particelle hanno RNG propri (Fx, biomi): accenderli o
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
        self.fx = Fx(seed)
        self.fx.shake_enabled = shake
        self.fx.flash_enabled = flash
        self.particles = particles
        # Sfondo: biomi in rotazione (biome=None) o fisso su un bioma
        self.background = None
        if background:
            from src.parallax import BiomeBackground
            self.background = BiomeBackground(seed, biome=biome)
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
        self.telegraphs = []     # Telegraph attivi (evento telegraph_start)
        self.scroll = 0.0
        self.tick = 0
        self.fx.particles.clear()
        self.fx.trauma = 0.0
        self.fx.flash_t = 0
        if self.background is not None:
            self.background.restart()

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

    def _boss_sprite(self, boss, part, flash):
        """(kind, variante) dello sprite di una parte del boss nell'atlas.

        Kind: i segmenti del serpent (`_turret` con `segment`) usano
        `boss_serpent_segment` e l'ultimo `boss_serpent_tail`. Variante: fase
        (`phase2`/`phase3`, solo se l'atlas le ha), poi `flash` o `enrage`,
        combinate come nei nomi dell'atlas (`phase2_flash`); se la
        combinazione manca si ripiega sulle parti, poi sulla palette
        dell'incontro (`mk2`) e infine sullo sprite base.
        """
        sprites = self.atlas.sprites
        kind = part.kind
        seg = getattr(part.pdef, "segment", 0)
        if seg and part.role == "turret" and kind.startswith("boss_serpent"):
            last = max(getattr(p.pdef, "segment", 0) for p in boss.parts)
            alt = "boss_serpent_tail" if seg == last else "boss_serpent_segment"
            if alt in sprites:
                kind = alt
        phase = f"phase{boss.phase + 1}" if boss.phase > 0 else None
        mod = "flash" if flash else ("enrage" if boss.enraged else None)
        for cand in (f"{phase}_{mod}" if phase and mod else None, phase, mod,
                     part.variant):
            if cand and f"{kind}:{cand}" in sprites:
                return kind, cand
        return kind, None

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
        self.fx.update()
        if self.telegraphs:
            self.telegraphs = [g for g in self.telegraphs if self.tick < g.end]

    def step(self, world):
        """Avanza effetti e sfondo di un passo (dopo World.step)."""
        self.tick += 1
        self.on_events(world.events, self.tick)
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
        self.fx.update()
        t = self.tick
        if self.explosions and t - self.explosions[0][2] >= EXPLOSION_MAX_TICKS:
            self.explosions = [e for e in self.explosions if t - e[2] < EXPLOSION_MAX_TICKS]
        if self.telegraphs:
            self.telegraphs = [g for g in self.telegraphs if t < g.end]

    # ── scena ──

    def items(self, world):
        """Item (kind, rect, variant, frame) della scena, dal fondo.

        Kind della simulazione = chiavi dell'atlas: archetipi (`drone`...
        `bulwark`, variante `elite`), asteroidi `asteroid_<taglia>` piu' la
        forma (0-2), pickup `pickup_<tipo>`, boss della campagna
        `boss_<telaio>` con le parti `_core`/`_turret` (variante della palette
        dell'incontro), laser `boss_laser` (`warn` in avviso) e colpi dei boss
        `bullet_enemy:boss`. Un nemico in telegraph lampeggia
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
        # Boss della campagna (world.boss): parti nell'ordine di disegno (scafo
        # sotto), variante della palette dell'incontro (`mk2`), `flash` dopo
        # un colpo, durante il telegraph e nell'agonia
        boss = getattr(world, "boss", None)
        if boss is not None:
            dying = not boss.alive
            flashing = (boss.telegraphing or dying) and (tick // 4) % 2 == 0
            core_open = getattr(boss, "core_open", True)
            for part in boss.parts:
                if part.role == "core" and not core_open:
                    # nucleo chiuso (fortress): resta l'alloggiamento scuro dello scafo
                    continue
                flash = flashing or wtick - part.hit_tick < ENEMY_HIT_FLASH_TICKS
                kind, v = self._boss_sprite(boss, part, flash)
                app((kind, part.rect, v, None))
        for e in world.enemies:
            if e.boss is not None:
                continue
            v = e.variant
            if wtick - e.hit_tick < ENEMY_HIT_FLASH_TICKS or (e.telegraphing and (tick // 4) % 2 == 0):
                v = "flash"
            app((e.kind, e.rect, v, None))
        for ship in world.ships:
            for m in ship.missiles:
                app(("missile", m.rect, None, None))
            for b in ship.bullets:
                app((b.kind, b.rect, f"t{b.tier}", None))
        # Laser dei boss: `boss_laser` (variante `warn` durante l'avviso)
        # (in avviso un filo sottile: il segnaposto e' dimensionato sul rect)
        for laser in getattr(world, "boss_hazards", ()):
            app((laser.kind, laser.rect if laser.active else laser.warn_rect,
                 laser.variant, None))
        # Colpi nemici: variante `boss` per quelli dei boss (sprite base se
        # l'atlas non ha la variante)
        for b in world.enemy_bullets:
            app(("bullet_enemy", b.rect, b.variant, None))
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
        for x, y, start, kind in self.explosions:
            age = tick - start
            per, n = EXPLOSION_ANIM[kind]
            if 0 <= age < per * n:
                app((kind, (x, y, 0, 0), None, age // per))
        return out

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

    def draw(self, target, world, overlay=None):
        """Frame completo del mondo su `target` (surface logica 640x360)."""
        self._world = world
        self.renderer.draw(target, self.items(world), background=self.background,
                           scroll=self.scroll, fx=self.fx, tick=self.tick,
                           overlay=overlay, extra=self._draw_extra)

    # ── HUD ──

    def draw_hud(self, target, world, hi_score=None):
        """HUD essenziale del World: delega a src/ui/hud.py (HudState).

        La partita costruisce il suo HudState completo (pickup, toast, REC,
        glifi dei tasti) in src/game.py; qui resta l'HUD di GameEnv con render.
        """
        from src.ui.hud import draw_world_hud
        draw_world_hud(target, world, hi_score)
