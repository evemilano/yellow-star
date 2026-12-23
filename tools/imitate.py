"""Rete di partenza del training: imita la politica a soglie (DAgger).

La `threshold_policy` (src/ai/controller.py) gioca bene ma e' scritta a mano.
Questo strumento addestra una rete 40-32-5 a fare le stesse mosse e la salva
come `ai/best_genome.pkl`: un genoma neat normale, che la coop, le demo e il
training usano senza sapere da dove viene. Il training parte da sue copie
mutate invece che da pesi a caso (NeatTrainer._seed_from_best).

Come funziona (DAgger): la politica gioca e si registrano osservazioni e
mosse; la rete impara; poi gioca la rete e si registra che cosa avrebbe fatto
la politica in quelle situazioni; si ripete. Senza il secondo passo la rete
non saprebbe rimediare ai propri errori. Le partite sono in solo su Normal,
piu' una quota in coop come nave 1 di un umano simulato e una su Easy e Hard.

La rete e' anche in `ai/start_genome.pkl`: TRAIN FAST (src/ppo_trainer.py) parte da
li' se il record e' una rete di NEAT che non sa continuare. Serve numpy.

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/imitate.py --out build/imitated.pkl
    venv/Scripts/python.exe tools/imitate.py --out build/imitated.pkl --check   # solo verifica
    venv/Scripts/python.exe tools/imitate.py --out build/imitated.pkl --install # la installa in ai/

La verifica gioca CHECK_SEEDS partite nuove con la rete e con la politica e
passa se il limite inferiore della differenza appaiata di fitness (95%) e'
sopra -1500. `--install` copia il genoma in ai/ con il suo sidecar (gioca i
CONFIRMATION_SEEDS) e non sovrascrive un genoma compatibile gia' presente
senza `--force`.
"""

import argparse
import os
import pickle
import sys
import time
from multiprocessing import Pool

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.ai.layered import GAIN, HIDDEN, to_genome      # noqa: E402

SAMPLE_EVERY = 5           # un passo ogni 5: quelli vicini sono quasi uguali
ROUNDS = 4                 # giri di DAgger
EPISODES = 42              # partite per giro
STEPS = 5000               # passi di Adam per giro
FINAL_STEPS = 12000
MARGIN = 1500
CHECK_SEEDS = tuple(range(3 * 10 ** 9, 3 * 10 ** 9 + 200))
SEED_BASE = 22 * 10 ** 8


def _init_worker():
    from src import neat_trainer
    neat_trainer._init_worker()


def _targets(a):
    """Uscite desiderate: oltre le soglie di decode_actions, con margine."""
    return (0.7 * a['vertical'], 0.7 * a['horizontal'], 0.8 if a['shoot'] else -0.4,
            0.9 if a['missile'] else -0.4, 0.9 if a['bomb'] else -0.4)


def _episode_kind(k):
    """(coop, difficolta') della partita k: 5 su 7 in solo, 4 su 7 su Normal."""
    return (k % 7 in (2, 5), {3: 'easy', 6: 'hard'}.get(k % 7, 'normal'))


def _rollout(args):
    """Una partita della rete (o della politica), con le mosse della politica."""
    import numpy as np
    genome, config, seed, k = args
    from src import neat_trainer as nt
    from src.ai.controller import decode_actions, scripted_human, threshold_policy
    from src.game_env import GameEnv
    coop, difficulty = _episode_kind(k)
    env = (GameEnv(partner=scripted_human, seat=1, difficulty=difficulty) if coop
           else GameEnv(difficulty=difficulty))
    act = nt.compile_network(genome, config) if genome is not None else None
    obs = env.reset(seed=seed)
    xs, ys = [], []
    for t in range(nt.MAX_FRAMES_PER_EPISODE):
        teacher = threshold_policy(obs)
        if (t + seed) % SAMPLE_EVERY == 0:
            xs.append(obs)
            ys.append(_targets(teacher))
        obs, _r, done = env.step(teacher if act is None else decode_actions(act(obs)))
        if done:
            break
    secs = env.frame_count / 60
    env.close()
    return np.array(xs, np.float32), np.array(ys, np.float32), secs


def _forward(params, x):
    import numpy as np
    out = [x]
    for w, b in params:
        out.append(np.tanh(GAIN * (out[-1] @ w + b)))
    return out


def _fit(params, x, y, rng, steps, lr=3e-3, batch=2048):
    """Regressione con Adam; pesano di piu' le mosse rare (schivate, missili, bombe)."""
    import numpy as np
    weight = np.ones(len(y))
    weight[y[:, 0] != 0] *= 1.5
    weight[y[:, 3] > 0] *= 6
    weight[y[:, 4] > 0] *= 6
    cdf = np.cumsum(weight)
    flat = [p for layer in params for p in layer]
    m = [np.zeros_like(p) for p in flat]
    v = [np.zeros_like(p) for p in flat]
    for t in range(1, steps + 1):
        idx = np.searchsorted(cdf, rng.random(batch) * cdf[-1])
        xb, yb = x[idx], y[idx]
        hs = _forward(params, xb)
        delta = 2 * (hs[-1] - yb) / batch
        grads = [None] * len(flat)
        for i in range(len(params) - 1, -1, -1):
            delta = delta * (1 - hs[i + 1] ** 2) * GAIN
            grads[2 * i] = hs[i].T @ delta
            grads[2 * i + 1] = delta.sum(0)
            delta = delta @ params[i][0].T
        rate = lr * (1.0 if t < steps * 0.5 else 0.25 if t < steps * 0.8 else 0.06)
        for k, g in enumerate(grads):
            m[k] = 0.9 * m[k] + 0.1 * g
            v[k] = 0.999 * v[k] + 0.001 * g * g
            flat[k] -= rate * (m[k] / (1 - 0.9 ** t)) / (np.sqrt(v[k] / (1 - 0.999 ** t)) + 1e-8)
            np.clip(flat[k], -5, 5, out=flat[k])       # weight_max_value di neat
    return params


