"""Percorsi di risorse e dati utente, da sorgente e da eseguibile PyInstaller.

- `resource_path(*parti)`: file in sola lettura distribuiti col gioco (asset,
  dashboard/index.html, ai/neat_config.txt, genoma di partenza). Da sorgente
  e' la root del repo, da eseguibile congelato la cartella di estrazione
  (`sys._MEIPASS`).
- `user_path(*parti)`: dati scrivibili (scores.json, checkpoint, genoma
  allenato, sessioni umane, storico e dati della dashboard, log). Da sorgente
  e' la root del repo, quindi il comportamento e' identico a prima; da
  eseguibile congelato `%LOCALAPPDATA%\\YellowStar`. La variabile d'ambiente
  `YELLOWSTAR_HOME` lo sostituisce in entrambi i casi.

Le funzioni non creano cartelle: chi scrive usa `ensure_parent(path)` (o
`os.makedirs`) al momento della scrittura, mai all'import.
"""

import os
import shutil
import sys

# Root del repo: src/paths.py -> src -> root
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_DIR_NAME = "YellowStar"
HOME_ENV_VAR = "YELLOWSTAR_HOME"


def is_frozen() -> bool:
    """True se il gioco gira da eseguibile PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def resource_root() -> str:
    """Cartella delle risorse in sola lettura."""
    if is_frozen():
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return _REPO_ROOT


def user_root() -> str:
    """Cartella dei dati scrivibili (non viene creata qui)."""
    override = os.environ.get(HOME_ENV_VAR)
    if override:
        return os.path.abspath(override)
    if is_frozen():
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, APP_DIR_NAME)
    return _REPO_ROOT


def resource_path(*parts: str) -> str:
    """Percorso di una risorsa in sola lettura."""
    return os.path.join(resource_root(), *parts)


def user_path(*parts: str) -> str:
    """Percorso di un file o di una cartella di dati scrivibili."""
    return os.path.join(user_root(), *parts)


def ensure_parent(path: str) -> str:
    """Crea la cartella padre di `path` se manca e ritorna `path`."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return path


# File distribuiti come risorse che, da eseguibile, servono anche nella
# cartella utente: (parti del percorso, sovrascrivi se diverso).
# index.html e' codice statico della dashboard e va tenuto aggiornato; il
# genoma e il suo sidecar sono solo il punto di partenza e non si toccano piu'
# una volta copiati (il training li riscrive).
_SEEDED_FILES = (
    (("dashboard", "index.html"), True),
    (("ai", "best_genome.pkl"), False),
    (("ai", "best_genome_meta.json"), False),
)


def seed_user_data() -> list[str]:
    """Copia nella cartella utente le risorse che il gioco legge da li'.

    Serve solo quando risorse e dati utente stanno in cartelle diverse
    (eseguibile congelato o `YELLOWSTAR_HOME`): da sorgente senza override le
    due cartelle coincidono e non fa niente. Ritorna i file copiati; gli
    errori di copia vengono ignorati (il gioco parte comunque).
    """
    copied = []
    if os.path.normcase(resource_root()) == os.path.normcase(user_root()):
        return copied
    for parts, overwrite in _SEEDED_FILES:
        src = resource_path(*parts)
        dst = user_path(*parts)
        if not os.path.isfile(src):
            continue
        try:
            if os.path.exists(dst):
                if not overwrite:
                    continue
                with open(src, "rb") as a, open(dst, "rb") as b:
                    if a.read() == b.read():
                        continue
            ensure_parent(dst)
            tmp = dst + ".tmp"
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
            copied.append(dst)
        except OSError:
            continue
    return copied
