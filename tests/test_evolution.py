"""Pezzi dell'evoluzione (src/ai/evolution.py), record e rete compilata."""

import math
import random

import neat
import pytest

from src.ai import evolution
from src import neat_trainer as nt
from test_m4 import trainer_paths  # noqa: F401  (fixture)


def _config():
    return neat.Config(evolution.DefaultGenome, neat.DefaultReproduction,
                       neat.DefaultSpeciesSet, neat.DefaultStagnation, nt.CONFIG_PATH)


class G:
    def __init__(self, est=None, prior=None):
        self.est, self.prior = est, prior


def test_estimate_is_the_mean_when_there_is_no_noise():
    genomes = [G(), G(), G()]
    est = evolution.estimate_fitness(genomes, [[10.0, 10.0], [50.0, 50.0], [90.0, 90.0]])
    assert est == pytest.approx([10.0, 50.0, 90.0])
    assert [g.est[0] for g in genomes] == pytest.approx(est)


def test_estimate_beats_the_raw_mean_with_strong_noise():
    """Figli di genitori diversi e partite molto rumorose: la stima e' piu'
    vicina alla bravura vera, e classifica meglio, della media degli episodi."""
    rng = random.Random(3)
    err_raw = err_est = 0.0
    top_raw = top_est = 0.0
    for _ in range(30):
        truth, genomes, episodes = [], [], []
        for _p in range(20):
            parent = rng.gauss(10000, 1500)
            for _c in range(5):
                t = parent - 500 + rng.gauss(0, 500)
                truth.append(t)
                genomes.append(G(prior=parent))
                episodes.append([t + rng.gauss(0, 6000) for _ in range(4)])
        est = evolution.estimate_fitness(genomes, episodes, commit=False)
        assert genomes[0].est is None
        raw = [sum(e) / len(e) for e in episodes]
        err_raw += sum((a - b) ** 2 for a, b in zip(raw, truth))
        err_est += sum((a - b) ** 2 for a, b in zip(est, truth))

        def best20(values):
            order = sorted(range(len(values)), key=lambda i: -values[i])[:20]
            return sum(truth[i] for i in order) / 20
        top_raw += best20(raw)
        top_est += best20(est)
    assert err_est < 0.3 * err_raw
    assert top_est > top_raw


def test_estimate_of_an_elite_sharpens_with_every_generation():
    rng = random.Random(1)
    elite, others = G(), [G() for _ in range(30)]
    variances = []
    for _ in range(6):
        eps = [[8000 + rng.gauss(0, 3000) for _ in range(4)]]
        eps += [[rng.gauss(3000, 1000) + rng.gauss(0, 3000) for _ in range(4)] for _ in others]
        evolution.estimate_fitness([elite] + others, eps)
        variances.append(elite.est[1])
    assert variances == sorted(variances, reverse=True)
    assert abs(elite.est[0] - 8000) < 2500


def test_children_inherit_the_parents_estimate_and_config_is_restored():
    random.seed(5)
    config = _config()
    pop = neat.Population(config)
    a, b = list(pop.population.values())[:2]
    a.fitness = b.fitness = 1.0
    a.est, b.est = (100.0, 1.0), (300.0, 1.0)
    child = evolution.DefaultGenome(999)
    child.configure_crossover(a, b, config.genome_config)
    assert child.prior == 200.0 and child.est is None
    power = config.genome_config.weight_mutate_power
    child.mutate(config.genome_config)
    assert config.genome_config.weight_mutate_power == power


def test_mutation_scale_is_inherited_from_the_better_parent():
    random.seed(9)
    config = _config()
    gc = config.genome_config
    pop = neat.Population(config)
    good, bad = list(pop.population.values())[:2]
    good.fitness, good.scale = 10.0, 0.02
    bad.fitness, bad.scale = 1.0, 1.0
    scales = []
    for i in range(300):
        child = config.genome_type(10 ** 6 + i)
        child.configure_crossover(good, bad, gc)
        assert child.scale == 0.02
        child.mutate(gc)
        scales.append(child.scale)
    assert all(evolution.MUTATION_SCALE_MIN <= s <= evolution.MUTATION_SCALE_MAX for s in scales)
    assert 0.015 < sorted(scales)[150] < 0.04      # la maggior parte resta vicina al genitore
    assert max(scales) > 0.2                       # ma qualcuno riparte da capo


