"""Salvataggio della campagna (save.json in user_path), versionato e tollerante.

Schema (versione SAVE_VERSION):

    {"version": 1,
     "unlocked": 3,                              # stage selezionabili (1..7)
     "best": {"normal": {"1": 41200, "2": 18800}, "easy": {...}},
     "cleared": {"normal": false, ...},          # campagna finita
     "settings": {"difficulty": "normal"}}

Gli stage si sbloccano finendo quello prima (con qualsiasi difficolta');
`best` tiene il miglior punteggio di fine stage per difficolta'. Un file
mancante, illeggibile, di un'altra versione o con valori sbagliati non
solleva eccezioni: ogni valore non valido torna al default. Scrittura
atomica (temporaneo + os.replace); un file non leggibile come JSON viene
rinominato in save.json.bak prima di salvare, cosi' non si perde.
"""

import copy
import json
import os

from src.paths import ensure_parent, user_path

SAVE_FILE = user_path("save.json")
SAVE_VERSION = 1
STAGE_COUNT = 7
DIFFICULTIES = ("easy", "normal", "hard")

DEFAULTS = {
    "version": SAVE_VERSION,
    "unlocked": 1,
    "best": {},
    "cleared": {},
    "settings": {"difficulty": "normal"},
}


def _int(value, lo, hi, default):
    if isinstance(value, int) and not isinstance(value, bool):
        return max(lo, min(hi, value))
    return default


def normalize(data):
    """Schema completo e valido a partire da dati qualsiasi."""
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict) or data.get("version") != SAVE_VERSION:
        return out
    out["unlocked"] = _int(data.get("unlocked"), 1, STAGE_COUNT, 1)
    best = data.get("best")
    if isinstance(best, dict):
        for diff, table in best.items():
            if diff not in DIFFICULTIES or not isinstance(table, dict):
                continue
            clean = {}
            for stage, score in table.items():
                try:
                    n = int(stage)
                except (TypeError, ValueError):
                    continue
                if 1 <= n <= STAGE_COUNT and isinstance(score, int) \
                        and not isinstance(score, bool) and score >= 0:
                    clean[str(n)] = score
            out["best"][diff] = clean
    cleared = data.get("cleared")
    if isinstance(cleared, dict):
        out["cleared"] = {d: bool(v) for d, v in cleared.items()
                          if d in DIFFICULTIES and isinstance(v, bool)}
    settings = data.get("settings")
    if isinstance(settings, dict) and settings.get("difficulty") in DIFFICULTIES:
        out["settings"]["difficulty"] = settings["difficulty"]
    return out


def _read(path):
    """(dati normalizzati, file corrotto)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return normalize(None), False
    except ValueError:      # non UTF-8
        return normalize(None), True
    if not text.strip():
        return normalize(None), False
    try:
        data = json.loads(text)
    except ValueError:
        return normalize(None), True
    if not isinstance(data, dict):
        return normalize(None), True
    return normalize(data), False


class CampaignSave:
    """Stage sbloccati, migliori punteggi e impostazioni della campagna."""

    def __init__(self, data=None, path=None, persist=True):
        self.path = path or SAVE_FILE
        self.data = normalize(data) if data is not None else normalize(None)
        self.persist = persist
        self._corrupted = False

    @classmethod
    def load(cls, path=None, persist=True):
        path = path or SAVE_FILE
        data, corrupted = _read(path)
        save = cls(path=path, persist=persist)
        save.data = data
        save._corrupted = corrupted
        return save

    def save(self) -> bool:
        """Scrittura atomica; ritorna False se il file non si puo' scrivere."""
        if not self.persist:
            return True
        path = self.path
        if self._corrupted:
            try:
                os.replace(path, path + ".bak")
            except OSError:
                return False
            self._corrupted = False
        tmp = path + ".tmp"
        try:
            ensure_parent(path)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False
        return True

    # ── lettura ──

    @property
    def unlocked(self):
        return self.data["unlocked"]

    def is_unlocked(self, stage):
        return 1 <= stage <= self.unlocked

    def best(self, difficulty, stage):
        return self.data["best"].get(difficulty, {}).get(str(stage), 0)

    def cleared(self, difficulty):
        return self.data["cleared"].get(difficulty, False)

    @property
    def difficulty(self):
        return self.data["settings"]["difficulty"]

    # ── scrittura (in memoria: poi save()) ──

    def set_difficulty(self, difficulty):
        if difficulty in DIFFICULTIES:
            self.data["settings"]["difficulty"] = difficulty

    def record_stage(self, difficulty, stage, score):
        """Stage finito: sblocca il successivo e aggiorna il record.

        Ritorna True se `score` e' un nuovo record dello stage.
        """
        if difficulty not in DIFFICULTIES or not 1 <= stage <= STAGE_COUNT:
            return False
        self.data["unlocked"] = max(self.unlocked, min(STAGE_COUNT, stage + 1))
        table = self.data["best"].setdefault(difficulty, {})
        if score > table.get(str(stage), 0):
            table[str(stage)] = int(score)
            return True
        return False

    def mark_cleared(self, difficulty):
        if difficulty in DIFFICULTIES:
            self.data["cleared"][difficulty] = True
