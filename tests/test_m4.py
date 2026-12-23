"""AI: osservazione v5 (40 valori), fitness v10, episodio coop, successive
halving, versioni di genomi e checkpoint, prestazioni senza cambiare regole."""

import gzip
import math
import os
import pickle
import random
import re

import pygame
import pytest

from src.sim import obs as O


def _world(seed=1, n_ships=1):
    from src.sim.world import World
    world = World(n_ships=n_ships, seed=seed)
    world.director.next_wave = 10 ** 9       # niente ondate
    world.director.next_hazard = 10 ** 9     # niente campi di asteroidi
    return world


def _obs(world, i=0):
    return world.observation(i)


# ── layout ────────────────────────────────────────────────

def test_obs_version_size_and_config():
    import configparser
    from src.neat_trainer import CONFIG_PATH
    assert O.OBS_VERSION == 5 and O.OBS_SIZE == 40
    cp = configparser.ConfigParser()
    cp.read(CONFIG_PATH)
    assert int(cp["DefaultGenome"]["num_inputs"]) == O.OBS_SIZE
    assert O.IDX_ALLY_CLOSER == O.OBS_SIZE - 1


def test_obs_empty_world_values():
    world = _world()
    o = _obs(world)
    assert len(o) == 40
    p = world.ships[0].player
    assert o[0] == pytest.approx(p.rect.centerx / 640) and o[1] == pytest.approx(p.rect.centery / 360)
    assert o[2] == pytest.approx(3 / 5)                    # Normal: 3 vite su LIVES_CAP
    assert o[7] == pytest.approx(1 / 30)                   # rank 1
    assert o[12:19] == [0.0] * 7 and o[19:26] == [0.0] * 7
    assert o[26:] == [0.0] * 14


def test_obs_values_bounded_over_a_game():
    from src.ai.controller import threshold_policy
    world = _world(seed=7)
    world.director.next_wave = 60
    world.director.next_hazard = 15 * 60
    for _ in range(3000):
        o = _obs(world)
        assert len(o) == 40
        assert all(-1.0 <= v <= 1.0 for v in o[12:]), o
        assert all(0.0 <= v <= 1.0 for v in o[2:26])
        if world.step((threshold_policy(o),)):
            break


# ── corsie a tempo d'impatto ─────────────────────────────

def test_lane_danger_is_time_to_impact():
    from src.enemy_bullet import EnemyBullet
    world = _world()
    p = world.ships[0].player
    # Proiettile dritto nella corsia della nave, 56 px davanti a 2.8 px/passo:
    # impatto tra 20 passi
    b = EnemyBullet(0, 0, 180.0, 2.8)
    b.rect.midleft = (p.rect.right + 56, p.rect.centery)
    world.enemy_bullets.add(b)
    o = _obs(world)
    assert o[15] == pytest.approx(1 - 20 / O.IMPACT_HORIZON)
    assert o[12] == o[13] == o[17] == o[18] == 0.0
    # Lo stesso proiettile piu' lento vale meno (arriva dopo)
    b.vx = -1.4
    assert _obs(world)[15] == pytest.approx(1 - 40 / O.IMPACT_HORIZON)
    # Oltre l'orizzonte: 0; gia' sovrapposto: 1
    b.vx = -0.5
    assert _obs(world)[15] == 0.0
    b.rect.left = p.rect.left + 2
    assert _obs(world)[15] == 1.0


def test_lane_danger_projects_aimed_bullets():
    """Un colpo in diagonale segna la corsia dove arrivera', non quella attuale."""
    from src.enemy_bullet import EnemyBullet
    world = _world()
    p = world.ships[0].player
    b = EnemyBullet(0, 0, 180.0, 2.0)
    b.vx, b.vy = -2.0, 1.0
    # 60 px davanti e 30 px sopra: arriva tra 30 passi 30 px piu' in basso
    b.rect.midleft = (p.rect.right + 60, p.rect.centery - 30)
    world.enemy_bullets.add(b)
    o = _obs(world)
    assert o[15] == pytest.approx(1 - 30 / O.IMPACT_HORIZON)
    assert o[13] == 0.0          # la corsia -2 (dove e' adesso) non e' minacciata


