"""Nucleo di simulazione unico: stato e passo del mondo per N navi.

World contiene le regole di gioco (azioni delle navi, movimento delle
entita', danni, punti, power-up, bombe, vite) e nient'altro: niente audio,
HUD, sfondo, esplosioni o rendering. Cosa compare e quando lo decide il
director (`src/sim/director.py`, EndlessDirector per l'Endless); i
comportamenti dei nemici sono in `src/sim/enemies.py`, la tabella delle
difficolta' in `src/sim/difficulty.py`. Lo usano GameEnv (training, una nave,
Normal), Game single player e Game coop.

Tempo e caso espliciti:
- `tick` intero, +1 a ogni step(); il tempo in ms che leggono cooldown,
  invincibilita' e fuoco nemico e' `now_ms()` = int(tick * 1000 / FPS) e le
  entita' lo ricevono come argomento (nessun orologio proprio);
- `rng` = random.Random(seed) privato per tutto il caso della simulazione
  (ondate, quote, elite, campi di asteroidi, drop): il `random` globale non
  viene ne' letto ne' riseminato. Le varianti estetiche delle entita'
  arrivano da contatori di spawn e non consumano RNG.

Regole dell'Endless (rules v4):
- danno unico: proiettile 1, missile homing perforante con MISSILE_DAMAGE (5)
  punti in tutto, bomba e speronamento uccidono; ogni danno a un nemico passa
  da `damage_enemy`, che alla morte assegna i punti (speronamento: meta',
  senza drop; elite: doppi), aggiorna i contatori per arma, tira il drop ed
  emette `enemy_killed` con la causa;
- asteroidi distruttibili (HP 2/4/8), assorbono i proiettili, il grande si
  divide in due piccoli, ASTEROID_POINTS (25) punti ciascuno; la bomba li
  distrugge sempre (senza divisione);
- drop dei potenziamenti POWERUP_DROP_CHANCE (10%) con pity: alla
  POWERUP_PITY_KILLS-esima (12) uccisione a secco il drop e' garantito; il
  Bulwark lascia sempre un drop. Tirano il drop solo le uccisioni a
  proiettile e missile (la bomba solo il drop garantito del Bulwark); Il tipo e' pesato verso la traccia piu'
  bassa della nave che ha ucciso (DROP_WEIGHT x (5 - livello + 1)^2, la bomba a
  peso dimezzato); lo scudo raccolto ricarica 1 punto. Un potenziamento
  gia' al massimo (o un missile oltre MISSILE_CAP) vale MAXED_PICKUP_POINTS;
- vita extra alle soglie EXTRA_LIFE_SCORES e poi ogni EXTRA_LIFE_STEP punti,
  fino a LIVES_CAP vite; alla vita persa -1 livello arma (non su Easy) e i
  proiettili nemici in volo spariscono; su Easy il colpo che costerebbe una
  vita consuma invece una bomba, se c'e'.

Eventi: `events` e' la lista delle tuple (tipo, x, y, nave, dati) del passo,
svuotata a inizio step(); `emit` e' un no-op finche' `listen` e' False
(headless: training e golden non pagano niente). Audio, effetti, HUD e
hit-stop sono listener fuori dal nucleo: accenderli non cambia la partita.
Tipi (EVENT_TYPES):
    shot_fired       muzzle, nave, {'tier', 'bullets'}
    missile_fired    muzzle, nave, None
    bomb_used        centro nave, nave, {'kills', 'auto'}
    enemy_hit        centro nemico, nave, {'kind', 'hp', 'cause'} (colpito, vivo)
    enemy_killed     centro nemico, nave o None, {'cause', 'kind', 'elite',
                     'points'}; cause: 'bullet', 'missile', 'bomb', 'ram'
    enemy_shot       origine del proiettile, None, None (sparo nemico, solo
                     per i listener: l'audio)
    telegraph_start  centro nemico, None, {'kind', 'tx', 'ty', 'ticks'}:
                     Charger (carica lungo la corsia) e Gunner (colpo mirato
                     verso (tx, ty)) tra `ticks` passi
    asteroid_hit     punto d'impatto del proiettile, nave, {'kind'}
    asteroid_destroyed centro, nave, {'kind', 'cause'} ('bullet', 'bomb')
    shield_hit       centro nave, nave, {'hp'}
    shield_break     centro nave, nave, None
    ship_hit         centro nave, nave, {'lives', 'source'} (vita persa)
    weapon_down      centro nave, nave, {'level'} (livello arma perso)
    extra_life       centro nave, nave, {'lives'}
    ship_eliminated  centro nave, nave, None (nave secondaria senza vite)
    pickup_collected centro pickup, nave, {'ptype', 'level', 'maxed'}
    level_up         None, None, None, {'level', 'rank'} (nuovo rank)
    biome_change     None, None, None, {'biome', 'rank'} (ogni 2 rank)
    hazard_start     None, None, None, {'ticks'} (campo di asteroidi)
    game_over        centro nave 0, 0, {'score'}

Eventi della campagna (mode='campaign', src/sim/stage_director.py e
src/sim/boss.py; nell'Endless non compaiono mai):
    boss_warning     None, None, None, {'boss', 'final', 'ticks'} (avviso,
                     checkpoint "boss" se e' il boss dello stage)
    boss_spawn       centro, None, {'boss', 'hp_max', 'final', 'name'}
    boss_hit         parte colpita, nave, {'boss', 'hp', 'hp_max'} (con
                     'blocked' se assorbito)
    boss_phase       punto debole, None, {'boss', 'phase'} (con 'enrage')
    boss_death       punto debole, nave o None, {'boss', 'points'} (con
                     'escaped' se il boss fugge allo scadere del tempo)
    stage_clear      None, None, None, {'stage', 'bonus', 'no_miss', 'boss'}
    campaign_victory None, None, None, {} (dopo l'ultimo stage)

Ordine di un passo:
1. per ogni nave attiva, in ordine di indice: movimento, invincibilita',
   sparo, missile, bomba (_apply_actions);
2. update di proiettili e missili delle navi, nemici (movimento, telegraph,
   fuoco), asteroidi, power-up, proiettili nemici;
3. director: rank, pickup missili, campi di asteroidi, ondate (spawn);
4. per ogni nave: proiettili contro nemici, missili contro nemici,
   proiettili contro asteroidi, raccolta power-up;
5. vite extra;
6. per ogni nave: collisioni con nemici (speronamento), asteroidi e
   proiettili nemici. Se la nave 0 perde l'ultima vita il passo finisce li'
   (done); un'altra nave viene eliminata (armi svuotate) e il passo continua;
7. near-miss per nave (anche nel passo del game over).
"""

