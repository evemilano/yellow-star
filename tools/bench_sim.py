"""Benchmark della simulazione: step/s di GameEnv headless.

Politica sempre-sparo, ferma; a ogni game over l'ambiente riparte con il
seed successivo, finche' non si raggiungono --steps passi.

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/bench_sim.py [--steps 60000] [--repeat 3]
"""

import argparse
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from tools._headless import init_headless  # noqa: E402

ACTION = {'vertical': 0, 'horizontal': 0, 'shoot': True,
          'missile': False, 'bomb': False}


def bench(steps, first_seed=1):
    """Esegue `steps` passi e ritorna (secondi, episodi giocati)."""
    from src.game_env import GameEnv
    env = GameEnv(render=False, screen=None)
    seed = first_seed
    env.reset(seed=seed)
    episodes = 1
    t0 = time.perf_counter()
    for _ in range(steps):
        _obs, _reward, done = env.step(dict(ACTION))
        if done:
            seed += 1
            episodes += 1
            env.reset(seed=seed)
    elapsed = time.perf_counter() - t0
    env.close()
    return elapsed, episodes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--steps", type=int, default=60000, help="passi per ripetizione")
    parser.add_argument("--repeat", type=int, default=3, help="ripetizioni (si tiene la migliore)")
    args = parser.parse_args(argv)

    init_headless()
    rates = []
    for i in range(args.repeat):
        elapsed, episodes = bench(args.steps)
        rate = args.steps / elapsed
        rates.append(rate)
        print(f"run {i + 1}: {args.steps} step in {elapsed:.2f} s, "
              f"{rate:,.0f} step/s ({episodes} episodi)")
    print(f"migliore: {max(rates):,.0f} step/s, mediana: {sorted(rates)[len(rates) // 2]:,.0f} step/s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