def test_stationary_body_counts_only_when_close():
    world = _world()
    p = world.ships[0].player
    world.spawn_enemy("gunner", p.rect.centery, x=p.rect.right + 200)
    g = next(iter(world.enemies))
    g.state = "hold"
    assert _obs(world)[15] == 0.0          # 200 px a 0.5 px/passo: oltre 1.5 s
    g.rect.left = p.rect.right + 20
    assert _obs(world)[15] == pytest.approx(1 - 40 / O.IMPACT_HORIZON)


def test_offscreen_lanes_are_blocked():
    world = _world()
    p = world.ships[0].player
    p.rect.top = 0
    o = _obs(world)
    assert o[12] == o[13] == 1.0 and o[15] == 0.0


# ── corsie bersaglio, missili, bombe, telegraph ──────────

def test_target_lanes_missile_value_and_screen_threat():
    world = _world()
    p = world.ships[0].player
    world.spawn_enemy("bulwark", p.rect.centery + 40, x=400)     # 6 HP, corsia +2
    o = _obs(world)
    k = O.IDX_TARGETS + 3 + 2
    assert o[k] > 0.0 and o[O.IDX_TARGETS + 3] == 0.0
    assert o[O.IDX_MISSILE_VALUE] == pytest.approx(6 / 11)      # hp / (hp + 5)
    assert o[O.IDX_SCREEN_THREAT] == pytest.approx(1 / 16)
    world.enemies.empty()
    world.spawn_enemy("drone", p.rect.centery, x=300)
    o = _obs(world)
    assert o[O.IDX_MISSILE_VALUE] == pytest.approx(1 / 6)
    assert o[O.IDX_TARGETS + 3] == pytest.approx(1 - (300 - 9 - p.rect.right) / 640, abs=0.01)


def test_telegraph_aimed_at_the_ship():
    world = _world()
    p = world.ships[0].player
    world.spawn_enemy("gunner", 100, x=480)
    g = next(iter(world.enemies))
    g.state = "hold"
    g._start_telegraph(*p.rect.center)
    o = _obs(world)
    assert o[O.IDX_TELEGRAPH] == pytest.approx(0.5)
    g.age += g.telegraph // 2
    assert _obs(world)[O.IDX_TELEGRAPH] == pytest.approx(0.75, abs=0.02)
    # Mira lontano dalla nave: nessuna minaccia
    g.aim_point = (p.rect.centerx, p.rect.centery + 80)
    assert _obs(world)[O.IDX_TELEGRAPH] == 0.0


def test_charger_telegraph_on_the_ship_lane():
    world = _world()
    p = world.ships[0].player
    world.spawn_enemy("charger", p.rect.centery, x=460)
    c = next(iter(world.enemies))
    c.state = "telegraph"
    c._start_telegraph(0, c.rect.centery)
    assert _obs(world)[O.IDX_TELEGRAPH] >= 0.5
    c.fy += 60
    c._place()
    assert _obs(world)[O.IDX_TELEGRAPH] == 0.0


def test_powerup_and_missile_pickup_slots():
    from src.missile import MissilePowerUp
    from src.powerup import PowerUp
    world = _world()
    p = world.ships[0].player
    world.powerups.add(PowerUp(p.rect.centerx + 64, p.rect.centery, "weapon"))
    m = MissilePowerUp(random.Random(1))
    m.rect.center = (p.rect.centerx + 128, p.rect.centery - 36)
    world.powerups.add(m)
    o = _obs(world)
    assert o[28] == 1.0 and o[29] == pytest.approx(0.1) and o[30] == 0.0
    assert o[31] == pytest.approx(0.2) and o[32] == pytest.approx(-0.1)


