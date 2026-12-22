"""AudioManager: effetti e musica pre-generati (assets/audio), bus e limiti di voce.

Uso (il gioco lo collega agli eventi del World con src/sounds.py GameAudio):

    from src import audio
    audio.pre_init()          # prima di pygame.init()
    pygame.init()
    am = audio.AudioManager()
    am.play_music("title")
    am.play("shoot", x=ship.rect.centerx)
    ...
    am.update()               # una volta per frame: fade, ducking, pulizia voci

Struttura:
- 24 canali; i primi 8 riservati (`pygame.mixer.set_reserved`): 4 deck di
  musica, 1 per gli stinger, 3 per gli effetti prioritari (colpo subito,
  bomba, scudo rotto, level up) che non devono mai essere rubati dalla
  raffica di spari ed esplosioni. Gli altri 16 sono il pool generico.
- Bus: volume finale = master * bus (music o sfx) * volume del suono *
  ducking (solo musica) * pan * margine del mix (`MIX_HEADROOM_DB`, -3 dB:
  SDL somma i canali senza limiter).
- Limiti per suono: istanze contemporanee e intervallo minimo tra due
  avvii; oltre il limite si ruba l'istanza piu' vecchia o si scarta.
- Varianti: gli eventi con piu' file (`shoot_t1`..`shoot_t6`, `shoot`,
  `explosion`) scelgono a caso tra i file del manifest senza ripetere la
  stessa due volte di fila.
- Raffiche: le voci della stessa famiglia (spari, esplosioni) che partono
  a pochi ms l'una dall'altra entrano via via piu' basse (`stack_gain`),
  cosi' sei esplosioni sovrapposte non saturano il mixer.
- Pan per posizione x sullo schermo (potenza costante, larghezza limitata).
- Ducking: gli eventi forti abbassano la musica e la fanno risalire.
- Musica in loop su Sound (non mixer.music): i brani dello stesso gruppo
  (title e menu) partono insieme e il cambio e' una dissolvenza a tempo.
- Stinger (`STINGERS`: game_over, boss_warning, stage_clear, victory,
  new_record) sul canale dedicato, uno alla volta, col ducking della musica.
- Effetti in loop (`SoundDef.loop`, l'allarme dell'ultima vita): suonano
  finche' `stop(evento)` o, con `loop_count` >= 0, per `loop_count + 1` giri
  (l'allarme: 5 giri da 1.6 s, poi tace da solo per non stancare).
- Pausa: `pause()` sospende tutto; `pause(music_db=PAUSE_MUSIC_DB)` (la
  pausa della partita) sospende solo gli effetti e lascia la musica
  attenuata, che torna piena con `resume()`.
- Suoni d'interfaccia (`SoundDef.ui`): suonano anche col gioco in pausa
  (pause_in va suonato dopo `pause()`, pause_out prima di `resume()` o dopo).
- Colonna sonora: `MUSIC_BY_SCENE`, `MUSIC_BY_BIOME` e `music_for_biome`
  dicono quale brano suonare; la tabella evento del World -> suono e' in
  tools/audio/README.md.
- Backend nullo se il mixer non si apre (niente scheda audio, RDP): stessa
  logica di limiti e ducking, nessun suono.

Il modulo non dipende da settings.py ne' dalle entita' del gioco.
"""

import json
import os
import random

import pygame

from src.paths import resource_path

FREQUENCY = 44100
SIZE = -16
CHANNELS = 2
BUFFER = 512

NUM_CHANNELS = 24
RESERVED = 8
MUSIC_DECKS = (0, 1, 2, 3)
STINGER_CHANNEL = 4
PRIORITY_CHANNELS = (5, 6, 7)

DEFAULT_SCREEN_WIDTH = 640
PAN_WIDTH = 0.7          # 1 = pan pieno ai bordi dello schermo
MANIFEST_REL = ("assets", "audio", "manifest.json")


def pre_init() -> None:
    """Parametri del mixer: va chiamata prima di `pygame.init()`.

    44.1 kHz, 16 bit, stereo, buffer di 512 campioni (~11.6 ms di latenza).
    """
    pygame.mixer.pre_init(FREQUENCY, SIZE, CHANNELS, BUFFER)


