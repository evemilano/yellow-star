"""Autodiagnosi di `main.py --selftest`, `--selftest-pool` e `--selftest-train`.

Servono soprattutto per l'eseguibile PyInstaller: verificano che risorse,
pygame headless, GameEnv, neat e il `multiprocessing.Pool` funzionino da
congelato. L'esito e' un dizionario JSON stampato su stdout e, quando stdout
non c'e' (eseguibile windowed) o il gioco gira da eseguibile, scritto anche in
`user_path('logs', '<nome>.json')`.
"""

import io
import json
import os
import sys
import time
import traceback

from src.paths import ensure_parent, is_frozen, resource_path, user_path, user_root
from src.version import __version__

SELFTEST_STEPS = 300

# Risorse che l'eseguibile deve contenere
_REQUIRED_RESOURCES = (
    ("assets", "gfx", "sprites.png"),
    ("assets", "gfx", "sprites.json"),
    ("assets", "audio", "manifest.json"),
    ("dashboard", "index.html"),
    ("ai", "neat_config.txt"),
)


def _base_report(kind):
    return {
        "selftest": kind,
        "version": __version__,
        "frozen": is_frozen(),
        "python": sys.version.split()[0],
        "user_root": user_root(),
        "ok": False,
    }


def _emit(report, name):
    """Stampa il JSON e, se serve, lo scrive nel log. Ritorna l'exit code."""
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if sys.stdout is not None:
        try:
            print(text, flush=True)
        except (OSError, ValueError):
            pass
    if sys.stdout is None or is_frozen():
        try:
            path = ensure_parent(user_path("logs", f"{name}.json"))
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            os.replace(tmp, path)
        except OSError:
            pass
    return 0 if report["ok"] else 1


def _init_headless():
    """Stessa init dei worker di training: driver dummy e finestra 1x1."""
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    # Niente banner di pygame: stdout deve contenere solo il JSON
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame
    pygame.init()
    pygame.display.set_mode((1, 1))


def run_selftest() -> int:
    """Risorse, GameEnv per SELFTEST_STEPS passi col sempre-sparo, atlas e
    renderer su una scena, genoma distribuito (facoltativo: dopo il cambio
    di osservazione v3 non c'e' ancora un genoma allenato; se c'e' deve
    essere compatibile)."""
    report = _base_report("game")
    try:
        missing = [os.path.join(*p) for p in _REQUIRED_RESOURCES
                   if not os.path.isfile(resource_path(*p))]
        report["missing_resources"] = missing

        t0 = time.perf_counter()
        _init_headless()
        from src.game_env import GameEnv, OBS_SIZE
        env = GameEnv()
        obs = env.reset(seed=1)
        action = {'vertical': 0, 'horizontal': 0, 'shoot': True,
                  'missile': False, 'bomb': False}
        done = False
        for _ in range(SELFTEST_STEPS):
            obs, _reward, done = env.step(action)
            if done:
                break
        report["env"] = {
            "obs_len": len(obs), "frames": env.frame_count, "score": env.score,
            "lives_lost": env.lives_lost, "done": done,
            "seconds": round(time.perf_counter() - t0, 3),
        }
        env_ok = len(obs) == OBS_SIZE and (done or env.frame_count == SELFTEST_STEPS)

        # Renderer unico su una scena del World (atlas, segnaposto, bloom)
        import pygame
        surf = pygame.Surface((640, 360))
        env2 = GameEnv(render=True, screen=surf)
        env2.reset(seed=2)
        for _ in range(120):
            env2.step(action)
        report["render"] = {"items": len(env2.view.items(env2.world)),
                            "atlas_sprites": len(env2.view.atlas.sprites)}
        render_ok = pygame.transform.average_color(surf)[:3] != (0, 0, 0)

        # Genoma distribuito: se c'e', caricabile e compatibile con la config
        import pickle
        import neat
        from src.game_env import OBS_VERSION
        from src.neat_trainer import compile_network
        genome_path = resource_path("ai", "best_genome.pkl")
        if os.path.isfile(genome_path):
            config = neat.Config(neat.DefaultGenome, neat.DefaultReproduction,
                                 neat.DefaultSpeciesSet, neat.DefaultStagnation,
                                 resource_path("ai", "neat_config.txt"))
            with open(genome_path, "rb") as f:
                genome = pickle.load(f)
            net = compile_network(genome, config)
            out = net(obs)
            report["genome"] = {
                "key": genome.key,
                "obs_version": getattr(genome, "obs_version", 1),
                "outputs": len(out),
            }
            genome_ok = (getattr(genome, "obs_version", 1) == OBS_VERSION
                         and len(out) == config.genome_config.num_outputs)
        else:
            report["genome"] = None
            genome_ok = True

        report["ok"] = bool(not missing and env_ok and render_ok and genome_ok)
    except Exception as e:  # l'autodiagnosi riporta qualsiasi errore
        report["error"] = repr(e)
        report["traceback"] = traceback.format_exc()
    return _emit(report, "selftest")