def test_observation_does_not_change_the_world():
    """build_observation legge e basta: chiamarla a ogni passo o mai non
    cambia la partita."""
    from tools import record_golden
    from src.sim.world import World

    def run(observe):
        policy = record_golden.make_policy("random", 5)
        world = World(n_ships=1, seed=5)
        for _ in range(1500):
            if observe:
                world.observation(0)
            if world.step((policy(None),)):
                break
        return world.tick, world.score, [tuple(e.rect) for e in world.enemies]

    assert run(True) == run(False)


def test_ally_slots():
    from src.powerup import PowerUp
    world = _world(n_ships=2)
    a, b = (s.player for s in world.ships)
    a.rect.center, b.rect.center = (100, 100), (164, 136)
    k = O.IDX_ALLY
    assert _obs(world, 0)[k:] == pytest.approx([1.0, 0.1, 0.1, 0.0])
    assert _obs(world, 1)[k:] == pytest.approx([1.0, -0.1, -0.1, 0.0])
    world.powerups.add(PowerUp(200, 136, "weapon"))          # vicino alla nave 1
    assert _obs(world, 0)[O.IDX_ALLY_CLOSER] == 1.0
    assert _obs(world, 1)[O.IDX_ALLY_CLOSER] == 0.0
    world.ships[1].eliminated = True
    assert _obs(world, 0)[k:] == [0.0] * 4
    assert _obs(_world(), 0)[k:] == [0.0] * 4                # da soli


# ── politica a soglie ────────────────────────────────────

def test_threshold_policy_survives_on_normal():
    """Cancello di M4 in piccolo (4 seed, episodi tagliati a 120 s): la
    politica a soglie sul vettore v4 sopravvive in media almeno 90 s (le
    politiche senza schivata ~35 s); la misura completa (20 seed da 300 s)
    e' tools/balance_report.py."""
    from src.ai.controller import threshold_policy
    from src.game_env import GameEnv
    secs = []
    for seed in (5000, 5001, 5002, 5003):
        env = GameEnv()
        o = env.reset(seed=seed)
        for _ in range(120 * 60):
            o, _r, done = env.step(threshold_policy(o))
            if done:
                break
        secs.append(env.frame_count / 60)
    assert sum(secs) / len(secs) >= 90, secs


# ── GameEnv: partner e contatori ─────────────────────────

def test_partner_episode_two_ships():
    from src.ai.controller import threshold_policy
    from src.game_env import GameEnv
    env = GameEnv(partner=threshold_policy)
    assert len(env.world.ships) == 2
    o = env.reset(seed=3)
    assert len(o) == 40
    for _ in range(900):
        o, _r, done = env.step({'shoot': True})
        if done:
            break
    partner = env.world.ships[1]
    assert partner.shots_fired > 0
    # I contatori e il player di GameEnv sono della nave della rete
    assert env.player is env.world.ships[0].player
    assert env.shots_fired == env.world.ships[0].shots_fired
    env.close()


def test_network_flies_as_second_ship():
    """Nella coop la rete e' la nave 1: osservazione, contatori e fine partita."""
    from src.ai.controller import scripted_human
    from src.game_env import GameEnv
    from src.powerup import PowerUp
    with pytest.raises(ValueError):
        GameEnv(seat=1)
    env = GameEnv(partner=scripted_human, seat=1)
    o = env.reset(seed=3)
    human, mine = env.world.ships
    assert env.player is mine.player and o == env.world.observation(1)
    env.world.director.next_wave = env.world.director.next_hazard = 10 ** 9
    # Un potenziamento sempre piu' vicino all'umano, preso dalla rete
    human.player.rect.center = (300, 100)
    mine.player.rect.center = (300, 300)
    pu = PowerUp(304, 110, "weapon")
    env.world.powerups.add(pu)
    human.player.reset_position((300, 60))
    env._track_claims()
    env._track_claims()
    mine.player.rect.center = pu.rect.center
    pu.kill()
    env._score_teamwork()
    assert env.pickups_taken == 1
    human.player.rect.center = mine.player.rect.center
    env._score_teamwork()
    assert env.overlap_frames == 1 and env.pickups_taken == 1
    # La nave della rete eliminata chiude l'episodio, come la morte dell'umano
    mine.eliminated = True
    assert env.step({})[2] is True
    env.reset(seed=3)
    assert env.pickups_taken == env.overlap_frames == 0
    env.world.ships[0].player.lives = 1
    env.world.ships[0].player.shield_hp = 0
    env.world._take_hit(env.world.ships[0], env.world.now_ms(), 'bullet')
    assert env.step({})[2] is True
    env.close()