class SoundDef:
    """Regole di riproduzione di un evento sonoro."""

    __slots__ = ("volume", "max_instances", "min_interval_ms", "steal", "priority",
                 "duck_db", "duck_hold_ms", "pan", "family", "loop", "loop_count", "ui")

    def __init__(self, volume=1.0, max_instances=4, min_interval_ms=0, steal=True,
                 priority=False, duck_db=0.0, duck_hold_ms=0, pan=True, family=None,
                 loop=False, loop_count=-1, ui=False):
        self.loop = loop                # suona in loop finche' `stop(evento)`
        self.loop_count = loop_count    # ripetizioni dopo la prima (-1 = senza fine)
        self.ui = ui                    # interfaccia: suona anche col gioco in pausa
        self.family = family            # famiglia per l'attenuazione delle raffiche
        self.volume = volume
        self.max_instances = max_instances
        self.min_interval_ms = min_interval_ms
        self.steal = steal              # oltre il limite: ruba la piu' vecchia
        self.priority = priority        # usa i canali riservati prioritari
        self.duck_db = duck_db          # abbassamento della musica (dB, <= 0)
        self.duck_hold_ms = duck_hold_ms
        self.pan = pan


# Regole per evento. I volumi bilanciano effetti normalizzati tutti alla stessa
# loudness a breve termine: lo sparo e' il suono piu' frequente (4-6 al
# secondo) e deve restare sotto il resto. Lo sparo sta nella banda media,
# dove l'orecchio e' piu' sensibile, l'esplosione ha il corpo sotto gli
# 800 Hz: a pari RMS lo sparo si sente di piu'.
# - shoot_t1..t6 (un evento per tier della nave, livelli arma 0-1, 2-3, 4-5,
#   6-7, 8-9, 10): la loudness K-weighted sale di ~0.6 LU per tier, a passi
#   regolari (da -33.0 a -30.0 LUFS effettivi), e cresce il carattere; con
#   0.17-0.40 LU tra t1 e t3 il gradino di livello non si sentiva. Anche il
#   t6 resta almeno 6 LU sotto ogni esplosione (test_shot_tiers_below_explosions);
# - shoot: alias del tier 1 (compatibilita');
# - explosion_s/m/l: nemico, elite e asteroide, Bulwark e boss; explosion:
#   varianti della media (compatibilita').
_SHOT = dict(max_instances=3, min_interval_ms=45, family="shoot")
_EXPL = dict(max_instances=4, min_interval_ms=30, family="explosion")
SOUND_DEFS = {
    "shoot": SoundDef(volume=0.158, **_SHOT),
    "shoot_t1": SoundDef(volume=0.158, **_SHOT),
    "shoot_t2": SoundDef(volume=0.185, **_SHOT),
    "shoot_t3": SoundDef(volume=0.230, **_SHOT),
    "shoot_t4": SoundDef(volume=0.211, **_SHOT),
    "shoot_t5": SoundDef(volume=0.244, **_SHOT),
    "shoot_t6": SoundDef(volume=0.289, **_SHOT),
    "explosion": SoundDef(volume=1.0, **_EXPL),
    "explosion_s": SoundDef(volume=0.9, **_EXPL),
    "explosion_m": SoundDef(volume=1.0, **_EXPL),
    "explosion_l": SoundDef(volume=0.95, max_instances=2, min_interval_ms=60, family="explosion",
                            duck_db=-3.0, duck_hold_ms=250),
    "missile": SoundDef(volume=0.55, max_instances=3, min_interval_ms=60),
    "powerup": SoundDef(volume=0.7, max_instances=2, min_interval_ms=80, pan=False),
    "shield_hit": SoundDef(volume=0.6, max_instances=2, min_interval_ms=60),
    "shield_break": SoundDef(volume=0.8, max_instances=1, priority=True,
                             duck_db=-4.0, duck_hold_ms=300, pan=False),
    "player_hit": SoundDef(volume=0.85, max_instances=1, min_interval_ms=150, priority=True,
                           duck_db=-6.0, duck_hold_ms=350, pan=False),
    "bomb": SoundDef(volume=0.85, max_instances=1, min_interval_ms=200, priority=True,
                     duck_db=-9.0, duck_hold_ms=900, pan=False),
    "level_up": SoundDef(volume=0.75, max_instances=1, priority=True,
                         duck_db=-5.0, duck_hold_ms=700, pan=False),
    # ── S3 ──
    # Volumi calibrati sulla loudness K-weighted effettiva (LUFS momentanei
    # col volume applicato), in ordine dal piu' basso:
    #   -37 sparo nemico, -36.5 sparo alleato (sotto il t1 del giocatore,
    #   -33), -33 colpo non letale, -32 tick del punteggio, -31.5 allarme
    #   ultima vita, -29/-28 tasti e cursore, -27 colpo sul boss, -25
    #   telegraph, impatto missile, missile alleato; -24/-23 asteroide, menu,
    #   pausa, ricarica scudo; -22 nave alleata persa; -20/-19 power-up per
    #   tipo, cambio di fase e morte del boss, morte del giocatore; -17.5
    #   vita extra. Gli effetti frequenti sono anche i piu' corti
    #   (test_frequent_sounds_are_quiet_and_short).
    # interfaccia (suona anche in pausa, mai in pan)
    "ui_move": SoundDef(volume=0.363, max_instances=2, min_interval_ms=40, pan=False,
                        family="ui", ui=True),
    "ui_accept": SoundDef(volume=0.617, max_instances=1, min_interval_ms=60, pan=False,
                          family="ui", ui=True),
    "ui_back": SoundDef(volume=0.589, max_instances=1, min_interval_ms=60, pan=False,
                        family="ui", ui=True),
    "ui_error": SoundDef(volume=0.447, max_instances=1, min_interval_ms=120, pan=False,
                         family="ui", ui=True),
    "pause_in": SoundDef(volume=0.537, max_instances=1, min_interval_ms=100, pan=False,
                         family="ui", ui=True),
    "pause_out": SoundDef(volume=0.562, max_instances=1, min_interval_ms=100, pan=False,
                          family="ui", ui=True),
    "name_key": SoundDef(volume=0.27, max_instances=3, min_interval_ms=30, pan=False,
                         family="ui", ui=True),
    "score_tick": SoundDef(volume=0.155, max_instances=2, min_interval_ms=35, pan=False,
                           family="ui", ui=True),
    # nave alleata (AI in coop): sotto la nave del giocatore
    "ally_shoot": SoundDef(volume=0.108, max_instances=2, min_interval_ms=60, family="shoot"),
    "ally_missile": SoundDef(volume=0.447, max_instances=2, min_interval_ms=80),
    "ally_down": SoundDef(volume=0.603, max_instances=1, duck_db=-3.0, duck_hold_ms=400),
    # colpi e nemici
    "missile_hit": SoundDef(volume=0.716, max_instances=3, min_interval_ms=40,
                            family="explosion"),
    "enemy_shoot": SoundDef(volume=0.123, max_instances=4, min_interval_ms=35,
                            family="enemy_shoot"),
    "enemy_hit": SoundDef(volume=0.15, max_instances=3, min_interval_ms=30, family="hit"),
    "asteroid_break": SoundDef(volume=0.841, max_instances=3, min_interval_ms=40,
                               family="explosion"),
    "telegraph": SoundDef(volume=0.243, max_instances=2, min_interval_ms=120),
    # boss
    "boss_hit": SoundDef(volume=0.562, max_instances=2, min_interval_ms=70, family="hit"),
    # il cambio di fase e' un impatto: nella famiglia delle esplosioni entra
    # attenuato in una raffica (render_stress_s3, caso peggiore da -0.8 a
    # -2.6 dBFS); la morte del boss e del giocatore no, sono il culmine
    "boss_phase": SoundDef(volume=1.0, max_instances=1, priority=True, family="explosion",
                           duck_db=-8.0, duck_hold_ms=1200, pan=False),
    "boss_death": SoundDef(volume=1.0, max_instances=1, priority=True,
                           duck_db=-12.0, duck_hold_ms=2200, pan=False),
    # nave del giocatore
    "player_death": SoundDef(volume=0.93, max_instances=1, priority=True,
                             duck_db=-10.0, duck_hold_ms=1500, pan=False),
    # allarme: 5 giri da 1.6 s (8 s) poi tace; si riarma con un nuovo play
    "low_life_alarm": SoundDef(volume=0.239, max_instances=1, steal=False, pan=False,
                               loop=True, loop_count=4),
    "shield_recharge": SoundDef(volume=0.5, max_instances=1, min_interval_ms=200, pan=False),
    "extra_life": SoundDef(volume=0.63, max_instances=1, priority=True, duck_db=-5.0,
                           duck_hold_ms=800, pan=False),
    # power-up per tipo
    "pickup_engine": SoundDef(volume=1.0, max_instances=2, min_interval_ms=80, pan=False),
    "pickup_weapon": SoundDef(volume=1.0, max_instances=2, min_interval_ms=80, pan=False),
    "pickup_shield": SoundDef(volume=0.64, max_instances=2, min_interval_ms=80, pan=False),
    "pickup_bomb": SoundDef(volume=1.0, max_instances=2, min_interval_ms=80, pan=False),
    "pickup_missile": SoundDef(volume=0.62, max_instances=2, min_interval_ms=80, pan=False),
    # stinger (canale dedicato, uno alla volta): abbassano la musica per la
    # loro durata; victory e stage_clear di solito seguono uno stop_music
    "game_over": SoundDef(volume=0.9, max_instances=1, steal=True,
                          duck_db=-14.0, duck_hold_ms=3200, pan=False),
    "boss_warning": SoundDef(volume=1.0, max_instances=1, duck_db=-10.0, duck_hold_ms=2600,
                             pan=False),
    "stage_clear": SoundDef(volume=0.9, max_instances=1, duck_db=-14.0, duck_hold_ms=3600,
                            pan=False),
    "victory": SoundDef(volume=1.0, max_instances=1, duck_db=-24.0, duck_hold_ms=11500,
                        pan=False),
    "new_record": SoundDef(volume=0.85, max_instances=1, duck_db=-8.0, duck_hold_ms=1800,
                           pan=False),
}
DEFAULT_DEF = SoundDef()
STINGERS = {"game_over", "boss_warning", "stage_clear", "victory", "new_record"}
LOOP_END = 2 ** 62          # fine "mai" delle voci in loop

