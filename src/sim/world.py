"""Nucleo di simulazione unico: stato e passo del mondo per N navi.

World contiene le regole di gioco (azioni delle navi, movimento delle
entita', spawn, collisioni, power-up, bombe, livelli) e nient'altro: niente
audio, HUD, sfondo, esplosioni o rendering. Lo usano GameEnv (training, una
nave), Game single player (una nave umana) e Game coop (umano + rete).

Tempo e caso espliciti (rules v2, M2):
- `tick` intero, +1 a ogni step(); il tempo in ms che leggono cooldown,
  invincibilita' e fire delay e' `now_ms()` = int(tick * 1000 / FPS) e le
  entita' lo ricevono come argomento (nessun monkeypatch di
  pygame.time.get_ticks, nessun orologio proprio);
- `rng` = random.Random(seed) privato per tutto il caso della simulazione
  (spawn, quote, velocita', tipo di shooter, drop): il `random` globale non
  viene ne' letto ne' riseminato. Le varianti estetiche delle entita'
  arrivano da contatori di spawn e non consumano RNG.

Eventi: `events` e' la lista delle tuple (tipo, x, y, nave, dati) del passo,
svuotata a inizio step(); `emit` e' un no-op finche' `listen` e' False
(headless: training e golden non pagano niente). Audio, effetti, HUD e
hit-stop sono listener fuori dal nucleo: accenderli non cambia la partita
(test_listeners_do_not_change_hash). Tipi (EVENT_TYPES):
    shot_fired       muzzle, nave, {'tier', 'bullets'}
    missile_fired    muzzle, nave, None
    bomb_used        centro nave, nave, {'kills'}
    enemy_killed     centro nemico, nave o None, {'cause', 'kind'}; cause:
                     'bullet', 'missile', 'bomb', 'ram' (speronamento)
    asteroid_hit     punto d'impatto del proiettile, nave, {'kind'}
    asteroid_destroyed centro, nave, {'kind'} (bomba lv2+)
    shield_hit       centro nave, nave, {'hp'}
    shield_break     centro nave, nave, None
    ship_hit         centro nave, nave, {'lives', 'source'} (vita persa)
    ship_eliminated  centro nave, nave, None (nave secondaria senza vite)
    pickup_collected centro pickup, nave, {'ptype', 'level'}
    level_up         None, None, None, {'level'} (il rank dell'endless, M3)
    game_over        centro nave 0, 0, {'score'}

Ordine di un passo:
1. per ogni nave attiva, in ordine di indice: movimento, invincibilita',
   sparo, missile, bomba (_apply_actions);
2. update di proiettili e missili delle navi, nemici, asteroidi, power-up,
   proiettili nemici, LevelManager;
3. spawn di nemici, asteroidi e pickup missili;
4. per ogni nave: proiettili contro nemici, punti dei missili, proiettili
   contro asteroidi, raccolta power-up;
5. level-up;
6. per ogni nave: collisioni con nemici, asteroidi e proiettili nemici. Se la
   nave 0 perde l'ultima vita il passo finisce li' (done); un'altra nave
   viene eliminata (proiettili e missili svuotati) e il passo continua;
7. near-miss per nave (anche nel passo del game over).
"""

import random
import pygame
from settings import (
    FPS,
    POWERUP_DROP_CHANCE,
    BOMB_FREEZE_DURATION, BOMB_FIELD_DURATION,
)
from src.enemy import Enemy
from src.asteroid import Asteroid
from src.missile import MissilePowerUp
from src.level import LevelManager
from src.powerup import PowerUp
from src.sim.obs import build_observation
from src.sim.ship import Ship

MS_PER_FRAME = 1000.0 / FPS  # ~16.7 ms a 60 FPS

# Versione delle regole della simulazione: cambia quando lo stesso seed con
# gli stessi input darebbe un'altra partita. Le sessioni umane v4 si
# rigiocano solo con la stessa versione (src/human_recorder.py).
# 1: M1 (1280x740, random globale, tempo con monkeypatch); 2: M2 (640x360,
# costanti dimezzate, hitbox fisse, tick e RNG privato)
RULES_VERSION = 2

# Distanza (px logici, centro-centro) entro cui uno sprite conta come near-miss
NEAR_MISS_DIST = 30
_NEAR_MISS_D2 = NEAR_MISS_DIST * NEAR_MISS_DIST

# Numero di varianti estetiche a rotazione (contatore di spawn)
ENEMY_VARIANTS = 4
ASTEROID_VARIANTS = 4