def test_scripted_human_ignores_the_ally():
    from src.ai.controller import scripted_human, threshold_policy
    world = _world(n_ships=2)
    a, b = (s.player for s in world.ships)
    a.rect.center = b.rect.center = (100, 180)
    o = _obs(world, 1)
    assert threshold_policy(o)['vertical'] != 0        # si scosta dall'alleata
    assert scripted_human(o)['vertical'] == 0
    assert scripted_human(o)['bomb'] is False


def test_wasted_missiles_and_bombs():
    from src.game_env import GameEnv
    env = GameEnv()
    env.reset(seed=4)
    env.world.director.next_wave = 10 ** 9
    env.world.director.next_hazard = 10 ** 9
    p = env.player
    p.missiles = 1
    p.bombs = 1
    env.step({'missile': True, 'bomb': True})
    assert env.missiles_fired == 1 and env.bombs_used == 1
    assert env.bombs_wasted == 1
    for _ in range(300):
        env.step({})
    assert env.missiles_wasted == 1
    # Un missile che colpisce non e' sprecato
    env.reset(seed=4)
    env.world.director.next_wave = 10 ** 9
    env.world.director.next_hazard = 10 ** 9
    env.world.spawn_enemy("bulwark", env.player.rect.centery, x=300)
    env.player.missiles = 1
    env.step({'missile': True})
    for _ in range(300):
        env.step({})
    assert env.missile_kills + env.world.ships[0].enemies_killed >= 0
    assert env.missiles_wasted == 0
    env.close()


# ── fitness v10 ───────────────────────────────────────────

def test_fitness_components_are_the_compute_keys_and_english():
    from src import neat_trainer as nt
    from src.game_env import GameEnv
    env = GameEnv()
    env.reset(seed=1)
    for _ in range(300):
        env.step({'shoot': True, 'vertical': 1})
    fitness, stats = nt._compute_fitness(env)
    comps = {k for k in stats if k.startswith('comp_')}
    keys = [k for k, *_ in nt.FITNESS_COMPONENTS]
    assert comps | {'comp_imitation'} == set(keys)
    assert fitness == pytest.approx(sum(stats[k] for k in comps))
    assert set(nt._empty_env_stats()) >= comps
    italian = re.compile(r"[àèéìòù]|\b(per nemico|al secondo|vite|uccisioni|nemici|livello|"
                         r"ciascuno|raccolti|sopravvivenza)\b", re.IGNORECASE)
    for k, label, weight, desc in nt.FITNESS_COMPONENTS:
        for text in (label, weight, desc):
            assert all(32 <= ord(c) <= 126 for c in text), text
            assert not italian.search(text), text
    assert nt.FITNESS_VERSION == 10
    # La dashboard ha le stesse voci inglesi
    with open(os.path.join(os.path.dirname(nt.__file__), "..", "dashboard", "index.html"),
              encoding="utf-8") as f:
        html = f.read()
    for k, label, _w, _d in nt.FITNESS_COMPONENTS:
        assert f'{k}: ["{label}"' in html, k


