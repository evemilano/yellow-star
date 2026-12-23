"""TRAIN FAST: addestra la rete con PPO (la matematica e' in src/ai/ppo.py).

NEAT muta una rete a caso e tiene chi fa piu' punti: con una rete gia' forte
quasi ogni mutazione peggiora. PPO invece corregge la rete in base a come e'
andata ogni mossa, e a parita' di tempo impara molto di piu'. Il risultato e'
comunque un genoma neat normale in ai/best_genome.pkl.

Un'iterazione:
1. i worker giocano GAMES_PER_ITERATION partite nuove con un po' di rumore sui
   comandi (una ogni COOP_EVERY in coop, come nave 1 di un umano simulato);
2. critico e rete imparano dalle mosse giocate (Learner.update);
3. ogni CHECK_EVERY iterazioni la rete, senza rumore, sfida il record sui
   CONFIRMATION_SEEDS (NeatTrainer._confirm, confronto appaiato): lo sostituisce
   solo se e' migliore oltre il rumore;
4. si salva il checkpoint (un solo file, atomico): fermandosi si perde al
   massimo l'iterazione in corso.

Punto di partenza: il checkpoint; senza, il record; se il record e' una rete
cresciuta con NEAT (non a uno strato), la rete imitata START_GENOME_PATH.

PpoTrainer eredita da NeatTrainer record, conferma, sidecar, dashboard e
interfaccia. I path si leggono sempre da neat_trainer: chi li dirotta (test,
script) lo fa in un posto solo.
"""

import datetime
import math
import multiprocessing
import os
import pickle
import random
import time

from settings import FPS
from src import neat_trainer as nt
from src.ai.layered import HIDDEN, layers_of, to_genome
from src.game_env import OBS_VERSION
from src.paths import ensure_parent, resource_path
from src.sim.obs import OBS_SIZE

GAMES_PER_ITERATION = 56
COOP_EVERY = 8              # una partita ogni 8 in coop
WARMUP_ITERATIONS = 3       # all'inizio impara solo il critico
CHECK_EVERY = 10            # iterazioni tra due sfide al record
CHECKPOINT_VERSION = 1
CHECKPOINT_NAME = "ppo-checkpoint.pkl"
START_GENOME_PATH = resource_path("ai", "start_genome.pkl")
# Seed delle partite: lontani da validazione (10^9) e strumenti (2-3 * 10^9)
SEED_BASE = 5 * 10 ** 9
SEEDS_PER_RUN = 10 ** 7
POLL_SECONDS = 0.1          # attesa tra due letture degli eventi


def available():
    """True se c'e' numpy (senza importarlo: serve solo al training)."""
    import importlib.util
    return importlib.util.find_spec("numpy") is not None


def checkpoint_path():
    return os.path.join(nt.AI_DIR, CHECKPOINT_NAME)


def _make_pool(workers):
    """Pool dei worker, con le librerie di calcolo a un thread per processo.

    La variabile vale per i processi figli (spawn): nel principale numpy e'
    gia' caricato e l'apprendimento usa tutti i core mentre i worker aspettano.
    """
    names = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")
    old = {n: os.environ.get(n) for n in names}
    os.environ.update({n: "1" for n in names})
    try:
        return multiprocessing.Pool(processes=workers, initializer=nt._init_worker)
    finally:
        for n, value in old.items():
            if value is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = value