def pool_probe(x):
    """Funzione top-level (picklable) eseguita dai worker del Pool."""
    return x * x, os.getpid()


def run_selftest_pool() -> int:
    """Crea un multiprocessing.Pool(2) e ci mappa pool_probe."""
    report = _base_report("pool")
    try:
        import multiprocessing
        t0 = time.perf_counter()
        with multiprocessing.Pool(2) as pool:
            results = pool.map(pool_probe, range(8))
        squares = [r[0] for r in results]
        pids = sorted({r[1] for r in results})
        report["pool"] = {
            "squares": squares,
            "worker_pids": pids,
            "parent_pid": os.getpid(),
            "seconds": round(time.perf_counter() - t0, 3),
        }
        report["ok"] = (squares == [x * x for x in range(8)]
                        and os.getpid() not in pids)
    except Exception as e:
        report["error"] = repr(e)
        report["traceback"] = traceback.format_exc()
    return _emit(report, "selftest_pool")


def run_selftest_train() -> int:
    """Un'iterazione minima di TRAIN FAST (numpy, Pool, record, checkpoint).

    Tutti i path del training sono dirottati in una cartella temporanea: record,
    checkpoint e storico veri non vengono letti ne' scritti.
    """
    report = _base_report("train")
    try:
        import tempfile
        _init_headless()
        from src import neat_trainer as nt
        from src import ppo_trainer as pt
        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="yellowstar_selftest_") as tmp:
            nt.AI_DIR = tmp
            nt.BEST_GENOME_PATH = os.path.join(tmp, "best_genome.pkl")
            nt.BEST_GENOME_META_PATH = os.path.join(tmp, "best_genome_meta.json")
            nt.CHECKPOINT_PREFIX = os.path.join(tmp, "neat-checkpoint-")
            nt.SESSIONS_DIR = os.path.join(tmp, "human_sessions")
            nt.HISTORY_PATH = os.path.join(tmp, "training_history.jsonl")
            nt.DASHBOARD_DIR = os.path.join(tmp, "dashboard")
            nt.DASHBOARD_AUTO_OPEN = False
            nt.MAX_FRAMES_PER_EPISODE = nt.VALIDATION_MAX_FRAMES = 600
            nt.CONFIRMATION_SEEDS = nt.CONFIRMATION_SEEDS[:4]
            nt.CONFIRMATION_BLOCK = 2
            pt.GAMES_PER_ITERATION = 8
            pt.WARMUP_ITERATIONS = 0
            make_pool = pt._make_pool
            pt._make_pool = lambda workers: make_pool(min(2, workers))
            trainer = pt.PpoTrainer(seed=1)
            out, sys.stdout = sys.stdout, io.StringIO()     # stdout: solo il JSON
            try:
                trainer.train(generations=1)
            finally:
                sys.stdout = out
            files = {n: os.path.isfile(os.path.join(tmp, n)) for n in
                     ("best_genome.pkl", pt.CHECKPOINT_NAME, "training_history.jsonl")}
        report["train"] = {
            "games": trainer.games_played, "record": round(trainer.best_fitness, 1),
            "finite": bool(trainer.learner.finite()), "files": files,
            "seconds": round(time.perf_counter() - t0, 1),
        }
        report["ok"] = bool(trainer.games_played == 8 and trainer.learner.finite()
                            and all(files.values()))
    except Exception as e:
        report["error"] = repr(e)
        report["traceback"] = traceback.format_exc()
    return _emit(report, "selftest_train")