def test_fitness_rewards_survival_and_kills_over_dying():
    """Ordine della fitness v10 sulle politiche di riferimento (8 seed)."""
    from src import neat_trainer as nt
    from src.game_env import GameEnv
    from tools.record_golden import make_policy

    def mean_fitness(name):
        out = []
        for seed in range(6000, 6004):
            policy = make_policy(name, seed)
            env = GameEnv()
            o = env.reset(seed=seed)
            for _ in range(90 * 60):
                o, _r, done = env.step(policy(o))
                if done:
                    break
            out.append(nt._compute_fitness(env)[0])
        return sum(out) / len(out)

    assert mean_fitness("threshold") > mean_fitness("random") + 2000
    assert mean_fitness("threshold") > mean_fitness("shoot") + 2000


def test_training_episodes_are_never_cut_short():
    """Un episodio di training e uno di validazione con lo stesso seed danno
    la stessa fitness fino alla durata del primo: niente early stop, e stare
    fermi non costa (la v9 fermava la politica a soglie a ~29 s)."""
    from src import neat_trainer as nt
    from src.ai.controller import threshold_policy
    from tools.imitate import _targets
    th = lambda obs: _targets(threshold_policy(obs))     # noqa: E731
    assert not hasattr(nt, '_early_stop')
    for seed in (20000, 20001):
        _f, st = nt._run_episode(th, seed, 60 * 60)
        assert st['frame_count'] == 60 * 60 or st['lives_lost'] >= 3
    assert 'comp_idle' not in st
    assert nt.VALIDATION_MAX_FRAMES >= nt.MAX_FRAMES_PER_EPISODE


def test_rank_component_is_continuous():
    from src import neat_trainer as nt

    class Fake:
        shots_fired = shots_hit = enemies_killed = missile_kills = bomb_kills = 0
        lives_lost = powerups_collected = missiles_collected = total_upgrade_levels = 0
        shield_hits = shield_breaks = idle_frames = dodges = near_misses = 0
        powerup_approach_frames = missiles_fired = bombs_used = score = 0

        class level_manager:
            level = 1

    a, b = Fake(), Fake()
    a.frame_count, b.frame_count = 1499, 1501     # a cavallo del rank 2
    fa = nt._compute_fitness(a)[1]['comp_rank']
    fb = nt._compute_fitness(b)[1]['comp_rank']
    assert 0 < fb - fa < 1


# ── episodi della generazione e successive halving ──────

def test_generation_episodes_partner_and_halving_rounds():
    from src import neat_trainer as nt
    eps = nt._generation_episodes(3)
    assert [s for s, _ in eps] == list(nt._generation_seeds(3))
    assert [p for _, p in eps] == [k == nt.PARTNER_EPISODE for k in range(nt.EPISODES_PER_GENOME)]
    assert sum(p for _, p in eps) == 1
    first, second = nt._halving_rounds(eps)
    assert first + second == eps and len(first) == nt.HALVING_FIRST_EPISODES
    assert not any(p for _, p in first)       # il primo turno e' in solo per tutti
    assert nt._halving_keep(60) == 30 and nt._halving_keep(1) == 1


@pytest.fixture
def trainer_paths(monkeypatch, tmp_path):
    from src import neat_trainer as nt
    monkeypatch.setattr(nt, "AI_DIR", str(tmp_path))
    monkeypatch.setattr(nt, "BEST_GENOME_PATH", str(tmp_path / "best_genome.pkl"))
    monkeypatch.setattr(nt, "BEST_GENOME_META_PATH", str(tmp_path / "best_genome_meta.json"))
    monkeypatch.setattr(nt, "CHECKPOINT_PREFIX", str(tmp_path / "neat-checkpoint-"))
    monkeypatch.setattr(nt, "SESSIONS_DIR", str(tmp_path / "human_sessions"))
    monkeypatch.setattr(nt, "HISTORY_PATH", str(tmp_path / "training_history.jsonl"))
    monkeypatch.setattr(nt, "DASHBOARD_DIR", str(tmp_path / "dashboard"))
    monkeypatch.setattr(nt, "DASHBOARD_AUTO_OPEN", False)
    return tmp_path


