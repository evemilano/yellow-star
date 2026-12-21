"""Golden della simulazione: rete di sicurezza per il refactor del nucleo.

Gioca il GameEnv attuale (senza modificarlo) su SEEDS x POLICIES e, ogni
CADENCE frame, registra un hash dello stato: frame_count, score, vite perse,
rect della nave e rect ordinati di tutti i gruppi di sprite, osservazione
arrotondata a 6 decimali. A fine episodio salva anche i valori finali in
chiaro.

Politiche:
- random: azioni da un random.Random proprio, seminato dal seed
  dell'episodio (il random globale lo risemina GameEnv.reset, non va usato);
- shoot: ferma, spara sempre;
- genome: il genoma congelato in tests/golden/ (copia di ai/best_genome.pkl),
  con compile_network e la decodifica unica (src/ai/controller.py), come
  _run_episode del trainer.

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/record_golden.py --record [--refresh-genome]
    venv/Scripts/python.exe tools/record_golden.py --check

--record riusa genoma e config congelati in tests/golden/; solo con
--refresh-genome (o se mancano) li ricopia da ai/best_genome.pkl e
ai/neat_config.txt (ai/ e' solo letto): il training puo' riscrivere
best_genome.pkl, il golden deve restare fisso. --check usa sempre le copie
congelate e stampa, per ogni episodio divergente, il primo checkpoint
diverso. L'hash della config ignora la differenza CRLF/LF.
"""

import argparse
import hashlib
import json
import os
import pickle
import platform
import random
import shutil
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from tools._headless import init_headless  # noqa: E402

GOLDEN_DIR = os.path.join(_ROOT, "tests", "golden")
GOLDEN_PATH = os.path.join(GOLDEN_DIR, "golden_v1.json")
GOLDEN_GENOME_PATH = os.path.join(GOLDEN_DIR, "golden_genome.pkl")
GOLDEN_CONFIG_PATH = os.path.join(GOLDEN_DIR, "golden_neat_config.txt")
SOURCE_GENOME_PATH = os.path.join(_ROOT, "ai", "best_genome.pkl")
SOURCE_CONFIG_PATH = os.path.join(_ROOT, "ai", "neat_config.txt")

GOLDEN_FORMAT = 1
SEEDS = (1, 2, 3, 7, 42, 123, 2024, 99991)
POLICIES = ("random", "shoot", "genome")
MAX_FRAMES = 18000     # 300 s a 60 FPS, il tetto degli episodi di training
CADENCE = 60           # un hash ogni secondo di gioco
HASH_LEN = 16          # caratteri esadecimali dello sha256


# ---------------------------------------------------------------------------
# Hash dello stato
# ---------------------------------------------------------------------------

def _sprite_groups(env):
    """Gruppi di sprite dell'ambiente, ordinati per nome dell'attributo."""
    import pygame
    return sorted(
        (name, value) for name, value in vars(env).items()
        if isinstance(value, pygame.sprite.AbstractGroup)
    )


def state_repr(env, obs):
    """Rappresentazione testuale canonica dello stato (input dell'hash)."""
    parts = [
        f"f={env.frame_count}",
        f"s={env.score}",
        f"l={env.lives_lost}",
        f"p={tuple(env.player.rect)}",
    ]
    for name, group in _sprite_groups(env):
        rects = sorted(tuple(s.rect) for s in group)
        parts.append(f"{name}={rects}")
    parts.append(f"o={[round(float(v), 6) for v in obs]}")
    return "|".join(parts)


def state_hash(env, obs):
    """sha256 troncato a HASH_LEN caratteri di state_repr."""
    return hashlib.sha256(state_repr(env, obs).encode("utf-8")).hexdigest()[:HASH_LEN]


# ---------------------------------------------------------------------------
# Politiche
# ---------------------------------------------------------------------------

def _file_sha256(path, text=False):
    """sha256 del file; con text=True a capo normalizzati a LF.

    La config e' un file di testo: con core.autocrlf un checkout su Windows
    la riscrive con CRLF senza cambiarne il contenuto.
    """
    with open(path, "rb") as f:
        data = f.read()
    if text:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def load_genome_act(genome_path=GOLDEN_GENOME_PATH, config_path=GOLDEN_CONFIG_PATH):
    """Carica (in sola lettura) genoma e config e ritorna la rete compilata."""
    import neat
    from src.game_env import OBS_VERSION
    from src.neat_trainer import compile_network

    config = neat.Config(
        neat.DefaultGenome,
        neat.DefaultReproduction,
        neat.DefaultSpeciesSet,
        neat.DefaultStagnation,
        config_path,
    )
    with open(genome_path, "rb") as f:
        genome = pickle.load(f)
    obs_version = getattr(genome, "obs_version", 1)
    if obs_version != OBS_VERSION:
        raise RuntimeError(
            f"genoma per l'osservazione v{obs_version}, GameEnv e' v{OBS_VERSION}")
    return compile_network(genome, config)