# ── Colonna sonora: quale brano per scena e per bioma ──────
# Lo collega l'integrazione (scene e StageDirector); la tabella completa
# evento -> suono e' in tools/audio/README.md.
MUSIC_BY_SCENE = {
    "title": "title",            # attract mode compreso
    "main_menu": "menu",         # title e menu sono a tempo: dissolvenza
    "options": "menu",
    "leaderboards": "menu",
    "how_to_play": "menu",
    "credits": "menu",
    "ai_lab": "menu",
    "name_entry": "menu",
    "results": "menu",
    "boss": "boss",
    "boss_final": "boss_final",  # Eclipse, il finale
}
MUSIC_BY_BIOME = {
    "mountain": "stage_a", "jungle": "stage_a",
    "sea": "stage_b", "arctic": "stage_b",
    "city": "stage_c", "desert": "stage_c",
    "space": "stage_d",
}


def music_for_biome(biome: str) -> str:
    """Brano di un bioma: accetta 'City', 'city' o il nome della classe 'CityBiome'."""
    key = biome.lower()
    if key.endswith("biome"):
        key = key[:-5]
    return MUSIC_BY_BIOME.get(key, "stage_a")

DUCK_ATTACK_MS = 60
DUCK_RELEASE_MS = 700

# Pausa: la musica continua attenuata (`pause(music_db=PAUSE_MUSIC_DB)`),
# con una rampa di 12 dB in 250 ms in discesa e in risalita
PAUSE_MUSIC_DB = -12.0
PAUSE_DIM_DB_PER_MS = 12.0 / 250

