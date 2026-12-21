"""Nucleo di simulazione unico: stato e passo del mondo per N navi.

World contiene le regole di gioco (azioni delle navi, movimento delle
entita', spawn, collisioni, power-up, bombe, livelli) e nient'altro: niente
audio, HUD, sfondo o rendering. Lo usano GameEnv (training, una nave), Game
single player (una nave umana) e Game coop (umano + rete).

Tempo virtuale: dentro step() `pygame.time.get_ticks` restituisce
`frame_count * (1000 / FPS)` (monkey-patch ripristinato nel finally), quindi
cooldown, invincibilita' e fire delay delle entita' seguono i passi e non il
tempo reale. Il random e' ancora quello globale (lo risemina reset(seed)).

Ordine di un passo (riferimento: il vecchio GameEnv._apply_actions/_update):
1. per ogni nave attiva, in ordine di indice: movimento, invincibilita',
   sparo, missile, bomba (_apply_actions);
2. update di proiettili e missili delle navi, nemici, asteroidi, power-up,
   esplosioni, proiettili nemici, LevelManager;
3. spawn di nemici, asteroidi e pickup missili;
4. per ogni nave: proiettili contro nemici, punti dei missili, proiettili
   contro asteroidi, raccolta power-up;
5. level-up;
6. per ogni nave: collisioni con nemici, asteroidi e proiettili nemici. Se la
   nave 0 perde l'ultima vita il passo finisce li' (done); un'altra nave
   viene eliminata (proiettili e missili svuotati) e il passo continua;
7. near-miss per nave (anche nel passo del game over).
Con una nave e' esattamente il vecchio GameEnv (golden bit per bit).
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
from src.explosion import Explosion
from src.level import LevelManager
from src.powerup import PowerUp
from src.sim.obs import build_observation
from src.sim.ship import Ship

MS_PER_FRAME = 1000.0 / FPS  # ~16.7 ms a 60 FPS

# Distanza (px, centro-centro) entro cui uno sprite conta come near-miss
NEAR_MISS_DIST = 60

# Azioni di una nave senza input (resta ferma; l'invincibilita' scorre)
_NO_ACTIONS = {}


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

    La nave 0 e' la nave "primaria": quando perde l'ultima vita la partita
    finisce (done). Le altre vengono solo eliminate.
    """

    def __init__(self, n_ships=1, pulse_inputs=None):
        if pulse_inputs is None:
            pulse_inputs = (False,) * n_ships
        if len(pulse_inputs) != n_ships:
            raise ValueError("pulse_inputs deve avere un valore per nave")

        # Gruppi di sprite condivisi (proiettili e missili sono per nave)
        self.enemies = pygame.sprite.Group()
        self.asteroids = pygame.sprite.Group()
        self.powerups = pygame.sprite.Group()
        self.explosions = pygame.sprite.Group()
        self.enemy_bullets = pygame.sprite.Group()

        self.ships = [Ship(i, pulse_inputs=pulse_inputs[i]) for i in range(n_ships)]
        self.level_manager = LevelManager()
        self._original_get_ticks = None
        self._reset_state()

    # ── Stato ──

    def _reset_state(self):
        self.frame_count = 0
        self.score = 0
        # Bomba lv8: freeze degli spawn, globale (frame)
        self.bomb_freeze_until = 0
        # Spawn timers (frame)
        self.last_enemy_spawn = 0
        self.last_asteroid_spawn = 0
        self.last_powerup_spawn = 0
        self.done = False

    def reset(self, seed=None):
        """Nuova partita; con `seed` risemina il random globale (per primo)."""
        if seed is not None:
            random.seed(seed)
        for ship in self.ships:
            ship.reset()
        self.enemies.empty()
        self.asteroids.empty()
        self.powerups.empty()
        self.explosions.empty()
        self.enemy_bullets.empty()
        self.level_manager.reset()
        self._reset_state()

    def now_ms(self):
        """Tempo virtuale in ms: frame_count * (1000 / FPS), troncato."""
        return int(self.frame_count * MS_PER_FRAME)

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
        self.explosions.empty()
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
        approach_delta, shot_this_frame e step_pickups del passo.
        """
        if self.done:
            return True

        self.frame_count += 1
        ships = self.ships
        active = []
        for ship in ships:
            ship.step_pickups = []
            if not ship.eliminated:
                ship._prev_lives = ship.player.lives
                active.append(ship)

        # Tempo virtuale deterministico per tutte le entita'
        self._original_get_ticks = pygame.time.get_ticks
        pygame.time.get_ticks = self.now_ms
        try:
            n_actions = len(actions)
            for i, ship in enumerate(ships):
                if not ship.eliminated:
                    act = actions[i] if i < n_actions else None
                    self._apply_actions(ship, act or _NO_ACTIONS, dt)
            self._update(dt)
        finally:
            pygame.time.get_ticks = self._original_get_ticks
            self._original_get_ticks = None

        for ship in active:
            lives_delta = ship._prev_lives - ship.player.lives
            if lives_delta > 0:
                ship.lives_lost += lives_delta
            self._track_near_misses(ship)
        return self.done

    def _apply_actions(self, ship, actions, dt):
        """Azioni di una nave: movimento, invincibilita', sparo, missile, bomba."""
        player = ship.player
        speed = player.upgrades.player_speed
        dx = actions.get('horizontal', 0) * speed
        dy = actions.get('vertical', 0) * speed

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
            now = self.now_ms()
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
            player.shoot(ship.bullets)
            if len(ship.bullets) > bullets_before:
                ship.shots_fired += 1
                ship.shot_this_frame = True

        # Missile: con l'output tenuto alto parte appena consentito, al
        # massimo uno ogni missile_interval ms (0 per i keydown della tastiera)
        if actions.get('missile', False):
            now = self.now_ms()
            if (now >= ship.next_missile_at
                    and player.shoot_missile(ship.missiles, self.enemies)):
                ship.next_missile_at = now + ship.missile_interval
                ship.missiles_fired += 1

        # Bomba sul fronte di salita (come il KEYDOWN umano): tenere alto
        # l'output non svuota le scorte in passi consecutivi
        bomb = bool(actions.get('bomb', False))
        if bomb and (ship.pulse_inputs or not ship.prev_bomb) and player.bombs > 0:
            self._use_bomb(ship)
        ship.prev_bomb = bomb

    def _update(self, dt):
        """Movimento delle entita', spawn, punti e collisioni."""
        lm = self.level_manager
        ships = self.ships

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
        self.enemies.update(dt)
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
        self.explosions.update(dt)
        self.enemy_bullets.update(dt)
        lm.update(dt, FPS)

        frozen = self.frame_count < self.bomb_freeze_until

        # Spawn nemici
        enemy_delay_frames = lm.enemy_spawn_delay / MS_PER_FRAME
        if not frozen and (self.frame_count - self.last_enemy_spawn) >= enemy_delay_frames:
            self.last_enemy_spawn = self.frame_count
            shoot_type, shoot_delay = lm.pick_shoot_config()
            self.enemies.add(Enemy(
                speed_min=lm.enemy_speed_min,
                speed_max=lm.enemy_speed_max,
                shoot_type=shoot_type,
                shoot_delay=shoot_delay,
                enemy_bullets=self.enemy_bullets,
                aim=self.aimed_target,
            ))

        # Spawn asteroidi
        asteroid_delay_frames = lm.asteroid_spawn_delay / MS_PER_FRAME
        if not frozen and (self.frame_count - self.last_asteroid_spawn) >= asteroid_delay_frames:
            self.last_asteroid_spawn = self.frame_count
            self.asteroids.add(Asteroid(
                speed_min=lm.asteroid_speed_min,
                speed_max=lm.asteroid_speed_max,
                size_min=lm.asteroid_size_min,
                size_max=lm.asteroid_size_max,
            ))

        # Spawn power-up missili
        powerup_delay_frames = lm.powerup_spawn_delay / MS_PER_FRAME
        if (self.frame_count - self.last_powerup_spawn) >= powerup_delay_frames:
            self.last_powerup_spawn = self.frame_count
            self.powerups.add(MissilePowerUp())

        # Punti, armi e raccolta, nave per nave
        for ship, snapshot in zip(ships, live_missiles):
            if ship.eliminated:
                continue
            self._score_ship(ship, snapshot)

        # Level-up
        lm.check_levelup(self.score)

        # Collisioni con le navi: la nave 0 che perde l'ultima vita chiude il
        # passo (niente altri danni), come il vecchio GameEnv
        for ship in ships:
            if ship.eliminated:
                continue
            if not self._collide_ship(ship) and ship.index == 0:
                return

    def _score_ship(self, ship, live_missiles):
        """Proiettili e missili di `ship` contro i bersagli, poi i pickup."""
        player = ship.player

        # Collisioni proiettile-nemico
        hits = groupcollide_fast(ship.bullets, self.enemies, True, True)
        for bullet, enemies_hit in hits.items():
            self.score += len(enemies_hit) * 100
            ship.enemies_killed += len(enemies_hit)
            ship.shots_hit += 1
            for enemy in enemies_hit:
                self.explosions.add(Explosion(enemy.rect.centerx, enemy.rect.centery))
                self._try_drop_powerup(enemy.rect.centerx, enemy.rect.centery)

        # Punti dai missili (anche quelli usciti dal gruppo in questo passo)
        for missile in live_missiles:
            if missile.total_kills > 0:
                self.score += missile.total_kills * 150
                ship.missile_kills += missile.total_kills
                missile.total_kills = 0
            for pos in missile.kill_positions:
                self.explosions.add(Explosion(*pos))
                self._try_drop_powerup(*pos)
            missile.kill_positions.clear()

        # Collisioni proiettile-asteroide (dopo quelle coi nemici: un
        # proiettile su nemico e asteroide uccide il nemico)
        ast_hits = groupcollide_fast(ship.bullets, self.asteroids, True, False)
        for bullet in ast_hits:
            self.explosions.add(Explosion(bullet.rect.centerx, bullet.rect.centery))

        # Raccolta power-up
        collected = pygame.sprite.spritecollide(player, self.powerups, True)
        for pu in collected:
            if isinstance(pu, MissilePowerUp):
                ship.missiles_collected += 1
                player.missiles += 1
                ship.step_pickups.append('missile')
            elif isinstance(pu, PowerUp):
                ship.powerups_collected += 1
                player.collect_powerup(pu.ptype)
                ship.step_pickups.append(pu.ptype)

    def _collide_ship(self, ship):
        """Danni a `ship` da nemici, asteroidi e proiettili nemici.

        Ritorna False se la nave ha perso l'ultima vita in questo passo.
        """
        player = ship.player
        # Campo protettivo bomba lv10: solo quello lanciato da questa nave
        bomb_field_active = self.frame_count < ship.bomb_field_until

        # Collisione nave-nemico
        if not player.invincible and not bomb_field_active:
            hit_enemy = pygame.sprite.spritecollideany(player, self.enemies)
            if hit_enemy:
                hit_enemy.kill()
                if not self._take_hit(ship):
                    return False

        # Collisione nave-asteroide
        if not player.invincible and not bomb_field_active:
            hit_ast = pygame.sprite.spritecollideany(player, self.asteroids)
            if hit_ast:
                # Uscendo non conta come schivata per questa nave
                hit_ast._hit_mask = getattr(hit_ast, '_hit_mask', 0) | ship.bit
                if not self._take_hit(ship):
                    return False

        # Collisione proiettile nemico -> nave
        if not player.invincible and not bomb_field_active:
            eb_hit = pygame.sprite.spritecollideany(player, self.enemy_bullets)
            if eb_hit:
                eb_hit.kill()
                if not self._take_hit(ship):
                    return False
        return True

    def _take_hit(self, ship):
        """Colpo alla nave, con conteggio scudo. Ritorna True se e' viva."""
        player = ship.player
        shield_before = player.shield_hp
        alive = player.hit()
        if shield_before > 0 and player.shield_hp < shield_before:
            ship.shield_hits += 1
        if player.shield_just_broke:
            ship.shield_breaks += 1
        if alive:
            return True
        ship.eliminated = True
        if ship.index == 0:
            self.done = True
        else:
            # Nave secondaria fuori gioco: sparisce con le sue armi
            player.lives = 0
            player.visible = False
            ship.bullets.empty()
            ship.missiles.empty()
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
        near_dist = NEAR_MISS_DIST
        for group in (self.enemy_bullets, self.enemies, self.asteroids):
            for sprite in group:
                mask = getattr(sprite, '_near_mask', 0)
                if mask & bit:
                    continue
                dx = sprite.rect.centerx - px
                dy = sprite.rect.centery - py
                dist = (dx * dx + dy * dy) ** 0.5
                if dist < near_dist:
                    sprite._near_mask = mask | bit
                    ship.near_misses += 1

    def _try_drop_powerup(self, x, y):
        if random.random() < POWERUP_DROP_CHANCE:
            self.powerups.add(PowerUp(x, y))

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

        for enemy in list(self.enemies):
            self.score += 100 * score_mult
            ship.bomb_kills += 1
            self.explosions.add(Explosion(enemy.rect.centerx, enemy.rect.centery))
            enemy.kill()

        self.enemy_bullets.empty()

        if up.bomb_destroys_asteroids:
            for ast in list(self.asteroids):
                self.explosions.add(Explosion(ast.rect.centerx, ast.rect.centery))
                ast.kill()

        if up.bomb_freeze_spawn:
            self.bomb_freeze_until = self.frame_count + int(BOMB_FREEZE_DURATION / MS_PER_FRAME)

        if up.bomb_shield_field:
            ship.bomb_field_until = self.frame_count + int(BOMB_FIELD_DURATION / MS_PER_FRAME)