class PpoTrainer(nt.NeatTrainer):
    """Training veloce: una rete sola, migliorata con PPO."""

    METHOD = 'ppo'

    def __init__(self, screen=None, ui=None, seed=None):
        super().__init__(screen, ui)
        self.run_seed = seed         # serie delle partite; None = a caso
        self.learner = None
        self.games_played = 0
        self._last_diag = {}
        self._last_games = []        # (coop, fitness, env_stats) dell'iterazione
        self._last_estimate = None   # ultima sfida al record, per la schermata

    # ── ciclo ──

    def train(self, generations=99999, headless=True):
        """Avvia o riprende il training; `generations` = iterazioni da fare."""
        self._headless = True
        self._training_start_time = time.time()
        self._start(self._load_checkpoint())
        self._start_generation = self.generation
        self._dash = nt.TrainingDashboard(self._dashboard_static(self.config),
                                          nt.HISTORY_PATH, nt.DASHBOARD_DIR)
        self._dash.publish()
        self._set_progress('avvio', force=True)
        if nt.DASHBOARD_AUTO_OPEN:
            self._dash.open()
        self._pool = _make_pool(max(1, multiprocessing.cpu_count() - 1))
        try:
            self._init_validation_record(self.config)
            self._session_start_record = self.best_fitness
            if self.best_fitness == -math.inf:
                # Nessun record: lo fissa la rete di partenza
                self._confirm(self._genome(), self.config)
            for _ in range(generations):
                self._iteration()
        except nt._TrainingInterrupted:
            print("\nTraining interrotto dall'utente.")
        finally:
            self._pool.terminate()
            self._pool.join()
            self._pool = None
            self._set_progress('fermo', force=True)
        if self.best_fitness > -math.inf:
            print(f"\nRecord di validazione: {self.best_fitness:.1f}")

    def _iteration(self):
        self._gen_start_time = time.time()
        games = self._play_games()
        self._set_progress('apprendimento', force=True)
        self._present_stats()
        backup = pickle.dumps(self.learner.state())
        self._last_diag = self.learner.update(games, WARMUP_ITERATIONS, self._tick)
        if not self.learner.finite():
            # Non e' mai successo; un peso non valido rovinerebbe tutto il resto
            print("  [PPO] pesi non validi: iterazione scartata")
            self.learner.load(pickle.loads(backup))
        self.games_played += len(games)
        self._last_games = [(self._is_coop(i), f, s) for i, *_, f, s in games]
        self._last_challenge = self._last_confirmation = None
        self._new_record_this_gen = False
        if (self.generation + 1) % CHECK_EVERY == 0:
            self._new_record_this_gen = self._confirm(self._genome(), self.config)
            self._last_estimate = self._last_challenge
        secs = time.time() - self._gen_start_time
        record, snapshot = self._iteration_report(secs)
        self._dash.record_generation(record, snapshot)
        print(f"[PPO] iterazione {self.generation}: fitness {record['fit']['mean']:.0f}, "
              f"{record['pop_stats']['surv']:.0f} s, critico {self._last_diag['explained']:.2f}, "
              f"kl {self._last_diag['kl']:.4f}, {secs:.0f} s", flush=True)
        self.generation += 1
        self._save_checkpoint()
        self._present_stats()

    @staticmethod
    def _is_coop(k):
        return k % COOP_EVERY == COOP_EVERY - 1

    def _tick(self):
        if self.ui is not None:
            self._present_stats()
            self._poll_interrupt()

    def _play_games(self):
        """Le partite dell'iterazione, in ordine di indice (non di arrivo)."""
        from src.ai import ppo
        first = SEED_BASE + self.run_seed * SEEDS_PER_RUN + self.games_played
        frames = self._get_max_frames()
        tasks = [(k, self.learner.policy, first + k, self._is_coop(k), frames)
                 for k in range(GAMES_PER_ITERATION)]
        self._gen_total = len(tasks)
        self._set_progress('partite', 0, len(tasks), force=True)
        pending = self._pool.imap_unordered(ppo.rollout, tasks, chunksize=1)
        games = []
        while len(games) < len(tasks):
            try:
                games.append(pending.next(timeout=POLL_SECONDS))
                self._set_progress('partite', len(games), len(tasks))
            except multiprocessing.TimeoutError:
                pass
            self._tick()
        games.sort(key=lambda g: g[0])
        return games

    def _genome(self):
        """La rete attuale come genoma (la chiave e' l'iterazione che l'ha prodotta)."""
        return to_genome(self.learner.policy, self.config, key=self.generation + 1)

    # ── partenza e checkpoint ──

    def _start(self, saved):
        import numpy as np
        from src.ai import ppo
        if self.run_seed is None:
            self.run_seed = (saved or {}).get('run_seed')
        if self.run_seed is None:
            self.run_seed = random.SystemRandom().randrange(10000)
        rng = np.random.default_rng(self.run_seed)
        if saved:
            self.generation = saved['iteration']
            self.games_played = saved['games_played']
            if saved['fitness_version'] == nt.FITNESS_VERSION:
                self.learner = ppo.Learner(saved['learner']['policy'], rng)
                self.learner.load(saved['learner'])
            else:
                # Punteggi su un'altra scala: la rete resta, il critico riparte
                print("Fitness cambiata: il critico riparte da zero")
                self.learner = ppo.Learner(saved['learner']['policy'], rng)
            print(f"Ripresa dall'iterazione {self.generation}")
            return
        params, origin = self._start_params()
        if params is None:
            params = ppo.init_layers((OBS_SIZE, HIDDEN, 5), rng)
        print(f"Inizio nuovo training PPO: {origin} (serie {self.run_seed})")
        self.learner = ppo.Learner(params, rng)

    def _start_params(self):
        for path, origin in ((nt.BEST_GENOME_PATH, "dal record"),
                             (START_GENOME_PATH, "dalla rete imitata")):
            try:
                with open(path, 'rb') as f:
                    genome = pickle.load(f)
                if getattr(genome, 'obs_version', 1) != OBS_VERSION:
                    continue
                params = layers_of(genome, self.config)
            except Exception:       # manca o illeggibile: si passa al prossimo
                continue
            if params is not None:
                return params, origin
        return None, "da pesi a caso"

    def _save_checkpoint(self):
        path = checkpoint_path()
        data = {
            'version': CHECKPOINT_VERSION, 'obs_version': OBS_VERSION,
            'fitness_version': nt.FITNESS_VERSION, 'iteration': self.generation,
            'games_played': self.games_played, 'run_seed': self.run_seed,
            'learner': self.learner.state(),
            'saved_at': datetime.datetime.now().isoformat(timespec='seconds'),
        }
        ensure_parent(path)
        with open(path + '.tmp', 'wb') as f:
            pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(path + '.tmp', path)

    def _load_checkpoint(self):
        """Checkpoint compatibile con l'osservazione attuale, o None."""
        path = checkpoint_path()
        try:
            with open(path, 'rb') as f:
                data = pickle.load(f)
            ok = (data['version'] == CHECKPOINT_VERSION and data['obs_version'] == OBS_VERSION)
        except FileNotFoundError:
            return None
        except Exception as e:
            print(f"Checkpoint illeggibile, ignorato: {path} ({e!r})")
            return None
        if not ok:
            print(f"Checkpoint di un'altra versione, ignorato: {path}")
            return None
        return data

    # ── dashboard e schermata ──

    def _dashboard_static(self, config):
        out = super()._dashboard_static(config)
        out.update({
            'games_per_iteration': GAMES_PER_ITERATION,
            'coop_every': COOP_EVERY,
            'warmup_iterations': WARMUP_ITERATIONS,
            'check_every': CHECK_EVERY,
            'hidden': HIDDEN,
        })
        return out

    def _iteration_report(self, secs):
        """Riga dello storico e dettaglio. Le medie sono delle partite in solo:
        in coop la partita finisce con l'umano e la fitness e' su un'altra scala."""
        solo = [(f, s) for coop, f, s in self._last_games if not coop]
        coop = [f for c, f, _ in self._last_games if c]
        keys = [k for k, *_ in nt.FITNESS_COMPONENTS]
        diag = self._last_diag
        conf = self._confirmation_summary()
        if conf:
            conf.update(self._last_challenge)
        record = {
            'gen': self.generation, 'ts': time.time(), 'fv': nt.FITNESS_VERSION,
            'method': self.METHOD, 'secs': secs, 'pop': len(self._last_games),
            'max_s': self._get_max_frames() / FPS,
            'fit': nt._summary([f for f, _ in solo]),
            'coop_fit': sum(coop) / len(coop) if coop else None,
            'pop_stats': nt._mean_dicts([nt._game_stats(s) for _, s in solo]),
            'comp_pop': {k: sum(s.get(k, 0) for _, s in solo) / len(solo) for k in keys},
            'conf': conf,
            'record': self.best_fitness,
            'record_key': getattr(self.best_genome, 'key', None),
            'new_record': self._new_record_this_gen,
            'record_stats': (self._record_info or {}).get('stats'),
            'ppo': {'explained': diag['explained'], 'kl': diag['kl'] * 1000,
                    'epochs': diag['epochs'], 'decisions': diag['decisions'],
                    'warmup': diag['warmup']},
            'games_total': self.games_played,
        }
        return record, {'gen': self.generation, 'record': self._record_info}

    def _stats_view_model(self):
        vm = super()._stats_view_model()
        hist = self._current_history()
        vm['chart'] = [(r['gen'], r['fit']['mean'], r.get('record'),
                        (r.get('conf') or {}).get('estimate'))
                       for r in hist[-200:] if r.get('fit')]
        vm['check'] = {'last': self._last_estimate,
                       'next': CHECK_EVERY - self.generation % CHECK_EVERY}
        vm['games'] = self.games_played
        return vm
