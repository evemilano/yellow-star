"""Il nucleo World: equivalenza con GameEnv, coop a 2 navi, Game headless.

- GameEnv e' un wrapper: lo stesso World guidato direttamente produce lo
  stesso stato (stessa rappresentazione del golden) passo per passo.
- Coop: 2 navi (politica casuale + politica a soglie) per 1200 passi senza
  eccezioni, e due run identici non divergono.
- Game (display dummy, audio finto, tasti scriptati) avanza con World.step;
  la sessione v4 registrata (seed + input per tick), rigiocata, ripercorre
  la partita e finisce con lo stesso score; la stessa coppia (obs, azioni)
  la vede GameEnv.
- Pausa e hit-stop non chiamano World.step: tick e timer restano fermi e la
  partita e' identica a una giocata senza interruzioni.
"""

import hashlib
import pickle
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
        'missiles': ship.missiles,
        'powerups': world.powerups,
    }
    parts = [
        f"f={world.tick}",
        f"s={world.score}",
        f"l={ship.lives_lost}",
        f"r={world.director.rank}",
        f"p={tuple(ship.player.rect)}",
    ]
    for name in sorted(groups):
        rects = sorted(tuple(s.rect) + (getattr(s, 'hp', 0),) for s in groups[name])
        parts.append(f"{name}={rects}")
    parts.append(f"o={[round(float(v), 6) for v in obs]}")
    return "|".join(parts)


def coop_state_hash(world):
    """Hash dello stato di tutte le navi e dei gruppi condivisi."""
    parts = [f"f={world.tick}", f"s={world.score}", f"lv={world.level_manager.level}"]
    for ship in world.ships:
        p = ship.player
        parts.append(f"ship{ship.index}={tuple(p.rect)},{p.lives},{p.shield_hp},"
                     f"{p.missiles},{p.bombs},{ship.eliminated},{ship.total_kills},"
                     f"{sorted(tuple(s.rect) for s in ship.bullets)},"
                     f"{sorted(tuple(s.rect) for s in ship.missiles)}")
    for name in ('asteroids', 'enemies', 'enemy_bullets', 'powerups'):
        parts.append(f"{name}={sorted(tuple(s.rect) for s in getattr(world, name))}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


class FakeAudio:
    """AudioManager finto: registra gli effetti suonati e la musica."""

    def __init__(self, events=("shoot", "explosion")):
        self._events = list(events)
        self.played = []
        self.music = []
        self.paused = False

    def events(self):
        return self._events

    def play(self, name, x=None, volume=1.0):
        self.played.append(name)

    def play_music(self, track, fade_ms=0):
        self.music.append(track)

    def stop_music(self, fade_ms=0):
        self.music.append(None)

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def update(self, now=None):
        pass

    def count(self, name):
        return sum(1 for p in self.played if p == name)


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
    bombe ogni 211.
    """
    if frame % 20 == 0:
        keys.held.clear()
        vertical = rng.choice((None, pygame.K_UP, pygame.K_DOWN, pygame.K_w))
        horizontal = rng.choice((None, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_d))
        for k in (vertical, horizontal):
            if k is not None:
                keys.held.add(k)
        if rng.random() < 0.85:
            keys.held.add(rng.choice((pygame.K_SPACE, pygame.K_z)))
    return frame % 90 == 45, frame % 211 == 100


@pytest.fixture
def compatible_genome(monkeypatch, tmp_path):
    """Un genoma nuovo (non allenato) per l'osservazione attuale, in tmp."""
    import neat
    from src import neat_trainer
    from src.sim.obs import OBS_VERSION
    config = neat.Config(neat.DefaultGenome, neat.DefaultReproduction,
                         neat.DefaultSpeciesSet, neat.DefaultStagnation,
                         neat_trainer.CONFIG_PATH)
    # neat 1.1 crea i genomi nuovi solo con l'innovation tracker della
    # Population: si prende il primo della popolazione iniziale
    population = neat.Population(config)
    genome = next(iter(population.population.values()))
    genome.obs_version = OBS_VERSION
    path = tmp_path / "best_genome.pkl"
    with open(path, "wb") as f:
        pickle.dump(genome, f)
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_PATH", str(path))
    return path


@pytest.fixture
def sessions_dir(monkeypatch, tmp_path):
    """Le sessioni registrate nei test finiscono in una cartella temporanea."""
    from src import human_recorder
    path = tmp_path / "human_sessions"
    monkeypatch.setattr(human_recorder, "SESSIONS_DIR", str(path))
    return path


@pytest.fixture
def scores_file(monkeypatch, tmp_path):
    """La classifica dei test in una cartella temporanea."""
    from src import scores
    monkeypatch.setattr(scores, "SCORES_FILE", str(tmp_path / "scores.json"))
    monkeypatch.setattr(scores, "SCORES_V1_BACKUP", str(tmp_path / "scores_v1.json"))
    return tmp_path / "scores.json"


# ---------------------------------------------------------------------------
# GameEnv == World
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("policy_name,seed", [("random", 11), ("shoot", 12), ("threshold", 13)])
def test_gameenv_equals_world(policy_name, seed):
    from src.game_env import GameEnv
    from src.sim.world import World

    policy_env = record_golden.make_policy(policy_name, seed)
    policy_world = record_golden.make_policy(policy_name, seed)

    env = GameEnv()
    obs_env = env.reset(seed=seed)
    world = World(n_ships=1, seed=seed)
    obs = world.observation(0)
    env_states = [record_golden.state_repr(env, obs_env)]
    world_states = [world_state_repr(world, obs)]
    # Alternati passo per passo: con l'RNG privato i due mondi non si toccano
    for _ in range(2400):
        obs_env, _r, done_env = env.step(policy_env(obs_env))
        env_states.append(record_golden.state_repr(env, obs_env))
        done = world.step((policy_world(obs),))
        obs = world.observation(0)
        world_states.append(world_state_repr(world, obs))
        assert done == done_env
        if done:
            break
    env.close()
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
                     'missiles', 'powerups']
    env.score += 5
    assert env.world.score == 5
    assert env.frame_count == env.world.tick == 0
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
    from src.ai.controller import threshold_policy
    from src.sim.world import World

    human_policy = record_golden.make_policy("random", seed)
    world = World(n_ships=2, pulse_inputs=(True, False), seed=seed)
    hashes = []
    resets = 0
    for _ in range(steps):
        obs0 = world.observation(0)
        ai = world.ships[1]
        actions = [human_policy(obs0),
                   None if ai.eliminated else threshold_policy(world.observation(1))]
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
    assert ai.shots_fired > 0 or ai.idle_frames < world.tick


