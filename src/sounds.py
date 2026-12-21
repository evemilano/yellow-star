"""Audio del gioco: listener degli eventi del World su AudioManager.

Fino a M1 questo modulo sintetizzava effetti e musica a ogni avvio; da M2
gli effetti sono file pre-generati in assets/audio (tools/audio/) e li
suona `src.audio.AudioManager`. Qui restano:
- `get_audio()`: l'AudioManager condiviso da menu e partita (creato alla
  prima richiesta, dopo `audio.pre_init()` e `pygame.init()` in main.py);
- `GameAudio`: traduce gli eventi di un passo (World.events) in effetti,
  con il pan sulla x dell'evento;
- `SoundManager`: shim dei vecchi metodi play_* per chi li usa ancora.

Lo sparo ha un suono per tier dell'arma se il manifest ha gli eventi
`shoot_t1`..`shoot_t6` (file assets/audio/sfx/shoot_t*.wav), altrimenti
usa `shoot` (varianti shoot_1..3).
"""

from src import audio

MUSIC_TRACK = "title"   # menu e partita, per ora (la colonna sonora e' M7)

_AUDIO = None


def get_audio():
    """AudioManager condiviso (backend nullo se il mixer non si apre)."""
    global _AUDIO
    if _AUDIO is None:
        _AUDIO = audio.AudioManager()
    return _AUDIO


class GameAudio:
    """Effetti sonori dagli eventi del World.

    `human` e' l'indice della nave che "si sente" (sparo, missile, colpi
    subiti): in coop la nave AI non copre il giocatore con i suoi spari.
    """

    def __init__(self, manager=None, human=0):
        self.am = manager if manager is not None else get_audio()
        self.human = human
        events = set(self.am.events()) if hasattr(self.am, "events") else set()
        self.shoot_events = {t: (f"shoot_t{t}" if f"shoot_t{t}" in events else "shoot")
                             for t in range(1, 7)}

    def on_events(self, events):
        play = self.am.play
        human = self.human
        for etype, x, y, ship, data in events:
            if etype == 'shot_fired':
                if ship == human:
                    play(self.shoot_events.get(data['tier'], "shoot"), x=x)
            elif etype == 'enemy_killed':
                # La bomba ha il suo suono, lo speronamento quello del colpo
                if data['cause'] in ('bullet', 'missile'):
                    play("explosion", x=x)
            elif etype == 'missile_fired':
                if ship == human:
                    play("missile", x=x)
            elif etype == 'bomb_used':
                play("bomb")
            elif etype == 'pickup_collected':
                play("powerup", x=x)
            elif etype == 'level_up':
                play("level_up")
            elif etype == 'shield_break':
                if ship == human:
                    play("shield_break")
            elif etype == 'shield_hit':
                if ship == human:
                    play("shield_hit", x=x)
            elif etype == 'ship_hit':
                if ship == human and data['lives'] > 0:
                    play("player_hit")
            elif etype == 'game_over':
                play("game_over")

    # musica e controllo, delegati al manager
    def start_music(self):
        self.am.play_music(MUSIC_TRACK)

    def stop_music(self, fade_ms=800):
        self.am.stop_music(fade_ms)

    def pause(self):
        self.am.pause()

    def resume(self):
        self.am.resume()

    def update(self):
        self.am.update()


class SoundManager:
    """Shim dei vecchi metodi play_* sull'AudioManager condiviso."""

    def __init__(self, manager=None):
        self.am = manager if manager is not None else get_audio()

    def play_shoot(self):
        self.am.play("shoot")

    def play_explosion(self):
        self.am.play("explosion")

    def play_powerup(self):
        self.am.play("powerup")

    def play_player_hit(self):
        self.am.play("player_hit")

    def play_game_over(self):
        self.am.play("game_over")

    def play_missile(self):
        self.am.play("missile")

    def play_bomb(self):
        self.am.play("bomb")

    def play_level_up(self):
        self.am.play("level_up")

    def play_shield_hit(self):
        self.am.play("shield_hit")

    def play_shield_break(self):
        self.am.play("shield_break")

    def start_music(self):
        self.am.play_music(MUSIC_TRACK)

    def stop_music(self):
        self.am.stop_music()

    def pause_music(self):
        self.am.pause()

    def resume_music(self):
        self.am.resume()
