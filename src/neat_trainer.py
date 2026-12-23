"""Orchestrazione training NEAT per Yellow Star.

Gestisce:
- Evoluzione della popolazione NEAT
- Valutazione fitness dei genomi (con rendering live)
- Bonus imitation dalle sessioni umane
- Validazione del miglior genoma su una suite di seed fissi
- Persistenza (salva/carica genomi, record di validazione e checkpoint)
- Modalita' "watch" per vedere il miglior genoma giocare

L'I/O e' iniettato: `NeatTrainer(ui=...)` riceve una TrainerUI
(src/scenes/training.py) con `poll()` (comandi dell'utente: 'stop',
'dashboard') e `present(view_model)` (dict di soli dati: schermata delle
statistiche, partita del training visuale, avanzamento della validazione).
Qui non si disegna e non si leggono eventi: senza ui il training gira
senza schermo (test, script).
"""

import datetime
import glob
import itertools
import gzip
import json
import math
import os
import pickle
import random
import time
import traceback
import multiprocessing
import neat
import pygame
from settings import FPS
from src.game_env import GameEnv, OBS_VERSION
from src.ai.controller import decode_actions, scripted_human
from src.ai import evolution
from src.human_recorder import SESSION_VERSION, replay_session, session_is_replayable
from src.sim.director import RANK_TICKS
from src.sim.world import RULES_VERSION, NEAR_MISS_DIST
from src.training_dashboard import TrainingDashboard
from src.paths import ensure_parent, resource_path, user_path

# Dati scrivibili in user_path (da sorgente la root del repo); la config NEAT
# e' una risorsa in sola lettura
AI_DIR = user_path("ai")
CONFIG_PATH = resource_path("ai", "neat_config.txt")
BEST_GENOME_PATH = os.path.join(AI_DIR, "best_genome.pkl")
# Record di validazione di best_genome.pkl (media, seed, versione della fitness)
BEST_GENOME_META_PATH = os.path.join(AI_DIR, "best_genome_meta.json")
CHECKPOINT_PREFIX = os.path.join(AI_DIR, "neat-checkpoint-")
MAX_CHECKPOINTS = 2  # mantieni solo gli ultimi N checkpoint
SESSIONS_DIR = os.path.join(AI_DIR, "human_sessions")
# Storico per generazione (stato del training, versionato) e cartella della
# dashboard HTML (index.html versionato, data.js e live.js generati)
HISTORY_PATH = os.path.join(AI_DIR, "training_history.jsonl")
DASHBOARD_DIR = user_path("dashboard")
DASHBOARD_AUTO_OPEN = True  # apre la dashboard nel browser all'avvio del training

# Durate in secondi di gioco, convertite in frame con settings.FPS (GameEnv
# avanza di 1000/FPS ms a ogni step). La durata di un episodio di training e'
# la stessa in tutte le generazioni: fino alla fitness v9 cresceva da 30 a
# 300 s in 50 generazioni e la media su piu' generazioni mescolava orizzonti
# diversi, a sfavore delle elite; non serviva nemmeno a risparmiare, perche'
# le reti iniziali muoiono da sole in 20-60 s
MAX_EPISODE_SECONDS = 300
MAX_FRAMES_PER_EPISODE = int(MAX_EPISODE_SECONDS * FPS)  # 18000 a 60 FPS
# Le partite di validazione durano di piu': a 300 s il 40% di quelle della
# threshold_policy arriva al tetto, che nasconderebbe chi gioca meglio
VALIDATION_EPISODE_SECONDS = 600
VALIDATION_MAX_FRAMES = int(VALIDATION_EPISODE_SECONDS * FPS)

# Velocita' di rendering durante il training visuale
TRAIN_RENDER_SKIP = 4  # mostra 1 frame su 4

# Popolazione del training headless (il visuale usa pop_size di neat_config.txt)
HEADLESS_POP_SIZE = 200

# Episodi per genoma: stessi seed per tutti i genomi della generazione
# (common random numbers), nuovi a ogni generazione; fitness = media.
# Con 2 la classifica dei migliori era dominata dal caso (ICC 0.58)
EPISODES_PER_GENOME = 4

# Episodio coop: nell'episodio PARTNER_EPISODE (indice nei seed della
# generazione) la rete gioca come nave 1 accanto a un umano simulato
# (scripted_human, src/ai/controller.py), come nella coop vera: la partita
# finisce quando l'umano perde l'ultima vita, quindi rende aiutarlo, e
# comp_ally toglie punti a chi gli prende i potenziamenti o gli sta addosso.
# La validazione resta in solo (record confrontabile)
PARTNER_EPISODE = 3

# Successive halving: tutti i genomi giocano i primi HALVING_FIRST_EPISODES
# seed; solo la meta' migliore (HALVING_KEEP) per fitness media su quei seed
# gioca gli altri. La fitness di chi si ferma e' la media dei suoi episodi:
# stimatore non distorto della stessa media (seed i.i.d.), solo piu'
# rumoroso, e quei genomi sono comunque sotto la mediana. Taglia gli
# episodi lunghi dei genomi mediocri che sopravvivono senza fare punti; i
# genomi pessimi li ferma gia' l'early stop. Misurato sulla popolazione
# della generazione 11 del dry-run di M4 (tutti i genomi su 4 episodi): 23%
# di passi in meno, nessuno dei 10 migliori per media su 4 episodi tagliato
# dopo il primo turno. L'episodio col partner rende un po' di piu' (690
# contro 591 di media: il partner attira il fuoco), un piccolo vantaggio che
# va solo a chi gioca il secondo turno
HALVING = True
HALVING_FIRST_EPISODES = 2
HALVING_KEEP = 0.5

# Speciazione: numero di specie che il threshold adattivo cerca di mantenere
# (_check_and_fix_stagnation). Il threshold si calibra sulle distanze della
# generazione: con un passo fisso del 5% il numero di specie oscillava tra 3
# e 12 (le specie in eccesso spariscono solo per stagnazione, in ritardo)
SPECIES_TARGET_MIN = 5
SPECIES_TARGET_MAX = 10
THRESHOLD_MIN = 0.0005   # le copie poco mutate di una rete distano pochi millesimi
THRESHOLD_MAX = 8.0
THRESHOLD_MAX_DROP = 0.15  # discesa massima per generazione (la salita e' libera)
# Genomi su cui si calibra il threshold: le distanze costano n^2 confronti e
# le reti dense hanno piu' di 1000 geni
THRESHOLD_SAMPLE = 60

# Imitation bonus: generazione di attivazione, tetto, sessioni usate
IMITATION_START_GEN = 10
IMITATION_MAX_BONUS = 300
IMITATION_TOP_SESSIONS = 5           # le sessioni con lo score piu' alto
IMITATION_SAMPLES_PER_SESSION = 200  # frame equidistanti per sessione
IMITATION_WEIGHT_CAP = 4.0           # peso = min(tetto, ln(1 + score / 1000))

# Versione della fitness: incrementarla quando cambiano _compute_fitness, le
# regole di GameEnv o la suite di validazione. Il record di validazione
# salvato con un'altra versione non e' confrontabile e viene ricalcolato;
# riprendendo un checkpoint di un'altra versione si azzera lo storico di
# fitness delle specie (vedi NeatTrainer._reset_species_history)
# 8 (M2, provvisoria): regole v2 a 640x360 (src/sim/world.py RULES_VERSION),
# near-miss a 30 px. 9 (M4, la "fitness v8 definitiva" del piano): regole v3,
# osservazione v4, pesi ribilanciati, rank continuo, missili e bombe
# sprecati, partner scriptato in un episodio su 4, successive halving.
# 10: regole v4, osservazione v5; niente early stop (fermava i piloti bravi:
# la threshold_policy valeva 9900 in training e 15960 a partita intera) e
# niente penalita' da fermo (la threshold_policy e' ferma meta' del tempo),
# orizzonte costante, episodio coop come nave 1 con comp_ally, validazione a
# 600 s con record solo per differenze significative
FITNESS_VERSION = 10

# Validazione del best in due fasi, su episodi interi (VALIDATION_MAX_FRAMES,
# niente imitation) con seed fissi fuori dalla serie del training:
# 1. selezione: i VALIDATION_TOP_K genomi con la fitness stimata piu' alta
#    giocano i VALIDATION_SEEDS;
# 2. conferma: il migliore della selezione, se non e' chiaramente sotto il
#    record, gioca i CONFIRMATION_SEEDS a blocchi di CONFIRMATION_BLOCK.
#    Diventa il record solo se su tutti i seed la differenza appaiata con il
#    record ha il limite inferiore sopra zero (RECORD_Z errori standard: un
#    pari merito passa al massimo il 5% delle volte); si smette prima quando
#    la differenza e' gia' negativa (GIVE_UP_Z).
# Con 40 seed e il solo confronto delle medie bastava la fortuna: la fitness
# di una rete forte varia di ~6000 da una partita all'altra
VALIDATION_TOP_K = 5
VALIDATION_SEEDS = tuple(range(10 ** 9, 10 ** 9 + 10))
CONFIRMATION_SEEDS = tuple(range(10 ** 9 + 1000, 10 ** 9 + 1200))
CONFIRMATION_BLOCK = 40
RECORD_Z = 1.645
GIVE_UP_Z = 0.5


# Fitness v10: pesi per episodio (quelli della v9 tranne idle e coop). Calibrati sulla threshold_policy della
# v4 (8 seed, 262 s di media, src/ai/controller.py): uccisioni a proiettile
# ~5600 (+1600 di precisione), rank ~3400, power-up ~4100 (51 raccolti),
# bombe ~1400, sopravvivenza ~800, vite perse ~-1100: nessun
# termine domina e un'uccisione vale quanto 4 secondi di sopravvivenza.
# Con la v8 (x50 per uccisione, +50 x livello^2) le uccisioni valevano 10
# volte sopravvivenza e rank, e il rank, che sale solo col tempo
# (1 + t / 25 s), era una scala a gradini di 25 s: ora e' continuo. Le
# politiche senza schivata (casuale, sempre-sparo) stanno tra -600 e +100

KILL_WEIGHT = 12            # per nemico ucciso a proiettile
MISSILE_KILL_WEIGHT = 20    # per nemico ucciso da un missile (scarsi: 1 ogni 10 s)
BOMB_KILL_WEIGHT = 8        # per nemico cancellato da una bomba (uccisioni facili)
MISSILE_WASTE_WEIGHT = 30   # per missile uscito o esaurito senza colpire nessuno
BOMB_WASTE_WEIGHT = 100     # per bomba lanciata su uno schermo senza bersagli
ACCURACY_WEIGHT = 5         # x precisione x uccisioni a proiettile
SURVIVAL_WEIGHT = 3         # al secondo
RANK_WEIGHT = 25            # x rank continuo al quadrato (1 + secondi / 25)
LIFE_WEIGHT = 300           # per vita persa
POWERUP_WEIGHT = 80         # per potenziamento raccolto
MISSILE_PICKUP_WEIGHT = 40  # per pickup missili raccolto
UPGRADE_WEIGHT = 20         # per livello di potenziamento a fine episodio
SHIELD_HIT_WEIGHT = 10      # per colpo assorbito dallo scudo
SHIELD_BREAK_WEIGHT = 60    # per scudo distrutto
DODGE_WEIGHT = 4            # per schivata
NEAR_MISS_WEIGHT = 1        # per passaggio ravvicinato
PU_APPROACH_WEIGHT = 10     # al secondo netto di avvicinamento a un power-up
SHOT_COST = 0.01            # per raffica
# Coop: un potenziamento tolto all'alleato costa il doppio di quanto rende
PICKUP_TAKEN_WEIGHT = 160   # per potenziamento che era dell'alleato
OVERLAP_WEIGHT = 10         # al secondo con le due navi sovrapposte

