"""Determinismo della simulazione (rules v2).

- stesso seed due volte nello stesso processo: stessi hash e valori finali;
- stesso seed in processi diversi (subprocess): stessi hash, quindi niente
  dipendenze da hash randomization, id() o stato globale del processo;
- hash invariato con render, eventi, effetti e bloom attivi o spenti;
- il World non legge ne' riscrive il random globale.
"""

import json
import os
import random
import subprocess
import sys

import pygame
import pytest

from tools import record_golden

FRAMES = 1800
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("policy", record_golden.POLICIES)
def test_same_seed_same_hash(policy):
    first = record_golden.run_episode(policy, 5, FRAMES)
    # Un episodio con un altro seed in mezzo: lo stato residuo (gruppi,
    # contatori) non deve contaminare la ripetizione
    record_golden.run_episode(policy, 6, 600)
    second = record_golden.run_episode(policy, 5, FRAMES)
    assert first == second


def test_different_seeds_differ():
    a = record_golden.run_episode("shoot", 1, 600)
    b = record_golden.run_episode("shoot", 2, 600)
    assert a['checkpoints'] != b['checkpoints']


def test_state_hash_sensitive_to_score():
    from src.game_env import GameEnv
    env = GameEnv()
    obs = env.reset(seed=1)
    h0 = record_golden.state_hash(env, obs)
    env.score += 1
    assert record_golden.state_hash(env, obs) != h0
    env.close()


_CHILD = """
import json, sys
sys.path.insert(0, {root!r})
from tools import record_golden
eps = [record_golden.run_episode(p, s, {frames}) for p in ('random', 'threshold') for s in (8, 9)]
print(json.dumps(eps))
"""


@pytest.mark.slow
def test_same_hash_across_processes():
    """Due interpreteri separati, con PYTHONHASHSEED diversi, e questo processo."""
    code = _CHILD.format(root=ROOT, frames=FRAMES)
    results = []
    for hash_seed in ("1", "12345"):
        env = dict(os.environ, PYTHONHASHSEED=hash_seed,
                   SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                   PYGAME_HIDE_SUPPORT_PROMPT="1")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                             capture_output=True, text=True, timeout=600, check=True)
        results.append(json.loads(out.stdout.strip().splitlines()[-1]))
    here = [record_golden.run_episode(p, s, FRAMES) for p in ('random', 'threshold') for s in (8, 9)]
    assert results[0] == results[1] == json.loads(json.dumps(here))


@pytest.mark.parametrize("policy,seed", [("threshold", 3), ("random", 4)])
def test_render_events_fx_do_not_change_hash(policy, seed):
    """Stesso episodio headless e con render + eventi + fx + bloom a ogni passo."""
    headless = record_golden.run_episode(policy, seed, FRAMES)
    screen = pygame.Surface((640, 360))
    rendered = record_golden.run_episode(policy, seed, FRAMES, render=True, screen=screen)
    plain = record_golden.run_episode(policy, seed, FRAMES, render=True, screen=screen, fx=False)
    assert headless == rendered == plain
    # E la scena e' stata davvero disegnata
    assert pygame.transform.average_color(screen)[:3] != (0, 0, 0)


def test_world_does_not_touch_global_random():
    from src.sim.world import World
    random.seed(1234)
    state = random.getstate()
    world = World(n_ships=1, seed=7, listen=True)
    for _ in range(600):
        world.step(({'shoot': True, 'vertical': 1},))
    assert random.getstate() == state
    # E il random globale non influenza la partita
    random.seed(1)
    a = World(n_ships=1, seed=7)
    random.seed(2)
    b = World(n_ships=1, seed=7)
    for _ in range(900):
        a.step(({'shoot': True},))
        random.random()
        b.step(({'shoot': True},))
    assert a.score == b.score and a.tick == b.tick
    assert sorted(tuple(e.rect) for e in a.enemies) == sorted(tuple(e.rect) for e in b.enemies)
