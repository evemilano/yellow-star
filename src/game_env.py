"""Ambiente di gioco steppabile per il training NEAT.

Wrapper sottile sul nucleo unico `src.sim.world.World` con una nave:
- reset(seed) risemina l'RNG privato del World e ritorna l'osservazione
  iniziale (il random globale non viene toccato)
- step(actions) avanza di un passo (World.step) e ritorna (obs, reward, done)
- headless per velocita' (niente immagini, niente eventi); con render=True
  ascolta gli eventi del World e disegna con il renderer unico
  (src/gfx/view.py, lo stesso di Game) su una surface logica 640x360,
  scalata sullo schermo se e' piu' grande (training visuale)

Le regole di gioco stanno solo in World: qui ci sono il reward per passo,
il disegno, il partner scriptato opzionale (l'altra nave del World guidata
da una politica, per gli episodi "coop" del training) e i contatori della
fitness che il World non tiene (missili e bombe sprecati, potenziamenti presi
all'alleato e tempo passato addosso a lui). Gli attributi letti da trainer, golden e strumenti (gruppi di
sprite, player, level_manager, contatori statistici) sono gli stessi
oggetti del World; i contatori sono proprieta' che leggono World e nave 0.
"""

import pygame
from src.sim.obs import (  # noqa: F401  (riesportati: API storica del modulo)
    OBS_VERSION, OBS_SIZE, LANE_HEIGHT, LANE_COUNT, LANE_RANGE, LEVEL_OBS_CAP,
    _lane_danger, _nearest_n, build_observation,
)
from src.sim.world import World, MS_PER_FRAME, groupcollide_fast  # noqa: F401


def _world_attr(name):
    """Proprieta' che legge/scrive `name` sul World."""
    return property(lambda self: getattr(self.world, name),
                    lambda self, value: setattr(self.world, name, value))


def _ship_attr(name, ship_name=None):
    """Proprieta' che legge/scrive un attributo della nave 0."""
    ship_name = ship_name or name
    return property(lambda self: getattr(self._ship, ship_name),
                    lambda self, value: setattr(self._ship, ship_name, value))