# Componenti di _compute_fitness come li mostra la dashboard (in inglese):
# tenerli allineati ai pesi qui sopra. (chiave, nome, peso, descrizione)
FITNESS_COMPONENTS = (
    ('comp_kills', "Bullet kills", f"+{KILL_WEIGHT} per enemy",
     "Enemies destroyed by bullets."),
    ('comp_missile_kills', "Missile kills", f"+{MISSILE_KILL_WEIGHT} per enemy",
     "Enemies destroyed by homing missiles."),
    ('comp_bomb_kills', "Bomb kills", f"+{BOMB_KILL_WEIGHT} per enemy",
     "Enemies wiped out by a bomb."),
    ('comp_missile_waste', "Wasted missiles", f"-{MISSILE_WASTE_WEIGHT} each",
     "Missiles that left the screen or burned out without hitting anything."),
    ('comp_bomb_waste', "Wasted bombs", f"-{BOMB_WASTE_WEIGHT} each",
     "Bombs dropped on a screen with no enemies, bullets or asteroids to clear."),
    ('comp_accuracy', "Accuracy", f"+{ACCURACY_WEIGHT} x accuracy x kills",
     "Share of bursts that hit, multiplied by the bullet kills."),
    ('comp_survival', "Survival", f"+{SURVIVAL_WEIGHT} per second",
     "Seconds played before the end of the episode."),
    ('comp_rank', "Rank reached", f"+{RANK_WEIGHT} x rank^2",
     "The Endless rank rises with time (1 + seconds / 25, continuous here): "
     "rewards lasting into the harder ranks."),
    ('comp_lives', "Lives lost", f"-{LIFE_WEIGHT} per life",
     "Each life lost."),
    ('comp_powerups', "Upgrades collected", f"+{POWERUP_WEIGHT} each",
     "Weapon, engine, shield or bomb power-ups collected."),
    ('comp_missiles', "Missiles collected", f"+{MISSILE_PICKUP_WEIGHT} each",
     "Missile pickups collected."),
    ('comp_upgrades', "Upgrade levels", f"+{UPGRADE_WEIGHT} per level",
     "Sum of the upgrade levels held at the end (a lost life costs a weapon level)."),
    ('comp_shield', "Shield hits",
     f"-{SHIELD_HIT_WEIGHT} per hit, -{SHIELD_BREAK_WEIGHT} if it breaks",
     "Hits absorbed by the shield and shields destroyed."),
    ('comp_dodges', "Dodges", f"+{DODGE_WEIGHT} each",
     f"Enemies or asteroids that passed within {NEAR_MISS_DIST} px and left without hitting."),
    ('comp_near_misses', "Near misses", f"+{NEAR_MISS_WEIGHT} each",
     f"Threats that came within {NEAR_MISS_DIST} px of the ship."),
    ('comp_pu_approach', "Approaching power-ups", f"+{PU_APPROACH_WEIGHT} per net second",
     "Net seconds spent moving towards the nearest power-up (never negative)."),
    ('comp_shoot_penalty', "Bursts fired", f"-{SHOT_COST} per burst",
     "Small cost per burst, against pointless constant fire."),
    ('comp_ally', "Teamwork", f"-{PICKUP_TAKEN_WEIGHT} per upgrade, -{OVERLAP_WEIGHT} per second",
     "Co-op runs only: upgrades taken from the ally ship and time spent on top of it."),
    ('comp_imitation', "Player imitation", f"up to +{IMITATION_MAX_BONUS}",
     f"Similarity to the best human runs beyond chance (from generation {IMITATION_START_GEN})."),
)
# Componenti calcolati da _compute_fitness (l'imitation lo aggiunge il trainer)
_GAME_COMPONENTS = tuple(k for k, *_ in FITNESS_COMPONENTS if k != 'comp_imitation')


def _compute_fitness(env):
    """Calcola fitness e statistiche da un GameEnv dopo la simulazione.

    Funzione top-level (picklable) usata sia dal worker che da _eval_single.
    I termini a tempo sono in secondi di gioco (frame / FPS), quindi i pesi
    non dipendono da settings.FPS. La fitness (v10) e' la somma dei componenti
    comp_* di env_stats (pesi in cima al modulo):

        uccisioni a proiettile x 12 + da missile x 20 + da bomba x 8
        - missili sprecati x 30 - bombe sprecate x 100
        + precisione x uccisioni a proiettile x 5
        + secondi x 3 + 25 x (1 + secondi / 25)^2 (rank continuo)
        - vite perse x 300
        + potenziamenti x 80 + pickup missili x 40 + livelli a fine episodio x 20
        - colpi allo scudo x 10 - scudi rotti x 60
        + schivate x 4 + near-miss x 1
        + saldo netto (>= 0) dei secondi in avvicinamento a un power-up x 10
        - raffiche x 0.01
        - potenziamenti tolti all'alleato x 160 - secondi addosso a lui x 10

    Stare fermi non costa niente: la threshold_policy lo e' per meta' del
    tempo, e chi resta fermo e viene colpito perde gia' vite e secondi.
    `missiles_wasted`, `bombs_wasted`, `pickups_taken` e `overlap_frames`
    sono contatori di GameEnv (0 per un oggetto che non li ha). Ritorna (fitness, env_stats).
    """
    accuracy = env.shots_hit / env.shots_fired if env.shots_fired > 0 else 0.0
    seconds = env.frame_count / FPS
    rank = 1.0 + env.frame_count / RANK_TICKS
    missiles_wasted = getattr(env, 'missiles_wasted', 0)
    bombs_wasted = getattr(env, 'bombs_wasted', 0)
    pickups_taken = getattr(env, 'pickups_taken', 0)
    overlap_frames = getattr(env, 'overlap_frames', 0)

    components = {
        'comp_kills': env.enemies_killed * KILL_WEIGHT,
        'comp_missile_kills': env.missile_kills * MISSILE_KILL_WEIGHT,
        'comp_bomb_kills': env.bomb_kills * BOMB_KILL_WEIGHT,
        'comp_missile_waste': -missiles_wasted * MISSILE_WASTE_WEIGHT,
        'comp_bomb_waste': -bombs_wasted * BOMB_WASTE_WEIGHT,
        # Solo le uccisioni a proiettile: l'accuracy misura i proiettili
        'comp_accuracy': accuracy * env.enemies_killed * ACCURACY_WEIGHT,
        'comp_survival': seconds * SURVIVAL_WEIGHT,
        'comp_rank': rank * rank * RANK_WEIGHT,
        'comp_lives': -env.lives_lost * LIFE_WEIGHT,
        'comp_powerups': env.powerups_collected * POWERUP_WEIGHT,
        'comp_missiles': env.missiles_collected * MISSILE_PICKUP_WEIGHT,
        'comp_upgrades': env.total_upgrade_levels * UPGRADE_WEIGHT,
        'comp_shield': -(env.shield_hits * SHIELD_HIT_WEIGHT
                         + env.shield_breaks * SHIELD_BREAK_WEIGHT),
        'comp_dodges': env.dodges * DODGE_WEIGHT,
        'comp_near_misses': env.near_misses * NEAR_MISS_WEIGHT,
        'comp_pu_approach': max(0, env.powerup_approach_frames) / FPS * PU_APPROACH_WEIGHT,
        'comp_shoot_penalty': -env.shots_fired * SHOT_COST,
        'comp_ally': -(pickups_taken * PICKUP_TAKEN_WEIGHT
                       + overlap_frames / FPS * OVERLAP_WEIGHT),
    }
    # NON clippare a 0: i genomi pessimi devono avere fitness negativa
    fitness = sum(components.values())

    env_stats = {
        'score': env.score,
        'frame_count': env.frame_count,
        'level': env.level_manager.level,
        'lives_lost': env.lives_lost,
        'powerups': env.powerups_collected,
        'missiles': env.missiles_collected,
        'upgrades': env.total_upgrade_levels,
        'idle_frames': env.idle_frames,
        'enemies_killed': env.enemies_killed,
        'missile_kills': env.missile_kills,
        'bomb_kills': env.bomb_kills,
        'dodges': env.dodges,
        'accuracy': accuracy,
        'near_misses': env.near_misses,
        'missiles_fired': env.missiles_fired,
        'missiles_wasted': missiles_wasted,
        'bombs_used': env.bombs_used,
        'bombs_wasted': bombs_wasted,
        **components,
    }

    return fitness, env_stats


def _empty_env_stats():
    """Statistiche di un genoma la cui valutazione e' fallita (tutte a zero)."""
    stats = {
        'score': 0, 'frame_count': 0, 'level': 1, 'lives_lost': 0,
        'powerups': 0, 'missiles': 0, 'upgrades': 0, 'idle_frames': 0,
        'enemies_killed': 0, 'missile_kills': 0, 'bomb_kills': 0,
        'dodges': 0, 'accuracy': 0, 'near_misses': 0,
        'missiles_fired': 0, 'missiles_wasted': 0, 'bombs_used': 0,
        'bombs_wasted': 0,
    }
    for key in _GAME_COMPONENTS:
        stats[key] = 0
    return stats


def _mean_stats(stats_list):
    """Media chiave per chiave delle env_stats di piu' episodi."""
    n = len(stats_list)
    return {k: sum(s[k] for s in stats_list) / n for k in stats_list[0]}


def _game_stats(s):
    """Statistiche di gioco leggibili da un dict env_stats (anche medio)."""
    frames = s.get('frame_count', 0)
    return {
        'score': s.get('score', 0),
        'surv': frames / FPS,
        'level': s.get('level', 1),
        'lives_lost': s.get('lives_lost', 0),
        'kills': s.get('enemies_killed', 0),
        'missile_kills': s.get('missile_kills', 0),
        'bomb_kills': s.get('bomb_kills', 0),
        'missiles_fired': s.get('missiles_fired', 0),
        'missiles': s.get('missiles', 0),
        'bombs_used': s.get('bombs_used', 0),
        'missiles_wasted': s.get('missiles_wasted', 0),
        'bombs_wasted': s.get('bombs_wasted', 0),
        'episodes': s.get('episodes', 0),
        'powerups': s.get('powerups', 0),
        'upgrades': s.get('upgrades', 0),
        'idle_pct': s.get('idle_frames', 0) / frames * 100 if frames else 0.0,
        'accuracy': s.get('accuracy', 0) * 100,
        'near_misses': s.get('near_misses', 0),
        'dodges': s.get('dodges', 0),
    }


def _mean_dicts(dicts):
    """Media chiave per chiave di dict con le stesse chiavi."""
    n = len(dicts)
    return {k: sum(d[k] for d in dicts) / n for k in dicts[0]} if n else {}


def _summary(values):
    """Media, mediana, percentili 10/90, minimo, massimo e deviazione standard."""
    v = sorted(values)
    n = len(v)
    if not n:
        return None
    mean = sum(v) / n

    def q(p):
        i = (n - 1) * p
        lo = int(i)
        hi = min(lo + 1, n - 1)
        return v[lo] + (v[hi] - v[lo]) * (i - lo)

    sd = (sum((x - mean) ** 2 for x in v) / (n - 1)) ** 0.5 if n > 1 else 0.0
    return {'mean': mean, 'median': q(0.5), 'p10': q(0.1), 'p90': q(0.9),
            'min': v[0], 'max': v[-1], 'sd': sd}