EVENT_TYPES = (
    'shot_fired', 'missile_fired', 'bomb_used', 'enemy_killed',
    'asteroid_hit', 'asteroid_destroyed', 'shield_hit', 'shield_break',
    'ship_hit', 'ship_eliminated', 'pickup_collected', 'level_up', 'game_over',
)

# Azioni di una nave senza input (resta ferma; l'invincibilita' scorre)
_NO_ACTIONS = {}


def _no_emit(event):
    """emit quando nessuno ascolta: niente lista, niente costo."""


def groupcollide_fast(groupa, groupb, dokilla, dokillb):
    """Equivalente di pygame.sprite.groupcollide (senza callback `collided`).

    Stesso risultato e stesso ordine: sprite di A nell'ordine del gruppo,
    bersagli nell'ordine di B, kill progressivi (un bersaglio ucciso da uno
    sprite di A non e' piu' visibile ai successivi), kill di A alla fine.
    Invece di una spritecollide Python per ogni sprite di A usa
    Rect.collidelistall sui rect di B letti una sola volta.
    """
    targets = groupb.sprites()
    if not targets:
        return {}
    rects = [s.rect for s in targets]
    alive = [True] * len(targets)
    hits = {}
    for a in groupa.sprites():
        hit = []
        for i in a.rect.collidelistall(rects):
            if alive[i]:
                hit.append(targets[i])
                if dokillb:
                    alive[i] = False
        if hit:
            if dokillb:
                for s in hit:
                    s.kill()
            hits[a] = hit
    if dokilla:
        for a in hits:
            a.kill()
    return hits