class GameEnv:
    """Ambiente di gioco steppabile per AI (una nave del World)."""

    def __init__(self, render=False, screen=None, fx=True, difficulty="normal",
                 partner=None, seat=0):
        """`partner`: politica obs -> azioni dell'altra nave (episodi coop
        del training: src/ai/controller.py scripted_human) o None (una nave).
        `seat`: nave guidata da chi chiama step(), 0 o 1. In coop la rete e'
        la nave 1 (seat=1) di un umano: l'episodio finisce quando l'umano
        perde l'ultima vita (fine della partita) o quando la perde lei."""
        if seat not in (0, 1) or (seat == 1 and partner is None):
            raise ValueError("seat=1 richiede un partner")
        self.render_mode = render
        self.screen = screen
        self.partner = partner

        # Con il render il World raccoglie gli eventi per effetti ed
        # esplosioni; senza, emit e' un no-op
        # Il training usa Normal; le altre difficolta' servono agli strumenti
        # (tools/balance_report.py)
        self.world = World(n_ships=2 if partner is not None else 1,
                           listen=render, difficulty=difficulty)
        self.seat = seat
        self._ship = self.world.ships[seat]
        self._partner_ship = self.world.ships[1 - seat] if partner is not None else None
        self._reset_counters()

        # Stessi oggetti del World, come attributi d'istanza: il golden
        # (tools/record_golden.py) li trova con vars(env)
        self.bullets = self._ship.bullets
        self.missiles = self._ship.missiles
        self.enemies = self.world.enemies
        self.asteroids = self.world.asteroids
        self.powerups = self.world.powerups
        self.enemy_bullets = self.world.enemy_bullets
        self.player = self._ship.player
        self.level_manager = self.world.level_manager

        # Renderer unico (atlas, City, bloom, fx): solo con render
        self.view = None
        self._canvas = None
        if self.render_mode:
            from src.gfx.view import WorldView
            self.view = WorldView(bloom=fx, shake=fx, flash=fx, particles=fx)

    # Stato del mondo
    frame_count = _world_attr('frame_count')
    score = _world_attr('score')
    done = _world_attr('done')
    bomb_freeze_until = _world_attr('bomb_freeze_until')

    def _reset_counters(self):
        self.missiles_wasted = 0
        self.bombs_wasted = 0
        # Coop: potenziamenti raccolti che erano dell'alleato (piu' vicino a
        # lui per piu' di meta' del tempo in cui sono stati in gioco) e passi
        # con le due navi sovrapposte
        self.pickups_taken = 0
        self.overlap_frames = 0
        self._claims = {}       # potenziamento -> [passi dell'alleato, passi]

    # Stato e statistiche della nave (fitness: _compute_fitness)
    bomb_field_until = _ship_attr('bomb_field_until')
    lives_lost = _ship_attr('lives_lost')
    powerups_collected = _ship_attr('powerups_collected')
    missiles_collected = _ship_attr('missiles_collected')
    enemies_killed = _ship_attr('enemies_killed')
    missile_kills = _ship_attr('missile_kills')
    bomb_kills = _ship_attr('bomb_kills')
    ram_kills = _ship_attr('ram_kills')
    asteroids_destroyed = _ship_attr('asteroids_destroyed')
    shield_hits = _ship_attr('shield_hits')
    shield_breaks = _ship_attr('shield_breaks')
    idle_frames = _ship_attr('idle_frames')
    dodges = _ship_attr('dodges')
    shots_fired = _ship_attr('shots_fired')
    shots_hit = _ship_attr('shots_hit')
    near_misses = _ship_attr('near_misses')
    powerup_approach_frames = _ship_attr('powerup_approach_frames')
    missiles_fired = _ship_attr('missiles_fired')
    bombs_used = _ship_attr('bombs_used')
    _next_missile_at = _ship_attr('_next_missile_at', 'next_missile_at')
    _prev_bomb = _ship_attr('_prev_bomb', 'prev_bomb')
    _approach_delta = _ship_attr('_approach_delta', 'approach_delta')
    _shot_this_frame = _ship_attr('_shot_this_frame', 'shot_this_frame')

    @property
    def total_upgrade_levels(self):
        return self._ship.total_upgrade_levels

    @property
    def total_kills(self):
        """Nemici uccisi con qualsiasi arma (proiettili, missili, bomba)."""
        return self._ship.total_kills

    def _virtual_ticks(self):
        """Tempo virtuale in ms basato sul contatore frame."""
        return self.world.now_ms()

    def reset(self, seed=None):
        """Reset completo del gioco (RNG del World da `seed`). Ritorna
        l'osservazione iniziale."""
        self.world.reset(seed)
        self._reset_counters()
        if self.view is not None:
            self.view.reset()
        return self.get_observation()

    def step(self, actions, draw=True):
        """Avanza di 1 frame con le azioni date.

        Args:
            actions: dict con chiavi:
                'vertical': -1 (su), 0, 1 (giu)
                'horizontal': -1 (sx), 0, 1 (dx)
                'shoot': bool
                'missile': bool
                'bomb': bool
            draw: con render attivo, False salta il disegno del frame (lo
                stato avanza comunque, effetti e sfondo compresi)

        Returns:
            (observation, reward_delta, done)
        """
        world = self.world
        if world.done or self._ship.eliminated:
            return self.get_observation(), 0.0, True

        ship = self._ship
        player = ship.player
        prev_lives = player.lives
        prev_kills = ship.total_kills
        prev_shield_hits = ship.shield_hits
        prev_shield_breaks = ship.shield_breaks
        prev_powerups = ship.powerups_collected
        prev_missiles = ship.missiles_collected
        prev_level = world.level_manager.level
        prev_upgrades = ship.total_upgrade_levels
        prev_near = ship.near_misses
        # Missili e bombe sprecati (fitness): missili in volo prima del passo,
        # bersagli che una bomba di questo passo potrebbe cancellare
        live_missiles = list(ship.missiles.spritedict) if ship.missiles else None
        prev_bombs = ship.bombs_used
        prev_bomb_kills = ship.bomb_kills
        prev_asteroids = ship.asteroids_destroyed
        bullets_before = len(world.enemy_bullets)

        partner = self._partner_ship
        if partner is not None:
            other = 1 - self.seat
            partner_actions = (None if partner.eliminated
                               else self.partner(world.observation(other)))
            self._track_claims()
            done = world.step((partner_actions, actions) if self.seat
                              else (actions, partner_actions))
            self._score_teamwork()
            done = done or ship.eliminated
        else:
            done = world.step((actions,))

        if live_missiles is not None:
            # Uscito dal gruppo senza aver colpito nessuno: fuori schermo o a
            # fine vita
            for m in live_missiles:
                if not m.hit and not m.alive():
                    self.missiles_wasted += 1
        if (ship.bombs_used > prev_bombs and ship.bomb_kills == prev_bomb_kills
                and ship.asteroids_destroyed == prev_asteroids and bullets_before == 0):
            self.bombs_wasted += 1
        # Effetti e sfondo hanno RNG propri: ascoltare gli eventi non tocca
        # la simulazione
        if self.view is not None:
            self.view.step(world)

        # Reward del passo (segnale separato dalla fitness)
        lives_delta = prev_lives - player.lives
        kills_delta = ship.total_kills - prev_kills
        reward = 0.02  # piccolo bonus sopravvivenza
        reward += kills_delta * 5.0  # uccisioni (proiettile, missile, bomba)
        reward -= lives_delta * 200
        # Penalita' sparo per evitare spam
        if ship.shot_this_frame:
            reward -= 0.01

        # Reward istantanei per eventi discreti
        reward -= (ship.shield_hits - prev_shield_hits) * 15
        reward -= (ship.shield_breaks - prev_shield_breaks) * 60
        reward += (ship.powerups_collected - prev_powerups) * 10
        reward += (ship.missiles_collected - prev_missiles) * 5
        level = world.level_manager.level
        if level - prev_level > 0:
            reward += level ** 2 * 5.0
        reward += (ship.total_upgrade_levels - prev_upgrades) * 5

        # Near-miss (World._track_near_misses): +3 ciascuno, sommati uno alla
        # volta come prima, per un reward identico bit per bit
        for _ in range(ship.near_misses - prev_near):
            reward += 3.0

        # Avvicinamento a power-up: solo lo spostamento della nave
        reward += ship.approach_delta * 0.1

        # Rendering opzionale
        if draw and self.render_mode and self.screen is not None:
            self._draw()

        return self.get_observation(), reward, done

    def _track_claims(self):
        """A chi e' piu' vicino ogni potenziamento in gioco (coop)."""
        partner = self._partner_ship
        if partner.eliminated:
            return
        mx, my = self._ship.player.rect.center
        ax, ay = partner.player.rect.center
        for pu in self.world.powerups.spritedict:
            if pu.ptype == 'missile':
                continue
            x, y = pu.rect.center
            claim = self._claims.setdefault(pu, [0, 0])
            claim[1] += 1
            if (x - ax) ** 2 + (y - ay) ** 2 < (x - mx) ** 2 + (y - my) ** 2:
                claim[0] += 1

    def _score_teamwork(self):
        """Potenziamenti tolti all'alleato e navi sovrapposte (coop)."""
        rect = self._ship.player.rect
        gone = [pu for pu in self._claims if not pu.alive()]
        for pu in gone:
            ally_steps, steps = self._claims.pop(pu)
            if ally_steps * 2 > steps and rect.colliderect(pu.rect):
                self.pickups_taken += 1
        partner = self._partner_ship
        if not partner.eliminated and rect.colliderect(partner.player.rect):
            self.overlap_frames += 1

    def get_observation(self):
        """Osservazione dello stato corrente (build_observation, OBS_SIZE valori)."""
        return self.world.observation(self.seat)

    def _draw(self):
        """Renderizza il frame corrente (solo se render_mode=True).

        Disegna a 640x360 (direttamente sullo schermo se ha quella
        dimensione, altrimenti su una surface logica scalata a interi).
        """
        from src import display
        screen = self.screen
        if screen.get_size() == display.LOGICAL_SIZE:
            target = screen
        else:
            if self._canvas is None:
                self._canvas = pygame.Surface(display.LOGICAL_SIZE, 0, screen)
            target = self._canvas
        view = self.view
        view.draw(target, self.world,
                  overlay=lambda surf: view.draw_hud(surf, self.world))
        display.present(screen, target)

    def close(self):
        """Pulizia risorse."""
        self.world.close()