def make_policy(name, seed, genome_act=None):
    """Ritorna policy(obs) -> dict di azioni per l'episodio con `seed`."""
    if name == "shoot":
        action = {'vertical': 0, 'horizontal': 0, 'shoot': True,
                  'missile': False, 'bomb': False}
        return lambda obs: dict(action)

    if name == "random":
        # RNG privato: non tocca il random globale usato da GameEnv
        rng = random.Random(seed * 7919 + 17)

        def policy(obs):
            return {
                'vertical': rng.choice((-1, 0, 1)),
                'horizontal': rng.choice((-1, 0, 1)),
                'shoot': rng.random() < 0.7,
                'missile': rng.random() < 0.05,
                'bomb': rng.random() < 0.01,
            }
        return policy

    if name == "genome":
        from src.ai.controller import decode_actions
        if genome_act is None:
            genome_act = load_genome_act()
        return lambda obs: decode_actions(genome_act(obs))

    raise ValueError(f"politica sconosciuta: {name}")


# ---------------------------------------------------------------------------
# Episodi
# ---------------------------------------------------------------------------

def run_episode(policy_name, seed, max_frames=MAX_FRAMES, cadence=CADENCE,
                genome_act=None):
    """Gioca un episodio e ritorna checkpoint [(frame, hash)] e valori finali."""
    init_headless()
    from src.game_env import GameEnv

    policy = make_policy(policy_name, seed, genome_act)
    env = GameEnv(render=False, screen=None)
    obs = env.reset(seed=seed)
    checkpoints = [[0, state_hash(env, obs)]]
    done = False
    total_reward = 0.0
    for _ in range(max_frames):
        obs, reward, done = env.step(policy(obs))
        total_reward += reward
        if env.frame_count % cadence == 0:
            checkpoints.append([env.frame_count, state_hash(env, obs)])
        if done:
            break
    if checkpoints[-1][0] != env.frame_count:
        checkpoints.append([env.frame_count, state_hash(env, obs)])
    final = {
        'frame_count': env.frame_count,
        'score': env.score,
        'lives_lost': env.lives_lost,
        'done': bool(done),
        'level': env.level_manager.level,
        'enemies_killed': env.enemies_killed,
        'missile_kills': env.missile_kills,
        'bomb_kills': env.bomb_kills,
        'reward': round(total_reward, 6),
        'final_hash': state_hash(env, obs),
    }
    env.close()
    return {'policy': policy_name, 'seed': seed,
            'checkpoints': checkpoints, 'final': final}


def run_all(max_frames=MAX_FRAMES, cadence=CADENCE, verbose=False):
    """Gioca tutti gli episodi SEEDS x POLICIES."""
    init_headless()
    genome_act = load_genome_act()
    episodes = []
    for policy_name in POLICIES:
        for seed in SEEDS:
            t0 = time.perf_counter()
            ep = run_episode(policy_name, seed, max_frames, cadence, genome_act)
            if verbose:
                fin = ep['final']
                print(f"  {policy_name:6s} seed {seed:6d}: {fin['frame_count']:5d} frame, "
                      f"score {fin['score']:6d}, vite perse {fin['lives_lost']}, livello {fin['level']} "
                      f"({time.perf_counter() - t0:.1f} s)")
            episodes.append(ep)
    return episodes


def _episode_key(ep):
    return f"{ep['policy']}/{ep['seed']}"


def compare(expected, actual):
    """Confronta due liste di episodi; ritorna la lista dei messaggi di errore."""
    errors = []
    exp_by_key = {_episode_key(e): e for e in expected}
    act_by_key = {_episode_key(e): e for e in actual}
    for key in sorted(set(exp_by_key) | set(act_by_key)):
        e, a = exp_by_key.get(key), act_by_key.get(key)
        if e is None or a is None:
            errors.append(f"{key}: episodio {'mancante' if a is None else 'in piu'}")
            continue
        prev_ok = None
        diverged = False
        for (fe, he), (fa, ha) in zip(e['checkpoints'], a['checkpoints']):
            if fe != fa or he != ha:
                where = (f"tra il frame {prev_ok} (ultimo uguale) e il frame {fe}"
                         if prev_ok is not None else f"al frame {fe} (subito dopo reset)")
                errors.append(f"{key}: primo checkpoint divergente {where}: "
                              f"atteso {fe}:{he}, ottenuto {fa}:{ha}")
                diverged = True
                break
            prev_ok = fe
        if not diverged and len(e['checkpoints']) != len(a['checkpoints']):
            errors.append(f"{key}: numero di checkpoint diverso "
                          f"({len(e['checkpoints'])} attesi, {len(a['checkpoints'])}), "
                          f"ultimo uguale al frame {prev_ok}")
            diverged = True
        if e['final'] != a['final']:
            diffs = {k: (e['final'].get(k), a['final'].get(k))
                     for k in set(e['final']) | set(a['final'])
                     if e['final'].get(k) != a['final'].get(k)}
            errors.append(f"{key}: valori finali diversi (atteso, ottenuto): {diffs}")
    return errors