def make_config():
    import neat
    from src.ai.evolution import DefaultGenome
    from src.neat_trainer import CONFIG_PATH
    return neat.Config(DefaultGenome, neat.DefaultReproduction, neat.DefaultSpeciesSet,
                       neat.DefaultStagnation, CONFIG_PATH)


def train(pool, rng, log=print):
    """Addestra la rete e ritorna il genoma."""
    import numpy as np
    from src.sim.obs import OBS_SIZE
    config = make_config()
    params = [[rng.normal(0, 0.5 / np.sqrt(n), (n, m)).astype(np.float32),
               np.zeros(m, np.float32)] for n, m in ((OBS_SIZE, HIDDEN), (HIDDEN, 5))]
    xs, ys = [], []
    genome = None
    for r in range(ROUNDS + 1):
        t0 = time.perf_counter()
        got = pool.map(_rollout, [(genome, config, SEED_BASE + 1000 * r + k, k)
                                  for k in range(EPISODES)], chunksize=1)
        xs.extend(g[0] for g in got)
        ys.extend(g[1] for g in got)
        x, y = np.concatenate(xs), np.concatenate(ys)
        t1 = time.perf_counter()
        _fit(params, x, y, rng, FINAL_STEPS if r == ROUNDS else STEPS)
        genome = to_genome(params, config)
        log(f"giro {r}: {'politica' if r == 0 else 'rete'} {sum(g[2] for g in got) / len(got):.0f} s "
            f"di media, {len(x)} esempi (partite {t1 - t0:.0f} s, addestramento "
            f"{time.perf_counter() - t1:.0f} s)", flush=True)
    return genome, config


def _evaluate(args):
    """(chi, seed, fitness, statistiche) di una partita di validazione intera."""
    genome, config, seed = args
    from src import neat_trainer as nt
    if genome is None:
        from src.ai.controller import threshold_policy
        act = lambda obs: _targets(threshold_policy(obs))      # noqa: E731
    else:
        act = nt.compile_network(genome, config)
    fitness, stats = nt._run_episode(act, seed, nt.VALIDATION_MAX_FRAMES)
    return genome is None, seed, fitness, stats


def compare(pool, genome, config, seeds, log=print):
    """Rete contro politica sugli stessi seed. Ritorna (differenza, semiampiezza 95%)."""
    from src.neat_trainer import _standard_error
    rows = pool.imap_unordered(_evaluate, [(g, config, s) for s in seeds for g in (genome, None)])
    by = {True: {}, False: {}}
    for teacher, seed, fitness, stats in rows:
        by[teacher][seed] = (fitness, stats)
    for teacher, name in ((True, "politica"), (False, "rete")):
        fits = [by[teacher][s][0] for s in seeds]
        secs = [by[teacher][s][1]['frame_count'] / 60 for s in seeds]
        log(f"{name:9s} fitness {sum(fits) / len(fits):7.0f} +-{1.96 * _standard_error(fits):.0f}, "
            f"sopravvivenza {sum(secs) / len(secs):.0f} s, "
            f"punti {sum(by[teacher][s][1]['score'] for s in seeds) / len(seeds):.0f}")
    diffs = [by[False][s][0] - by[True][s][0] for s in seeds]
    gain, half = sum(diffs) / len(diffs), 1.96 * _standard_error(diffs)
    log(f"differenza appaiata {gain:+.0f} +-{half:.0f} su {len(seeds)} seed")
    return gain, half


def install(pool, genome, config, force=False):
    """Copia il genoma in ai/ come record, con il sidecar della suite di conferma."""
    from src import neat_trainer as nt
    if os.path.exists(nt.BEST_GENOME_PATH) and not force:
        with open(nt.BEST_GENOME_PATH, 'rb') as f:
            old = pickle.load(f)
        if getattr(old, 'obs_version', 1) == nt.OBS_VERSION:
            print("ai/best_genome.pkl compatibile gia' presente: --force per sostituirlo")
            return 1
    trainer = nt.NeatTrainer()
    trainer._pool = pool
    mean, stats, fits = trainer._run_validation([genome], config,
                                                seeds=nt.CONFIRMATION_SEEDS)[genome.key]
    trainer._save_best_genome(genome, mean, fits, stats)
    print(f"Installato in {nt.BEST_GENOME_PATH}: record {mean:.0f}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True, help="file .pkl del genoma")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--check", action="store_true", help="non addestrare: verifica --out")
    parser.add_argument("--install", action="store_true",
                        help="non addestrare: installa --out in ai/")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    import numpy as np
    workers = max(1, (os.cpu_count() or 2) - 1)
    with Pool(workers, initializer=_init_worker) as pool:
        if args.check or args.install:
            with open(args.out, 'rb') as f:
                genome = pickle.load(f)
            config = make_config()
        else:
            genome, config = train(pool, np.random.default_rng(args.seed))
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            with open(args.out, 'wb') as f:
                pickle.dump(genome, f)
            print(f"Salvata {args.out}")
            return 0
        if args.install:
            return install(pool, genome, config, args.force)
        gain, half = compare(pool, genome, config, CHECK_SEEDS)
        passed = gain - half > -MARGIN
        print("VERIFICA", "SUPERATA" if passed else "FALLITA")
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