class World:
    """Stato del mondo condiviso e navi; step() avanza di un passo (dt = 1).

    Args:
        n_ships: numero di navi (1 in training e single player, 2 in coop)
        pulse_inputs: per nave, True se missile e bomba arrivano come keydown
            (tastiera) invece che come output tenuti (rete); vedi Ship.
            Default: tutte False
        seed: seed della prima partita (reset); None = casuale
        listen: True per raccogliere gli eventi in `events`

    La nave 0 e' la nave "primaria": quando perde l'ultima vita la partita
    finisce (done). Le altre vengono solo eliminate.
    """

    def __init__(self, n_ships=1, pulse_inputs=None, seed=None, listen=False):
        if pulse_inputs is None:
            pulse_inputs = (False,) * n_ships
        if len(pulse_inputs) != n_ships:
            raise ValueError("pulse_inputs deve avere un valore per nave")

        # Gruppi di sprite condivisi (proiettili e missili sono per nave)
        self.enemies = pygame.sprite.Group()
        self.asteroids = pygame.sprite.Group()
        self.powerups = pygame.sprite.Group()
        self.enemy_bullets = pygame.sprite.Group()

        self.ships = [Ship(i, pulse_inputs=pulse_inputs[i]) for i in range(n_ships)]
        self.level_manager = LevelManager()
        self.rng = random.Random()
        self.events = []
        self.listen = listen
        self.reset(seed)

    # ── Eventi ──

    @property
    def listen(self):
        """True se gli eventi del passo vengono raccolti in `events`."""
        return self._listen

    @listen.setter
    def listen(self, value):
        self._listen = bool(value)
        self.emit = self.events.append if self._listen else _no_emit
        if not self._listen:
            self.events.clear()

    # ── Stato ──

    @property
    def frame_count(self):
        """Alias di `tick` (nome storico letto da trainer e strumenti)."""
        return self.tick

    @frame_count.setter
    def frame_count(self, value):
        self.tick = value

    def reset(self, seed=None):
        """Nuova partita con l'RNG privato riseminato da `seed`.

        Con None il seed e' estratto a caso (SystemRandom) e resta in
        `self.seed`: chi registra la partita (HumanRecorder) lo salva.
        """
        if seed is None:
            seed = random.SystemRandom().randrange(2 ** 32)
        self.seed = seed
        self.rng.seed(seed)
        for ship in self.ships:
            ship.reset()
        self.enemies.empty()
        self.asteroids.empty()
        self.powerups.empty()
        self.enemy_bullets.empty()
        self.level_manager.reset()
        self.tick = 0
        self.score = 0
        # Bomba lv8: freeze degli spawn, globale (tick)
        self.bomb_freeze_until = 0
        # Spawn timers (tick)
        self.last_enemy_spawn = 0
        self.last_asteroid_spawn = 0
        self.last_powerup_spawn = 0
        # Contatori di spawn: varianti estetiche senza consumare RNG
        self.enemies_spawned = 0
        self.asteroids_spawned = 0
        self.done = False
        self.events.clear()

    def now_ms(self):
        """Tempo virtuale in ms: tick * (1000 / FPS), troncato."""
        return int(self.tick * MS_PER_FRAME)

    def observation(self, index=0):
        """Osservazione (build_observation) della nave `index`."""
        return build_observation(
            self.ships[index].player, self.enemies, self.asteroids,
            self.enemy_bullets, self.powerups,
            self.level_manager, self.now_ms()
        )

    def aimed_target(self, x, y):
        """Bersaglio dei nemici 'aimed': la nave non eliminata piu' vicina.

        Valutato a ogni sparo (non allo spawn); a parita' vince l'indice
        minore. Con una sola nave e' sempre il suo Player.
        """
        best = None
        best_d = 0
        for ship in self.ships:
            if ship.eliminated:
                continue
            r = ship.player.rect
            d = (r.centerx - x) ** 2 + (r.centery - y) ** 2
            if best is None or d < best_d:
                best, best_d = ship.player, d
        return best

    def close(self):
        """Svuota tutti i gruppi."""
        for ship in self.ships:
            ship.bullets.empty()
            ship.missiles.empty()
        self.enemies.empty()
        self.asteroids.empty()
        self.powerups.empty()
        self.enemy_bullets.empty()

    # ── Passo ──

    def step(self, actions, dt=1.0):
        """Avanza di un passo.

        Args:
            actions: sequenza con un dict di azioni per nave (vedi
                src/ai/controller.py), o None per una nave senza input; le
                navi eliminate ignorano le azioni
            dt: passo (1.0: le velocita' sono in px per passo a FPS)

        Ritorna done. Dopo il passo, su ogni nave: lives_lost aggiornato,
        approach_delta, shot_this_frame e step_pickups del passo; in
        `events` gli eventi del passo (se `listen`).
        """
        if self.done:
            return True

        self.events.clear()
        self.tick += 1
        now = self.now_ms()
        ships = self.ships
        active = []
        for ship in ships:
            ship.step_pickups = []
            if not ship.eliminated:
                ship._prev_lives = ship.player.lives
                active.append(ship)

        n_actions = len(actions)
        for i, ship in enumerate(ships):
            if not ship.eliminated:
                act = actions[i] if i < n_actions else None
                self._apply_actions(ship, act or _NO_ACTIONS, dt, now)
        self._update(dt, now)

        for ship in active:
            lives_delta = ship._prev_lives - ship.player.lives
            if lives_delta > 0:
                ship.lives_lost += lives_delta
            self._track_near_misses(ship)
        return self.done

    def _apply_actions(self, ship, actions, dt, now):
        """Azioni di una nave: movimento, invincibilita', sparo, missile, bomba."""
        player = ship.player
        speed = player.upgrades.player_speed
        vertical = actions.get('vertical', 0)
        dx = actions.get('horizontal', 0) * speed
        dy = vertical * speed
        ship.last_vertical = vertical

        # Power-up piu' vicino nella sua posizione attuale (scorre dopo, in
        # _update): la distanza prima e dopo il movimento isola il contributo
        # della nave, lo scorrimento del power-up non conta
        rect = player.rect
        pos_before = rect.topleft
        target = None
        if self.powerups:
            px, py = rect.center
            target = min(
                self.powerups.sprites(),
                key=lambda p: (p.rect.centerx - px) ** 2 + (p.rect.centery - py) ** 2
            )
            dist_before = (target.rect.centerx - px) ** 2 + (target.rect.centery - py) ** 2

        # Unico movimento delle navi (sub-pixel + clamp)
        player.move(dx, dy, dt)

        # Inattivita' misurata sullo spostamento reale: anche premere contro
        # il bordo (rect invariato dopo il clamp) conta come fermo
        rect = player.rect
        if rect.topleft == pos_before:
            ship.idle_frames += 1
        ship.approach_delta = 0
        if target is not None:
            px, py = rect.center
            dist_after = (target.rect.centerx - px) ** 2 + (target.rect.centery - py) ** 2
            if dist_after < dist_before:
                ship.approach_delta = 1
            elif dist_after > dist_before:
                ship.approach_delta = -1
            ship.powerup_approach_frames += ship.approach_delta

        # Invincibilita' (lampeggio)
        if player.invincible:
            inv_time = player.upgrades.invincible_time
            if now - player.invincible_timer >= inv_time:
                player.invincible = False
                player.visible = True
            else:
                player.blink_timer += 1
                player.visible = (player.blink_timer // 3) % 2 == 0

        # Sparo
        ship.shot_this_frame = False
        if actions.get('shoot', False):
            bullets_before = len(ship.bullets)
            player.shoot(ship.bullets, now)
            fired = len(ship.bullets) - bullets_before
            if fired > 0:
                ship.shots_fired += 1
                ship.shot_this_frame = True
                self.emit(('shot_fired', rect.right, rect.centery, ship.index,
                           {'tier': player.tier, 'bullets': fired}))

        # Missile: con l'output tenuto alto parte appena consentito, al
        # massimo uno ogni missile_interval ms (0 per i keydown della tastiera)
        if actions.get('missile', False):
            if (now >= ship.next_missile_at
                    and player.shoot_missile(ship.missiles, self.enemies)):
                ship.next_missile_at = now + ship.missile_interval
                ship.missiles_fired += 1
                self.emit(('missile_fired', rect.right, rect.centery, ship.index, None))

        # Bomba sul fronte di salita (come il KEYDOWN umano): tenere alto
        # l'output non svuota le scorte in passi consecutivi
        bomb = bool(actions.get('bomb', False))
        if bomb and (ship.pulse_inputs or not ship.prev_bomb) and player.bombs > 0:
            self._use_bomb(ship)
        ship.prev_bomb = bomb

    def _update(self, dt, now):
        """Movimento delle entita', spawn, punti e collisioni."""
        lm = self.level_manager
        ships = self.ships
        rng = self.rng

        for ship in ships:
            ship.bullets.update(dt)
        # Snapshot: un missile esaurito o uscito dallo schermo lascia il gruppo
        # dentro update(), ma le kill del suo ultimo passo vanno contate
        live_missiles = []
        for ship in ships:
            live_missiles.append(ship.missiles.sprites())
            ship.missiles.update(dt)
        # Schivate: nemici e asteroidi che escono dallo schermo (l'unico modo
        # di lasciare il gruppo dentro update(): missili, proiettili e bomba
        # uccidono altrove) dopo un near-miss della nave senza averla colpita;
        # un asteroide che colpisce resta in gioco
        enemies_before = self.enemies.sprites()
        self.enemies.update(dt, now)
        if len(self.enemies) < len(enemies_before):
            for e in enemies_before:
                if not e.alive():
                    mask = getattr(e, '_near_mask', 0)
                    if mask:
                        for ship in ships:
                            if mask & ship.bit:
                                ship.dodges += 1
        asteroids_before = self.asteroids.sprites()
        self.asteroids.update(dt)
        if len(self.asteroids) < len(asteroids_before):
            for a in asteroids_before:
                if not a.alive():
                    mask = getattr(a, '_near_mask', 0) & ~getattr(a, '_hit_mask', 0)
                    if mask:
                        for ship in ships:
                            if mask & ship.bit:
                                ship.dodges += 1
        self.powerups.update(dt)
        self.enemy_bullets.update(dt)
        lm.update(dt, FPS)

        frozen = self.tick < self.bomb_freeze_until

        # Spawn nemici
        enemy_delay_frames = lm.enemy_spawn_delay / MS_PER_FRAME
        if not frozen and (self.tick - self.last_enemy_spawn) >= enemy_delay_frames:
            self.last_enemy_spawn = self.tick
            shoot_type, shoot_delay = lm.pick_shoot_config(rng)
            self.enemies.add(Enemy(
                rng, now,
                speed_min=lm.enemy_speed_min,
                speed_max=lm.enemy_speed_max,
                shoot_type=shoot_type,
                shoot_delay=shoot_delay,
                enemy_bullets=self.enemy_bullets,
                aim=self.aimed_target,
                variant=self.enemies_spawned % ENEMY_VARIANTS,
            ))
            self.enemies_spawned += 1

        # Spawn asteroidi
        asteroid_delay_frames = lm.asteroid_spawn_delay / MS_PER_FRAME
        if not frozen and (self.tick - self.last_asteroid_spawn) >= asteroid_delay_frames:
            self.last_asteroid_spawn = self.tick
            self.asteroids.add(Asteroid(
                rng,
                speed_min=lm.asteroid_speed_min,
                speed_max=lm.asteroid_speed_max,
                size_min=lm.asteroid_size_min,
                size_max=lm.asteroid_size_max,
                variant=self.asteroids_spawned % ASTEROID_VARIANTS,
            ))
            self.asteroids_spawned += 1

        # Spawn power-up missili
        powerup_delay_frames = lm.powerup_spawn_delay / MS_PER_FRAME
        if (self.tick - self.last_powerup_spawn) >= powerup_delay_frames:
            self.last_powerup_spawn = self.tick
            self.powerups.add(MissilePowerUp(rng))

        # Punti, armi e raccolta, nave per nave
        for ship, snapshot in zip(ships, live_missiles):
            if ship.eliminated:
                continue
            self._score_ship(ship, snapshot)

        # Level-up
        if lm.check_levelup(self.score):
            self.emit(('level_up', None, None, None, {'level': lm.level}))

        # Collisioni con le navi: la nave 0 che perde l'ultima vita chiude il
        # passo (niente altri danni)
        for ship in ships:
            if ship.eliminated:
                continue
            if not self._collide_ship(ship, now) and ship.index == 0:
                return

    def _score_ship(self, ship, live_missiles):
        """Proiettili e missili di `ship` contro i bersagli, poi i pickup."""
        player = ship.player
        emit = self.emit
        idx = ship.index

        # Collisioni proiettile-nemico
        hits = groupcollide_fast(ship.bullets, self.enemies, True, True)
        for bullet, enemies_hit in hits.items():
            self.score += len(enemies_hit) * 100
            ship.enemies_killed += len(enemies_hit)
            ship.shots_hit += 1
            for enemy in enemies_hit:
                x, y = enemy.rect.center
                emit(('enemy_killed', x, y, idx, {'cause': 'bullet', 'kind': enemy.kind}))
                self._try_drop_powerup(x, y)

        # Punti dai missili (anche quelli usciti dal gruppo in questo passo)
        for missile in live_missiles:
            if missile.total_kills > 0:
                self.score += missile.total_kills * 150
                ship.missile_kills += missile.total_kills
                missile.total_kills = 0
            for x, y, kind in missile.kill_positions:
                emit(('enemy_killed', x, y, idx, {'cause': 'missile', 'kind': kind}))
                self._try_drop_powerup(x, y)
            missile.kill_positions.clear()

        # Collisioni proiettile-asteroide (dopo quelle coi nemici: un
        # proiettile su nemico e asteroide uccide il nemico)
        ast_hits = groupcollide_fast(ship.bullets, self.asteroids, True, False)
        for bullet, asts in ast_hits.items():
            emit(('asteroid_hit', bullet.rect.right, bullet.rect.centery, idx,
                  {'kind': asts[0].kind}))

        # Raccolta power-up
        collected = pygame.sprite.spritecollide(player, self.powerups, True)
        for pu in collected:
            if isinstance(pu, MissilePowerUp):
                ship.missiles_collected += 1
                player.missiles += 1
                ship.step_pickups.append('missile')
                emit(('pickup_collected', pu.rect.centerx, pu.rect.centery, idx,
                      {'ptype': 'missile', 'level': player.missiles}))
            elif isinstance(pu, PowerUp):
                ship.powerups_collected += 1
                player.collect_powerup(pu.ptype)
                ship.step_pickups.append(pu.ptype)
                emit(('pickup_collected', pu.rect.centerx, pu.rect.centery, idx,
                      {'ptype': pu.ptype, 'level': player.upgrades.levels[pu.ptype]}))

    def _collide_ship(self, ship, now):
        """Danni a `ship` da nemici, asteroidi e proiettili nemici.

        Ritorna False se la nave ha perso l'ultima vita in questo passo.
        """
        player = ship.player
        # Campo protettivo bomba lv10: solo quello lanciato da questa nave
        bomb_field_active = self.tick < ship.bomb_field_until

        # Collisione nave-nemico
        if not player.invincible and not bomb_field_active:
            hit_enemy = pygame.sprite.spritecollideany(player, self.enemies)
            if hit_enemy:
                hit_enemy.kill()
                x, y = hit_enemy.rect.center
                self.emit(('enemy_killed', x, y, ship.index,
                           {'cause': 'ram', 'kind': hit_enemy.kind}))
                if not self._take_hit(ship, now, 'enemy'):
                    return False

        # Collisione nave-asteroide
        if not player.invincible and not bomb_field_active:
            hit_ast = pygame.sprite.spritecollideany(player, self.asteroids)
            if hit_ast:
                # Uscendo non conta come schivata per questa nave
                hit_ast._hit_mask = getattr(hit_ast, '_hit_mask', 0) | ship.bit
                if not self._take_hit(ship, now, 'asteroid'):
                    return False

        # Collisione proiettile nemico -> nave
        if not player.invincible and not bomb_field_active:
            eb_hit = pygame.sprite.spritecollideany(player, self.enemy_bullets)
            if eb_hit:
                eb_hit.kill()
                if not self._take_hit(ship, now, 'bullet'):
                    return False
        return True

    def _take_hit(self, ship, now, source):
        """Colpo alla nave, con conteggio scudo. Ritorna True se e' viva."""
        player = ship.player
        shield_before = player.shield_hp
        lives_before = player.lives
        alive = player.hit(now)
        x, y = player.rect.center
        if shield_before > 0 and player.shield_hp < shield_before:
            ship.shield_hits += 1
            if player.shield_just_broke:
                self.emit(('shield_break', x, y, ship.index, None))
            else:
                self.emit(('shield_hit', x, y, ship.index, {'hp': player.shield_hp}))
        if player.shield_just_broke:
            ship.shield_breaks += 1
        if player.lives < lives_before:
            self.emit(('ship_hit', x, y, ship.index,
                       {'lives': max(0, player.lives), 'source': source}))
        if alive:
            return True
        ship.eliminated = True
        if ship.index == 0:
            self.done = True
            self.emit(('game_over', x, y, 0, {'score': self.score}))
        else:
            # Nave secondaria fuori gioco: sparisce con le sue armi
            player.lives = 0
            player.visible = False
            ship.bullets.empty()
            ship.missiles.empty()
            self.emit(('ship_eliminated', x, y, ship.index, None))
        return False

    def _track_near_misses(self, ship):
        """Near-miss: sprite entro NEAR_MISS_DIST px, contati una volta per nave.

        Il marcatore e' una maschera di bit sullo sprite (non un set di id():
        CPython riusa gli indirizzi degli oggetti liberati) e serve anche alle
        schivate.
        """
        px = ship.player.rect.centerx
        py = ship.player.rect.centery
        bit = ship.bit
        near_d2 = _NEAR_MISS_D2
        for group in (self.enemy_bullets, self.enemies, self.asteroids):
            for sprite in group:
                mask = getattr(sprite, '_near_mask', 0)
                if mask & bit:
                    continue
                dx = sprite.rect.centerx - px
                dy = sprite.rect.centery - py
                if dx * dx + dy * dy < near_d2:
                    sprite._near_mask = mask | bit
                    ship.near_misses += 1

    def _try_drop_powerup(self, x, y):
        rng = self.rng
        if rng.random() < POWERUP_DROP_CHANCE:
            self.powerups.add(PowerUp(x, y, rng=rng))

    def _use_bomb(self, ship):
        """Bomba di `ship`, con i suoi livelli bomba.

        Distrugge nemici e proiettili nemici (e asteroidi da lv2); il freeze
        degli spawn (lv8) vale per tutti, il campo protettivo (lv10) protegge
        solo la nave che l'ha lanciata.
        """
        player = ship.player
        if not player.use_bomb():
            return
        ship.bombs_used += 1
        up = player.upgrades
        score_mult = 2 if up.bomb_double_score else 1
        emit = self.emit
        idx = ship.index

        kills = 0
        for enemy in list(self.enemies):
            self.score += 100 * score_mult
            ship.bomb_kills += 1
            kills += 1
            emit(('enemy_killed', enemy.rect.centerx, enemy.rect.centery, idx,
                  {'cause': 'bomb', 'kind': enemy.kind}))
            enemy.kill()

        self.enemy_bullets.empty()

        if up.bomb_destroys_asteroids:
            for ast in list(self.asteroids):
                emit(('asteroid_destroyed', ast.rect.centerx, ast.rect.centery, idx,
                      {'kind': ast.kind}))
                ast.kill()

        if up.bomb_freeze_spawn:
            self.bomb_freeze_until = self.tick + int(BOMB_FREEZE_DURATION / MS_PER_FRAME)

        if up.bomb_shield_field:
            ship.bomb_field_until = self.tick + int(BOMB_FIELD_DURATION / MS_PER_FRAME)

        x, y = player.rect.center
        emit(('bomb_used', x, y, idx, {'kills': kills}))
