"""Registra le sessioni umane come coppie (osservazione, azione).

Le sessioni salvate vengono usate dal trainer NEAT per calcolare
un bonus di fitness "imitation": i genomi che si comportano come
il giocatore umano nelle stesse situazioni ricevono un bonus.
"""

import os
import pickle
import time
import pygame
from src.ai.controller import keyboard_actions
from src.sim.obs import OBS_VERSION
from src.paths import user_path


AI_DIR = user_path("ai")
SESSIONS_DIR = os.path.join(AI_DIR, "human_sessions")

# Versione del formato delle sessioni ('version' in session_data). Le sessioni
# senza campo sono della versione 1: osservazione presa dopo sparo, missile e
# bomba del frame e, con tasti opposti premuti, azione registrata opposta al
# movimento reale. Dalla 2 la coppia (obs, azione) e' quella di GameEnv; dalla
# 3 la sessione registra anche 'obs_version' (layout di build_observation:
# senza campo e' la versione 1 a 52 valori, non usabile dal trainer attuale).
SESSION_VERSION = 3


class HumanRecorder:
    """Registra coppie (osservazione, azione) durante il gioco umano."""

    def __init__(self):
        self.frames = []

    def record_frame(self, game):
        """Registra un singolo frame della sessione umana.

        Accoppia l'osservazione di fine passo precedente (game._pending_obs,
        presa prima di qualsiasi azione di questo passo) alle azioni del passo:
        tasti premuti + flag keydown per missile/bomba. E' la stessa coppia
        che vede la rete in GameEnv (obs dello step precedente, poi azione).
        """
        obs = getattr(game, '_pending_obs', None)
        if obs is None:
            obs = self.observe(game)
        actions = self._get_actions_from_keys(game)
        self.frames.append((obs, actions))

    @staticmethod
    def observe(game):
        """Osservazione dello stato corrente (vettore di build_observation)."""
        return HumanRecorder._get_observation(game)

    @staticmethod
    def _get_observation(game):
        """Stesso vettore di GameEnv: World.observation della nave umana (0),
        col tempo virtuale del World (lo stesso di last_shot)."""
        return game.world.observation(0)

    def _get_actions_from_keys(self, game):
        """Converte i tasti premuti nel formato azioni dell'AI.

        Missile e bomba sono eventi keydown, non held keys,
        quindi li leggiamo dai flag settati in Game._handle_events().
        E' la stessa funzione (keyboard_actions) con cui Game muove la nave
        umana nel World: con tasti opposti vincono giu' e destra, e l'azione
        registrata coincide con il movimento.
        """
        return keyboard_actions(pygame.key.get_pressed(),
                                game._frame_missile_pressed,
                                game._frame_bomb_pressed)

    def save_session(self, score):
        """Salva la sessione registrata su disco."""
        if not self.frames:
            return

        os.makedirs(SESSIONS_DIR, exist_ok=True)

        session_data = {
            'frames': self.frames,
            'score': score,
            'num_frames': len(self.frames),
            'timestamp': time.time(),
            'version': SESSION_VERSION,
            'obs_version': OBS_VERSION,
        }

        filename = f"session_{int(time.time())}.pkl"
        filepath = os.path.join(SESSIONS_DIR, filename)

        with open(filepath, 'wb') as f:
            pickle.dump(session_data, f)

        # Tieni max 20 sessioni (cancella le piu' vecchie)
        self._cleanup_old_sessions()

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
