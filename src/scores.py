"""Classifiche locali (scores.json, schema v2) per modalita', difficolta' e giocatori.

Schema v2:

    {"version": 2,
     "tables": {"endless:normal:solo": [{"name": ..., "score": ...}, ...],
                "endless:normal:coop": [...], ...}}

Chiave di tabella: `table_key(modalita', difficolta', giocatori)`. Ogni
tabella tiene le MAX_SCORES voci migliori.

Migrazione: un scores.json v1 (una lista di voci, fino a M1 committata nel
repo) viene copiato una volta in scores_v1.json e convertito nella tabella
`endless:normal:solo`. Il file sta in `user_path` (da sorgente la root del
repo, ignorato da git; da eseguibile %LOCALAPPDATA%\\YellowStar).

Scrittura atomica (temporaneo + os.replace); un file non leggibile come JSON
viene rinominato in scores.json.bak prima di salvare.
"""

import json
import os
import shutil

from src.paths import ensure_parent, user_path

SCORES_FILE = user_path("scores.json")
SCORES_V1_BACKUP = user_path("scores_v1.json")
SCHEMA_VERSION = 2
MAX_SCORES = 10
DEFAULT_TABLE = "endless:normal:solo"


def table_key(mode="endless", difficulty="normal", players="solo"):
    """Chiave di una tabella: 'modalita:difficolta:giocatori'."""
    return f"{mode}:{difficulty}:{players}"


def _is_valid_entry(entry) -> bool:
    """Voce di classifica valida: dict con name stringa e score intero."""
    if not isinstance(entry, dict):
        return False
    score = entry.get("score")
    return (isinstance(entry.get("name"), str)
            and isinstance(score, int) and not isinstance(score, bool))


def _clean(entries):
    valid = [{"name": s["name"], "score": s["score"]} for s in entries if _is_valid_entry(s)]
    valid.sort(key=lambda s: s["score"], reverse=True)
    return valid[:MAX_SCORES]


def _read_file():
    """Legge scores.json. Ritorna (dati v2, file corrotto, era v1).

    File mancante, illeggibile o vuoto: (vuoto, False, False). JSON non
    valido, encoding diverso o struttura sconosciuta: (vuoto, True, False).
    """
    empty = {"version": SCHEMA_VERSION, "tables": {}}
    try:
        with open(SCORES_FILE, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return empty, False, False
    except ValueError:  # UnicodeDecodeError: file non in UTF-8
        return empty, True, False
    if not text.strip():
        return empty, False, False
    try:
        data = json.loads(text)
    except ValueError:  # JSONDecodeError (es. marcatori di un conflitto di merge)
        return empty, True, False
    if isinstance(data, list):
        # v1: una sola classifica, quella dell'endless single player
        return {"version": SCHEMA_VERSION, "tables": {DEFAULT_TABLE: _clean(data)}}, False, True
    if (isinstance(data, dict) and data.get("version") == SCHEMA_VERSION
            and isinstance(data.get("tables"), dict)):
        tables = {k: _clean(v) for k, v in data["tables"].items()
                  if isinstance(k, str) and isinstance(v, list)}
        return {"version": SCHEMA_VERSION, "tables": tables}, False, False
    return empty, True, False


def _write(data) -> bool:
    tmp = SCORES_FILE + ".tmp"
    try:
        ensure_parent(SCORES_FILE)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, SCORES_FILE)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    return True


def migrate() -> bool:
    """Converte uno scores.json v1 nello schema v2 (copia in scores_v1.json).

    Ritorna True se ha migrato. Idempotente: un file gia' v2 non si tocca.
    """
    data, corrupted, was_v1 = _read_file()
    if not was_v1 or corrupted:
        return False
    try:
        if not os.path.exists(SCORES_V1_BACKUP):
            shutil.copyfile(SCORES_FILE, SCORES_V1_BACKUP)
    except OSError:
        return False  # senza copia di sicurezza non si riscrive l'originale
    return _write(data)


def load_scores(table: str = DEFAULT_TABLE) -> list[dict]:
    """Classifica di una tabella, ordinata per punteggio decrescente.

    Con file mancante, vuoto, non valido o con struttura inattesa ritorna
    una classifica vuota (o le sole voci valide): non solleva eccezioni.
    """
    data, _corrupted, _v1 = _read_file()
    return list(data["tables"].get(table, []))


def save_score(name: str, score: int, table: str = DEFAULT_TABLE) -> int:
    """Salva un punteggio in una tabella e ritorna la posizione (0-based).

    Ritorna -1 se il punteggio non rientra nella top 10 o se il file non
    si può scrivere. Un file v1 viene prima migrato (con la copia
    scores_v1.json); uno corrotto (es. conflitto di merge) viene rinominato
    in scores.json.bak, così non viene sovrascritto.
    """
    data, corrupted, was_v1 = _read_file()
    if corrupted:
        try:
            os.replace(SCORES_FILE, SCORES_FILE + ".bak")
        except OSError:
            return -1  # meglio non salvare che perdere il file originale
    elif was_v1:
        if not migrate():
            return -1
    entry = {"name": name, "score": score}
    entries = data["tables"].get(table, [])
    entries.append(entry)
    entries.sort(key=lambda s: s["score"], reverse=True)
    entries = entries[:MAX_SCORES]
    data["tables"][table] = entries
    if not _write(data):
        return -1
    # Posizione per identità: una voce uguale (stesso nome e score) già in
    # classifica non deve far risultare in top 10 una voce esclusa
    return next((i for i, s in enumerate(entries) if s is entry), -1)


def qualifies(score: int, table: str = DEFAULT_TABLE) -> bool:
    """True se `score` (> 0) entrerebbe nella top MAX_SCORES della tabella."""
    if score <= 0:
        return False
    entries = load_scores(table)
    return len(entries) < MAX_SCORES or score > entries[-1]["score"]


def count_scores() -> int:
    """Voci salvate in tutte le tabelle."""
    data, _corrupted, _v1 = _read_file()
    return sum(len(v) for v in data["tables"].values())


def clear_scores() -> bool:
    """Cancella tutte le classifiche (Options > Data, con conferma).

    Scrive un file v2 vuoto (atomico); un file corrotto viene prima
    rinominato in scores.json.bak come in save_score.
    """
    _data, corrupted, _v1 = _read_file()
    if corrupted:
        try:
            os.replace(SCORES_FILE, SCORES_FILE + ".bak")
        except OSError:
            return False
    return _write({"version": SCHEMA_VERSION, "tables": {}})
