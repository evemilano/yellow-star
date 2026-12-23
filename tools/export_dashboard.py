"""Esporta la dashboard del training come sito statico (GitHub Pages).

Legge lo storico versionato (`ai/training_history.jsonl`) e scrive in una
cartella la pagina con i suoi dati: `index.html`, `data.js` e un `live.js` che
segna il training fermo all'ultima riga dello storico. Non tocca `dashboard/`
ne' `ai/`.

    venv/Scripts/python.exe tools/export_dashboard.py [--out build/pages]
"""

import argparse
import os
import shutil
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import ROOT, init_headless  # noqa: E402


def export(out_dir, history_path=None):
    """Scrive il sito in `out_dir`; ritorna il numero di righe dello storico."""
    init_headless()
    from src.ppo_trainer import PpoTrainer
    from src.training_dashboard import TrainingDashboard, _write_js
    history_path = history_path or os.path.join(ROOT, "ai", "training_history.jsonl")
    trainer = PpoTrainer()
    dash = TrainingDashboard(trainer._dashboard_static(trainer.config), history_path, out_dir)
    if not dash.history:
        raise SystemExit(f"storico vuoto o assente: {history_path}")
    dash.publish()
    last = dash.history[-1]
    stopped = int(last["ts"] * 1000)
    _write_js(dash.live_path, "YS_LIVE", {
        "phase": "fermo", "done": 0, "total": 0, "gen": last["gen"] + 1,
        "session_start": None, "gen_start": stopped, "updated": stopped,
        "session": last.get("session"), "data_stamp": dash.stamp})
    shutil.copyfile(os.path.join(ROOT, "dashboard", "index.html"), dash.index_path)
    return len(dash.history)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "pages"))
    args = ap.parse_args()
    n = export(os.path.abspath(args.out))
    print(f"{n} iterazioni esportate in {args.out}")


if __name__ == "__main__":
    main()