# Raffiche: ogni voce della stessa famiglia partita entro la finestra della
# famiglia abbassa la nuova di STACK_GAIN. Sei esplosioni in 200 ms a volume
# pieno sommavano a +2.4 dBFS (saturazione di SDL); con 0.6 e il ducking
# di BURST_DUCK il caso peggiore su 16 raffiche col title sotto era -0.5 dBFS
# prima del margine del mix (tools/audio/demos.py); con scenari piu' densi
# saturava ancora, da qui MIX_HEADROOM_DB.
# La finestra degli spari resta sotto l'intervallo del fuoco continuo (6
# colpi al secondo = 167 ms): lo sparo singolo non si abbassa, due navi che
# sparano insieme si'.
STACK_GAIN = 0.6
STACK_WINDOW_MS = {"explosion": 300, "shoot": 150, "enemy_shoot": 120, "hit": 100, "ui": 60}
DEFAULT_STACK_WINDOW_MS = 150
# dalla terza esplosione ravvicinata la musica fa spazio: con title sotto,
# sei esplosioni in 200 ms arrivavano a 0 dBFS
BURST_DUCK = {"explosion": (3, -4.0, 400)}   # famiglia -> (voci, dB, tenuta ms)
# Margine del mix: il mixer di SDL somma i canali e satura a int16 senza
# limiter. Gli effetti escono con il picco a -2.6/-2.9 dBFS e la musica a
# -2.6: con guadagno pieno, su 100 scenari densi (6 esplosioni in 40-200 ms,
# bomba, fuoco continuo di due navi t6, title sotto) il picco arrivava a
# +1.7 dBFS (saturazione udibile proprio nelle raffiche). Il margine abbassa
# tutto il mix allo stesso modo (gli equilibri non cambiano): il caso
# peggiore scende a -1.3 dBFS (demos.render_stress, test_dense_mix_headroom).
MIX_HEADROOM_DB = -3.0


def stack_gain(recent: int) -> float:
    """Guadagno di una voce che parte con `recent` voci recenti della sua famiglia."""
    return STACK_GAIN ** max(0, recent)


def stack_window(family: str) -> int:
    return STACK_WINDOW_MS.get(family, DEFAULT_STACK_WINDOW_MS)


def family_of(event: str) -> str:
    rule = SOUND_DEFS.get(event)
    return (rule.family if rule is not None and rule.family else event)


def _db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def pan_gains(pan: float) -> tuple[float, float]:
    """Pan a potenza costante; al centro entrambi i canali valgono 1."""
    import math
    p = max(-1.0, min(1.0, pan))
    theta = (p + 1.0) * math.pi / 4.0
    g = math.sqrt(2.0)
    return min(1.0, math.cos(theta) * g), min(1.0, math.sin(theta) * g)


