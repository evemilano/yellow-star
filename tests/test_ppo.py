"""PPO: matematica (src/ai/ppo.py), rete a strati e PpoTrainer (TRAIN FAST)."""

import itertools
import json
import math
import os
import pickle
import random
import subprocess
import sys

import neat
import numpy as np
import pytest

from src import neat_trainer as nt
from src import ppo_trainer as pt
from src.ai import ppo
from src.ai.controller import decode_actions
from src.ai.layered import HIDDEN, layers_of, to_genome
from src.sim.obs import OBS_SIZE
from tests.test_m4 import trainer_paths      # noqa: F401  (fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def config():
    return nt.NeatTrainer().config


def _params(seed=0, scale=0.5):
    return ppo.init_layers((OBS_SIZE, HIDDEN, 5), np.random.default_rng(seed), scale)


# ── rete a strati <-> genoma ───────────────────────────────

def test_layers_and_genome_are_the_same_network(config):
    params = _params(1)
    genome = to_genome(params, config, key=9)
    again = layers_of(genome, config)
    for (w, b), (w2, b2) in zip(params, again):
        assert np.array_equal(w, np.array(w2, np.float32))
        assert np.array_equal(b, np.array(b2, np.float32))
    act = nt.compile_network(genome, config)
    rng = np.random.default_rng(2)
    for _ in range(200):
        x = rng.uniform(-1, 1, OBS_SIZE).astype(np.float32)
        out = ppo.forward(params, x[None])[-1][0]
        # Stessi comandi con le soglie prima della tanh e con decode_actions
        level = (out > ppo.LOW).astype(int) + (out > ppo.HIGH)
        assert ppo.decode(level) == decode_actions(act(list(map(float, x))))


def test_evolved_networks_are_not_layered(config):
    # Le reti iniziali di neat collegano gli ingressi alle uscite
    genome = next(iter(neat.Population(config).population.values()))
    assert layers_of(genome, config) is None
    big = to_genome(ppo.init_layers((OBS_SIZE, HIDDEN + 1, 5), np.random.default_rng(0)), config)
    assert layers_of(big, config) is None
    small = to_genome(ppo.init_layers((OBS_SIZE, 4, 5), np.random.default_rng(0)), config)
    params = layers_of(small, config)
    assert len(params[0][1]) == HIDDEN          # i nodi mancanti valgono 0


# ── matematica ─────────────────────────────────────────────

def test_action_probabilities_match_the_noise():
    """Le probabilita' sommano a 1 e sono le frequenze del rumore logistico."""
    out = np.array([[0.15, -0.3, 0.35, 0.5, 0.7]])
    every = np.array(list(itertools.product(range(3), range(3), range(2), range(2), range(2))))
    total = np.exp(ppo.log_prob(np.repeat(out, len(every), 0), every)).sum()
    assert total == pytest.approx(1, abs=1e-5)
    rng = np.random.default_rng(3)
    u = rng.random((200000, 5))
    noisy = out + ppo.TAU * np.log(u / (1 - u))
    level = (noisy > ppo.LOW).astype(int) + (noisy > ppo.HIGH)
    want = np.exp(ppo.log_prob(out, np.array([[2, 0, 1, 0, 1]])))[0]
    got = np.mean((level == [2, 0, 1, 0, 1]).all(1))
    assert got == pytest.approx(want, abs=0.005)


def test_gradients_match_finite_differences():
    rng = np.random.default_rng(4)
    layers = [[w.astype(np.float64), b.astype(np.float64)]
              for w, b in ppo.init_layers((6, 7, 5), rng, 0.3)]
    x = rng.uniform(-1, 1, (12, 6))
    level = np.stack([rng.integers(0, 3, 12), rng.integers(0, 3, 12), *rng.integers(0, 2, (3, 12))], 1)

    def value():
        return ppo.log_prob(ppo.forward(layers, x)[-1], level).sum()
    acts = ppo.forward(layers, x)
    grads = ppo.backward(layers, acts, ppo.log_prob(acts[-1], level, True)[1])
    flat = [p for layer in layers for p in layer]
    for p, g in zip(flat, grads):
        for _ in range(6):
            i = tuple(rng.integers(0, n) for n in p.shape)
            old, eps = p[i], 1e-6
            p[i] = old + eps
            up = value()
            p[i] = old - eps
            down = value()
            p[i] = old
            assert g[i] == pytest.approx((up - down) / (2 * eps), rel=1e-3, abs=1e-4)