def _standard_error(values):
    """Errore standard della media (0 con meno di 2 valori)."""
    n = len(values)
    if n < 2:
        return 0.0
    mean = sum(values) / n
    return (sum((x - mean) ** 2 for x in values) / (n - 1) / n) ** 0.5


def _trend(values, k=15):
    """Confronta le ultime k generazioni con le k precedenti.

    Ritorna (z, variazione %) o None con meno di 8 valori; |z| >= 2 indica
    una differenza oltre il rumore tra generazioni.
    """
    v = [x for x in values if x is not None]
    if len(v) < 8:
        return None
    k = min(k, len(v) // 2)
    a, b = v[-2 * k:-k], v[-k:]
    ma, mb = sum(a) / k, sum(b) / k
    va = sum((x - ma) ** 2 for x in a) / (k - 1)
    vb = sum((x - mb) ** 2 for x in b) / (k - 1)
    se = ((va + vb) / k) ** 0.5
    z = (mb - ma) / se if se > 0 else 0.0
    pct = (mb - ma) / abs(ma) * 100 if ma else 0.0
    return z, pct


def _generation_seeds(generation):
    """Seed comuni a tutti i genomi della generazione (common random numbers)."""
    return tuple(generation * 1000 + k for k in range(EPISODES_PER_GENOME))


def _generation_episodes(generation):
    """Episodi (seed, partner) della generazione, uguali per tutti i genomi.

    `partner` e' True per l'episodio PARTNER_EPISODE (coop, come nave 1 di un
    umano simulato). Con HALVING i primi HALVING_FIRST_EPISODES formano il primo
    turno, giocato da tutti.
    """
    return tuple((seed, k == PARTNER_EPISODE)
                 for k, seed in enumerate(_generation_seeds(generation)))


def _halving_rounds(episodes):
    """Episodi del primo turno (tutti i genomi) e del secondo (la meta' migliore)."""
    if not HALVING or len(episodes) <= HALVING_FIRST_EPISODES:
        return episodes, ()
    return episodes[:HALVING_FIRST_EPISODES], episodes[HALVING_FIRST_EPISODES:]


def _halving_keep(n):
    """Genomi che passano al secondo turno su `n`."""
    return max(1, int(math.ceil(n * HALVING_KEEP)))


# Decodifica unica degli output della rete (src/ai/controller.py), condivisa
# con la nave AI in coop; il nome resta per worker, golden e strumenti
_decode_actions_static = decode_actions


def compile_network(genome, config):
    """Compila la rete feed-forward del genoma in una funzione Python generata.

    Stessi nodi, pesi e formule di neat.nn.FeedForwardNetwork.activate:
    tanh(2.5 x (bias + response x somma pesata)). La somma pesata la fa
    math.sumprod (in C): su una rete densa 40-32-5 e' ~5 volte piu' veloce
    dei prodotti in Python. sumprod arrotonda una volta sola, quindi i valori
    possono differire da activate nelle ultime cifre (< 1e-12); tutti
    (training, coop, demo) usano questa funzione, percio' la stessa rete fa
    ovunque le stesse mosse. I nodi con gli stessi ingressi leggono la stessa
    tupla; attivazioni o aggregazioni diverse da tanh e sum passano dalla
    funzione di neat.

    Restituisce act(inputs) -> lista degli output. La funzione non e'
    picklable: non salvarla sul genoma (finirebbe nei checkpoint e in
    best_genome.pkl).
    """
    net = neat.nn.FeedForwardNetwork.create(genome, config)
    in_idx = {k: j for j, k in enumerate(net.input_nodes)}
    all_inputs = tuple(range(len(in_idx)))
    # repr() di inf/nan produce un nome, non un letterale
    ns = {'inf': math.inf, 'nan': math.nan, 'T': math.tanh, 'S': math.sumprod}

    def ref(k):
        if k in in_idx:
            return f"x[{in_idx[k]}]"
        return f"n_{'m' if k < 0 else 'p'}{abs(k)}"

    # feed_forward_layers garantisce che ogni link referenzi un input o un
    # nodo gia' calcolato nelle righe precedenti
    lines = ["def act(x):"]
    computed = set()
    vectors = {}     # ingressi (in ordine) -> nome della tupla gia' costruita
    for j, (node, act_func, agg_func, bias, response, links) in enumerate(net.node_evals):
        if agg_func is neat.aggregations.sum_aggregation:
            links = sorted(links, key=lambda link: (in_idx.get(link[0], math.inf), link[0]))
            keys = tuple(i for i, _w in links)
            vec = vectors.get(keys)
            if vec is None:
                if tuple(in_idx.get(k) for k in keys) == all_inputs:
                    vec = "x"
                else:
                    vec = f"v{len(vectors)}"
                    lines.append(f"    {vec} = ({''.join(ref(k) + ', ' for k in keys)})")
                vectors[keys] = vec
            ns[f"W{j}"] = tuple(w for _i, w in links)
            total = f"S(W{j}, {vec})"
        else:
            ns[f"G{j}"] = agg_func
            terms = "".join(f"{ref(i)} * {w!r}, " for i, w in links)
            total = f"G{j}(({terms}))"
        value = f"{bias!r} + {response!r} * {total}"
        if act_func is neat.activations.tanh_activation:
            lines.append(f"    {ref(node)} = T(2.5 * ({value}))")
        else:
            ns[f"A{j}"] = act_func
            lines.append(f"    {ref(node)} = A{j}({value})")
        computed.add(node)
    # Output mai calcolati: restano a 0.0 come in FeedForwardNetwork.values
    outs = ", ".join(ref(k) if k in computed else "0.0" for k in net.output_nodes)
    lines.append(f"    return [{outs}]")
    exec(compile("\n".join(lines), "<neat-net>", "exec"), ns)
    return ns["act"]


def _prune_unexpressed(genome, config):
    """Elimina i geni che non entrano nella rete espressa (fenotipo invariato).

    Tiene le uscite, i nodi valutati da FeedForwardNetwork.create e le sole
    connessioni che quei nodi leggono: spariscono le connessioni disabilitate,
    i nodi senza percorso verso un'uscita e i loro collegamenti. La rete
    compilata resta identica bit per bit (stessi nodi, stessi link nello
    stesso ordine). Senza potatura le reti accumulavano ~90 nodi e ~440
    connessioni con ~13 espresse: mutate_add_connection sceglie la
    destinazione tra tutti i nodi, quindi quasi ogni mutazione strutturale
    finiva su geni morti, e la popolazione usava in mediana 6 input su 52.
    """
    net = neat.nn.FeedForwardNetwork.create(genome, config)
    keep_nodes = set(config.genome_config.output_keys)
    keep_conns = set()
    for node, _act, _agg, _bias, _resp, links in net.node_evals:
        keep_nodes.add(node)
        keep_conns.update((i, node) for i, _w in links)
    for key in [k for k in genome.connections if k not in keep_conns]:
        del genome.connections[key]
    for key in [k for k in genome.nodes if k not in keep_nodes]:
        del genome.nodes[key]


def _distance_matrix(genomes, genome_config):
    """Distanze genetiche (DefaultGenome.distance) tra tutte le coppie."""
    n = len(genomes)
    dist = [[0.0] * n for _ in range(n)]
    for i in range(n):
        gi, row = genomes[i], dist[i]
        for j in range(i + 1, n):
            row[j] = dist[j][i] = gi.distance(genomes[j], genome_config)
    return dist


def _greedy_species_count(dist, threshold):
    """Specie che si formerebbero da zero con `threshold`.

    Stesso criterio di DefaultSpeciesSet: un genoma entra nella specie del
    primo rappresentante a distanza < threshold, altrimenti ne fonda una.
    """
    reps = []
    for i, row in enumerate(dist):
        if all(row[r] >= threshold for r in reps):
            reps.append(i)
    return len(reps)


def _threshold_for_species(dist, target):
    """Threshold piu' basso che forma al massimo `target` specie (bisezione)."""
    lo, hi = THRESHOLD_MIN, THRESHOLD_MAX
    if _greedy_species_count(dist, lo) <= target:
        return lo
    if _greedy_species_count(dist, hi) > target:
        return hi
    for _ in range(20):
        mid = (lo * hi) ** 0.5
        if _greedy_species_count(dist, mid) <= target:
            hi = mid
        else:
            lo = mid
    return hi


# Componenti confrontate dall'imitation bonus e loro valori: missile e bomba
# sono esclusi (nelle sessioni umane sono pressioni rarissime, quindi il
# confronto premierebbe solo il non usarli mai)
_IMITATION_COMPONENTS = {
    'vertical': (-1, 0, 1),
    'horizontal': (-1, 0, 1),
    'shoot': (False, True),
}


def _component_agreement(component, ai_value, human_value):
    """Accordo (0-1) su una componente: assi 1 / 0.5 (adiacente) / 0, sparo 1 / 0."""
    if component == 'shoot':
        return 1.0 if ai_value == human_value else 0.0
    diff = abs(ai_value - human_value)
    if diff == 0:
        return 1.0
    return 0.5 if diff == 1 else 0.0


def _action_frequencies(samples, actions=None):
    """Frequenze pesate dei valori di ogni componente.

    Senza `actions` sono quelle delle azioni umane dei campioni, altrimenti
    quelle di `actions` (una per campione, stesso ordine). None se il peso
    totale e' zero.
    """
    total = sum(w for _, _, w in samples)
    if total <= 0:
        return None
    freq = {c: dict.fromkeys(values, 0.0) for c, values in _IMITATION_COMPONENTS.items()}
    for i, (_obs, human_action, weight) in enumerate(samples):
        action = human_action if actions is None else actions[i]
        for c in freq:
            freq[c][action[c]] += weight / total
    return freq


def _chance_similarity(ai_freq, human_freq):
    """Somiglianza attesa tra due policy indipendenti dall'osservazione.

    E' la somiglianza che otterrebbe una policy con le stesse frequenze
    d'azione del genoma ma scelte a caso rispetto allo stato: per una policy
    costante coincide con la sua somiglianza effettiva.
    """
    total = 0.0
    for c, values in _IMITATION_COMPONENTS.items():
        total += sum(
            _component_agreement(c, a, h) * ai_freq[c][a] * human_freq[c][h]
            for a in values for h in values
        )
    return total / len(_IMITATION_COMPONENTS)


def _imitation_bonus_from_samples(act, samples, human_freq):
    """Bonus fitness per somiglianza alle azioni umane registrate (0-300).

    `act` e' la rete compilata del genoma, `samples` la lista di tuple
    (obs, azione umana, peso) e `human_freq` le frequenze pesate delle azioni
    umane, entrambi da NeatTrainer._load_imitation_samples. Conta solo la
    somiglianza oltre quella dovuta alle frequenze d'azione del genoma
    (kappa di Cohen pesato):
        bonus = max(0, sim - sim_caso) / (1 - sim_caso) * 300
    Ogni policy costante (ferma, sempre a sparare...) e ogni policy casuale
    indipendente dallo stato prendono 0: rende solo agire come l'umano
    nelle stesse situazioni.
    """
    if not samples or human_freq is None:
        return 0.0
    actions = [_decode_actions_static(act(obs)) for obs, _, _ in samples]
    total_match = 0.0
    total_weight = 0.0
    for action, (_obs, human_action, weight) in zip(actions, samples):
        total_match += NeatTrainer._action_similarity(action, human_action) * weight
        total_weight += weight
    similarity = total_match / total_weight
    chance = _chance_similarity(_action_frequencies(samples, actions), human_freq)
    # Margine minimo: per una policy costante sim e sim_caso coincidono a
    # meno dell'arrotondamento
    if chance >= 1.0 or similarity - chance <= 1e-9:
        return 0.0
    return (similarity - chance) / (1.0 - chance) * IMITATION_MAX_BONUS


# Imitation bonus nel processo worker (impostati da _init_worker)
_IMITATION_SAMPLES = None
_IMITATION_HUMAN_FREQ = None


def _init_worker(imitation_samples=None, imitation_human_freq=None):
    """Inizializza pygame in ogni processo worker del Pool.

    `imitation_samples` e `imitation_human_freq` sono estratti in train()
    prima di creare il Pool: il worker calcola l'imitation bonus in parallelo
    invece di lasciarlo in serie al processo principale.
    """
    global _IMITATION_SAMPLES, _IMITATION_HUMAN_FREQ
    _IMITATION_SAMPLES = imitation_samples
    _IMITATION_HUMAN_FREQ = imitation_human_freq
    import os
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"  # i worker non aprono il device audio
    pygame.init()
    pygame.display.set_mode((1, 1))
    # Imposta priorità bassa per non saturare le CPU
    try:
        import ctypes
        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.kernel32.SetPriorityClass(handle, BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass


def _make_env(partner, render=False):
    """GameEnv di un episodio: in solo, o come nave 1 di un umano simulato."""
    if partner:
        return GameEnv(render=render, screen=None, partner=scripted_human, seat=1)
    return GameEnv(render=render, screen=None)


def _run_episode(act, seed, max_frames, partner=False):
    """Gioca un episodio headless e ritorna (fitness, env_stats).

    L'episodio dura fino al game over o a max_frames, in training come in
    validazione. Con `partner` la rete gioca in coop come nave 1 accanto a un
    umano simulato (scripted_human).
    """
    env = _make_env(partner)
    obs = env.reset(seed=seed)
    for _ in range(max_frames):
        obs, reward, done = env.step(_decode_actions_static(act(obs)))
        if done:
            break
    result = _compute_fitness(env)
    env.close()
    return result


def _eval_genome_worker(args):
    """Valuta un genoma su una lista di episodi in un processo del Pool.

    Funzione top-level per essere picklable. `episodes` e' una tupla di
    (seed, partner) (un turno del successive halving); con `imitation` il
    worker calcola anche l'imitation bonus (una volta per genoma, nel primo
    turno). Restituisce (idx, [(fitness, env_stats) per episodio],
    imitation_bonus o None) per imap_unordered.
    """
    idx, genome, config, max_frames, generation, episodes, imitation = args

    try:
        act = compile_network(genome, config)
        results = [_run_episode(act, seed, max_frames, partner)
                   for seed, partner in episodes]

        # Imitation bonus calcolato qui, in parallelo, invece che nel main
        imitation_bonus = None
        if imitation:
            imitation_bonus = 0.0
            if _IMITATION_SAMPLES is not None and generation >= IMITATION_START_GEN:
                imitation_bonus = _imitation_bonus_from_samples(
                    act, _IMITATION_SAMPLES, _IMITATION_HUMAN_FREQ
                )
        return idx, results, imitation_bonus
    except Exception:
        # Fitness molto negativa per non bloccare il training, ma con traccia
        # in console: un errore sistematico deve essere visibile
        print(f"[worker] valutazione del genoma {getattr(genome, 'key', '?')} "
              f"fallita:\n{traceback.format_exc()}", flush=True)
        return idx, [(-10000.0, _empty_env_stats())] * len(episodes), 0.0 if imitation else None


def _validation_worker(args):
    """Un episodio della suite di validazione (top-level per il Pool).

    Restituisce (key, seed, fitness, env_stats); fitness None se la
    valutazione fallisce (genoma incompatibile).
    """
    key, genome, config, seed, max_frames = args
    try:
        act = compile_network(genome, config)
        fitness, env_stats = _run_episode(act, seed, max_frames)
        return key, seed, fitness, env_stats
    except Exception:
        print(f"[validazione] genoma {key}, seed {seed} fallito:\n"
              f"{traceback.format_exc()}", flush=True)
        return key, seed, None, None


def _list_checkpoints(prefix=None):
    """Checkpoint su disco come lista ordinata di (generazione, path).

    Ignora i file con suffisso non numerico (es. neat-checkpoint-80.bak o il
    temporaneo di scrittura neat-checkpoint-tmp).
    """
    prefix = prefix or CHECKPOINT_PREFIX
    base = os.path.basename(prefix)
    found = []
    for path in glob.glob(glob.escape(prefix) + "*"):
        suffix = os.path.basename(path)[len(base):]
        if suffix.isdigit():
            found.append((int(suffix), path))
    found.sort()
    return found


class _RollingCheckpointer(neat.Checkpointer):
    """Checkpointer atomico che mantiene solo gli ultimi MAX_CHECKPOINTS file."""

    def save_checkpoint(self, config, population, species_set, generation):
        """Stesso contenuto e formato di neat.Checkpointer.save_checkpoint
        (neat-python 1.1.0, letto da restore_checkpoint), ma scritto su un file
        temporaneo e poi rinominato: un'interruzione durante la scrittura non
        lascia un checkpoint troncato con il numero piu' alto.
        """
        filename = f'{self.filename_prefix}{generation}'
        tmp = f'{self.filename_prefix}tmp'
        print(f"Saving checkpoint to {filename}")
        ensure_parent(tmp)  # da eseguibile la cartella utente puo' non esistere
        with gzip.open(tmp, 'w', compresslevel=5) as f:
            data = (generation, config, population, species_set, random.getstate())
            pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, filename)
        self._cleanup_old_checkpoints(self.filename_prefix, generation)

    @staticmethod
    def _cleanup_old_checkpoints(prefix=None, saved_generation=None):
        """Tiene gli ultimi MAX_CHECKPOINTS fino a quello appena salvato.

        I file con numero piu' alto (illeggibili, saltati alla ripresa) non
        contano: altrimenti la rotazione cancellerebbe checkpoint validi.
        """
        files = _list_checkpoints(prefix)
        if saved_generation is not None:
            files = [(g, p) for g, p in files if g <= saved_generation]
        if len(files) <= MAX_CHECKPOINTS:
            return
        for _, old in files[:-MAX_CHECKPOINTS]:
            try:
                os.remove(old)
            except OSError:
                pass


class NeatTrainer:
    """Gestisce il ciclo di vita NEAT: training, salvataggio, replay.

    E' il training di TRAIN WATCH. TRAIN FAST usa PpoTrainer
    (src/ppo_trainer.py), che ne eredita record, conferma, dashboard e ui.
    """

    METHOD = 'neat'   # nello storico e nel sidecar: chi ha prodotto i dati

    def __init__(self, screen=None, ui=None):
        # `screen` resta per compatibilita' (ignorato): lo schermo e' della ui
        self.ui = ui
        self.config = neat.Config(
            evolution.DefaultGenome,
            neat.DefaultReproduction,
            neat.DefaultSpeciesSet,
            neat.DefaultStagnation,
            CONFIG_PATH,
        )
        self.best_genome = None
        # Record di validazione: media della suite di conferma
        # (CONFIRMATION_SEEDS) del genoma in best_genome.pkl, -inf se non
        # ancora stabilito
        self.best_fitness = -math.inf
        self.generation = 0
        self._start_generation = 0  # generazione di partenza della sessione
        # Imitation bonus: campioni (obs, azione umana, peso) dalle sessioni
        # umane con lo score piu' alto e frequenze delle azioni umane,
        # caricati una volta in train() prima del Pool
        self._imitation_samples = None
        self._imitation_human_freq = None
        self._human_sessions_count = None  # None = sessioni non ancora caricate
        self._headless = False
        # Riferimenti NEAT (set in train())
        self._population = None
        self._stats_reporter = None
        self._checkpointer = None
        # Dashboard HTML (storico, dettaglio dell'ultima generazione, stato live)
        self._dash = None
        self._training_start_time = None
        self._gen_start_time = None
        self._gen_total = 0             # genomi della generazione corrente
        self._gen_rows = []             # genomi valutati: genoma, fitness, env_stats
        self._progress = ('avvio', 0, 0)  # fase, completati, totale
        self._new_record_this_gen = False
        # Record: chiave, valore, statistiche e fitness per seed del genoma in
        # best_genome.pkl; record a inizio sessione per il delta di sessione
        self._record_info = None
        self._session_start_record = -math.inf
        # Validazione: cache per genome.key (media, statistiche medie, fitness
        # per seed) della selezione e della conferma, valide per tutta la
        # sessione (suite e fitness non cambiano); migliore della selezione e
        # conferma dell'ultima generazione (key, media), None se non giocata
        self._val_cache = {}
        self._conf_cache = {}
        self._last_validation = None
        self._last_confirmation = None
        self._last_challenge = None     # esito dell'ultima _confirm (dict)
        self._pool = None
        # Successive halving dell'ultima generazione (dashboard)
        self._last_halving = None

    def train(self, generations=99999, headless=False):
        """Avvia o riprende il training NEAT.

        Args:
            headless: se True, niente rendering del gioco, solo stats a schermo.
        """
        self._headless = headless
        self._training_start_time = time.time()

        # In headless: popolazione piu' grande per piu' diversita'. Va
        # impostata prima del restore, che riparte da self.config
        if headless:
            self.config.pop_size = HEADLESS_POP_SIZE
        # Versioni di fitness e osservazione, salvate nei checkpoint con la config
        self.config.fitness_version = FITNESS_VERSION
        self.config.obs_version = OBS_VERSION

        # Cerca checkpoint per riprendere
        checkpoint, saved_config = self._find_latest_checkpoint()
        if checkpoint:
            print(f"Ripresa dal checkpoint: {checkpoint}")
            # Il compatibility threshold e' stato del controllo di speciazione
            # (_check_and_fix_stagnation), non un iperparametro: si riprende il
            # valore adattato nel checkpoint, quello del file vale per un run nuovo
            threshold = saved_config.species_set_config.compatibility_threshold
            self.config.species_set_config.compatibility_threshold = threshold
            # new_config: pop_size, mutazioni, stagnazione e riproduzione da
            # neat_config.txt (senza, neat usa la config pickled nel checkpoint)
            p = neat.Checkpointer.restore_checkpoint(checkpoint, new_config=self.config)
            # Lo species set ripristinato ha ancora la species_set_config del
            # pickle: senza questo il threshold non agirebbe sulla speciazione
            p.species.species_set_config = p.config.species_set_config
            self._restore_node_indexer(p, saved_config)
            # Sincronizza generazione interna con il checkpoint
            self.generation = p.generation
            print(f"  Generazione ripristinata: {self.generation}, "
                  f"pop_size {p.config.pop_size}, threshold {threshold:.3f}")
            saved_version = getattr(saved_config, 'fitness_version', 1)
            if saved_version != FITNESS_VERSION:
                self._reset_species_history(p, saved_version)
        else:
            print(f"Inizio nuovo training (pop_size={self.config.pop_size})")
            p = neat.Population(self.config)
            self._seed_from_best(p)
        self._start_generation = self.generation

        # Reporter
        p.add_reporter(neat.StdOutReporter(True))
        stats = neat.StatisticsReporter()
        p.add_reporter(stats)
        self._checkpointer = _RollingCheckpointer(
            generation_interval=10,
            filename_prefix=CHECKPOINT_PREFIX,
        )
        p.add_reporter(self._checkpointer)

        self._population = p
        self._stats_reporter = stats

        # Dashboard HTML: storico (anche delle sessioni precedenti) e stato live
        self._dash = TrainingDashboard(self._dashboard_static(p.config),
                                       HISTORY_PATH, DASHBOARD_DIR)
        self._dash.publish()
        self._set_progress('avvio', force=True)
        if DASHBOARD_AUTO_OPEN:
            self._dash.open()

        # Sessioni umane per l'imitation bonus: caricate prima del Pool,
        # perche' i campioni vengono passati ai worker con initargs
        self._load_imitation_samples()

        # Pool persistente per headless (evita di ricreare i processi ogni gen)
        if headless:
            num_workers = max(1, multiprocessing.cpu_count() - 1)
            self._pool = multiprocessing.Pool(
                processes=num_workers, initializer=_init_worker,
                initargs=(self._imitation_samples, self._imitation_human_freq),
            )

        try:
            # Record di validazione di best_genome.pkl (sidecar o rivalutazione)
            self._init_validation_record(p.config)
            self._session_start_record = self.best_fitness
            p.run(self._eval_genomes, generations)
        except _TrainingInterrupted:
            print("\nTraining interrotto dall'utente.")
            self._save_interrupt_checkpoint(p)
        except KeyboardInterrupt:
            self._save_interrupt_checkpoint(p)
            raise
        finally:
            if self._pool:
                self._pool.terminate()
                self._pool.join()
                self._pool = None
            self._set_progress('fermo', force=True)

        # Il miglior genoma e' gia' salvato incrementalmente in _eval_genomes
        if self.best_genome and self.best_fitness > -math.inf:
            print(f"\nRecord di validazione: {self.best_fitness:.1f}")

    def _seed_from_best(self, p):
        """Senza checkpoint, parte da copie mutate di best_genome.pkl.

        Il genoma distribuito e' la rete imitata (tools/imitate.py) o il
        campione di un training precedente: partire da li' invece che da
        pesi a caso risparmia le prime decine di generazioni. Senza un genoma
        compatibile la popolazione resta quella casuale di neat.
        """
        try:
            with open(BEST_GENOME_PATH, 'rb') as f:
                seed = pickle.load(f)
        except Exception:      # manca o illeggibile: si parte da zero
            return
        if getattr(seed, 'obs_version', 1) != OBS_VERSION:
            return
        evolution.seed_population(p, seed, self.config)
        # Il threshold del file vale per reti a caso: le copie sono vicinissime
        genomes = list(p.population.values())
        dist = _distance_matrix(genomes[:THRESHOLD_SAMPLE], self.config.genome_config)
        self.config.species_set_config.compatibility_threshold = _threshold_for_species(
            dist, SPECIES_TARGET_MIN)
        print(f"Popolazione iniziale da best_genome.pkl (genoma {seed.key}, "
              f"{len(seed.nodes)} nodi, {len(seed.connections)} connessioni)")

    @staticmethod
    def _restore_node_indexer(p, saved_config):
        """Riprende il contatore delle chiavi dei nodi dopo il restore.

        restore_checkpoint con new_config trasferisce il tracker delle
        innovazioni ma non il node_indexer della config pickled: neat lo
        ricreerebbe dal massimo dei nodi del primo genoma mutato e, con le
        reti potate (_prune_unexpressed), riuserebbe chiavi di nodi presenti
        in altri genomi (AssertionError in get_new_node_key). Riparte dal
        massimo tra il contatore salvato e le chiavi della popolazione e dei
        rappresentanti delle specie.
        """
        gc = p.config.genome_config
        genomes = list(p.population.values())
        genomes += [s.representative for s in p.species.species.values() if s.representative]
        next_id = max((k for g in genomes for k in g.nodes), default=gc.num_outputs - 1) + 1
        saved = getattr(saved_config.genome_config, 'node_indexer', None)
        if saved is not None:
            next_id = max(next_id, next(saved))
        gc.node_indexer = itertools.count(next_id)

    @staticmethod
    def _reset_species_history(p, saved_version):
        """Azzera lo storico di fitness delle specie dopo un cambio di fitness.

        DefaultStagnation considera migliorata una specie solo se supera il
        massimo del suo storico: con lo storico nella vecchia scala nessuna
        specie migliorerebbe e dopo max_stagnation generazioni verrebbero
        eliminate tutte tranne le species_elitism protette.
        """
        for s in p.species.species.values():
            s.fitness_history = []
            s.last_improved = p.generation
            s.fitness = None
            s.adjusted_fitness = None
        print(f"  Fitness del checkpoint v{saved_version}, attuale v{FITNESS_VERSION}: "
              f"storico di {len(p.species.species)} specie azzerato")

    def _save_interrupt_checkpoint(self, p):
        """Checkpoint all'interruzione (ESC, chiusura, Ctrl+C).

        Salva la popolazione della generazione in corso, prima della sua
        valutazione (lo stesso stato del checkpoint periodico con quel
        numero). Solo se in questa sessione e' stata completata almeno una
        generazione: altrimenti lo stato coincide con il checkpoint ripreso.
        """
        if self._checkpointer is None or p.generation <= self._start_generation:
            return
        try:
            self._checkpointer.save_checkpoint(p.config, p.population, p.species, p.generation)
        except Exception as e:
            print(f"Checkpoint di interruzione non salvato: {e!r}")

    def _eval_genomes(self, genomes, config):
        """Valuta tutti i genomi della popolazione.

        In modalita' headless usa il Pool per parallelizzare. Gli episodi
        della generazione (seed e partner, gli stessi per tutti i genomi)
        si giocano in due turni (successive halving, _halving_rounds): il
        primo per tutti, il secondo per la meta' migliore secondo la media
        del primo. La fitness e' stimata dagli episodi giocati e dai genitori
        (evolution.estimate_fitness); a fine generazione i migliori passano
        dalla validazione.
        """
        # Sessioni umane (di norma gia' caricate in train())
        if self._human_sessions_count is None:
            self._load_imitation_samples()

        self._gen_start_time = time.time()

        n = len(genomes)
        self._gen_total = n
        self._gen_rows = []
        render = self.ui is not None and not self._headless

        max_frames = self._get_max_frames()
        episodes = _generation_episodes(self.generation)
        seeds = tuple(seed for seed, _ in episodes)
        first, second = _halving_rounds(episodes)
        keep_n = _halving_keep(n) if second else 0
        progress = [0, n + keep_n]   # task (genoma x turno) completati, totali
        results = {idx: [] for idx in range(n)}
        imitation = {}
        self._set_progress('valutazione', 0, progress[1], force=True)

        self._play_round(genomes, range(n), first, config, max_frames, results,
                         imitation, progress, render, with_imitation=True)
        survivors = n
        if second:
            # Classifica del primo turno (a parita' l'indice: deterministica)
            est = evolution.estimate_fitness(
                [g for _, g in genomes], [[f for f, _ in results[i]] for i in range(n)],
                commit=False)
            ranked = sorted(range(n), key=lambda i: (-est[i], i))
            survivors = keep_n
            self._play_round(genomes, ranked[:keep_n], second, config, max_frames,
                             results, imitation, progress, render, with_imitation=False)
        self._last_halving = {'first': len(first), 'second': len(second),
                              'survivors': survivors, 'pop': n}

        # Fitness di gioco stimata (senza imitation): conta anche quanto valgono
        # i genitori e, per le elite, le generazioni gia' giocate
        game_fitness = dict(enumerate(evolution.estimate_fitness(
            [g for _, g in genomes], [[f for f, _ in results[i]] for i in range(n)])))
        for idx, (_genome_id, genome) in enumerate(genomes):
            res = results[idx]
            genome.fitness = game_fitness[idx]
            stats = _mean_stats([s for _, s in res])
            stats['episodes'] = len(res)
            self._collect_stats(genome, stats, imitation.get(idx))

        # Potatura dei geni inespressi: la rete di ogni genoma non cambia, le
        # mutazioni della generazione dopo agiscono sulla rete vera
        for _genome_id, genome in genomes:
            _prune_unexpressed(genome, config)

        # Validazione dei migliori: salva best_genome.pkl se batte il record
        self._new_record_this_gen = self._validate_top_genomes(genomes, game_fitness, config)

        # Storico e dettaglio della generazione per la dashboard
        gen_time = time.time() - self._gen_start_time
        if self._dash is not None and self._gen_rows:
            record, snapshot = self._generation_report(gen_time, max_frames, seeds)
            self._dash.record_generation(record, snapshot)

        self.generation += 1

        # Controllo speciazione (threshold adattivo)
        self._check_and_fix_stagnation(config, [g for _, g in genomes])

        # In headless: aggiorna schermata fine generazione
        if self._headless and self.ui is not None:
            self._present_stats()

    def _play_round(self, genomes, indices, episodes, config, max_frames, results,
                    imitation, progress, render, with_imitation):
        """Un turno della valutazione: i genomi `indices` giocano `episodes`.

        Aggiunge i risultati per episodio a `results[idx]` e gli imitation
        bonus calcolati dal worker a `imitation[idx]`; `progress` e' la
        coppia [completati, totali] dei task della generazione.
        """
        if not episodes:
            return
        if self._headless:
            # ── Valutazione PARALLELA (headless, pool persistente) ──
            worker_args = [
                (idx, genomes[idx][1], config, max_frames, self.generation, episodes,
                 with_imitation)
                for idx in indices
            ]
            # imap_unordered: i worker non restano mai idle in attesa
            # dei genomi piu' lenti — appena uno finisce, parte il successivo
            for idx, res, bonus in self._pool.imap_unordered(
                _eval_genome_worker, worker_args, chunksize=1
            ):
                results[idx].extend(res)
                if bonus is not None:
                    imitation[idx] = bonus
                progress[0] += 1
                self._set_progress('valutazione', progress[0], progress[1])
                # Aggiorna la schermata durante la valutazione
                if self.ui is not None and (progress[0] % 5 == 0 or progress[0] == progress[1]):
                    self._present_stats()
                    self._poll_interrupt()
        else:
            # ── Valutazione SERIALE (con rendering) ──
            for idx in indices:
                results[idx].extend(self._eval_episodes(
                    genomes[idx][1], config, idx + 1, len(genomes), render,
                    episodes, max_frames))
                progress[0] += 1
                self._set_progress('valutazione', progress[0], progress[1])

    def _poll_interrupt(self):
        """Comandi della ui: 'stop' (ESC, chiusura) interrompe il training,
        'dashboard' (D) apre la dashboard nel browser."""
        if self.ui is None:
            return
        commands = self.ui.poll()
        if 'dashboard' in commands:
            self._open_dashboard()
        if 'stop' in commands:
            raise _TrainingInterrupted()

    # ── Validazione e persistenza del best ──

    def _validate_top_genomes(self, genomes, game_fitness, config):
        """Validazione in due fasi dei genomi con la fitness stimata piu' alta.

        Selezione: i VALIDATION_TOP_K migliori giocano i VALIDATION_SEEDS.
        Conferma (_confirm): il migliore della selezione, se non e'
        chiaramente sotto il record, lo sfida sui CONFIRMATION_SEEDS. I
        genomi gia' giocati in questa sessione (elite riportate identiche
        alla generazione dopo) escono dalle cache. Ritorna True se nuovo
        record.
        """
        self._last_confirmation = None
        if not game_fitness:
            return False
        ranked = sorted(game_fitness, key=lambda i: game_fitness[i], reverse=True)
        candidates = [genomes[i][1] for i in ranked[:VALIDATION_TOP_K]]
        todo = [g for g in candidates if g.key not in self._val_cache]
        if todo:
            self._val_cache.update(self._run_validation(todo, config))
        # Chi ha gia' perso la sfida col record non la rigioca
        fresh = [g for g in candidates if g.key not in self._conf_cache] or candidates
        best = max(fresh, key=lambda g: self._val_cache[g.key][0])
        screen_mean, _stats, screen = self._val_cache[best.key]
        self._last_validation = (best.key, screen_mean)
        print(f"  [Validazione] top-{len(candidates)} ({len(todo)} nuovi): migliore genoma "
              f"{best.key}, media {screen_mean:.1f} su {len(VALIDATION_SEEDS)} seed "
              f"(record {self.best_fitness:.1f})")
        if (best.key in self._conf_cache or screen_mean == -math.inf
                or best.key == getattr(self.best_genome, 'key', None)):
            return False
        error = _standard_error(screen)
        if screen_mean + GIVE_UP_Z * error <= self.best_fitness:
            return False
        return self._confirm(best, config)

    def _confirm(self, genome, config):
        """Sfida al record sui CONFIRMATION_SEEDS, a blocchi. True se lo batte.

        Il confronto e' appaiato: stessa partita, differenza di fitness tra
        `genome` e il record. Senza record basta giocare tutta la suite.
        """
        record = (self._record_info or {}).get('per_seed')
        if self.best_fitness == -math.inf or not record or len(record) != len(CONFIRMATION_SEEDS):
            record = None
        fits, stats_list = [], []
        gain = lower = None
        step = max(1, CONFIRMATION_BLOCK)
        for start in range(0, len(CONFIRMATION_SEEDS), step):
            seeds = CONFIRMATION_SEEDS[start:start + step]
            mean, stats, per_seed = self._run_validation(
                [genome], config, phase='conferma', seeds=seeds,
                offset=start, total=len(CONFIRMATION_SEEDS))[genome.key]
            if mean == -math.inf:
                self._conf_cache[genome.key] = (mean, None, per_seed)
                return False
            fits.extend(per_seed)
            stats_list.extend([stats] * len(seeds))
            if record is None:
                continue
            diffs = [a - b for a, b in zip(fits, record)]
            gain = sum(diffs) / len(diffs)
            error = _standard_error(diffs)
            lower = gain - RECORD_Z * error
            if gain + GIVE_UP_Z * error < 0:
                break
        mean = sum(fits) / len(fits)
        stats = _mean_stats(stats_list)
        self._conf_cache[genome.key] = (mean, stats, fits)
        self._last_confirmation = (genome.key, mean)
        complete = len(fits) == len(CONFIRMATION_SEEDS)
        won = complete and (lower > 0 if record is not None else mean > self.best_fitness)
        # `estimate`: fitness sulla scala del record anche con la sfida
        # interrotta prima (i primi blocchi possono essere piu' facili o difficili)
        self._last_challenge = {
            'gain': gain, 'runs': len(fits), 'won': won,
            'estimate': mean if gain is None else self.best_fitness + gain}
        detail = ("" if record is None else
                  f", differenza {gain:+.1f} (limite inferiore {lower:+.1f})")
        print(f"  [Conferma] genoma {genome.key}: media {mean:.1f} su {len(fits)} seed "
              f"(record {self.best_fitness:.1f}{detail}): "
              f"{'nuovo record' if won else 'record invariato'}")
        if not won:
            return False
        self.best_fitness = mean
        self.best_genome = genome
        self._record_info = self._make_record_info(genome, mean, stats, fits, self.generation)
        self._save_best_genome(genome, mean, fits, stats)
        return True

    def _run_validation(self, genomes, config, phase='validazione', seeds=VALIDATION_SEEDS,
                        offset=0, total=None):
        """Gioca una suite di validazione (`seeds`) per ogni genoma.

        In headless usa il Pool (un task per genoma e seed), nel visuale gira
        nel processo principale senza rendering. Ritorna {key: (media,
        env_stats medi, [fitness per seed in ordine di seed])}; media -inf se
        un episodio fallisce (genoma incompatibile). `phase` e' la fase
        mostrata da schermata e dashboard durante la suite; `offset` e
        `total` la contano come parte di una suite piu' lunga (conferma a
        blocchi).
        """
        max_frames = VALIDATION_MAX_FRAMES
        tasks = [(g.key, g, config, seed, max_frames) for g in genomes for seed in seeds]
        per_key = {g.key: {} for g in genomes}
        if self._pool is not None:
            results = self._pool.imap_unordered(_validation_worker, tasks, chunksize=1)
        else:
            results = (_validation_worker(t) for t in tasks)
        done = offset
        total = total or len(tasks)
        self._set_progress(phase, done, total, force=True)
        for key, seed, fitness, env_stats in results:
            per_key[key][seed] = (fitness, env_stats)
            done += 1
            self._set_progress(phase, done, total)
            if self.ui is not None:
                if self._headless:
                    self._present_stats()
                else:
                    self.ui.present({
                        'kind': 'validation', 'generation': self.generation + 1,
                        'phase': self._progress[0], 'done': done, 'total': total,
                        'record': self._record_value(),
                    })
                self._poll_interrupt()

        out = {}
        for key, by_seed in per_key.items():
            # In ordine di seed: la media non dipende dall'ordine di arrivo
            ordered = [by_seed[s] for s in seeds]
            fits = [f for f, _ in ordered]
            if any(f is None for f in fits):
                out[key] = (-math.inf, None, fits)
            else:
                out[key] = (sum(fits) / len(fits), _mean_stats([s for _, s in ordered]), fits)
        return out

    def _init_validation_record(self, config):
        """Fissa il record di validazione all'avvio.

        Legge BEST_GENOME_META_PATH. Se manca, e' illeggibile, si riferisce a
        un altro genoma o a un'altra versione della fitness/suite, rivaluta
        best_genome.pkl con la suite corrente e riscrive il sidecar (il pkl non
        cambia). Senza best_genome.pkl caricabile il record resta -inf e il
        primo genoma confermato viene salvato. La suite del record e' quella di
        conferma (CONFIRMATION_SEEDS).
        """
        self.best_fitness = -math.inf
        if not os.path.exists(BEST_GENOME_PATH):
            return
        try:
            with open(BEST_GENOME_PATH, 'rb') as f:
                self.best_genome = pickle.load(f)
        except Exception as e:
            print(f"best_genome.pkl non caricabile, record azzerato: {e!r}")
            self.best_genome = None
            return
        obs_version = getattr(self.best_genome, 'obs_version', 1)
        if obs_version != OBS_VERSION:
            # Rivalutarlo darebbe un record senza senso: legge valori diversi
            print(f"best_genome.pkl e' per l'osservazione v{obs_version}, attuale "
                  f"v{OBS_VERSION}: record azzerato, il primo genoma confermato lo sostituisce")
            self.best_genome = None
            return

        meta = self._read_best_meta()
        if meta is not None:
            self.best_fitness = float(meta['validation_mean'])
            self._record_info = self._make_record_info(
                self.best_genome, self.best_fitness, meta.get('validation_stats'),
                meta.get('validation_fitness'), meta.get('generation'))
            print(f"Record di validazione: {self.best_fitness:.1f} ({BEST_GENOME_META_PATH})")
            return

        print("Rivalutazione di best_genome.pkl sulla suite di conferma "
              f"({len(CONFIRMATION_SEEDS)} seed, fitness v{FITNESS_VERSION})...")
        mean, stats, per_seed = self._run_validation(
            [self.best_genome], config, phase='rivalutazione',
            seeds=CONFIRMATION_SEEDS)[self.best_genome.key]
        if mean == -math.inf:
            print("  best_genome.pkl non valutabile: record azzerato")
            return
        self.best_fitness = mean
        self._record_info = self._make_record_info(self.best_genome, mean, stats, per_seed, None)
        print(f"  Record di validazione: {mean:.1f}")
        self._write_best_meta(self.best_genome, mean, per_seed, stats)

    def _read_best_meta(self):
        """Sidecar del best se valido per il genoma e la suite correnti, altrimenti None."""
        try:
            with open(BEST_GENOME_META_PATH, encoding='utf-8') as f:
                meta = json.load(f)
            float(meta['validation_mean'])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if (meta.get('fitness_version') != FITNESS_VERSION
                or meta.get('validation_seeds') != list(CONFIRMATION_SEEDS)
                or meta.get('max_frames') != VALIDATION_MAX_FRAMES
                or meta.get('genome_key') != getattr(self.best_genome, 'key', None)):
            return None
        return meta

    def _write_best_meta(self, genome, mean, per_seed, stats=None):
        """Scrive il sidecar del best (JSON, atomico: .tmp + os.replace).

        `stats` (env_stats medi della suite) servono alla dashboard per la
        scomposizione della fitness del record anche dopo un riavvio.
        """
        meta = {
            'fitness_version': FITNESS_VERSION,
            'method': self.METHOD,
            'validation_mean': mean,
            'validation_seeds': list(CONFIRMATION_SEEDS),
            'validation_fitness': per_seed,
            'max_frames': VALIDATION_MAX_FRAMES,
            'genome_key': genome.key,
            'generation': self.generation,
            'saved_at': datetime.datetime.now().isoformat(timespec='seconds'),
        }
        if stats:
            meta['validation_stats'] = {k: v for k, v in stats.items()
                                        if isinstance(v, (int, float))}
        os.makedirs(os.path.dirname(BEST_GENOME_META_PATH), exist_ok=True)
        tmp = BEST_GENOME_META_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(meta, f, indent=1)
        os.replace(tmp, BEST_GENOME_META_PATH)

    def _save_best_genome(self, genome, mean, per_seed, stats=None):
        """Salva best_genome.pkl (stesso formato: il genoma pickled) e il sidecar."""
        os.makedirs(AI_DIR, exist_ok=True)
        # Layout dell'osservazione: la coop e la ripresa rifiutano i genomi
        # di un'altra versione (girerebbero, ma leggendo altri valori)
        genome.obs_version = OBS_VERSION
        tmp = BEST_GENOME_PATH + '.tmp'
        with open(tmp, 'wb') as f:
            pickle.dump(genome, f)
        os.replace(tmp, BEST_GENOME_PATH)
        self._write_best_meta(genome, mean, per_seed, stats)

    def _get_max_frames(self):
        """Durata massima di un episodio di training (uguale in ogni generazione)."""
        return MAX_FRAMES_PER_EPISODE

    def _collect_stats(self, genome, env_stats, imitation_bonus=None):
        """Raccoglie le statistiche di un genoma valutato.

        Applica anche l'imitation bonus se disponibile: in headless arriva
        gia' calcolato dal worker, nel training visuale viene calcolato qui.
        Il bonus entra nei componenti come 'comp_imitation'.
        """
        bonus = 0.0
        if self._imitation_samples is not None and self.generation >= IMITATION_START_GEN:
            if imitation_bonus is None:
                imitation_bonus = self._imitation_bonus(genome, self.config)
            bonus = imitation_bonus
            genome.fitness += bonus
        self._gen_rows.append({
            'genome': genome,
            'fitness': genome.fitness,
            'stats': dict(env_stats, comp_imitation=bonus),
        })

    def _eval_single(self, genome, config, genome_num=0, total=0, render=False,
                     seeds=None, max_frames=None, episodes=None):
        """Valuta un genoma nel processo principale; ritorna (media fitness,
        env_stats medi) come il worker.

        `episodes`: tupla di (seed, partner); senza, i `seeds` dati (in solo)
        o gli episodi della generazione. Vedi _eval_episodes.
        """
        if episodes is None:
            episodes = (tuple((s, False) for s in seeds) if seeds is not None
                        else _generation_episodes(self.generation))
        results = self._eval_episodes(genome, config, genome_num, total, render,
                                      episodes, max_frames)
        fitness = sum(f for f, _ in results) / len(results)
        return fitness, _mean_stats([s for _, s in results])

    def _eval_episodes(self, genome, config, genome_num, total, render, episodes,
                       max_frames=None):
        """Gioca `episodes` ((seed, partner)) e ritorna [(fitness, env_stats)].

        Se render=True, mostra le partite sullo schermo in tempo reale.
        Stesse regole del worker (_run_episode): negli episodi coop la rete
        e' la nave 1 di un umano simulato.
        """
        act = compile_network(genome, config)
        if max_frames is None:
            max_frames = self._get_max_frames()
        results = []
        for ep, (seed, partner) in enumerate(episodes):
            # Con render il GameEnv ascolta gli eventi per gli effetti; il
            # disegno lo fa la ui (screen=None: step non disegna)
            env = _make_env(partner, render)
            obs = env.reset(seed=seed)

            for frame in range(max_frames):
                # Comandi dell'utente (ESC per interrompere)
                if render:
                    try:
                        self._poll_interrupt()
                    except _TrainingInterrupted:
                        env.close()
                        raise

                output = act(obs)
                actions = self._decode_actions(output)
                obs, reward, done = env.step(actions, draw=False)

                # Rendering: la ui mostra 1 frame su TRAIN_RENDER_SKIP (lo
                # sfondo e gli effetti avanzano comunque a ogni passo)
                if render and frame % TRAIN_RENDER_SKIP == 0:
                    self.ui.present({
                        'kind': 'game', 'env': env, 'generation': self.generation + 1,
                        'genome': genome_num, 'total': total, 'episode': ep + 1,
                        'episodes': len(episodes), 'frame': frame,
                        'record': self._record_value(),
                        'sessions': self._human_sessions_count or 0,
                    })

                if done:
                    break

            results.append(_compute_fitness(env))
            env.close()
        return results

    def _check_and_fix_stagnation(self, config, genomes):
        """Controllo della speciazione: adatta il compatibility threshold.

        Agisce sulla speciazione della generazione successiva perche' lo
        species set usa config.species_set_config (anche dopo il restore, vedi
        train()). La stagnazione delle specie la gestisce neat
        (DefaultStagnation: max_stagnation, species_elitism).

        Tiene le specie tra SPECIES_TARGET_MIN e SPECIES_TARGET_MAX (con 20
        specie da ~10 genomi le linee migliori si estinguevano in ~20
        generazioni). Il threshold si calibra sulle distanze di `genomes`
        (la generazione appena valutata): i valori che da zero formerebbero
        SPECIES_TARGET_MAX, il punto medio e SPECIES_TARGET_MIN specie. Con
        poche specie scende al valore del punto medio, con troppe sale al
        valore del punto medio (le specie esistenti restano e spariscono solo
        per stagnazione), altrimenti resta nella fascia tra gli estremi. Un
        passo fisso reagiva al numero di specie, che cambia in ritardo, e
        oscillava tra 3 e 12 specie.
        """
        if not self._population or len(genomes) < 2:
            return

        # Le specie di troppo si fondono subito: dopo la valutazione i membri
        # hanno la fitness, e la riproduzione usa le specie rimaste
        merged = evolution.merge_species(self._population.species, config.genome_config,
                                         SPECIES_TARGET_MAX)
        if merged:
            print(f"  [Speciazione] {merged} specie fuse con la piu' simile")
        num_species = len(self._population.species.species)
        threshold = config.species_set_config.compatibility_threshold
        sample = genomes[::max(1, len(genomes) // THRESHOLD_SAMPLE)][:THRESHOLD_SAMPLE]
        dist = _distance_matrix(sample, config.genome_config)
        t_lo = _threshold_for_species(dist, SPECIES_TARGET_MAX)
        t_hi = max(t_lo, _threshold_for_species(dist, SPECIES_TARGET_MIN))
        t_mid = min(max(_threshold_for_species(
            dist, (SPECIES_TARGET_MIN + SPECIES_TARGET_MAX) // 2), t_lo), t_hi)
        # Scende al massimo di THRESHOLD_MAX_DROP per generazione: le distanze
        # dei figli mutati sono piu' grandi di quelle dei genitori su cui si
        # calibra, e una specie in piu' vive almeno max_stagnation generazioni
        # (all'avvio da zero, con distanze tutte simili, un salto da 3.0 a
        # 0.56 aveva creato 36 specie su 60 genomi)
        floor = threshold * (1 - THRESHOLD_MAX_DROP)
        if num_species < SPECIES_TARGET_MIN:
            new_t = max(min(threshold, t_mid), floor)
        elif num_species > SPECIES_TARGET_MAX:
            new_t = max(threshold, t_mid)
        else:
            new_t = max(min(max(threshold, t_lo), t_hi), floor)
        if new_t != threshold:
            config.species_set_config.compatibility_threshold = new_t
            print(f"  [Speciazione] {num_species} specie (obiettivo {SPECIES_TARGET_MIN}-"
                  f"{SPECIES_TARGET_MAX}), threshold {threshold:.2f} -> {new_t:.2f} "
                  f"(fascia {t_lo:.2f}-{t_hi:.2f})")

    def _record_value(self):
        """Record di validazione (None se non ancora fissato)."""
        return self.best_fitness if self.best_fitness > -math.inf else None

    # ── Dati per la dashboard HTML ──

    def _dashboard_static(self, config):
        """Parametri del training mostrati e spiegati dalla dashboard."""
        stag = config.stagnation_config
        return {
            'method': self.METHOD,
            'fitness_version': FITNESS_VERSION,
            'headless': self._headless,
            'pop_size': config.pop_size,
            'workers': max(1, multiprocessing.cpu_count() - 1) if self._headless else 1,
            'episodes_per_genome': EPISODES_PER_GENOME,
            'partner_episode': PARTNER_EPISODE,
            'halving': HALVING,
            'halving_first': HALVING_FIRST_EPISODES,
            'halving_keep_pct': HALVING_KEEP * 100,
            'validation_seeds': len(VALIDATION_SEEDS),
            'confirmation_seeds': len(CONFIRMATION_SEEDS),
            'validation_top_k': VALIDATION_TOP_K,
            'species_target': [SPECIES_TARGET_MIN, SPECIES_TARGET_MAX],
            'num_inputs': config.genome_config.num_inputs,
            'max_episode_s': MAX_EPISODE_SECONDS,
            'validation_episode_s': VALIDATION_EPISODE_SECONDS,
            'confirmation_block': CONFIRMATION_BLOCK,
            'imitation_start_gen': IMITATION_START_GEN,
            'imitation_max_bonus': IMITATION_MAX_BONUS,
            'max_stagnation': stag.max_stagnation,
            'species_elitism': stag.species_elitism,
            'elitism': config.reproduction_config.elitism,
            'components': [
                {'key': k, 'label': label, 'weight': weight, 'desc': desc}
                for k, label, weight, desc in FITNESS_COMPONENTS
            ],
        }

    def _set_progress(self, phase, done=0, total=0, force=False):
        """Fase e avanzamento correnti, per la schermata e per live.js.

        Fasi: avvio, rivalutazione (record all'avvio), valutazione,
        validazione (selezione), conferma, fermo.
        """
        self._progress = (phase, done, total)
        if self._dash is None:
            return
        self._dash.update_live({
            'phase': phase,
            'done': done,
            'total': total,
            'gen': self.generation,
            'record': self.best_fitness,
            'session_start': int(self._training_start_time * 1000) if self._training_start_time else None,
            'gen_start': int(self._gen_start_time * 1000) if self._gen_start_time else None,
        }, force=force)

    def _open_dashboard(self):
        if self._dash is not None:
            self._dash.open()

    @staticmethod
    def _make_record_info(genome, mean, stats, per_seed, generation):
        """Riepilogo del genoma record per la dashboard (stats = env_stats medi)."""
        info = {
            'key': getattr(genome, 'key', None),
            'value': mean,
            'generation': generation,
            'per_seed': per_seed,
            'seeds': list(CONFIRMATION_SEEDS),
        }
        if stats:
            info['stats'] = _game_stats(stats)
            info['comp'] = {k: stats.get(k, 0) for k, *_ in FITNESS_COMPONENTS}
        return info

    @staticmethod
    def _suite_summary(last, cache):
        """Media, dispersione e statistiche di gioco di una suite giocata
        nell'ultima generazione (`last` = (key, media)), None se non giocata."""
        if not last:
            return None
        key, mean = last
        _, stats, per_seed = cache.get(key, (None, None, None))
        out = {'key': key, 'mean': mean, 'runs': len(per_seed or ())}
        if per_seed and all(f is not None for f in per_seed):
            out['sd'] = _summary(per_seed)['sd']
        if stats:
            out.update(_game_stats(stats))
        return out

    def _validation_summary(self):
        """Migliore della selezione (VALIDATION_SEEDS) della generazione."""
        return self._suite_summary(self._last_validation, self._val_cache)

    def _confirmation_summary(self):
        """Conferma (CONFIRMATION_SEEDS) della generazione, None se non giocata."""
        return self._suite_summary(self._last_confirmation, self._conf_cache)

    def _species_rows(self):
        """Specie della generazione valutata, ordinate per fitness migliore."""
        rows = []
        if self._population is None:
            return rows
        for sid, sp in self._population.species.species.items():
            members = [g for g in sp.members.values() if g.fitness is not None]
            fits = [g.fitness for g in members]
            best = max(members, key=lambda g: g.fitness) if members else None
            rows.append({
                'id': sid,
                'age': self.generation - sp.created,
                'size': len(sp.members),
                'fit_mean': sum(fits) / len(fits) if fits else None,
                'fit_max': best.fitness if best else None,
                'best_key': best.key if best else None,
                'stag': self.generation - sp.last_improved,
            })
        rows.sort(key=lambda r: -math.inf if r['fit_max'] is None else r['fit_max'], reverse=True)
        return rows

    def _generation_report(self, gen_time, max_frames, seeds):
        """Riga dello storico e dettaglio della generazione appena valutata."""
        rows = self._gen_rows
        genome_to_species = self._population.species.genome_to_species if self._population else {}
        ranked = sorted(rows, key=lambda r: r['fitness'], reverse=True)
        top = ranked[:max(1, len(ranked) // 10)]
        comp_keys = [k for k, *_ in FITNESS_COMPONENTS]

        def net_size(genome):
            enabled = [k for k, c in genome.connections.items() if c.enabled]
            # Input distinti letti dalla rete (chiavi negative)
            return len(genome.nodes), len(enabled), len({i for i, _ in enabled if i < 0})

        sizes = [net_size(r['genome']) for r in rows]
        species = self._species_rows()
        best = ranked[0]
        record = {
            'gen': self.generation,
            'ts': time.time(),
            'fv': FITNESS_VERSION,
            'method': self.METHOD,
            'secs': gen_time,
            'pop': len(rows),
            'max_s': max_frames / FPS,
            'fit': _summary([r['fitness'] for r in rows]),
            'imit': _summary([r['stats']['comp_imitation'] for r in rows]),
            'pop_stats': _mean_dicts([_game_stats(r['stats']) for r in rows]),
            'top_stats': _mean_dicts([_game_stats(r['stats']) for r in top]),
            'comp_pop': {k: sum(r['stats'].get(k, 0) for r in rows) / len(rows) for k in comp_keys},
            'gen_best': dict(_game_stats(best['stats']), key=best['genome'].key,
                             fitness=best['fitness'],
                             species=genome_to_species.get(best['genome'].key)),
            'val': self._validation_summary(),
            'conf': self._confirmation_summary(),
            'record': self.best_fitness,
            'record_key': getattr(self.best_genome, 'key', None),
            'new_record': self._new_record_this_gen,
            'record_stats': (self._record_info or {}).get('stats'),
            'halving': self._last_halving,
            'species': {
                'n': len(species),
                'threshold': self.config.species_set_config.compatibility_threshold,
                'max_stag': max((r['stag'] for r in species), default=0),
                'sizes': {str(r['id']): r['size'] for r in species},
            },
            'net': {
                'nodes_mean': sum(n for n, _, _ in sizes) / len(sizes),
                'conns_mean': sum(c for _, c, _ in sizes) / len(sizes),
                'nodes_max': max(n for n, _, _ in sizes),
                'conns_max': max(c for _, c, _ in sizes),
                'inputs_mean': sum(i for _, _, i in sizes) / len(sizes),
                'inputs_max': max(i for _, _, i in sizes),
            },
        }

        top_genomes = []
        for rank, r in enumerate(ranked[:10], 1):
            nodes, conns, inputs = net_size(r['genome'])
            top_genomes.append(dict(
                _game_stats(r['stats']), rank=rank, key=r['genome'].key,
                species=genome_to_species.get(r['genome'].key),
                fitness=r['fitness'], imitation=r['stats']['comp_imitation'],
                nodes=nodes, conns=conns, inputs=inputs,
            ))
        snapshot = {
            'gen': self.generation,
            'seeds': list(seeds),
            'top_genomes': top_genomes,
            'species_table': species,
            'record': self._record_info,
        }
        return record, snapshot

    # ── Schermata del training (dati per la ui) ──
    # Riepilogo essenziale: grafici, spiegazioni e tabelle sono nella
    # dashboard HTML (tasto D). Il disegno e' in src/scenes/training.py.

    def _current_history(self):
        """Righe dello storico di questo metodo con la versione di fitness corrente."""
        if self._dash is None:
            return []
        return [r for r in self._dash.history if r.get('fv') == FITNESS_VERSION
                and r.get('method', 'neat') == self.METHOD]

    def _stats_view_model(self):
        """Dati della schermata del training (solo numeri e stringhe)."""
        hist = self._current_history()
        elapsed = time.time() - self._training_start_time if self._training_start_time else 0.0
        gens = self.generation - self._start_generation
        rate = gens / (elapsed / 60) if gens > 0 and elapsed > 0 else None
        if self.best_fitness == -math.inf:
            delta = ('waiting', None)
        elif self._session_start_record == -math.inf:
            delta = ('first', None)
        elif self.best_fitness > self._session_start_record:
            delta = ('improved', self.best_fitness - self._session_start_record)
        else:
            delta = ('none', None)
        rec = (self._record_info or {}).get('stats')
        record_stats = None
        if rec:
            record_stats = {
                'score': rec['score'], 'surv': rec['surv'], 'level': rec['level'],
                'kills': rec['kills'] + rec['missile_kills'] + rec['bomb_kills'],
                'lives_lost': rec['lives_lost'],
            }
        means = [r['fit']['mean'] for r in hist if r.get('fit')]
        pop_mean = sum(means[-10:]) / len(means[-10:]) if means else None
        trend = _trend(means) if means else None
        species = None
        if self._population is not None:
            sp = self._population.species.species
            species = {
                'n': len(sp),
                'threshold': self.config.species_set_config.compatibility_threshold,
                'max_stag': max((self.generation - x.last_improved for x in sp.values()),
                                default=0),
                'limit': self.config.stagnation_config.max_stagnation,
            }
        chart = [(r['gen'], r['fit']['mean'], r.get('record'), (r.get('val') or {}).get('mean'))
                 for r in hist[-200:] if r.get('fit')]
        phase, done, total = self._progress
        return {
            'kind': 'stats', 'method': self.METHOD, 'headless': self._headless,
            'generation': self.generation, 'session_seconds': elapsed, 'gens_per_min': rate,
            'phase': phase, 'done': done, 'total': total,
            'record': self._record_value(), 'record_delta': delta,
            'confirmation_seeds': len(CONFIRMATION_SEEDS),
            'record_stats': record_stats,
            'pop_mean': pop_mean, 'trend': trend, 'trend_wait': max(0, 8 - len(means)),
            'species': species, 'chart': chart,
            'dashboard_path': os.path.join(DASHBOARD_DIR, "index.html"),
        }

    def _present_stats(self):
        if self.ui is not None:
            self.ui.present(self._stats_view_model())

    # ── Helper: formattazione tempo ──

    @staticmethod
    def _format_time(seconds):
        """Formatta secondi in stringa leggibile (es. '1h 23m', '45s')."""
        if seconds < 60:
            return f"{seconds:.0f}s"
        minutes = seconds / 60
        if minutes < 60:
            return f"{minutes:.0f}m {seconds % 60:.0f}s"
        hours = int(minutes // 60)
        mins = int(minutes % 60)
        return f"{hours}h {mins}m"

    def _imitation_bonus(self, genome, config):
        """Bonus fitness per somiglianza alle azioni umane registrate.

        Calcolato nel main solo dal training visuale: in headless lo calcola
        il worker (_eval_genome_worker) con gli stessi campioni e frequenze.
        """
        if self._imitation_samples is None:
            return 0.0
        return _imitation_bonus_from_samples(
            compile_network(genome, config), self._imitation_samples,
            self._imitation_human_freq,
        )

    @staticmethod
    def _action_similarity(ai_action, human_action):
        """Calcola somiglianza tra azione AI e azione umana (0-1).

        Media dell'accordo su movimento verticale, orizzontale (match esatto
        = 1, off-by-one = 0.5) e sparo (match esatto); missile e bomba sono
        esclusi (vedi _IMITATION_COMPONENTS).
        """
        score = 0.0
        for c in _IMITATION_COMPONENTS:
            score += _component_agreement(c, ai_action[c], human_action[c])
        return score / len(_IMITATION_COMPONENTS)

    @staticmethod
    def _decode_actions(output):
        """Converte output della rete in azioni di gioco."""
        return _decode_actions_static(output)

    def _load_imitation_samples(self):
        """Carica le sessioni umane ed estrae i campioni per l'imitation bonus.

        Usa le IMITATION_TOP_SESSIONS sessioni valide con lo score piu' alto
        (a parita' la piu' recente), ognuna pesata
        min(IMITATION_WEIGHT_CAP, ln(1 + score / 1000)): il tetto impedisce
        che una sola partita domini il bonus. Le sessioni sono v4 (seed e
        input per tick, src/human_recorder.py): ognuna si rigioca con le
        regole attuali e si tengono solo IMITATION_SAMPLES_PER_SESSION passi
        equidistanti, con l'osservazione ricalcolata. File illeggibili,
        sessioni di un altro formato o di altre regole (RULES_VERSION) e
        sessioni malformate vengono saltati con un avviso.

        Imposta _imitation_samples, lista di (obs, azione umana, peso) o None
        se non c'e' nessuna sessione valida, _imitation_human_freq (frequenze
        pesate delle azioni umane, per la somiglianza attesa per caso) e
        _human_sessions_count (file .pkl su disco, mostrato nell'overlay del
        training visuale).
        """
        self._imitation_samples = None
        self._imitation_human_freq = None
        self._human_sessions_count = 0
        if not os.path.isdir(SESSIONS_DIR):
            return

        filenames = sorted(f for f in os.listdir(SESSIONS_DIR) if f.endswith('.pkl'))
        self._human_sessions_count = len(filenames)
        num_inputs = self.config.genome_config.num_inputs
        candidates = []  # (score, nome file, [(obs, azione)])
        for filename in filenames:
            filepath = os.path.join(SESSIONS_DIR, filename)
            try:
                with open(filepath, 'rb') as f:
                    session = pickle.load(f)
                score = float(session['score'])
                # Sessioni v4: seed + input per tick, l'osservazione attuale
                # si ricalcola rigiocando la partita (stesse regole)
                if not session_is_replayable(session):
                    raise ValueError(
                        f"sessione v{session.get('version', 1)} con regole "
                        f"{session.get('rules_version')}, attuali v{SESSION_VERSION} "
                        f"con regole {RULES_VERSION}")
                total = len(session['inputs'])
                n = min(IMITATION_SAMPLES_PER_SESSION, total)
                wanted = {i * total // n for i in range(n)}
                picked = []
                for _i, obs, action in replay_session(session, wanted):
                    if len(obs) != num_inputs:
                        raise ValueError(f"obs di {len(obs)} valori invece di {num_inputs}")
                    action = {c: action[c] for c in _IMITATION_COMPONENTS}
                    if any(action[c] not in values for c, values in _IMITATION_COMPONENTS.items()):
                        raise ValueError(f"azione non valida: {action}")
                    picked.append((obs, action))
            except Exception as e:
                # pickle e sessioni malformate possono sollevare quasi ogni
                # eccezione (UnpicklingError, EOFError, AttributeError,
                # ModuleNotFoundError, KeyError, TypeError, ...)
                print(f"Sessione umana ignorata ({filename}): {e!r}")
                continue
            if picked:
                candidates.append((score, filename, picked))

        if not candidates:
            return
        candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
        samples = []
        for score, _filename, picked in candidates[:IMITATION_TOP_SESSIONS]:
            weight = min(IMITATION_WEIGHT_CAP, math.log1p(max(0.0, score) / 1000.0))
            samples.extend((obs, action, weight) for obs, action in picked)
        self._imitation_samples = samples
        self._imitation_human_freq = _action_frequencies(samples)

    def _find_latest_checkpoint(self):
        """Trova il checkpoint NEAT leggibile con la generazione piu' alta.

        Ignora i suffissi non numerici e salta i file illeggibili (troncati
        o corrotti), passando al precedente. Ritorna (path, config salvata
        nel checkpoint) oppure (None, None).
        """
        num_inputs = self.config.genome_config.num_inputs
        for _generation, path in reversed(_list_checkpoints()):
            try:
                with gzip.open(path) as f:
                    data = pickle.load(f)
            except Exception as e:
                print(f"Checkpoint illeggibile, ignorato: {path} ({e!r})")
                continue
            # Popolazione allenata su un altro layout dell'osservazione
            obs_version = getattr(data[1], 'obs_version', 1)
            if obs_version != OBS_VERSION or data[1].genome_config.num_inputs != num_inputs:
                print(f"Checkpoint per l'osservazione v{obs_version}, attuale v{OBS_VERSION}: "
                      f"ignorato ({path})")
                continue
            return path, data[1]
        return None, None

class _TrainingInterrupted(Exception):
    """Eccezione interna per interrompere il training con ESC."""
    pass
