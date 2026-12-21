"""Il nucleo World: equivalenza con GameEnv, coop a 2 navi, Game headless.

- GameEnv e' un wrapper: lo stesso World guidato direttamente produce lo
  stesso stato (stessa rappresentazione del golden) passo per passo.
- Coop: 2 navi (politica casuale + rete del golden) per 1200 passi senza
  eccezioni, e due run identici non divergono.
- Game (display dummy, audio finto, tasti scriptati) avanza con World.step;
  la sessione registrata da HumanRecorder, rigiocata in GameEnv con lo
  stesso seed, ripercorre le stesse osservazioni e finisce con lo stesso score.
"""

import hashlib
import random

import pygame
import pytest

from tools import record_golden


# ---------------------------------------------------------------------------
# Utilita'
# ---------------------------------------------------------------------------

def world_state_repr(world, obs, ship_index=0):
    """Come record_golden.state_repr, ma letto da World e da una nave."""
    ship = world.ships[ship_index]
    groups = {
        'asteroids': world.asteroids,
        'bullets': ship.bullets,
        'enemies': world.enemies,
        'enemy_bullets': world.enemy_bullets,
        'explosions': world.explosions,
        'missiles': ship.missiles,
        'powerups': world.powerups,
    }
    parts = [
        f"f={world.frame_count}",
        f"s={world.score}",
        f"l={ship.lives_lost}",
        f"p={tuple(ship.player.rect)}",
    ]
    for name in sorted(groups):
        rects = sorted(tuple(s.rect) for s in groups[name])
        parts.append(f"{name}={rects}")
    parts.append(f"o={[round(float(v), 6) for v in obs]}")
    return "|".join(parts)