# ── Backend ────────────────────────────────────────────────

class _NullChannel:
    def __init__(self, index):
        self.index = index

    def play(self, sound, loops=0):
        pass

    def stop(self):
        pass

    def pause(self):
        pass

    def unpause(self):
        pass

    def set_volume(self, left, right=None):
        pass


class NullBackend:
    """Nessun dispositivo audio: le chiamate non fanno niente."""

    available = False

    def __init__(self):
        self._channels = [_NullChannel(i) for i in range(NUM_CHANNELS)]

    def load(self, path):
        return path

    def channel(self, index):
        return self._channels[index]

    def find_channel(self):
        return None  # il manager sceglie lui i canali liberi del pool

    def stop_all(self):
        pass

    def pause_all(self):
        pass

    def resume_all(self):
        pass


class MixerBackend:
    """pygame.mixer reale."""

    available = True

    def __init__(self):
        init = pygame.mixer.get_init()
        if init and init != (FREQUENCY, SIZE, CHANNELS):
            # inizializzato altrove con altri parametri (pygame.init() senza
            # pre_init): si riapre con quelli giusti
            pygame.mixer.quit()
            init = None
        if not init:
            pygame.mixer.init(FREQUENCY, SIZE, CHANNELS, BUFFER)
        pygame.mixer.set_num_channels(NUM_CHANNELS)
        pygame.mixer.set_reserved(RESERVED)
        self._channels = [pygame.mixer.Channel(i) for i in range(NUM_CHANNELS)]

    def load(self, path):
        return pygame.mixer.Sound(path)

    def channel(self, index):
        return self._channels[index]

    def find_channel(self):
        return None

    def stop_all(self):
        pygame.mixer.stop()

    def pause_all(self):
        pygame.mixer.pause()

    def resume_all(self):
        pygame.mixer.unpause()


def open_backend(enabled: bool = True):
    """Mixer reale se si apre, altrimenti backend nullo."""
    if not enabled:
        return NullBackend()
    try:
        return MixerBackend()
    except pygame.error:
        return NullBackend()


# ── Voci ───────────────────────────────────────────────────

class _Voice:
    __slots__ = ("event", "channel", "start", "end", "base_l", "base_r")

    def __init__(self, event, channel, start, end, base_l, base_r):
        self.event = event
        self.channel = channel      # indice del canale
        self.start = start
        self.end = end
        self.base_l = base_l
        self.base_r = base_r


class _Deck:
    """Un deck di musica: un brano in loop su un canale riservato."""
    __slots__ = ("track", "channel", "gain", "target", "rate", "stop_at_zero")

    def __init__(self, track, channel):
        self.track = track
        self.channel = channel
        self.gain = 0.0             # 0..1, dissolvenza
        self.target = 0.0
        self.rate = 0.0             # unita' di gain al ms
        self.stop_at_zero = False