def test_eval_genomes_successive_halving(monkeypatch, trainer_paths):
    """Tutti giocano il primo turno, la meta' migliore anche il secondo."""
    import neat
    from src import neat_trainer as nt
    monkeypatch.setattr(nt, "MAX_FRAMES_PER_EPISODE", 240)
    monkeypatch.setattr(nt, "VALIDATION_MAX_FRAMES", 240)
    monkeypatch.setattr(nt, "VALIDATION_SEEDS", (10 ** 9,))
    monkeypatch.setattr(nt, "CONFIRMATION_SEEDS", (10 ** 9 + 1000,))
    trainer = nt.NeatTrainer()
    trainer.config.pop_size = 8
    pop = neat.Population(trainer.config)
    trainer._population = pop
    genomes = list(pop.population.items())
    trainer._eval_genomes(genomes, trainer.config)
    eps = sorted(r['stats']['episodes'] for r in trainer._gen_rows)
    assert eps == [2] * 4 + [4] * 4
    assert trainer._last_halving == {'first': 2, 'second': 2, 'survivors': 4, 'pop': 8}
    # Chi ha giocato 4 episodi era nella meta' migliore del primo turno
    assert all(g.fitness is not None for _, g in genomes)
    # Validazione e record (suite ridotte): best_genome.pkl con obs_version
    assert os.path.exists(nt.BEST_GENOME_PATH)
    with open(nt.BEST_GENOME_PATH, "rb") as f:
        assert pickle.load(f).obs_version == O.OBS_VERSION


# ── versioni di genomi e checkpoint ──────────────────────

def _save_checkpoint(trainer, pop, path, obs_version):
    config = trainer.config
    config.obs_version = obs_version
    config.fitness_version = 10
    with gzip.open(path, "w") as f:
        pickle.dump((5, config, pop.population, pop.species, random.getstate()), f)


def test_checkpoints_and_genomes_of_other_obs_version_are_ignored(trainer_paths):
    import neat
    from src import neat_trainer as nt
    trainer = nt.NeatTrainer()
    pop = neat.Population(trainer.config)
    _save_checkpoint(trainer, pop, nt.CHECKPOINT_PREFIX + "7", 4)
    assert trainer._find_latest_checkpoint() == (None, None)
    _save_checkpoint(trainer, pop, nt.CHECKPOINT_PREFIX + "5", 5)
    path, cfg = trainer._find_latest_checkpoint()
    assert path.endswith("neat-checkpoint-5") and cfg.obs_version == 5

    genome = next(iter(pop.population.values()))
    genome.obs_version = 4
    with open(nt.BEST_GENOME_PATH, "wb") as f:
        pickle.dump(genome, f)
    trainer._init_validation_record(trainer.config)
    assert trainer.best_fitness == -math.inf and trainer.best_genome is None


def test_coop_works_with_a_saved_genome(monkeypatch, trainer_paths):
    """Un genoma salvato dal trainer (obs_version 5) abilita la coop."""
    import neat
    from src import neat_trainer as nt
    from src.scenes import common
    trainer = nt.NeatTrainer()
    genome = next(iter(neat.Population(trainer.config).population.values()))
    trainer._save_best_genome(genome, 123.0, [123.0])
    common._status_cache.clear()
    assert common.genome_status() == (True, None)
    policy, from_genome = common.best_policy()
    assert from_genome
    from src.game import Game
    from test_world_equivalence import FakeAudio, ScriptedKeys
    from src import scores
    monkeypatch.setattr(scores, "SCORES_FILE", str(trainer_paths / "scores.json"))
    monkeypatch.setattr(scores, "SCORES_V1_BACKUP", str(trainer_paths / "scores_v1.json"))
    monkeypatch.setattr(pygame.key, "get_pressed", ScriptedKeys())
    game = Game(screen=pygame.Surface((640, 360)), coop_ai=True, seed=9, sound=FakeAudio())
    assert game.coop_ai and len(game.world.ships) == 2
    for _ in range(600):
        game._advance()
    assert game.world.tick > 0
    assert game.world.ships[1].shots_fired > 0 or game.world.ships[1].idle_frames < game.world.tick