def test_advantages_are_zero_when_the_critic_is_right():
    reward = np.array([1.0, 0.0, 2.0])
    values = [0.0]
    for r in reward[::-1]:
        values.insert(0, r + ppo.GAMMA * values[0])
    adv, ret = ppo.advantages(reward, np.array(values), True)
    assert np.allclose(adv, 0) and np.allclose(ret, values[:-1])
    # Partita interrotta dal tempo massimo: conta il valore della fine
    adv, _ret = ppo.advantages(reward, np.array(values[:-1] + [10.0]), False)
    assert adv[-1] == pytest.approx(ppo.GAMMA * 10)


def test_learning_makes_rewarded_moves_more_likely(monkeypatch):
    """Gioco finto: spara (tasto 2) solo quando il primo ingresso e' positivo."""
    rng = np.random.default_rng(5)
    learner = ppo.Learner(_params(5), rng)
    monkeypatch.setattr(ppo, "BATCH", 1000)       # poche mosse: piu' passi per giro

    def games(n=6, steps=2000):
        out = []
        for k in range(n):
            x = rng.uniform(-1, 1, (steps + 1, OBS_SIZE)).astype(np.float32)
            u = np.clip(rng.random((steps, 5)), 1e-6, 1 - 1e-6)
            z = ppo.forward(learner.policy, x[:-1])[-1] + ppo.TAU * np.log(u / (1 - u))
            level = (z > ppo.LOW).astype(np.int8) + (z > ppo.HIGH)
            reward = ((level[:, 2] == 1) == (x[:-1, 0] > 0)).astype(np.float32)
            out.append((k, x, level, reward, True, 0.0, {}))
        return out

    def score(batch):
        return np.mean([g[3].mean() for g in batch])
    first = games()
    before = score(first)
    assert learner.update(first, 1)['warmup']           # primo giro: solo il critico
    assert score(games()) == pytest.approx(before, abs=0.03)
    for _ in range(8):
        learner.update(games(), 1)
    # 12000 mosse: errore ~0.005. Con premi indipendenti la crescita e' lenta (~0.01 a giro)
    assert score(games()) > before + 0.04
    assert learner.finite()


def test_rollout_rewards_add_up_to_the_fitness():
    args = (3, _params(6), 77, False, 900)
    index, x, level, reward, _done, fitness, stats = ppo.rollout(args)
    assert index == 3 and len(x) == len(level) + 1 == len(reward) + 1
    env = nt.GameEnv()
    env.reset(seed=77)
    start = nt._compute_fitness(env)[0]
    assert float(reward.sum()) * ppo.REWARD_SCALE == pytest.approx(fitness - start, rel=1e-3)
    assert stats['frame_count'] <= 900
    again = ppo.rollout(args)
    assert np.array_equal(again[2], level) and again[5] == fitness


# ── trainer ────────────────────────────────────────────────

class _InlinePool:
    """Pool nel processo principale: i test non avviano processi."""

    class _Results:
        def __init__(self, it):
            self.it = it

        def next(self, timeout=None):
            return next(self.it)

        def __iter__(self):
            return self.it

    def imap_unordered(self, fn, tasks, chunksize=1):
        return self._Results(iter([fn(t) for t in reversed(list(tasks))]))

    def terminate(self):
        pass

    join = terminate


class _UI:
    def __init__(self, stop_after=None):
        self.stop_after = stop_after
        self.seen = []

    def poll(self):
        stop = self.stop_after is not None and len(self.seen) >= self.stop_after
        return {"stop"} if stop else set()

    def present(self, vm):
        self.seen.append(vm)