class AudioManager:
    """Riproduzione di effetti e musica con bus, limiti, pan e ducking.

    `clock` e' una funzione che ritorna i millisecondi correnti (default
    `pygame.time.get_ticks`): i test ne passano una finta per essere
    deterministici. `backend` forza un backend (test o audio disattivato).
    """

    def __init__(self, manifest_path: str | None = None, clock=None, backend=None,
                 enabled: bool = True, screen_width: int = DEFAULT_SCREEN_WIDTH,
                 seed: int | None = None):
        self.clock = clock or pygame.time.get_ticks
        self.backend = backend if backend is not None else open_backend(enabled)
        self.screen_width = screen_width
        self._rng = random.Random(seed)
        self.bus = {"master": 1.0, "music": 0.8, "sfx": 1.0}
        self._events: dict[str, list[str]] = {}     # evento -> file (varianti)
        self._music: dict[str, dict] = {}           # brano -> voce del manifest
        self._sounds: dict[str, object] = {}        # file -> Sound
        self._lengths: dict[str, int] = {}          # file -> durata in ms
        self._last_variant: dict[str, str] = {}
        self._last_start: dict[str, int] = {}
        self._voices: list[_Voice] = []
        self._decks: dict[int, _Deck] = {}
        self._music_track: str | None = None
        self._music_group: str | None = None
        self._duck_db = 0.0          # livello attuale (<= 0)
        self._duck_target = 0.0
        self._duck_until = 0
        self._last_update = None
        self._paused = False
        self._paused_at = 0
        self._pause_dim = False      # pausa con la musica attenuata (non fermata)
        self._dim_db = 0.0           # attenuazione attuale della musica in pausa
        self._dim_target = 0.0
        self._dim_last = None
        self.stats = {"played": 0, "dropped": 0, "stolen": 0, "throttled": 0}
        self._load(manifest_path or resource_path(*MANIFEST_REL))

    # ── caricamento ──

    @property
    def available(self) -> bool:
        return self.backend.available

    def _load(self, manifest_path: str) -> None:
        try:
            with open(manifest_path, encoding="utf-8") as f:
                manifest = json.load(f)
        except (OSError, ValueError):
            manifest = {"files": {}}
        base = os.path.dirname(manifest_path)
        for rel, entry in manifest.get("files", {}).items():
            path = os.path.join(base, *rel.split("/"))
            try:
                self._sounds[rel] = self.backend.load(path)
            except (pygame.error, FileNotFoundError):
                continue
            self._lengths[rel] = int(round(entry.get("duration_s", 0.0) * 1000))
            event = entry.get("event", rel)
            if entry.get("kind") == "music":
                self._music[event] = dict(entry, file=rel)
            else:
                self._events.setdefault(event, []).append(rel)
        for files in self._events.values():
            files.sort()

    def events(self) -> list[str]:
        return sorted(self._events)

    def tracks(self) -> list[str]:
        return sorted(self._music)

    # ── volumi ──

    def set_volume(self, bus: str, value: float) -> None:
        """Volume di un bus ('master', 'music', 'sfx') tra 0 e 1."""
        if bus not in self.bus:
            raise KeyError(bus)
        self.bus[bus] = max(0.0, min(1.0, float(value)))
        self._apply_music_volume()
        for v in self._voices:
            self._apply_voice_volume(v)

    def _sfx_gain(self) -> float:
        return self.bus["master"] * self.bus["sfx"] * _db_to_lin(MIX_HEADROOM_DB)

    def _music_gain(self) -> float:
        return (self.bus["master"] * self.bus["music"]
                * _db_to_lin(self._duck_db + self._dim_db) * _db_to_lin(MIX_HEADROOM_DB))

    def _apply_voice_volume(self, v: _Voice) -> None:
        g = self._sfx_gain()
        self.backend.channel(v.channel).set_volume(v.base_l * g, v.base_r * g)

    def _apply_music_volume(self) -> None:
        g = self._music_gain()
        for d in self._decks.values():
            self.backend.channel(d.channel).set_volume(d.gain * g, d.gain * g)

    # ── effetti ──

    def _pick_variant(self, event: str) -> str | None:
        files = self._events.get(event)
        if not files:
            return None
        if len(files) == 1:
            return files[0]
        last = self._last_variant.get(event)
        choices = [f for f in files if f != last] or files
        pick = self._rng.choice(choices)
        self._last_variant[event] = pick
        return pick

    def _prune(self, now: int) -> None:
        self._voices = [v for v in self._voices if v.end > now]

    def active(self, event: str | None = None) -> int:
        """Voci di effetti in corso (di un evento o in totale)."""
        now = self.clock()
        self._prune(now)
        if event is None:
            return len(self._voices)
        return sum(1 for v in self._voices if v.event == event)

    def _free_channel(self, candidates) -> int | None:
        busy = {v.channel for v in self._voices}
        for c in candidates:
            if c not in busy:
                return c
        return None

    def play(self, event: str, x: float | None = None, volume: float = 1.0):
        """Suona un effetto; ritorna l'indice del canale o None se scartato.

        `x` e' la posizione orizzontale in pixel logici (pan); None = centro.
        """
        now = self.clock()
        rule = SOUND_DEFS.get(event, DEFAULT_DEF)
        if self._paused and not rule.ui:
            return None
        last = self._last_start.get(event)
        if last is not None and now - last < rule.min_interval_ms:
            self.stats["throttled"] += 1
            return None
        rel = self._pick_variant(event)
        if rel is None:
            return None
        self._prune(now)
        if event in STINGERS:
            channel = STINGER_CHANNEL
            for v in [v for v in self._voices if v.channel == channel]:
                self._voices.remove(v)
        else:
            mine = [v for v in self._voices if v.event == event]
            channel = None
            if len(mine) >= rule.max_instances:
                if not rule.steal:
                    self.stats["dropped"] += 1
                    return None
                oldest = min(mine, key=lambda v: v.start)
                self._voices.remove(oldest)
                self.backend.channel(oldest.channel).stop()
                channel = oldest.channel
                self.stats["stolen"] += 1
            if channel is None:
                pool = PRIORITY_CHANNELS if rule.priority else range(RESERVED, NUM_CHANNELS)
                channel = self._free_channel(pool)
                if channel is None and rule.priority:
                    channel = self._free_channel(range(RESERVED, NUM_CHANNELS))
                if channel is None:
                    # pool pieno: si ruba la voce generica piu' vecchia, ma
                    # non un effetto prioritario finito nel pool perche' i
                    # canali riservati erano occupati (a meno che siano tutti tali)
                    generic = [v for v in self._voices if v.channel >= RESERVED]
                    normal = [v for v in generic
                              if not SOUND_DEFS.get(v.event, DEFAULT_DEF).priority]
                    generic = normal or generic
                    if not generic:
                        self.stats["dropped"] += 1
                        return None
                    oldest = min(generic, key=lambda v: v.start)
                    self._voices.remove(oldest)
                    self.backend.channel(oldest.channel).stop()
                    channel = oldest.channel
                    self.stats["stolen"] += 1
        if rule.pan and x is not None and self.screen_width > 0:
            pan = (2.0 * x / self.screen_width - 1.0) * PAN_WIDTH
        else:
            pan = 0.0
        gl, gr = pan_gains(pan)
        fam = family_of(event)
        win = stack_window(fam)
        recent = sum(1 for v in self._voices
                     if now - v.start < win and family_of(v.event) == fam)
        vol = rule.volume * volume * stack_gain(recent)
        loops = (rule.loop_count if rule.loop else 0)
        if loops < 0:
            end = LOOP_END
        else:
            end = now + max(1, self._lengths.get(rel, 0)) * (loops + 1)
        voice = _Voice(event, channel, now, end, gl * vol, gr * vol)
        ch = self.backend.channel(channel)
        ch.play(self._sounds[rel], loops=loops)
        self._apply_voice_volume(voice)
        self._voices.append(voice)
        self._last_start[event] = now
        self.stats["played"] += 1
        if rule.duck_db < 0:
            self.duck(rule.duck_db, rule.duck_hold_ms)
        burst = BURST_DUCK.get(fam)
        if burst and recent + 1 >= burst[0]:
            self.duck(burst[1], burst[2])
        return channel

    def stop(self, event: str) -> int:
        """Ferma le voci di un evento (gli effetti in loop, come l'allarme
        dell'ultima vita); ritorna quante ne ha fermate."""
        mine = [v for v in self._voices if v.event == event]
        for v in mine:
            self._voices.remove(v)
            self.backend.channel(v.channel).stop()
        return len(mine)

    def playing(self, event: str) -> bool:
        return self.active(event) > 0

    # ── ducking ──

    def duck(self, depth_db: float, hold_ms: int) -> None:
        """Abbassa la musica di `depth_db` per almeno `hold_ms`, poi la rilascia.

        Due ducking sovrapposti: vale il piu' profondo e la tenuta piu' lunga.
        """
        now = self.clock()
        self._duck_target = min(self._duck_target if now < self._duck_until else 0.0, depth_db)
        self._duck_until = max(self._duck_until, now + hold_ms)

    @property
    def duck_db(self) -> float:
        return self._duck_db

    # ── musica ──

    def play_music(self, track: str, fade_ms: int = 1200) -> bool:
        """Avvia un brano in loop con dissolvenza.

        Se il brano e' nello stesso gruppo di quello che suona (title e menu),
        i due sono gia' in parallelo a tempo e si dissolve solo il volume.
        Altrimenti i deck in uso sfumano e il nuovo gruppo parte da capo.
        """
        entry = self._music.get(track)
        if entry is None:
            return False
        if track == self._music_track:
            return True
        now = self.clock()
        self._update_fades(now)
        group = entry.get("group") or track
        if group != self._music_group or not self._decks_for_group(group):
            for d in self._decks.values():
                self._fade(d, 0.0, fade_ms, stop=True)
            members = sorted(t for t, e in self._music.items() if (e.get("group") or t) == group)
            free = [c for c in MUSIC_DECKS if c not in self._decks]
            if len(free) < len(members):
                # deck esauriti (cambi rapidissimi): si chiude subito il vecchio
                self._stop_all_decks()
                free = list(MUSIC_DECKS)
            for t, c in zip(members, free):
                d = _Deck(t, c)
                self._decks[c] = d
                self.backend.channel(c).set_volume(0.0, 0.0)
            # partono tutti nello stesso istante: restano a tempo
            for d in self._decks_for_group(group):
                self.backend.channel(d.channel).play(self._sounds[self._music[d.track]["file"]],
                                                     loops=-1)
            self._music_group = group
        for d in self._decks_for_group(group):
            self._fade(d, 1.0 if d.track == track else 0.0, fade_ms)
        self._music_track = track
        self._apply_music_volume()
        return True

    def _decks_for_group(self, group) -> list[_Deck]:
        return [d for d in self._decks.values() if not d.stop_at_zero
                and (self._music[d.track].get("group") or d.track) == group]

    def _fade(self, d: _Deck, target: float, ms: int, stop: bool = False) -> None:
        d.target = target
        d.stop_at_zero = stop
        if ms <= 0:
            d.gain = target
            d.rate = 0.0
        else:
            d.rate = 1.0 / ms

    def stop_music(self, fade_ms: int = 800) -> None:
        for d in self._decks.values():
            self._fade(d, 0.0, fade_ms, stop=True)
        self._music_track = None
        self._music_group = None
        if fade_ms <= 0:
            self._update_fades(self.clock())

    def _stop_all_decks(self) -> None:
        for c in list(self._decks):
            self.backend.channel(c).stop()
        self._decks.clear()

    @property
    def music_track(self) -> str | None:
        return self._music_track

    def deck_gains(self) -> dict[str, float]:
        return {d.track: d.gain for d in self._decks.values()}

    # ── aggiornamento ──

    def _update_fades(self, now: int, duck: bool = True) -> None:
        """Fade dei deck e, con `duck`, il ducking (fermo nella pausa)."""
        last = self._last_update if self._last_update is not None else now
        dt = max(0, now - last)
        self._last_update = now
        for c, d in list(self._decks.items()):
            if d.gain < d.target:
                d.gain = min(d.target, d.gain + d.rate * dt) if d.rate else d.target
            elif d.gain > d.target:
                d.gain = max(d.target, d.gain - d.rate * dt) if d.rate else d.target
            if d.stop_at_zero and d.gain <= 0.0:
                self.backend.channel(c).stop()
                del self._decks[c]
        if not duck:
            return
        # ducking: attacco e rilascio lineari in dB
        target = self._duck_target if now < self._duck_until else 0.0
        if now >= self._duck_until:
            self._duck_target = 0.0
        if self._duck_db > target:
            step = dt * (abs(target) + 1.0) / DUCK_ATTACK_MS
            self._duck_db = max(target, self._duck_db - step)
        elif self._duck_db < target:
            step = dt * 12.0 / DUCK_RELEASE_MS
            self._duck_db = min(target, self._duck_db + step)

    def _update_dim(self, now: int) -> None:
        """Attenuazione della musica in pausa: rampa lineare verso il target."""
        last = self._dim_last if self._dim_last is not None else now
        dt = max(0, now - last)
        self._dim_last = now
        target = self._dim_target
        if self._dim_db == target:
            return
        step = dt * PAUSE_DIM_DB_PER_MS
        if self._dim_db > target:
            self._dim_db = max(target, self._dim_db - step)
        else:
            self._dim_db = min(target, self._dim_db + step)

    def update(self, now: int | None = None) -> None:
        """Da chiamare una volta per frame: fade, ducking e voci finite.

        In pausa piena non fa niente; nella pausa con la musica attenuata
        (`pause(music_db=...)`) avanzano solo l'attenuazione e i fade dei
        deck (il ducking resta congelato come le voci): un crossfade di
        bioma o uno stop_music in corso all'apertura della pausa finisce,
        invece di lasciare due brani sovrapposti per tutta la pausa.
        """
        now = self.clock() if now is None else now
        if self._paused:
            if self._pause_dim:
                self._update_fades(now, duck=False)
                self._update_dim(now)
                self._apply_music_volume()
            return
        self._update_fades(now)
        self._update_dim(now)
        self._prune(now)
        self._apply_music_volume()

    # ── controllo globale ──

    def pause(self, music_db: float | None = None) -> None:
        """Sospende gli effetti (menu di pausa); i fade e il ducking si fermano.

        Con `music_db` (dB, <= 0) la musica non si ferma: continua
        attenuata di `music_db` (rampa di ~250 ms) e torna piena con
        `resume()`. Senza, si sospende tutto, musica compresa.
        """
        if self._paused:
            return
        now = self.clock()
        self._paused = True
        self._paused_at = now
        if music_db is None:
            self._pause_dim = False
            self.backend.pause_all()
        else:
            self._pause_dim = True
            self._dim_last = now
            self._dim_target = min(0.0, float(music_db))
            for c in range(NUM_CHANNELS):
                if c not in MUSIC_DECKS:
                    self.backend.channel(c).pause()

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def music_dim_db(self) -> float:
        """Attenuazione attuale della musica per la pausa (0 = piena)."""
        return self._dim_db

    def resume(self) -> None:
        if not self._paused:
            return
        now = self.clock()
        self._dim_target = 0.0
        self._dim_last = now
        self._pause_dim = False
        delta = now - self._paused_at
        # le voci in pausa non avanzano: si sposta la loro fine prevista
        # (non quelle partite durante la pausa, cioe' i suoni d'interfaccia,
        # e non i loop, che finiscono solo con stop)
        for v in self._voices:
            if v.start <= self._paused_at and v.end != LOOP_END:
                v.start += delta
                v.end += delta
        self._duck_until += delta
        self._last_update = now
        self._paused = False
        self.backend.resume_all()

    def stop_all(self) -> None:
        self.backend.stop_all()
        self._voices.clear()
        self._decks.clear()
        self._music_track = None
        self._music_group = None