import random
import pygame
from settings import (
    FPS, SCREEN_WIDTH,
    POWERUP_DROP_CHANCE, POWERUP_PITY_KILLS, MAXED_PICKUP_POINTS,
    BOMB_FREEZE_DURATION, BOMB_FIELD_DURATION,
    ASTEROID_POINTS, MISSILE_CAP, ENEMY_BULLET_CAP,
    LIVES_CAP, EXTRA_LIFE_SCORES, EXTRA_LIFE_STEP,
)
from src.asteroid import Asteroid
from src.dims import ASTEROID
from src.enemy_bullet import EnemyBullet
from src.missile import MissilePowerUp
from src.powerup import PowerUp
from src.upgrades import CATEGORIES, DROP_WEIGHT
from src.sim.difficulty import get_difficulty
from src.sim.director import EndlessDirector, _weighted
from src.sim.enemies import Enemy
from src.sim.obs import build_observation
from src.sim.ship import Ship
from src.sim.sprites import SimGroup, first_collide

MS_PER_FRAME = 1000.0 / FPS  # ~16.7 ms a 60 FPS

# Versione delle regole della simulazione: cambia quando lo stesso seed con
# gli stessi input darebbe un'altra partita. Le sessioni umane v4 si
# rigiocano solo con la stessa versione (src/human_recorder.py).
# 1: M1 (1280x740, random globale, tempo con monkeypatch); 2: M2 (640x360,
# costanti dimezzate, hitbox fisse, tick e RNG privato); 3: M3 (regole
# definitive dell'Endless: archetipi con HP, director a rank, asteroidi
# distruttibili a campi, missile homing, pity, vite extra, difficolta'); 4: i
# Charger tengono ognuno la propria corsia (non si sovrappongono piu')
RULES_VERSION = 4