def test_seed_population_starts_from_the_genome():
    random.seed(2)
    config = _config()
    seed = next(iter(neat.Population(config).population.values()))
    pop = neat.Population(config)
    evolution.seed_population(pop, seed, config)
    genomes = list(pop.population.values())
    assert len(genomes) == config.pop_size == len(pop.species.genome_to_species)
    x = [0.1] * config.genome_config.num_inputs
    want = nt.compile_network(seed, config)(x)
    assert nt.compile_network(genomes[0], config)(x) == want
    assert any(nt.compile_network(g, config)(x) != want for g in genomes[1:])
    # Innovazioni e nodi nuovi non ricalcano quelli del genoma di partenza
    top = max(c.innovation for c in seed.connections.values())
    known = set(seed.connections)
    assert all(c.innovation > top for g in genomes for k, c in g.connections.items()
               if k not in known)


def test_merge_species_keeps_every_member():
    random.seed(4)
    config = _config()
    config.species_set_config.compatibility_threshold = 0.01    # ogni genoma una specie
    config.pop_size = 14
    pop = neat.Population(config)
    assert len(pop.species.species) == 14
    assert evolution.merge_species(pop.species, config.genome_config, 5) == 9
    assert len(pop.species.species) == 5
    members = [k for s in pop.species.species.values() for k in s.members]
    assert sorted(members) == sorted(pop.population)
    assert all(k in pop.species.species[sid].members
               for k, sid in pop.species.genome_to_species.items())


def test_compiled_network_matches_neat():
    from src.ai.controller import decode_actions
    random.seed(9)
    config = _config()
    rng = random.Random(1)
    for g in list(neat.Population(config).population.values())[:6]:
        for _ in range(60):
            g.mutate(config.genome_config)
        act = nt.compile_network(g, config)
        ref = neat.nn.FeedForwardNetwork.create(g, config)
        for _ in range(30):
            x = [rng.uniform(-1, 1) for _ in range(config.genome_config.num_inputs)]
            a, b = act(x), ref.activate(x)
            assert a == pytest.approx(b, abs=1e-12)
            assert decode_actions(a) == decode_actions(b)


# ── record ───────────────────────────────────────────────

def _challenge(monkeypatch, scores, record):
    """Sfida di un genoma con fitness per seed `scores` a un record noto."""
    trainer = nt.NeatTrainer()
    played = []

    def fake(genomes, config, phase=None, seeds=(), offset=0, total=None):
        played.extend(seeds)
        fits = [scores[nt.CONFIRMATION_SEEDS.index(s)] for s in seeds]
        return {genomes[0].key: (sum(fits) / len(fits), {'score': 1.0}, fits)}
    monkeypatch.setattr(trainer, "_run_validation", fake)
    monkeypatch.setattr(trainer, "_save_best_genome", lambda *a, **k: None)
    if record is not None:
        trainer.best_fitness = sum(record) / len(record)
        trainer._record_info = {'per_seed': record}
    genome = neat.DefaultGenome(7)
    return trainer._confirm(genome, trainer.config), len(played), trainer


def test_record_needs_a_significant_advantage(monkeypatch, trainer_paths):  # noqa: F811
    rng = random.Random(6)
    n = len(nt.CONFIRMATION_SEEDS)
    record = [rng.gauss(14000, 5000) for _ in range(n)]
    # Molto meglio: record. Molto peggio: si smette al primo blocco
    won, played, trainer = _challenge(
        monkeypatch, [rng.gauss(17000, 5000) for _ in range(n)], record)
    assert won and played == n and trainer.best_fitness > 15500
    won, played, _t = _challenge(monkeypatch, [rng.gauss(9000, 5000) for _ in range(n)], record)
    assert not won and played == nt.CONFIRMATION_BLOCK
    # Senza record basta giocare tutta la suite
    won, played, _t = _challenge(monkeypatch, record, None)
    assert won and played == n


def test_equal_genomes_rarely_become_the_record(monkeypatch, trainer_paths):  # noqa: F811
    """Un pari merito passa al massimo ~5% delle volte (era ~50%)."""
    rng = random.Random(8)
    n = len(nt.CONFIRMATION_SEEDS)
    wins = 0
    for _ in range(300):
        diffs = [rng.gauss(0, 7600) for _ in range(n)]
        gain = sum(diffs) / n
        wins += gain - nt.RECORD_Z * nt._standard_error(diffs) > 0
    assert wins / 300 < 0.09
    assert math.isclose(nt._standard_error([1.0, 3.0]), 1.0)
