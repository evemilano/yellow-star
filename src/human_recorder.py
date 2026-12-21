"""Registra le sessioni umane come seed + input per tick (formato v4).

Le sessioni salvate vengono usate dal trainer NEAT per calcolare un bonus di
fitness "imitation": i genomi che si comportano come il giocatore umano
nelle stesse situazioni ricevono un bonus.

Dalla versione 4 la sessione non contiene osservazioni: registra il seed
della partita, le regole (RULES_VERSION del World) e l'azione di ogni passo
di simulazione, un byte per tick. Le osservazioni si ricalcolano rigiocando
la partita (`replay_session`): una sessione resta valida per qualsiasi
layout dell'osservazione finche' le regole non cambiano. Pausa e hit-stop
non chiamano World.step e quindi non registrano niente.
"""

import os
import pickle
import time

from src.paths import user_path
from src.sim.obs import OBS_VERSION
from src.sim.world import World, RULES_VERSION


AI_DIR = user_path("ai")
SESSIONS_DIR = os.path.join(AI_DIR, "human_sessions")

# Versione del formato delle sessioni ('version' in session_data). Le
# versioni 1-3 registravano coppie (osservazione, azione) e sono archiviate
# con lo stato della loro osservazione (ai/archive_obs1, ai/archive_obs2);
# la 4 registra seed e input per tick (vedi docstring del modulo).
SESSION_VERSION = 4

_MOVE = (-1, 0, 1)


def encode_actions(actions):
    """Un byte per azione: verticale e orizzontale (2 bit ciascuno), sparo,
    missile, bomba."""
    v = actions.get('vertical', 0) + 1
    h = actions.get('horizontal', 0) + 1
    return (v | (h << 2)
            | (bool(actions.get('shoot')) << 4)
            | (bool(actions.get('missile')) << 5)
            | (bool(actions.get('bomb')) << 6))


def decode_actions(code):
    """Inverso di encode_actions."""
    return {
        'vertical': _MOVE[code & 3],
        'horizontal': _MOVE[(code >> 2) & 3],
        'shoot': bool(code & 16),
        'missile': bool(code & 32),
        'bomb': bool(code & 64),
    }


class HumanRecorder:
    """Registra seed e azioni per tick di una partita umana."""

    def __init__(self, seed=None):
        self.seed = seed
        self.inputs = bytearray()

    def start(self, seed):
        """Nuova partita: seed del World e input azzerati."""
        self.seed = seed
        self.inputs = bytearray()

    def record(self, actions):
        """Azioni della nave umana passate al World in questo passo."""
        self.inputs.append(encode_actions(actions))

    @property
    def frames(self):
        """Numero di passi registrati."""
        return len(self.inputs)

    def session_data(self, score):
        return {
            'version': SESSION_VERSION,
            'rules_version': RULES_VERSION,
            'seed': self.seed,
            'inputs': bytes(self.inputs),
            'score': score,
            'num_frames': len(self.inputs),
            'timestamp': time.time(),
            # Osservazione in uso alla registrazione (informativo: in replay
            # si ricalcola quella attuale)
            'obs_version': OBS_VERSION,
        }

    def save_session(self, score):
        """Salva la sessione registrata su disco (atomico)."""
        if not self.inputs or self.seed is None:
            return None

        os.makedirs(SESSIONS_DIR, exist_ok=True)
        filename = f"session_{int(time.time() * 1000)}.pkl"
        filepath = os.path.join(SESSIONS_DIR, filename)
        tmp = filepath + ".tmp"
        with open(tmp, 'wb') as f:
            pickle.dump(self.session_data(score), f)
        os.replace(tmp, filepath)

        # Tieni max 20 sessioni (cancella le piu' vecchie)
        self._cleanup_old_sessions()
        return filepath

    def _cleanup_old_sessions(self, max_sessions=20):
        """Rimuove le sessioni piu' vecchie se ce ne sono troppe."""
        if not os.path.exists(SESSIONS_DIR):
            return

        files = sorted(
            [f for f in os.listdir(SESSIONS_DIR) if f.endswith('.pkl')],
            key=lambda f: os.path.getmtime(os.path.join(SESSIONS_DIR, f))
        )

        while len(files) > max_sessions:
            os.remove(os.path.join(SESSIONS_DIR, files.pop(0)))


def session_is_replayable(session):
    """True se la sessione e' v4 e registrata con le regole attuali."""
    return (isinstance(session, dict)
            and session.get('version') == SESSION_VERSION
            and session.get('rules_version') == RULES_VERSION
            and isinstance(session.get('inputs'), (bytes, bytearray))
            and session.get('seed') is not None)


def replay_session(session, indices=None):
    """Rigioca una sessione v4 e genera (indice, osservazione, azioni).

    L'osservazione e' quella di fine passo precedente (la coppia che vede
    la rete in GameEnv); la nave umana legge missile e bomba come keydown
    (pulse_inputs), come in Game. Con `indices` (insieme di passi) genera
    solo quei passi: la partita si rigioca comunque tutta, ma
    l'osservazione si calcola solo dove serve. Solleva ValueError se la
    sessione non e' rigiocabile con le regole attuali.
    """
    if not session_is_replayable(session):
        raise ValueError("sessione non rigiocabile con le regole attuali "
                         f"(versione {session.get('version')}, regole "
                         f"{session.get('rules_version')}, attuali {RULES_VERSION})")
    world = World(n_ships=1, pulse_inputs=(True,), seed=session['seed'])
    for i, code in enumerate(session['inputs']):
        actions = decode_actions(code)
        if indices is None or i in indices:
            yield i, world.observation(0), actions
        if world.step((actions,)):
            break


def replay_score(session):
    """Score finale rigiocando la sessione (verifica di integrita')."""
    if not session_is_replayable(session):
        raise ValueError("sessione non rigiocabile")
    world = World(n_ships=1, pulse_inputs=(True,), seed=session['seed'])
    for code in session['inputs']:
        if world.step((decode_actions(code),)):
            break
    return world.score