# Distanza (px logici, centro-centro) entro cui uno sprite conta come near-miss
NEAR_MISS_DIST = 30
_NEAR_MISS_D2 = NEAR_MISS_DIST * NEAR_MISS_DIST

# Forme degli asteroidi nell'atlas (variante estetica a rotazione)
ASTEROID_VARIANTS = 3
# Punti di un nemico elite rispetto al normale
ELITE_POINTS_MULT = 2
# Divisione dell'asteroide grande: due piccoli che si allontanano in verticale
SPLIT_INTO = {"l": "s"}
SPLIT_VY = 0.55

EVENT_TYPES = (
    'shot_fired', 'missile_fired', 'bomb_used', 'enemy_hit', 'enemy_killed',
    'enemy_shot', 'telegraph_start', 'asteroid_hit', 'asteroid_destroyed', 'shield_hit',
    'shield_break', 'ship_hit', 'weapon_down', 'extra_life', 'ship_eliminated',
    'pickup_collected', 'level_up', 'biome_change', 'hazard_start', 'game_over',
    # campagna (M6)
    'boss_warning', 'boss_spawn', 'boss_hit', 'boss_phase', 'boss_death',
    'stage_clear', 'campaign_victory',
)
MODES = ("endless", "campaign")

# Azioni di una nave senza input (resta ferma; l'invincibilita' scorre)
_NO_ACTIONS = {}


def _no_emit(event):
    """emit quando nessuno ascolta: niente lista, niente costo."""


