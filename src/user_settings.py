"""Impostazioni dell'utente (settings.json in user_path), versionate.

Schema (versione SETTINGS_VERSION):

    {"version": 1,
     "audio": {"master": 0.8, "music": 0.7, "sfx": 0.9},
     "video": {"fullscreen": false, "scale": 0, "vsync": true,
               "screen_shake": true, "reduced_flashes": false,
               "high_contrast": false, "bloom": true},
     "controls": {"keys": {azione: [codici]}, "pad": {azione: [pulsanti]}},
     "gameplay": {"record_sessions": true},
     "endless": {"players": "solo", "difficulty": "normal"},
     "profile": {"last_name": ""}}

Default tolleranti: un file mancante, illeggibile, di un'altra versione o
con valori del tipo sbagliato non solleva eccezioni; ogni valore non valido
torna al default (numeri limitati al loro intervallo). Scrittura atomica
(temporaneo + os.replace); un file non leggibile come JSON viene rinominato
in settings.json.bak prima di salvare, cosi' non si perde.

`scale` e' la scala intera della finestra (0 = automatica, scelta da SDL).
I controlli vuoti valgono come mappatura di default (src/input.py).
"""

import copy
import json
import os

from src.paths import ensure_parent, user_path

SETTINGS_FILE = user_path("settings.json")
SETTINGS_VERSION = 1

DIFFICULTIES = ("easy", "normal", "hard")
PLAYERS = ("solo", "coop")
SCALES = (0, 1, 2, 3, 4)

DEFAULTS = {
    "audio": {"master": 0.8, "music": 0.7, "sfx": 0.9},
    "video": {"fullscreen": False, "scale": 0, "vsync": True,
              "screen_shake": True, "reduced_flashes": False,
              "high_contrast": False, "bloom": True},
    "controls": {"keys": {}, "pad": {}},
    "gameplay": {"record_sessions": True},
    "endless": {"players": "solo", "difficulty": "normal"},
    "profile": {"last_name": ""},
}

# Valori ammessi per le voci a scelta (le altre si validano sul tipo del default)
_CHOICES = {
    ("endless", "players"): PLAYERS,
    ("endless", "difficulty"): DIFFICULTIES,
    ("video", "scale"): SCALES,
}
NAME_MAX_LEN = 10


def _valid(section, key, value, default):
    """Valore validato (o il default) per una voce dello schema."""
    choices = _CHOICES.get((section, key))
    if choices is not None:
        return value if value in choices and type(value) is type(default) else default
    if isinstance(default, bool):
        return value if isinstance(value, bool) else default
    if isinstance(default, float):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return max(0.0, min(1.0, float(value)))
        return default
    if isinstance(default, str):
        if isinstance(value, str):
            return value[:NAME_MAX_LEN] if key == "last_name" else value
        return default
    if isinstance(default, dict):
        return copy.deepcopy(value) if isinstance(value, dict) else copy.deepcopy(default)
    return default


def normalize(data):
    """Schema completo e valido a partire da dati qualsiasi."""
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict) or data.get("version") != SETTINGS_VERSION:
        return out
    for section, values in DEFAULTS.items():
        given = data.get(section)
        if not isinstance(given, dict):
            continue
        for key, default in values.items():
            if key in given:
                out[section][key] = _valid(section, key, given[key], default)
    return out


class Settings:
    """Impostazioni in memoria con lettura/scrittura di settings.json.

    `path=None` usa SETTINGS_FILE; `persist=False` non scrive mai (test,
    screenshot).
    """

    def __init__(self, data=None, path=None, persist=True):
        self.path = path or SETTINGS_FILE
        self.persist = persist
        self.data = normalize(dict(data, version=SETTINGS_VERSION) if data else None)
        self._corrupted = False

    @classmethod
    def load(cls, path=None, persist=True):
        s = cls(path=path, persist=persist)
        try:
            with open(s.path, "r", encoding="utf-8") as f:
                text = f.read()
        except OSError:
            return s
        except ValueError:
            s._corrupted = True
            return s
        if not text.strip():
            return s
        try:
            raw = json.loads(text)
        except ValueError:
            s._corrupted = True
            return s
        s.data = normalize(raw)
        return s

    def get(self, section, key):
        return self.data[section][key]

    def set(self, section, key, value):
        """Imposta una voce (validata) e ritorna il valore memorizzato."""
        default = DEFAULTS[section][key]
        self.data[section][key] = _valid(section, key, value, default)
        return self.data[section][key]

    def reset_section(self, section):
        self.data[section] = copy.deepcopy(DEFAULTS[section])

    def to_json(self):
        return dict(self.data, version=SETTINGS_VERSION)

    def save(self):
        """Scrittura atomica; ritorna False se il file non si puo' scrivere."""
        if not self.persist:
            return True
        path = self.path
        if self._corrupted:
            try:
                os.replace(path, path + ".bak")
            except OSError:
                pass
            self._corrupted = False
        tmp = path + ".tmp"
        try:
            ensure_parent(path)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.to_json(), f, indent=1)
            os.replace(tmp, path)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False
        return True
