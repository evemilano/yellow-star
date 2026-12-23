"""Quanto e' buono l'alleato AI: partite coop con un umano simulato.

La nave 0 e' `scripted_human` (src/ai/controller.py: la politica a soglie
che ignora l'alleata e non usa bombe), la nave 1 l'alleata da misurare. Per
ogni seed si gioca da soli e con ogni alleata (stessi seed) e si riportano:

- durata della partita (finisce quando l'umano perde l'ultima vita) e
  differenza appaiata rispetto a giocare da soli;
- potenziamenti raccolti dall'umano, contro quelli che prende da solo;
- tempo in cui le due navi sono sovrapposte.

Un buon alleato allunga la partita (intervallo al 95% sopra zero), lascia
all'umano almeno il 90% dei potenziamenti che avrebbe da solo e gli sta
addosso per meno del 10% del tempo.

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/coop_report.py                    # ai/best_genome.pkl
    venv/Scripts/python.exe tools/coop_report.py --genome build/imitated.pkl --seeds 60
"""

import argparse
import os
import pickle
import sys
from multiprocessing import Pool

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

SEED_BASE = 31 * 10 ** 8
MAX_TICKS = 18000


def _init_worker():
    from src import neat_trainer
    neat_trainer._init_worker()


def play(args):
    """(alleata, seed, secondi, potenziamenti umano, potenziamenti alleata,
    quota di tempo sovrapposte, vite perse dall'umano)."""
    name, genome, config, seed = args
    from src.ai.controller import NetworkController, scripted_human, threshold_policy
    from src.neat_trainer import compile_network
    from src.sim.world import World
    ally = {"none": None, "policy": threshold_policy}.get(name)
    if name == "genome":
        ally = NetworkController(compile_network(genome, config))
    world = World(n_ships=2 if ally else 1, seed=seed)
    human = world.ships[0]
    mate = world.ships[1] if ally else None
    overlap = together = 0
    while world.tick < MAX_TICKS:
        actions = [scripted_human(world.observation(0))]
        if mate is not None:
            actions.append(None if mate.eliminated else ally(world.observation(1)))
        if world.step(actions):
            break
        if mate is not None and not mate.eliminated:
            together += 1
            overlap += human.player.rect.colliderect(mate.player.rect)
    return (name, seed, world.tick / 60, human.powerups_collected,
            mate.powerups_collected if mate else 0, overlap / max(1, together),
            human.lives_lost)


def report(genome, config, n_seeds, pool, log=print):
    from src.neat_trainer import _standard_error
    names = ["none", "policy"] + (["genome"] if genome is not None else [])
    tasks = [(n, genome if n == "genome" else None, config, SEED_BASE + k)
             for k in range(n_seeds) for n in names]
    rows = {n: {} for n in names}
    for row in pool.imap_unordered(play, tasks):
        rows[row[0]][row[1]] = row[2:]
    alone = rows["none"]
    base = sum(r[1] for r in alone.values()) / n_seeds
    log(f"{'alleata':8s} {'durata s':>8s} {'differenza':>14s} {'pot. umano':>10s} "
        f"{'%':>5s} {'pot. AI':>8s} {'sovrapp.':>8s}")
    out = {}
    for n in names:
        r = rows[n]
        diffs = [r[s][0] - alone[s][0] for s in r]
        gain, half = sum(diffs) / n_seeds, 1.96 * _standard_error(diffs)
        mean = [sum(v[i] for v in r.values()) / n_seeds for i in range(5)]
        log(f"{n:8s} {mean[0]:8.0f} {'' if n == 'none' else f'{gain:+.0f} +-{half:.0f}':>14s} "
            f"{mean[1]:10.1f} {100 * mean[1] / base:4.0f}% {mean[2]:8.1f} {100 * mean[3]:7.1f}%")
        out[n] = (gain, half, mean[1] / base, mean[3])
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--genome", default=None, help="default: ai/best_genome.pkl")
    parser.add_argument("--seeds", type=int, default=60)
    args = parser.parse_args(argv)
    from src.neat_trainer import BEST_GENOME_PATH
    from tools.imitate import make_config
    path = args.genome or BEST_GENOME_PATH
    genome = None
    if os.path.exists(path):
        with open(path, "rb") as f:
            genome = pickle.load(f)
    else:
        print(f"{path} non c'e': solo la politica a soglie")
    with Pool(max(1, (os.cpu_count() or 2) - 1), initializer=_init_worker) as pool:
        out = report(genome, make_config(), args.seeds, pool)
    if genome is None:
        return 0
    gain, half, share, overlap = out["genome"]
    good = gain - half > 0 and share >= 0.9 and overlap < 0.1
    print("ALLEATO", "BUONO" if good else "DA MIGLIORARE")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