def test_aimed_target_nearest_living_ship():
    from src.sim.world import World
    world = World(n_ships=2, seed=1)
    human, ai = world.ships
    human.player.rect.center = (50, 50)
    ai.player.rect.center = (50, 300)
    assert world.aimed_target(450, 275) is ai.player
    assert world.aimed_target(450, 75) is human.player
    ai.eliminated = True
    assert world.aimed_target(450, 275) is human.player


def test_secondary_ship_elimination_does_not_end_game():
    from src.sim.world import World
    world = World(n_ships=2, seed=2, listen=True)
    ai = world.ships[1]
    ai.player.lives = 1
    ai.player.shield_hp = 0
    ai.player.invincible = False
    assert world._take_hit(ai, world.now_ms(), 'bullet') is False
    assert ai.eliminated and not world.done
    assert len(ai.bullets) == 0 and not ai.player.visible
    assert any(e[0] == 'ship_eliminated' and e[3] == 1 for e in world.events)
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
    screen = pygame.Surface((640, 360))
    kwargs.setdefault("sound", FakeAudio())
    game = Game(screen=screen, **kwargs)
    return game, keys


def test_game_coop_headless_runs(monkeypatch, compatible_genome, sessions_dir, scores_file):
    game, keys = _make_game(monkeypatch, coop_ai=True, record_for_ai=True, seed=31)
    assert game.coop_ai and game.ai_controller is not None
    assert len(game.world.ships) == 2
    rng = random.Random(5)
    for frame in range(1200):
        missile, bomb = scripted_human(frame, keys, rng)
        game.input.set_pulses(missile, bomb)
        if game.game_over:
            game._restart()
        game._advance()
        if frame % 50 == 0:
            game._draw()
    assert game.world.tick > 0
    assert game.audio.am.count("shoot") > 0
    # Il tempo dei timer e' quello del World
    assert game.player.last_shot <= game.world.now_ms()


def test_game_coop_without_valid_genome_plays_solo(monkeypatch, tmp_path, scores_file):
    from src import neat_trainer
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_PATH", str(tmp_path / "missing.pkl"))
    game, _keys = _make_game(monkeypatch, coop_ai=True)
    assert not game.coop_ai and len(game.world.ships) == 1
    assert game.ai_error_msg_timer > 0
    for _ in range(120):
        game._advance()
    game._draw()


def test_game_rejects_genome_of_other_obs_version(monkeypatch, compatible_genome, scores_file):
    with open(compatible_genome, "rb") as f:
        genome = pickle.load(f)
    genome.obs_version = 2
    with open(compatible_genome, "wb") as f:
        pickle.dump(genome, f)
    game, _keys = _make_game(monkeypatch, coop_ai=True)
    assert not game.coop_ai and game.ai_error_msg_timer > 0