# ---------------------------------------------------------------------------
# Record / check
# ---------------------------------------------------------------------------

def record(path=GOLDEN_PATH, refresh_genome=False):
    """Scrive il golden con il genoma congelato in tests/golden/.

    Con refresh_genome (o se la copia congelata manca) ricopia prima
    ai/best_genome.pkl e ai/neat_config.txt in tests/golden/ (ai/ e' solo
    letto): senza il flag un --record dopo un training non cambia genoma.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    frozen = os.path.exists(GOLDEN_GENOME_PATH) and os.path.exists(GOLDEN_CONFIG_PATH)
    if refresh_genome or not frozen:
        shutil.copyfile(SOURCE_GENOME_PATH, GOLDEN_GENOME_PATH)
        shutil.copyfile(SOURCE_CONFIG_PATH, GOLDEN_CONFIG_PATH)
        print("Genoma e config copiati da ai/ in tests/golden/")
    else:
        print("Genoma e config congelati in tests/golden/ riusati")
    init_headless()
    import pygame
    t0 = time.perf_counter()
    episodes = run_all(verbose=True)
    data = {
        'format': GOLDEN_FORMAT,
        'seeds': list(SEEDS),
        'policies': list(POLICIES),
        'max_frames': MAX_FRAMES,
        'cadence': CADENCE,
        'hash_len': HASH_LEN,
        'genome_sha256': _file_sha256(GOLDEN_GENOME_PATH),
        'config_sha256': _file_sha256(GOLDEN_CONFIG_PATH, text=True),
        'recorded_with': {
            'python': platform.python_version(),
            'pygame': pygame.version.ver,
        },
        'episodes': episodes,
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    print(f"Golden scritto: {path} ({len(episodes)} episodi, "
          f"{time.perf_counter() - t0:.1f} s)")


def load_golden(path=GOLDEN_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check(path=GOLDEN_PATH, verbose=False):
    """Rigioca gli episodi e ritorna gli errori rispetto al golden."""
    data = load_golden(path)
    errors = []
    if data.get('format') != GOLDEN_FORMAT:
        return [f"formato del golden {data.get('format')}, atteso {GOLDEN_FORMAT}"]
    if (data['seeds'] != list(SEEDS) or data['policies'] != list(POLICIES)
            or data['max_frames'] != MAX_FRAMES or data['cadence'] != CADENCE):
        return ["parametri del golden diversi da quelli dello strumento: "
                "rigenerare con --record"]
    if _file_sha256(GOLDEN_GENOME_PATH) != data['genome_sha256']:
        errors.append("golden_genome.pkl diverso da quello del record")
    if _file_sha256(GOLDEN_CONFIG_PATH, text=True) != data['config_sha256']:
        errors.append("golden_neat_config.txt diverso da quello del record")
    actual = run_all(data['max_frames'], data['cadence'], verbose=verbose)
    errors.extend(compare(data['episodes'], actual))
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true",
                      help="registra (sovrascrive) tests/golden/golden_v1.json")
    mode.add_argument("--check", action="store_true",
                      help="confronta con il golden registrato")
    parser.add_argument("--golden", default=GOLDEN_PATH, help="percorso del golden")
    parser.add_argument("--refresh-genome", action="store_true",
                        help="con --record: ricopia ai/best_genome.pkl e ai/neat_config.txt "
                             "in tests/golden/ invece di riusare le copie congelate")
    args = parser.parse_args(argv)
    if args.refresh_genome and not args.record:
        parser.error("--refresh-genome vale solo con --record")

    if args.record:
        record(args.golden, refresh_genome=args.refresh_genome)
        return 0
    t0 = time.perf_counter()
    errors = check(args.golden, verbose=True)
    elapsed = time.perf_counter() - t0
    if errors:
        print(f"GOLDEN DIVERGENTE ({len(errors)} differenze, {elapsed:.1f} s):")
        for err in errors:
            print("  " + err)
        return 1
    print(f"Golden OK ({elapsed:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