def extra_life_threshold(index):
    """Punteggio della vita extra numero `index` (0, 1, ...)."""
    n = len(EXTRA_LIFE_SCORES)
    if index < n:
        return EXTRA_LIFE_SCORES[index]
    return EXTRA_LIFE_SCORES[-1] + (index - n + 1) * EXTRA_LIFE_STEP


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
        difficulty: 'easy', 'normal' (default, quella del training), 'hard'
            o una Difficulty (src/sim/difficulty.py)
        mode: 'endless' (default, EndlessDirector) o 'campaign'
            (StageDirector dello stage `stage`, dal checkpoint `section`:
            'start' o 'boss'); `loadout` (stage_director.Loadout) applicato a
            ogni reset: nave, punteggio e vite portati dallo stage prima

    Campagna: `boss` e' il boss in gioco (src/sim/boss.py) o None, letto
    dall'HUD; `boss_hazards` i suoi laser; `cleared` diventa True a fine
    stage (evento stage_clear). Nell'Endless `boss` resta None e
    `boss_hazards` vuoto: le regole sono identiche bit per bit.

    La nave 0 e' la nave "primaria": quando perde l'ultima vita la partita
    finisce (done). Le altre vengono solo eliminate.
    """

    def __init__(self, n_ships=1, pulse_inputs=None, seed=None, listen=False,
                 difficulty="normal", mode="endless", stage=1, section="start",
                 loadout=None):
        if pulse_inputs is None:
            pulse_inputs = (False,) * n_ships
        if len(pulse_inputs) != n_ships:
            raise ValueError("pulse_inputs deve avere un valore per nave")
        self.difficulty = get_difficulty(difficulty)
        if mode not in MODES:
            raise ValueError(f"modalita' sconosciuta: {mode!r}")
        self.mode = mode
        self.loadout = loadout

        # Gruppi di sprite condivisi (proiettili e missili sono per nave);
        # SimGroup: stessa semantica di pygame.sprite.Group, piu' veloce
        self.enemies = SimGroup()
        self.asteroids = SimGroup()
        self.powerups = SimGroup()
        self.enemy_bullets = SimGroup()
        # Campagna: laser dei boss (vuoto nell'Endless)
        self.boss_hazards = SimGroup()
        self.boss = None
        self.cleared = False

        self.ships = [Ship(i, pulse_inputs=pulse_inputs[i]) for i in range(n_ships)]
        self.rng = random.Random()
        self.events = []
        self.listen = listen
        self.tick = 0
        if mode == "campaign":
            from src.sim.stage_director import StageDirector
            self.director = StageDirector(self, stage, section)
        else:
            self.director = EndlessDirector(self)
        # Compatibilita': HUD, trainer e strumenti leggono level_manager.level
        # (il rank del director)
        self.level_manager = self.director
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

    @property
    def rank(self):
        return self.director.rank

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
            ship.reset(lives=self.difficulty.lives)
        self.enemies.empty()
        self.asteroids.empty()
        self.powerups.empty()
        self.enemy_bullets.empty()
        self.tick = 0
        self.score = 0
        # Bomba lv3+: freeze degli spawn, globale (tick)
        self.bomb_freeze_until = 0
        # Uccisioni consecutive senza drop (pity)
        self.dry_kills = 0
        # Vite extra gia' assegnate e soglia della prossima
        self.extra_lives = 0
        self.next_extra_life = extra_life_threshold(0)
        # Contatori di spawn: varianti estetiche senza consumare RNG
        self.enemies_spawned = 0
        self.asteroids_spawned = 0
        self.done = False
        self.boss = None
        self.boss_hazards.empty()
        self.cleared = False
        self._missed = False
        self.events.clear()
        self.director.reset()
        for ship in self.ships:
            ship.player.upgrades.caps["weapon"] = self.director.weapon_cap
        if self.loadout is not None:
            self.loadout.apply(self)

    def now_ms(self):
        """Tempo virtuale in ms: tick * (1000 / FPS), troncato."""
        return int(self.tick * MS_PER_FRAME)

    def observation(self, index=0):
        """Osservazione (build_observation) della nave `index`.

        In coop comprende l'altra nave in gioco (la prima non eliminata).
        """
        ally = None
        if len(self.ships) > 1:
            for ship in self.ships:
                if ship.index != index and not ship.eliminated:
                    ally = ship.player
                    break
        return build_observation(
            self.ships[index].player, self.enemies, self.asteroids,
            self.enemy_bullets, self.powerups,
            self.director, self.now_ms(), ally
        )

    def aimed_target(self, x, y):
        """Bersaglio dei nemici che mirano: la nave non eliminata piu' vicina.

        Valutato a ogni mira (non allo spawn); a parita' vince l'indice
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
        self.boss_hazards.empty()
        self.director.pending.clear()

    # ── Servizi per director ed entita' ──

    def add_score(self, points):
        """Aggiunge punti col moltiplicatore della difficolta'."""
        mult = self.difficulty.score_mult
        self.score += points if mult == 1.0 else int(points * mult + 0.5)

    def spawn_enemy(self, kind, y, side=1, elite=False, x=None):
        """Nuovo nemico dell'archetipo `kind` (parametri del rank attuale)."""
        d = self.director
        self.enemies.add(Enemy(
            self, kind, y, self.now_ms(), self.rng, elite=elite, side=side,
            speed_mult=d.speed_mult, fire_mult=d.fire_mult,
            telegraph_mult=self.difficulty.telegraph, x=x, hp_mult=d.hp_mult,
        ))
        self.enemies_spawned += 1

    def spawn_asteroid(self, size, x, y, vx, vy=0.0):
        """Nuovo asteroide; x None = appena fuori dal bordo destro."""
        if x is None:
            x = SCREEN_WIDTH + ASTEROID[size][0]
        self.asteroids.add(Asteroid(size, x, y, vx, vy,
                                    variant=self.asteroids_spawned % ASTEROID_VARIANTS))
        self.asteroids_spawned += 1

    def enemy_fire(self, x, y, angle, speed=None, variant=None):
        """Proiettile nemico, se sotto il tetto ENEMY_BULLET_CAP. True se sparato.

        `speed` (default: quella del director) e `variant` (solo estetica,
        'boss' per i colpi dei boss) servono ai boss della campagna.
        """
        if len(self.enemy_bullets) >= ENEMY_BULLET_CAP:
            return False
        b = EnemyBullet(x, y, angle, self.director.bullet_speed if speed is None else speed)
        if variant is not None:
            b.variant = variant
        self.enemy_bullets.add(b)
        self.emit(('enemy_shot', x, y, None, None))
        return True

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
        """Movimento delle entita', spawn, danni, punti e collisioni."""
        ships = self.ships

        for ship in ships:
            ship.bullets.update(dt)
        for ship in ships:
            ship.missiles.update(dt)
        # Schivate: nemici e asteroidi che escono dallo schermo (l'unico modo
        # di lasciare il gruppo dentro update(): armi, bomba e speronamento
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

        director = self.director
        director.update(dt, FPS)
        director.step(self.tick < self.bomb_freeze_until)

        # Danni, punti e raccolta, nave per nave
        for ship in ships:
            if not ship.eliminated:
                self._score_ship(ship)

        # Vite extra
        if self.score >= self.next_extra_life:
            self._award_extra_lives()

        # Collisioni con le navi: la nave 0 che perde l'ultima vita chiude il
        # passo (niente altri danni)
        for ship in ships:
            if ship.eliminated:
                continue
            if not self._collide_ship(ship, now) and ship.index == 0:
                return

    # ── Danni ──

    def damage_enemy(self, enemy, amount, cause, ship=None, score_mult=1):
        """Unica funzione di danno ai nemici. Ritorna True se lo uccide.

        `cause`: 'bullet', 'missile', 'bomb' o 'ram'. Alla morte: punti
        (x2 elite, x`score_mult` per la bomba lv4+, meta' allo
        speronamento), contatore dell'arma sulla nave, drop (non allo
        speronamento), evento enemy_killed.
        """
        if enemy.boss is not None:
            # Parte di un boss (campagna): danno, fasi e punti del boss
            return enemy.boss.damage(enemy, amount, cause, ship)
        if enemy.hp <= 0:
            return False
        enemy.hp -= amount
        idx = ship.index if ship is not None else None
        x, y = enemy.rect.center
        if enemy.hp > 0:
            enemy.hit_tick = self.tick
            self.emit(('enemy_hit', x, y, idx,
                       {'kind': enemy.kind, 'hp': enemy.hp, 'cause': cause}))
            return False
        enemy.kill()
        points = enemy.points * (ELITE_POINTS_MULT if enemy.elite else 1) * score_mult
        if cause == 'ram':
            points //= 2
        self.add_score(points)
        if ship is not None:
            if cause == 'bullet':
                ship.enemies_killed += 1
            elif cause == 'missile':
                ship.missile_kills += 1
            elif cause == 'bomb':
                ship.bomb_kills += 1
            else:
                ship.ram_kills += 1
        self.emit(('enemy_killed', x, y, idx,
                   {'cause': cause, 'kind': enemy.kind, 'elite': enemy.elite,
                    'points': points}))
        # Drop solo dalle armi: la bomba non genera drop (tranne quello
        # garantito del Bulwark), lo speronamento mai
        if cause in ('bullet', 'missile') or (cause == 'bomb' and enemy.guaranteed_drop):
            self._roll_drop(x, y, ship, enemy.guaranteed_drop)
        return True

    def damage_asteroid(self, asteroid, amount, ship, cause='bullet', at=None):
        """Danno a un asteroide; alla distruzione punti ed eventuale divisione."""
        if asteroid.hp <= 0:
            return False
        asteroid.hp -= amount
        if asteroid.hp > 0:
            asteroid.hit_tick = self.tick
            x, y = at if at is not None else asteroid.rect.center
            self.emit(('asteroid_hit', x, y, ship.index if ship is not None else None,
                       {'kind': asteroid.kind}))
            return False
        self._destroy_asteroid(asteroid, ship, cause, split=(cause != 'bomb'))
        return True

    def _destroy_asteroid(self, asteroid, ship, cause, split=True):
        asteroid.hp = 0
        asteroid.kill()
        self.add_score(ASTEROID_POINTS)
        if ship is not None:
            ship.asteroids_destroyed += 1
        x, y = asteroid.rect.center
        self.emit(('asteroid_destroyed', x, y, ship.index if ship is not None else None,
                   {'kind': asteroid.kind, 'cause': cause}))
        piece = SPLIT_INTO.get(asteroid.size) if split else None
        if piece is not None:
            for vy in (-SPLIT_VY, SPLIT_VY):
                self.spawn_asteroid(piece, asteroid.fx, asteroid.fy + (6 if vy > 0 else -6),
                                    asteroid.vx, asteroid.vy + vy)

    def _roll_drop(self, x, y, ship, guaranteed=False):
        """Drop di un potenziamento: 10%, pity a 12 uccisioni a secco, garantito."""
        roll = self.rng.random()
        if guaranteed or roll < POWERUP_DROP_CHANCE or self.dry_kills + 1 >= POWERUP_PITY_KILLS:
            self.dry_kills = 0
            self.powerups.add(PowerUp(x, y, self._pick_ptype(ship)))
        else:
            self.dry_kills += 1

    def _pick_ptype(self, ship):
        """Tipo del drop pesato verso la traccia piu' bassa di `ship`."""
        up = (ship if ship is not None else self.ships[0]).player.upgrades
        levels, caps = up.levels, up.caps
        return _weighted(self.rng, [(c, DROP_WEIGHT[c] * (caps[c] - levels[c] + 1) ** 2)
                                    for c in CATEGORIES])

    def _score_ship(self, ship):
        """Proiettili e missili di `ship` contro i bersagli, poi i pickup."""
        player = ship.player
        emit = self.emit
        idx = ship.index

        # Proiettili contro nemici: ogni proiettile colpisce il primo nemico
        # vivo che tocca (ordine del gruppo) e sparisce
        if ship.bullets and self.enemies:
            enemies = self.enemies.sprites()
            rects = [e.rect for e in enemies]
            for bullet in ship.bullets.sprites():
                for i in bullet.rect.collidelistall(rects):
                    enemy = enemies[i]
                    if enemy.hp > 0:
                        bullet.kill()
                        ship.shots_hit += 1
                        self.damage_enemy(enemy, bullet.damage, 'bullet', ship)
                        break

        # Missili: perforanti, ogni nemico attraversato prende i punti che gli
        # servono (al massimo quelli rimasti al missile)
        if ship.missiles and self.enemies:
            for missile in ship.missiles.sprites():
                for enemy in pygame.sprite.spritecollide(missile, self.enemies, False):
                    if enemy in missile.hit:
                        continue
                    dmg = min(missile.damage_left, enemy.hp)
                    missile.damage_left -= dmg
                    missile.hit.append(enemy)
                    self.damage_enemy(enemy, dmg, 'missile', ship)
                    if missile.damage_left <= 0:
                        missile.kill()
                        break

        # Proiettili contro asteroidi (dopo quelli coi nemici: un proiettile
        # su nemico e asteroide colpisce il nemico); gli asteroidi li assorbono
        if ship.bullets and self.asteroids:
            asts = self.asteroids.sprites()
            rects = [a.rect for a in asts]
            for bullet in ship.bullets.sprites():
                for i in bullet.rect.collidelistall(rects):
                    ast = asts[i]
                    if ast.hp > 0:
                        bullet.kill()
                        self.damage_asteroid(ast, bullet.damage, ship, 'bullet',
                                             at=(bullet.rect.right, bullet.rect.centery))
                        break

        # Raccolta power-up
        if self.powerups:
            for pu in pygame.sprite.spritecollide(player, self.powerups, True):
                maxed = False
                if isinstance(pu, MissilePowerUp):
                    ship.missiles_collected += 1
                    if player.missiles < MISSILE_CAP:
                        player.missiles += 1
                    else:
                        maxed = True
                    level = player.missiles
                else:
                    ship.powerups_collected += 1
                    maxed = not player.collect_powerup(pu.ptype)
                    level = player.upgrades.levels[pu.ptype]
                if maxed:
                    self.add_score(MAXED_PICKUP_POINTS)
                ship.step_pickups.append(pu.ptype)
                emit(('pickup_collected', pu.rect.centerx, pu.rect.centery, idx,
                      {'ptype': pu.ptype, 'level': level, 'maxed': maxed}))

    def _award_extra_lives(self):
        """Vite extra per ogni soglia superata, alle navi in gioco (tetto LIVES_CAP)."""
        while self.score >= self.next_extra_life:
            self.extra_lives += 1
            self.next_extra_life = extra_life_threshold(self.extra_lives)
            for ship in self.ships:
                p = ship.player
                if not ship.eliminated and p.lives < LIVES_CAP:
                    p.lives += 1
                    ship._prev_lives += 1
                    self.emit(('extra_life', p.rect.centerx, p.rect.centery, ship.index,
                               {'lives': p.lives}))

    def _collide_ship(self, ship, now):
        """Danni a `ship` da nemici, asteroidi e proiettili nemici.

        Ritorna False se la nave ha perso l'ultima vita in questo passo.
        """
        player = ship.player
        # Campo protettivo bomba lv5: solo quello lanciato da questa nave
        bomb_field_active = self.tick < ship.bomb_field_until

        # Speronamento: il nemico muore (meta' punti, niente drop), la nave
        # prende il colpo
        if not player.invincible and not bomb_field_active:
            hit_enemy = first_collide(player.rect, self.enemies)
            if hit_enemy:
                self.damage_enemy(hit_enemy, hit_enemy.hp, 'ram', ship)
                if not self._take_hit(ship, now, 'enemy'):
                    return False

        # Collisione nave-asteroide (l'asteroide resta in gioco)
        if not player.invincible and not bomb_field_active:
            hit_ast = first_collide(player.rect, self.asteroids)
            if hit_ast:
                # Uscendo non conta come schivata per questa nave
                hit_ast._hit_mask |= ship.bit
                if not self._take_hit(ship, now, 'asteroid'):
                    return False

        # Collisione proiettile nemico -> nave
        if not player.invincible and not bomb_field_active:
            eb_hit = first_collide(player.rect, self.enemy_bullets)
            if eb_hit:
                eb_hit.kill()
                if not self._take_hit(ship, now, 'bullet'):
                    return False

        # Laser dei boss attivi (campagna; nell'Endless il gruppo e' vuoto)
        if self.boss_hazards and not player.invincible and not bomb_field_active:
            prect = player.rect
            for laser in self.boss_hazards:
                if laser.active and laser.rect.colliderect(prect):
                    if not self._take_hit(ship, now, 'laser'):
                        return False
                    break
        return True

    def _take_hit(self, ship, now, source):
        """Colpo alla nave, con scudo e auto-bomba. Ritorna True se e' viva."""
        player = ship.player
        diff = self.difficulty
        if (diff.auto_bomb and player.shield_hp == 0 and player.bombs > 0
                and not player.invincible):
            # Easy: il colpo che costerebbe una vita fa scattare la bomba
            self._use_bomb(ship, auto=True)
            player.invincible = True
            player.invincible_timer = now
            player.blink_timer = 0
            return True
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
            # Vita persa: i proiettili nemici in volo spariscono (niente
            # catene di colpi a fine invincibilita' dallo stesso Gunner)
            self.enemy_bullets.empty()
            if alive and diff.weapon_loss and player.upgrades.downgrade('weapon'):
                self.emit(('weapon_down', x, y, ship.index,
                           {'level': player.upgrades.levels['weapon']}))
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
        px, py = ship.player.rect.center
        bit = ship.bit
        near_d2 = _NEAR_MISS_D2
        found = 0
        # Solo letture e attributi degli sprite: si itera sui dict dei gruppi
        # senza copiarli (stesso ordine di pygame)
        for group in (self.enemy_bullets, self.enemies, self.asteroids):
            for sprite in group.spritedict:
                mask = sprite._near_mask
                if mask & bit:
                    continue
                cx, cy = sprite.rect.center
                dx = cx - px
                dy = cy - py
                if dx * dx + dy * dy < near_d2:
                    sprite._near_mask = mask | bit
                    found += 1
        if found:
            ship.near_misses += found

    def _use_bomb(self, ship, auto=False):
        """Bomba di `ship`, con i suoi livelli bomba.

        Distrugge nemici (damage_enemy, causa 'bomb'), proiettili nemici e
        asteroidi (senza divisione); il freeze degli spawn (lv3+) vale per
        tutti, il campo protettivo (lv5) protegge solo la nave che l'ha
        lanciata. `auto`: auto-bomba di Easy.
        """
        player = ship.player
        if not player.use_bomb():
            return
        ship.bombs_used += 1
        up = player.upgrades
        score_mult = 2 if up.bomb_double_score else 1

        kills = 0
        for enemy in list(self.enemies):
            if self.damage_enemy(enemy, enemy.hp, 'bomb', ship, score_mult):
                kills += 1

        self.enemy_bullets.empty()
        if self.boss is not None:
            self.boss.on_bomb()

        for ast in list(self.asteroids):
            self._destroy_asteroid(ast, ship, 'bomb', split=False)

        if up.bomb_freeze_spawn:
            self.bomb_freeze_until = self.tick + int(BOMB_FREEZE_DURATION / MS_PER_FRAME)

        if up.bomb_shield_field:
            ship.bomb_field_until = self.tick + int(BOMB_FIELD_DURATION / MS_PER_FRAME)

        x, y = player.rect.center
        self.emit(('bomb_used', x, y, ship.index, {'kills': kills, 'auto': auto}))