def test_game_single_headless_game_over_and_restart(monkeypatch, sessions_dir, scores_file):
    game, keys = _make_game(monkeypatch, record_for_ai=True, seed=41)
    assert len(game.world.ships) == 1 and game.ai_player is None
    # Fermo in mezzo allo schermo senza sparare: prima o poi arriva il game over
    for _ in range(60 * 600):
        game._advance()
        if game.game_over:
            break
    assert game.game_over and game.game_over_phase == 1
    assert game.audio.am.count('game_over') == 1
    saved = list(sessions_dir.glob("*.pkl"))
    assert len(saved) == 1
    game._draw()
    # Nome e conferma: classifica v2 nella tabella dell'endless single
    from src import input as inp
    from src.scores import load_scores
    game.player_name = "ACE"
    game._on_actions((inp.UI_CONFIRM,))
    assert game.game_over_phase == 2
    assert load_scores("endless:normal:solo")[0]["name"] == "ACE"
    game._draw()
    game._on_actions((inp.UI_CONFIRM,))
    assert not game.game_over and game.world.tick == 0
    assert game.score == 0 and game.player.lives == 3
    game._advance()
    assert game.world.tick == 1


def test_recorded_session_replays(monkeypatch, sessions_dir, scores_file):
    """Sessione v4: seed + input per tick; il replay ritrova partita e score,
    e GameEnv vede le stesse osservazioni per le stesse azioni."""
    from src.game_env import GameEnv
    from src.human_recorder import replay_session, replay_score

    game, keys = _make_game(monkeypatch, record_for_ai=True, seed=77)
    rng = random.Random(9)
    for frame in range(3600):
        missile, bomb = scripted_human(frame, keys, rng)
        game.input.set_pulses(missile, bomb)
        game._advance()
        if game.game_over:
            break
    recorder = game.recorder
    # L'hit-stop non registra passi: un input per tick del World
    assert recorder.frames == game.world.tick > 600
    # Gli impulsi di missile e bomba sono nella registrazione
    assert any(code & 32 for code in recorder.inputs)
    assert any(code & 64 for code in recorder.inputs)
    final_score = game.score
    session = recorder.session_data(final_score)
    assert session['version'] == 4 and session['seed'] == 77

    assert replay_score(session) == final_score
    pairs = list(replay_session(session))
    assert len(pairs) == recorder.frames
    # La stessa coppia (obs, azioni) la vede GameEnv: missile e bomba mai in
    # passi consecutivi, quindi le regole keydown e a output tenuto coincidono
    env = GameEnv()
    obs = env.reset(seed=77)
    for i, rec_obs, actions in pairs:
        assert rec_obs == obs, f"osservazione diversa al passo {i}"
        obs, _r, _done = env.step(actions)
    assert env.score == final_score
    env.close()


def test_pause_and_hitstop_freeze_the_world(monkeypatch, scores_file):
    """Pausa e hit-stop non chiamano World.step: tick e timer fermi, e la
    partita e' identica a quella giocata senza interruzioni."""
    from src.ai.controller import threshold_policy
    from src import input as inp

    def play(pauses):
        game, keys = _make_game(monkeypatch, seed=5)
        policy_calls = []

        def actions(consume=True):
            policy_calls.append(game.world.tick)
            return threshold_policy(game.world.observation(0))
        monkeypatch.setattr(game.input, "game_actions", actions)
        hashes = []
        hitstop_frames = 0
        frame = 0
        while game.world.tick < 1500 and not game.game_over:
            frame += 1
            if frame in pauses:
                game._on_actions((inp.PAUSE,))
                assert game.paused
                before = (game.world.tick, game.player.last_shot, game.player.invincible_timer)
                for _ in range(120):     # frame in pausa: il ciclo non avanza
                    game._run_steps(3)
                assert (game.world.tick, game.player.last_shot,
                        game.player.invincible_timer) == before
                game._on_actions((inp.PAUSE,))
                assert not game.paused
            if game.hitstop:
                hitstop_frames += 1
                tick = game.world.tick
                game._run_steps(1)
                assert game.world.tick == tick
                continue
            game._run_steps(1)
            hashes.append((game.world.tick, coop_state_hash(game.world)))
        return hashes, hitstop_frames, game

    plain, hs_a, game = play(set())
    paused, hs_b, _ = play({100, 400, 401, 900})
    assert plain == paused
    # Con la politica a soglie la nave viene colpita almeno una volta in 25 s
    # a questo seed? Se si', l'hit-stop ha saltato esattamente HITSTOP_STEPS
    # passi per colpo
    from src.game import HITSTOP_STEPS
    assert hs_a == hs_b
    assert hs_a % HITSTOP_STEPS == 0
    # ESC dalla pausa torna al menu
    game._on_actions((inp.PAUSE,))
    game._on_actions((inp.UI_BACK, inp.PAUSE))
    assert not game.running


def test_hitstop_after_life_lost(monkeypatch, scores_file):
    from src.game import HITSTOP_STEPS
    game, _keys = _make_game(monkeypatch, seed=6)
    world = game.world
    world.events.append(('ship_hit', 50, 180, 0, {'lives': 2, 'source': 'bullet'}))
    game._react(world.events)
    assert game.hitstop == HITSTOP_STEPS
    tick = world.tick
    for _ in range(HITSTOP_STEPS):
        game._advance()
    assert world.tick == tick and game.hitstop == 0
    game._advance()
    assert world.tick == tick + 1
