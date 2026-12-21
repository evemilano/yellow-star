"""Stesso seed due volte nello stesso processo: stessi hash e stessi valori finali."""

import pytest

from tools import record_golden

FRAMES = 1800


@pytest.mark.parametrize("policy", record_golden.POLICIES)
def test_same_seed_same_hash(policy):
    genome_act = record_golden.load_genome_act() if policy == "genome" else None
    first = record_golden.run_episode(policy, 5, FRAMES, genome_act=genome_act)
    # Un episodio con un altro seed in mezzo: lo stato globale residuo
    # (random, gruppi, contatori) non deve contaminare la ripetizione
    record_golden.run_episode(policy, 6, 600, genome_act=genome_act)
    second = record_golden.run_episode(policy, 5, FRAMES, genome_act=genome_act)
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
