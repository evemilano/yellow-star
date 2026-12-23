"""AI Lab: stato del genoma (best_genome_meta.json) e azioni sull'AI.

Voci: PLAY CO-OP WITH AI (disattivata senza genoma compatibile), WATCH AI
PLAY (demo senza training: il genoma, o la politica a soglie se manca),
TRAIN FAST (PPO senza video, con conferma; disattivata senza numpy), TRAIN
WATCH (NEAT visuale, con conferma), OPEN DASHBOARD (dashboard/index.html nel browser), HOW IT WORKS.
"""

import glob
import json
import os
from pathlib import Path

from src import strings as S
from src.scenes.common import MenuScene, confirm, genome_status
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import Button, Menu


def read_meta():
    """Sidecar del record (dict) o None se manca o non e' leggibile."""
    from src import neat_trainer
    try:
        with open(neat_trainer.BEST_GENOME_META_PATH, encoding="utf-8") as f:
            meta = json.load(f)
        return meta if isinstance(meta, dict) else None
    except (OSError, ValueError):
        return None


def count_sessions():
    from src import human_recorder
    try:
        return len(glob.glob(os.path.join(human_recorder.SESSIONS_DIR, "*.pkl")))
    except OSError:
        return 0


def dashboard_path():
    from src.paths import user_path
    return user_path("dashboard", "index.html")


class AiLabScene(MenuScene):
    title = S.AILAB_TITLE

    def __init__(self, app):
        super().__init__(app)
        self.refresh()
        self.form = Menu(self._items(), L.cell_rect(3, 8, 30, 12), focus=1)

    def refresh(self):
        self.ok, self.reason = genome_status()
        self.meta = read_meta() if self.ok else None
        self.sessions = count_sessions()

    def _items(self):
        from src import ppo_trainer
        D = S.AILAB_DESC
        return [
            Button(S.AILAB_PLAY_COOP, "coop", enabled=self.ok, reason=self.reason, desc=D["coop"]),
            Button(S.AILAB_WATCH, "watch", desc=D["watch"]),
            Button(S.AILAB_TRAIN_FAST, "train_fast", enabled=ppo_trainer.available(),
                   reason=S.AILAB_NO_NUMPY, desc=D["train_fast"]),
            Button(S.AILAB_TRAIN_WATCH, "train_watch", desc=D["train_watch"]),
            Button(S.AILAB_DASHBOARD, "dashboard", desc=D["dashboard"]),
            Button(S.AILAB_HOW, "how", desc=D["how"]),
        ]

    def resume(self):
        self.refresh()
        self.form.set_items(self._items())

    def on_result(self, result):
        kind, key = result
        if kind != "activate":
            return
        app = self.app
        if key == "coop":
            from src.scenes.gameplay import GameScene
            app.scenes.push(GameScene(app, coop=True,
                                      difficulty=app.settings.get("endless", "difficulty")))
        elif key == "watch":
            from src.scenes.gameplay import WatchScene
            app.scenes.push(WatchScene(app))
        elif key == "train_fast":
            confirm(app, S.TRAIN_CONFIRM_TITLE, S.TRAIN_CONFIRM_MESSAGE,
                    lambda: self._train(True))
        elif key == "train_watch":
            confirm(app, S.TRAIN_WATCH_CONFIRM_TITLE, S.TRAIN_WATCH_CONFIRM_MESSAGE,
                    lambda: self._train(False))
        elif key == "dashboard":
            self.open_dashboard()
        elif key == "how":
            from src.scenes.info import HowItWorksScene
            app.scenes.push(HowItWorksScene(app))

    def _train(self, headless):
        from src.scenes.training import TrainingScene
        self.app.scenes.push(TrainingScene(self.app, headless=headless))

    def open_dashboard(self):
        path = dashboard_path()
        if not os.path.isfile(path):
            self.app.toast(S.AILAB_DASHBOARD_MISSING, theme.BAD)
            return
        if getattr(self.app, "allow_browser", True):
            import webbrowser
            try:
                webbrowser.open(Path(path).as_uri())
            except Exception:   # nessun browser: solo il messaggio
                pass
        self.app.toast(S.AILAB_DASHBOARD_OPENED, theme.GOOD)

    def _status_rows(self):
        meta = self.meta or {}
        stats = meta.get("validation_stats") or {}
        rows = [(S.AILAB_GENOME,
                 S.AILAB_GENOME_OK if self.ok else
                 (S.AILAB_GENOME_BAD if self.reason == S.COOP_BAD_GENOME else S.AILAB_NO_GENOME),
                 theme.GOOD if self.ok else theme.WARN)]
        if meta:
            rows.append((S.AILAB_RECORD, T.thousands(meta.get("validation_mean", 0)), theme.ACCENT))
            gen = meta.get("generation")
            label = S.AILAB_ITERATION if meta.get("method") == "ppo" else S.AILAB_GENERATION
            rows.append((label, str(gen) if gen is not None else "-", theme.TEXT))
            if stats:
                rows.append((S.AILAB_AVG_SCORE, T.thousands(stats.get("score", 0)), theme.TEXT))
                from settings import FPS
                rows.append((S.AILAB_AVG_TIME, f"{stats.get('frame_count', 0) / FPS:.0f} s",
                             theme.TEXT))
            saved = str(meta.get("saved_at", "-")).replace("T", " ")[:16]
            rows.append((S.AILAB_SAVED, saved, theme.MUTED))
        rows.append((S.AILAB_SESSIONS, str(self.sessions), theme.TEXT))
        return rows

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        menu_panel = self.form.rect.inflate(L.g(2), L.g(2))
        theme.panel(surface, menu_panel)
        self.form.draw(surface)
        panel = L.cell_rect(36, 7, 41, 16)
        theme.panel(surface, panel, accent=theme.GOOD)
        T.draw(surface, (panel.x + L.g(1), panel.y + L.g(1)), S.AILAB_STATUS, theme.ACCENT)
        y = panel.y + L.g(3)
        for label, value, color in self._status_rows():
            T.draw(surface, (panel.x + L.g(2), y), label, theme.MUTED)
            T.draw(surface, (panel.right - L.g(2), y), value, color, align="right")
            y += L.g(1) + 5
        if not self.ok:
            T.draw_wrapped(surface, (panel.x + L.g(2), panel.bottom - L.g(3), panel.width - L.g(4)),
                           S.AILAB_BASELINE, theme.DIM)
        self.draw_description(surface, L.g(26))
        self.draw_footer(surface)
