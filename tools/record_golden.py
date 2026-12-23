"""Golden della simulazione: rete di sicurezza del nucleo (formato 3, rules v4).

Gioca GameEnv su SEEDS x POLICIES e, ogni CADENCE passi, registra un hash
dello stato: tick, score, vite perse, rank, rect della nave, rect (con gli HP
di nemici e asteroidi) ordinati di tutti i gruppi di sprite, osservazione
arrotondata a 6 decimali. A fine episodio salva anche i valori finali in
chiaro. Difficolta' Normal (quella del training).

Storia: golden_v2.json (M2, rules v2) e' stato sostituito da golden_v3.json
con le regole definitive dell'Endless (M3: archetipi con HP, director a
rank, asteroidi a campi, missile homing, pity, vite extra, difficolta'):
lo stesso seed da' un'altra partita, quindi RULES_VERSION 3 e nuovo file.
In M4 (OBS_VERSION 4, 36 valori) il file e' stato rigenerato senza cambiare
regole: l'hash contiene l'osservazione e la politica a soglie la legge (gioca
un'altra partita). Le politiche random e shoot non leggono l'osservazione:
i loro hash calcolati senza l'osservazione (state_repr senza `o=`) e i
valori finali sono rimasti identici prima e dopo il cambio.

golden_v4.json (rules v4, OBS_VERSION 5): i Charger tengono ognuno la propria
corsia, quindi lo stesso seed da' un'altra partita. L'osservazione v5 da sola
non cambiava le partite: con le regole v3 tutti i 24 valori finali erano
rimasti identici.

Politiche (nessuna dipende da un genoma: con le regole v2 il genoma v2 non
e' piu' compatibile e il golden v1 con il genoma congelato e' stato
sostituito da questo):
- random: azioni da un random.Random proprio, seminato dal seed
  dell'episodio (il World ha un RNG privato, il random globale non conta);
- shoot: ferma, spara sempre;
- threshold: la politica a soglie scritta a mano sul vettore di
  osservazione (src/ai/controller.py threshold_policy).

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/record_golden.py --record
    venv/Scripts/python.exe tools/record_golden.py --check

--check stampa, per ogni episodio divergente, il primo checkpoint diverso.
Il golden registra anche RULES_VERSION e OBS_VERSION: se cambiano va
rigenerato (solo per modifiche intenzionali alle regole).
"""

import argparse
import hashlib
import json
import os
import platform
import random
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from tools._headless import init_headless  # noqa: E402

GOLDEN_DIR = os.path.join(_ROOT, "tests", "golden")
GOLDEN_PATH = os.path.join(GOLDEN_DIR, "golden_v4.json")

GOLDEN_FORMAT = 3
SEEDS = (1, 2, 3, 7, 42, 123, 2024, 99991)
POLICIES = ("random", "shoot", "threshold")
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
        f"r={env.level_manager.level}",
        f"p={tuple(env.player.rect)}",
    ]
    for name, group in _sprite_groups(env):
        rects = sorted(tuple(s.rect) + (getattr(s, 'hp', 0),) for s in group)
        parts.append(f"{name}={rects}")
    parts.append(f"o={[round(float(v), 6) for v in obs]}")
    return "|".join(parts)


def state_hash(env, obs):
    """sha256 troncato a HASH_LEN caratteri di state_repr."""
    return hashlib.sha256(state_repr(env, obs).encode("utf-8")).hexdigest()[:HASH_LEN]


# ---------------------------------------------------------------------------
# Politiche
# ---------------------------------------------------------------------------

def make_policy(name, seed):
    """Ritorna policy(obs) -> dict di azioni per l'episodio con `seed`."""
    if name == "shoot":
        action = {'vertical': 0, 'horizontal': 0, 'shoot': True,
                  'missile': False, 'bomb': False}
        return lambda obs: dict(action)

    if name == "random":
        # RNG proprio della politica, indipendente da quello del World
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

    if name == "threshold":
        from src.ai.controller import threshold_policy
        return threshold_policy

    raise ValueError(f"politica sconosciuta: {name}")


# ---------------------------------------------------------------------------
# Episodi
# ---------------------------------------------------------------------------

def run_episode(policy_name, seed, max_frames=MAX_FRAMES, cadence=CADENCE,
                render=False, screen=None, fx=True):
    """Gioca un episodio e ritorna checkpoint [(frame, hash)] e valori finali.

    Con `render` (e uno `screen`) l'ambiente ascolta gli eventi e disegna
    ogni passo con renderer, effetti e bloom: l'hash non deve cambiare.
    """
    init_headless()
    from src.game_env import GameEnv

    policy = make_policy(policy_name, seed)
    env = GameEnv(render=render, screen=screen, fx=fx)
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
        'rank': env.level_manager.level,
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
    episodes = []
    for policy_name in POLICIES:
        for seed in SEEDS:
            t0 = time.perf_counter()
            ep = run_episode(policy_name, seed, max_frames, cadence)
            if verbose:
                fin = ep['final']
                print(f"  {policy_name:9s} seed {seed:6d}: {fin['frame_count']:5d} frame, "
                      f"score {fin['score']:6d}, vite perse {fin['lives_lost']}, rank {fin['rank']} "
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

def _versions():
    from src.sim.obs import OBS_VERSION
    from src.sim.world import RULES_VERSION
    return {'rules_version': RULES_VERSION, 'obs_version': OBS_VERSION}


def record(path=GOLDEN_PATH):
    """Scrive (sovrascrive) il golden."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    init_headless()
    import pygame
    t0 = time.perf_counter()
    episodes = run_all(verbose=True)
    data = {
        'format': GOLDEN_FORMAT,
        **_versions(),
        'seeds': list(SEEDS),
        'policies': list(POLICIES),
        'max_frames': MAX_FRAMES,
        'cadence': CADENCE,
        'hash_len': HASH_LEN,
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
    init_headless()
    versions = _versions()
    for key, value in versions.items():
        if data.get(key) != value:
            errors.append(f"golden registrato con {key} {data.get(key)}, attuale {value}: "
                          "rigenerare con --record se il cambio e' intenzionale")
    actual = run_all(data['max_frames'], data['cadence'], verbose=verbose)
    errors.extend(compare(data['episodes'], actual))
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true",
                      help="registra (sovrascrive) tests/golden/golden_v4.json")
    mode.add_argument("--check", action="store_true",
                      help="confronta con il golden registrato")
    parser.add_argument("--golden", default=GOLDEN_PATH, help="percorso del golden")
    args = parser.parse_args(argv)

    if args.record:
        record(args.golden)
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