@pytest.fixture
def small(trainer_paths, monkeypatch, tmp_path):      # noqa: F811
    monkeypatch.setattr(pt, "_make_pool", lambda workers: _InlinePool())
    monkeypatch.setattr(pt, "GAMES_PER_ITERATION", 8)
    monkeypatch.setattr(pt, "CHECK_EVERY", 2)
    monkeypatch.setattr(pt, "WARMUP_ITERATIONS", 1)
    monkeypatch.setattr(pt, "START_GENOME_PATH", str(tmp_path / "start.pkl"))
    monkeypatch.setattr(nt, "MAX_FRAMES_PER_EPISODE", 240)
    monkeypatch.setattr(nt, "VALIDATION_MAX_FRAMES", 240)
    monkeypatch.setattr(nt, "CONFIRMATION_SEEDS", tuple(range(10 ** 9, 10 ** 9 + 4)))
    monkeypatch.setattr(nt, "CONFIRMATION_BLOCK", 2)
    return tmp_path


def _rows():
    with open(nt.HISTORY_PATH, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_ppo_trainer_records_resumes_and_reports(small):
    from src.scenes import training
    import pygame
    ui = _UI()
    trainer = pt.PpoTrainer(ui=ui, seed=1)
    trainer.train(2)
    # Senza record lo fissa la rete di partenza, con la chiave dell'iterazione
    with open(nt.BEST_GENOME_PATH, "rb") as f:
        best = pickle.load(f)
    assert best.obs_version == nt.OBS_VERSION and layers_of(best, trainer.config)
    with open(nt.BEST_GENOME_META_PATH, encoding="utf-8") as f:
        assert json.load(f)["method"] == "ppo"
    rows = _rows()
    assert [r["gen"] for r in rows] == [0, 1] and all(r["method"] == "ppo" for r in rows)
    assert rows[0]["ppo"]["warmup"] and not rows[1]["ppo"]["warmup"]
    assert rows[0]["conf"] is None and rows[1]["conf"]["runs"] in (2, 4)
    assert rows[1]["games_total"] == 16
    # La schermata disegna i dati del PPO
    vm = ui.seen[-1]
    assert vm["method"] == "ppo" and vm["games"] == 16 and vm["check"]["last"]
    training.draw_stats(pygame.Surface((640, 360)), vm)
    # Ripresa: stessa rete, contatori e serie di partite
    weights = [p.copy() for layer in trainer.learner.policy for p in layer]
    again = pt.PpoTrainer(ui=_UI())
    again._start(again._load_checkpoint())
    assert (again.generation, again.games_played, again.run_seed) == (2, 16, 1)
    assert all(np.array_equal(a, b) for a, b in
               zip(weights, (p for layer in again.learner.policy for p in layer)))
    again.train(1)
    assert [r["gen"] for r in _rows()] == [0, 1, 2]
    # Un training NEAT non mescola le proprie righe con queste
    other = nt.NeatTrainer()
    other._dash = again._dash
    assert other._current_history() == [] and len(again._current_history()) == 3


def test_resumed_training_equals_an_uninterrupted_one(small):
    whole = pt.PpoTrainer(seed=2)
    whole.train(3)
    want = [p.copy() for layer in whole.learner.policy for p in layer]
    os.remove(pt.checkpoint_path())
    for path in (nt.BEST_GENOME_PATH, nt.BEST_GENOME_META_PATH):
        os.remove(path)
    for n in (2, 1):
        part = pt.PpoTrainer(seed=2)
        part.train(n)
    got = [p for layer in part.learner.policy for p in layer]
    assert all(np.array_equal(a, b) for a, b in zip(want, got))


def test_stop_keeps_the_finished_iterations(small):
    trainer = pt.PpoTrainer(ui=_UI(stop_after=30), seed=3)
    trainer.train()
    assert trainer._pool is None
    done = len(_rows()) if os.path.exists(nt.HISTORY_PATH) else 0
    saved = trainer._load_checkpoint()
    assert (saved["iteration"] if saved else 0) == done == trainer.generation


def test_start_network_and_bad_checkpoints(small, config, capsys):
    trainer = pt.PpoTrainer(seed=4)
    assert trainer._start_params() == (None, "da pesi a caso")
    start = to_genome(_params(7), config)
    with open(pt.START_GENOME_PATH, "wb") as f:
        pickle.dump(start, f)
    assert trainer._start_params()[1] == "dalla rete imitata"
    # Record cresciuto con NEAT: non e' a strati, si parte dalla rete imitata
    evolved = next(iter(neat.Population(config).population.values()))
    evolved.obs_version = nt.OBS_VERSION
    with open(nt.BEST_GENOME_PATH, "wb") as f:
        pickle.dump(evolved, f)
    assert trainer._start_params()[1] == "dalla rete imitata"
    with open(nt.BEST_GENOME_PATH, "wb") as f:
        pickle.dump(start, f)
    assert trainer._start_params()[1] == "dal record"
    with open(pt.checkpoint_path(), "wb") as f:
        f.write(b"rotto")
    assert trainer._load_checkpoint() is None
    trainer._start(None)
    trainer._save_checkpoint()
    data = trainer._load_checkpoint()
    assert data["iteration"] == 0
    # Altra fitness: la rete resta, il critico riparte dal riscaldamento
    data["fitness_version"] -= 1
    data["learner"]["updates"] = 50
    trainer._start(data)
    assert trainer.learner.updates == 0
    data["obs_version"] -= 1
    with open(pt.checkpoint_path(), "wb") as f:
        pickle.dump(data, f)
    assert trainer._load_checkpoint() is None


def test_invalid_weights_are_discarded(small, monkeypatch):
    trainer = pt.PpoTrainer(seed=5)
    real = ppo.Learner.update

    def broken(self, *args):
        out = real(self, *args)
        self.policy[0][0][0, 0] = math.nan
        return out
    monkeypatch.setattr(ppo.Learner, "update", broken)
    trainer.train(1)
    assert trainer.learner.finite()


def test_training_seeds_never_touch_the_test_games():
    top = pt.SEED_BASE + 9999 * pt.SEEDS_PER_RUN
    assert pt.SEED_BASE > max(nt.CONFIRMATION_SEEDS + nt.VALIDATION_SEEDS)
    assert random.Random(top).random() >= 0          # seed validi per il World


# ── AI Lab ─────────────────────────────────────────────────

def test_only_fast_training_loads_numpy():
    """Il gioco, la coop e TRAIN WATCH non caricano numpy."""
    code = ("import sys; import src.neat_trainer, src.ppo_trainer, src.scenes.ai_lab, "
            "src.scenes.training; assert src.ppo_trainer.available(); "
            "print('numpy' in sys.modules)")
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=60)
    assert out.stdout.strip().endswith("False"), out.stdout + out.stderr


def test_ai_lab_picks_the_trainer(monkeypatch, tmp_path):
    from src import strings as S
    from src.scenes import tour
    from src.scenes.ai_lab import AiLabScene
    from src.scenes.training import TrainingScene
    app = tour.make_headless_app(str(tmp_path))
    started = []
    monkeypatch.setattr(pt.PpoTrainer, "train", lambda self, headless: started.append("ppo"))
    monkeypatch.setattr(nt.NeatTrainer, "train", lambda self, headless: started.append("neat"))
    lab = AiLabScene(app)
    app.scenes.reset(lab)
    for headless in (True, False):
        app.scenes.push(TrainingScene(app, headless=headless))
        app.tick(16)
    assert started == ["ppo", "neat"]
    monkeypatch.setattr(pt, "available", lambda: False)
    fast = next(b for b in lab._items() if b.key == "train_fast")
    assert not fast.enabled and fast.reason == S.AILAB_NO_NUMPY
