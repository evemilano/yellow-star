"""Ambiente di gioco steppabile per il training NEAT.

Wrapper sottile sul nucleo unico `src.sim.world.World` con una nave:
- reset(seed) risemina il random globale e ritorna l'osservazione iniziale
- step(actions) avanza di un passo (World.step) e ritorna (obs, reward, done)
- headless per velocita', rendering opzionale (sfondo + HUD minimo)

Le regole di gioco stanno solo in World: qui ci sono il reward per passo,
lo sfondo e il disegno. Gli attributi letti da trainer, golden e strumenti
(gruppi di sprite, player, level_manager, contatori statistici) restano
quelli di prima: gruppi e player sono gli stessi oggetti del World, i
contatori sono proprieta' che leggono World e nave 0.
"""

import pygame
from settings import SCREEN_WIDTH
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

    def __init__(self, render=False, screen=None):
        self.render_mode = render
        self.screen = screen

        self.world = World(n_ships=1)
        self._ship = self.world.ships[0]

        # Stessi oggetti del World, come attributi d'istanza: il golden
        # (tools/record_golden.py) li trova con vars(env)
        self.bullets = self._ship.bullets
        self.missiles = self._ship.missiles
        self.enemies = self.world.enemies
        self.asteroids = self.world.asteroids
        self.powerups = self.world.powerups
        self.explosions = self.world.explosions
        self.enemy_bullets = self.world.enemy_bullets
        self.player = self._ship.player
        self.level_manager = self.world.level_manager

        # Parallasse e font per rendering
        self._bg = None
        self._hud_font = None
        if self.render_mode:
            from src.parallax import ParallaxBackground
            self._bg = ParallaxBackground()
            self._hud_font = pygame.font.Font(None, 36)

    # Stato del mondo
    frame_count = _world_attr('frame_count')
    score = _world_attr('score')
    done = _world_attr('done')
    bomb_freeze_until = _world_attr('bomb_freeze_until')
    last_enemy_spawn = _world_attr('last_enemy_spawn')
    last_asteroid_spawn = _world_attr('last_asteroid_spawn')
    last_powerup_spawn = _world_attr('last_powerup_spawn')

    # Stato e statistiche della nave (fitness: _compute_fitness)
    bomb_field_until = _ship_attr('bomb_field_until')
    lives_lost = _ship_attr('lives_lost')
    powerups_collected = _ship_attr('powerups_collected')
    missiles_collected = _ship_attr('missiles_collected')
    enemies_killed = _ship_attr('enemies_killed')
    missile_kills = _ship_attr('missile_kills')
    bomb_kills = _ship_attr('bomb_kills')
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
        """Reset completo del gioco. Ritorna osservazione iniziale."""
        self.world.reset(seed)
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
                stato avanza comunque, sfondo compreso)

        Returns:
            (observation, reward_delta, done)
        """
        world = self.world
        if world.done:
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

        # Lo sfondo usa un random.Random proprio: l'ordine rispetto al passo
        # non tocca la simulazione
        if self._bg is not None:
            self._bg.update(1.0, prev_level)

        done = world.step((actions,))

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

    def get_observation(self):
        """Osservazione dello stato corrente (build_observation, OBS_SIZE valori)."""
        return self.world.observation(0)

    def _draw(self):
        """Renderizza il frame corrente (solo se render_mode=True)."""
        if self._bg:
            self._bg.draw(self.screen)
        else:
            self.screen.fill((10, 10, 30))

        self.bullets.draw(self.screen)
        self.missiles.draw(self.screen)
        self.enemy_bullets.draw(self.screen)
        self.powerups.draw(self.screen)
        self.enemies.draw(self.screen)
        self.asteroids.draw(self.screen)
        self.explosions.draw(self.screen)

        if self.player.visible:
            self.screen.blit(self.player.image, self.player.rect)

        # HUD minimale
        font = self._hud_font

        # Vite
        lives_text = font.render(f"Lives: {self.player.lives}", True, (255, 255, 255))
        self.screen.blit(lives_text, (10, 10))

        # Score
        score_text = font.render(f"{self.score}", True, (255, 255, 255))
        score_rect = score_text.get_rect(topright=(SCREEN_WIDTH - 15, 10))
        self.screen.blit(score_text, score_rect)

        # Livello
        level_text = font.render(
            f"Level {self.level_manager.level}", True, (255, 255, 0)
        )
        self.screen.blit(
            level_text, level_text.get_rect(midtop=(SCREEN_WIDTH // 2, 10))
        )

    def close(self):
        """Pulizia risorse."""
        self.world.close()