def coop_state_hash(world):
    """Hash dello stato di tutte le navi e dei gruppi condivisi."""
    parts = [f"f={world.frame_count}", f"s={world.score}", f"lv={world.level_manager.level}"]
    for ship in world.ships:
        p = ship.player
        parts.append(f"ship{ship.index}={tuple(p.rect)},{p.lives},{p.shield_hp},"
                     f"{p.missiles},{p.bombs},{ship.eliminated},{ship.total_kills},"
                     f"{sorted(tuple(s.rect) for s in ship.bullets)},"
                     f"{sorted(tuple(s.rect) for s in ship.missiles)}")
    for name in ('asteroids', 'enemies', 'enemy_bullets', 'explosions', 'powerups'):
        parts.append(f"{name}={sorted(tuple(s.rect) for s in getattr(world, name))}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


class NullSound:
    """SoundManager finto: accetta ogni play_*/musica e conta le chiamate."""

    def __init__(self):
        self.calls = {}

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls[name] = self.calls.get(name, 0) + 1
        return call


class ScriptedKeys:
    """Sostituto di pygame.key.get_pressed: tasti tenuti in un set."""

    def __init__(self):
        self.held = set()

    def __call__(self):
        held = self.held

        class _Pressed:
            def __getitem__(self, key):
                return key in held
        return _Pressed()


def scripted_human(frame, keys, rng):
    """Input umano scriptato: cambia direzione ogni 20 passi, spara quasi sempre.

    Ritorna (missile, bomba) premuti in questo passo: missili ogni 90 passi e
    bombe ogni 211, mai in passi consecutivi (cosi' la regola keydown della
    tastiera e quella a output tenuto della rete coincidono, vedi Ship).
    """
    if frame % 20 == 0:
        keys.held.clear()
        vertical = rng.choice((None, pygame.K_UP, pygame.K_DOWN))
        horizontal = rng.choice((None, pygame.K_LEFT, pygame.K_RIGHT))
        for k in (vertical, horizontal):
            if k is not None:
                keys.held.add(k)
        if rng.random() < 0.85:
            keys.held.add(pygame.K_SPACE)
    return frame % 90 == 45, frame % 211 == 100


@pytest.fixture
def golden_genome_paths(monkeypatch):
    """La coop carica il genoma congelato del golden invece di ai/best_genome.pkl."""
    from src import neat_trainer
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_PATH", record_golden.GOLDEN_GENOME_PATH)
    monkeypatch.setattr(neat_trainer, "CONFIG_PATH", record_golden.GOLDEN_CONFIG_PATH)


@pytest.fixture
def sessions_dir(monkeypatch, tmp_path):
    """Le sessioni registrate nei test finiscono in una cartella temporanea."""
    from src import human_recorder
    path = tmp_path / "human_sessions"
    monkeypatch.setattr(human_recorder, "SESSIONS_DIR", str(path))
    return path


# ---------------------------------------------------------------------------
# GameEnv == World
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("policy_name,seed", [("random", 11), ("shoot", 12), ("genome", 13)])
def test_gameenv_equals_world(policy_name, seed):
    from src.game_env import GameEnv
    from src.sim.world import World

    genome_act = record_golden.load_genome_act() if policy_name == "genome" else None
    policy_env = record_golden.make_policy(policy_name, seed, genome_act)
    policy_world = record_golden.make_policy(policy_name, seed, genome_act)

    env = GameEnv()
    obs_env = env.reset(seed=seed)
    # Il World diretto parte dopo: reset(seed) risemina il random globale,
    # quindi i due run si alternano a blocchi senza contaminarsi
    env_states = [record_golden.state_repr(env, obs_env)]
    for _ in range(2400):
        obs_env, _r, done = env.step(policy_env(obs_env))
        env_states.append(record_golden.state_repr(env, obs_env))
        if done:
            break
    env.close()

    world = World(n_ships=1)
    world.reset(seed)
    obs = world.observation(0)
    world_states = [world_state_repr(world, obs)]
    for _ in range(2400):
        done = world.step((policy_world(obs),))
        obs = world.observation(0)
        world_states.append(world_state_repr(world, obs))
        if done:
            break

    assert len(world_states) == len(env_states)
    for i, (a, b) in enumerate(zip(env_states, world_states)):
        assert a == b, f"divergenza al passo {i}"


def test_gameenv_exposes_world_objects():
    """Gli attributi letti dal golden e dal trainer sono quelli del World."""
    from src.game_env import GameEnv
    env = GameEnv()
    env.reset(seed=3)
    ship = env.world.ships[0]
    assert env.player is ship.player
    assert env.bullets is ship.bullets and env.missiles is ship.missiles
    assert env.enemies is env.world.enemies
    assert env.level_manager is env.world.level_manager
    names = sorted(n for n, _ in record_golden._sprite_groups(env))
    assert names == ['asteroids', 'bullets', 'enemies', 'enemy_bullets',
                     'explosions', 'missiles', 'powerups']
    env.score += 5
    assert env.world.score == 5
    env.close()


def test_decode_aliases_are_the_controller():
    from src.ai.controller import decode_actions
    from src.game import Game
    from src.neat_trainer import _decode_actions_static, NeatTrainer
    assert _decode_actions_static is decode_actions
    assert Game._decode_ai_actions is decode_actions
    out = NeatTrainer._decode_actions([0.21, -0.21, 0.31, 0.5, 0.51])
    assert out == {'vertical': 1, 'horizontal': -1, 'shoot': True,
                   'missile': False, 'bomb': True}


# ---------------------------------------------------------------------------
# Coop a 2 navi
# ---------------------------------------------------------------------------

def _run_coop(seed, steps=1200):
    from src.ai.controller import NetworkController
    from src.sim.world import World

    controller = NetworkController(record_golden.load_genome_act())
    human_policy = record_golden.make_policy("random", seed)
    world = World(n_ships=2, pulse_inputs=(True, False))
    world.reset(seed)
    hashes = []
    resets = 0
    for _ in range(steps):
        obs0 = world.observation(0)
        ai = world.ships[1]
        actions = [human_policy(obs0),
                   None if ai.eliminated else controller(world.observation(1))]
        if world.step(actions):
            resets += 1
            world.reset(seed + 1000 * resets)
        hashes.append(coop_state_hash(world))
    return hashes, world


def test_coop_two_ships_deterministic():
    first, world = _run_coop(21)
    second, _ = _run_coop(21)
    assert len(first) == 1200
    assert first == second
    # La seconda nave ha giocato davvero: si e' mossa o ha sparato
    ai = world.ships[1]
    assert ai.shots_fired > 0 or ai.idle_frames < world.frame_count


def test_aimed_target_nearest_living_ship():
    from src.sim.world import World
    world = World(n_ships=2)
    world.reset(1)
    human, ai = world.ships
    human.player.rect.center = (100, 100)
    ai.player.rect.center = (100, 600)
    assert world.aimed_target(900, 550) is ai.player
    assert world.aimed_target(900, 150) is human.player
    ai.eliminated = True
    assert world.aimed_target(900, 550) is human.player


def test_secondary_ship_elimination_does_not_end_game():
    from src.sim.world import World
    world = World(n_ships=2)
    world.reset(2)
    ai = world.ships[1]
    ai.player.lives = 1
    ai.player.shield_hp = 0
    ai.player.invincible = False
    assert world._take_hit(ai) is False
    assert ai.eliminated and not world.done
    assert len(ai.bullets) == 0 and not ai.player.visible
    # Il mondo continua con la sola nave 0
    for _ in range(30):
        world.step(({'shoot': True}, {'shoot': True}))
    assert ai.shots_fired == 0 and world.ships[0].shots_fired > 0


# ---------------------------------------------------------------------------
# Game headless
# ---------------------------------------------------------------------------

def _make_game(monkeypatch, **kwargs):
    from src.game import Game
    keys = ScriptedKeys()
    monkeypatch.setattr(pygame.key, "get_pressed", keys)
    screen = pygame.Surface((8, 8))
    game = Game(screen=screen, sound=NullSound(), **kwargs)
    return game, keys


def test_game_coop_headless_runs(monkeypatch, golden_genome_paths, sessions_dir):
    game, keys = _make_game(monkeypatch, coop_ai=True, record_for_ai=True)
    assert game.coop_ai and game.ai_controller is not None
    assert len(game.world.ships) == 2
    rng = random.Random(5)
    game.world.reset(31)
    game._capture_pending_obs()
    for frame in range(1200):
        missile, bomb = scripted_human(frame, keys, rng)
        game._frame_missile_pressed = missile
        game._frame_bomb_pressed = bomb
        if game.game_over:
            game._restart()
        game._update(1.0)
        if frame % 50 == 0:
            game._draw()
    assert game.world.frame_count > 0
    assert game.sound.calls.get('play_shoot', 0) > 0
    # Il tempo dei timer e' quello virtuale del World
    assert game.player.last_shot <= game.world.now_ms()


def test_game_coop_without_valid_genome_plays_solo(monkeypatch, tmp_path):
    from src import neat_trainer
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_PATH", str(tmp_path / "missing.pkl"))
    game, _keys = _make_game(monkeypatch, coop_ai=True)
    assert not game.coop_ai and len(game.world.ships) == 1
    assert game.ai_error_msg_timer > 0
    for _ in range(120):
        game._update(1.0)
    game._draw()


def test_game_single_headless_game_over_and_restart(monkeypatch, sessions_dir):
    game, keys = _make_game(monkeypatch, record_for_ai=True)
    assert len(game.world.ships) == 1 and game.ai_player is None
    game.world.reset(41)
    game._capture_pending_obs()
    # Fermo in mezzo allo schermo senza sparare: prima o poi arriva il game over
    for _ in range(60 * 300):
        game._update(1.0)
        if game.game_over:
            break
    assert game.game_over and game.game_over_phase == 1
    assert game.sound.calls.get('play_game_over') == 1
    saved = list(sessions_dir.glob("*.pkl"))
    assert len(saved) == 1
    game._draw()
    game._restart()
    assert not game.game_over and game.world.frame_count == 0
    assert game.score == 0 and game.player.lives == 3
    game._update(1.0)
    assert game.world.frame_count == 1


def test_recorded_session_replays_in_gameenv(monkeypatch, sessions_dir):
    """La coppia (obs, azioni) di HumanRecorder e' quella di GameEnv."""
    from src.game_env import GameEnv

    game, keys = _make_game(monkeypatch, record_for_ai=True)
    seed = 77
    game.world.reset(seed)
    game._capture_pending_obs()
    recorder = game.recorder
    rng = random.Random(9)
    for frame in range(3600):
        missile, bomb = scripted_human(frame, keys, rng)
        game._frame_missile_pressed = missile
        game._frame_bomb_pressed = bomb
        game._update(1.0)
        if game.game_over:
            break
    frames = recorder.frames
    assert len(frames) == game.world.frame_count > 600
    assert game.world.ships[0].missiles_fired > 0
    final_score = game.score

    env = GameEnv()
    obs = env.reset(seed=seed)
    for i, (rec_obs, actions) in enumerate(frames):
        assert rec_obs == obs, f"osservazione diversa al passo {i}"
        obs, _r, done = env.step(actions)
    assert env.score == final_score
    assert done == game.game_over
    env.close()
