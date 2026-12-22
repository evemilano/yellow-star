"""Bilanciamento dell'Endless: sopravvivenza delle politiche di riferimento.

Gioca GameEnv per ogni difficolta' (Easy, Normal, Hard) con le tre politiche
del golden (tools/record_golden.py: casuale, sempre-sparo, a soglie) su N
seed, episodi fino a 300 s (il tetto del training), e stampa sopravvivenza
media, mediana, minima e massima in secondi, punteggio e rank medi.

Target di Normal (piano, M3):
    random     25-40 s di media
    shoot      30-50 s
    threshold  150-300 s su 20 seed (il gioco e' vincibile a lungo da chi schiva)

La fascia della politica a soglie era 120-240 s con l'osservazione v3
(media 167 s); con la v4 (M4: corsie a tempo d'impatto, telegraph) la stessa
idea di politica arriva a ~250 s sulle stesse regole, quindi la fascia e'
salita: il limite basso e' anche il cancello del training (la politica a
soglie sul vettore definitivo deve giocare almeno come quella della v3).

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/balance_report.py              # 20 seed, tutte
    venv/Scripts/python.exe tools/balance_report.py --seeds 10 --difficulty normal
    venv/Scripts/python.exe tools/balance_report.py --markdown   # tabella per il README

Ritorna 1 se Normal e' fuori target (con --check).
"""

import argparse
import os
import statistics
import sys
import time
from multiprocessing import Pool

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

POLICIES = ("random", "shoot", "threshold")
DIFFICULTIES = ("easy", "normal", "hard")
MAX_FRAMES = 18000
SEED_BASE = 5000          # seed diversi da quelli del golden
TARGETS = {               # Normal: (min, max) della sopravvivenza media in s
    "random": (25, 40),
    "shoot": (30, 50),
    "threshold": (150, 300),
}


def run_one(args):
    """Un episodio: ritorna (difficolta', politica, seed, secondi, score, rank, kills)."""
    difficulty, policy_name, seed, max_frames = args
    from tools._headless import init_headless
    init_headless()
    from settings import FPS
    from src.game_env import GameEnv
    from tools.record_golden import make_policy

    policy = make_policy(policy_name, seed)
    env = GameEnv(difficulty=difficulty)
    obs = env.reset(seed=seed)
    for _ in range(max_frames):
        obs, _r, done = env.step(policy(obs))
        if done:
            break
    out = (difficulty, policy_name, seed, env.frame_count / FPS, env.score,
           env.level_manager.level, env.total_kills)
    env.close()
    return out


def collect(difficulties, n_seeds, max_frames=MAX_FRAMES, workers=None):
    tasks = [(d, p, SEED_BASE + k, max_frames)
             for d in difficulties for p in POLICIES for k in range(n_seeds)]
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    if workers == 1:
        results = [run_one(t) for t in tasks]
    else:
        with Pool(workers) as pool:
            results = pool.map(run_one, tasks, chunksize=1)
    table = {}
    for d, p, _seed, secs, score, rank, kills in results:
        table.setdefault((d, p), []).append((secs, score, rank, kills))
    return table


def summarize(rows):
    secs = [r[0] for r in rows]
    return {
        "mean": statistics.fmean(secs),
        "median": statistics.median(secs),
        "min": min(secs),
        "max": max(secs),
        "full": sum(1 for s in secs if s >= MAX_FRAMES / 60 - 1e-9),
        "score": statistics.fmean(r[1] for r in rows),
        "rank": statistics.fmean(r[2] for r in rows),
        "kills": statistics.fmean(r[3] for r in rows),
        "n": len(rows),
    }


def in_target(policy, mean):
    lo, hi = TARGETS[policy]
    return lo <= mean <= hi


def print_table(table, difficulties, markdown=False):
    if markdown:
        print("| difficulty | policy | mean s | median s | min-max s | 300 s | score | rank | kills |")
        print("|---|---|---|---|---|---|---|---|---|")
    else:
        print(f"{'diff':7s} {'policy':10s} {'mean':>6s} {'median':>6s} {'min':>6s} {'max':>6s} "
              f"{'300s':>5s} {'score':>7s} {'rank':>5s} {'kills':>6s}  target")
    for d in difficulties:
        for p in POLICIES:
            s = summarize(table[(d, p)])
            tgt = ""
            if d == "normal":
                lo, hi = TARGETS[p]
                tgt = f"{lo}-{hi} s {'OK' if in_target(p, s['mean']) else 'FUORI'}"
            if markdown:
                print(f"| {d} | {p} | {s['mean']:.1f} | {s['median']:.1f} | "
                      f"{s['min']:.0f}-{s['max']:.0f} | {s['full']}/{s['n']} | {s['score']:.0f} | "
                      f"{s['rank']:.1f} | {s['kills']:.0f} |")
            else:
                print(f"{d:7s} {p:10s} {s['mean']:6.1f} {s['median']:6.1f} {s['min']:6.1f} "
                      f"{s['max']:6.1f} {s['full']:5d} {s['score']:7.0f} {s['rank']:5.1f} "
                      f"{s['kills']:6.0f}  {tgt}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--difficulty", choices=DIFFICULTIES + ("all",), default="all")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--check", action="store_true",
                        help="esce con 1 se Normal e' fuori target")
    args = parser.parse_args(argv)
    diffs = DIFFICULTIES if args.difficulty == "all" else (args.difficulty,)
    t0 = time.perf_counter()
    table = collect(diffs, args.seeds, workers=args.workers)
    print_table(table, diffs, markdown=args.markdown)
    print(f"({args.seeds} seed per riga, {time.perf_counter() - t0:.0f} s)")
    if args.check and "normal" in diffs:
        bad = [p for p in POLICIES if not in_target(p, summarize(table[("normal", p)])["mean"])]
        if bad:
            print("Normal fuori target:", ", ".join(bad))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
