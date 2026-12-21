"""Endless Setup: giocatori (Solo | Co-op with AI) e difficolta', poi START.

La coop e' disattivata, con il motivo, se manca un genoma allenato e
compatibile. La difficolta' e' salvata nelle impostazioni e passata a Game,
che la passa al World solo se il parametro esiste (TODO M3: il director
dell'endless con Easy/Normal/Hard a tabella); fino ad allora si gioca con
le regole Normal e lo dice una nota.
"""

from src import strings as S
from src.scenes.common import MenuScene, genome_status
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import Button, Choice, Form, Label


class EndlessSetupScene(MenuScene):
    title = S.SETUP_TITLE

    def __init__(self, app):
        super().__init__(app)
        st = app.settings
        ok, reason = genome_status()
        self.coop_ok = ok
        self.coop_reason = reason
        if not ok and st.get("endless", "players") == "coop":
            st.set("endless", "players", "solo")
        players = Choice(S.SETUP_PLAYERS, "players",
                         [("solo", S.SETUP_SOLO, True, None),
                          ("coop", S.SETUP_COOP, ok, reason)],
                         lambda: st.get("endless", "players"),
                         lambda v: st.set("endless", "players", v))
        difficulty = Choice(S.SETUP_DIFFICULTY, "difficulty",
                            [(d, S.DIFFICULTY_LABELS[d]) for d in ("easy", "normal", "hard")],
                            lambda: st.get("endless", "difficulty"),
                            lambda v: st.set("endless", "difficulty", v),
                            desc=self._difficulty_note())
        start = Button(S.SETUP_START, "start")
        self.form = Form([players, difficulty, Label(""), start],
                         L.centered(56, 8, row=13), focus=3)
        self.form.rect.y = L.g(13)
        self.form.layout()

    @staticmethod
    def _difficulty_note():
        from src.game import _world_accepts
        return None if _world_accepts("difficulty") else S.SETUP_DIFFICULTY_NOTE

    def describe(self):
        item = self.form.focused
        if item is not None and item.key == "players":
            coop = self.app.settings.get("endless", "players") == "coop"
            return (S.SETUP_COOP_DESC if coop else S.SETUP_SOLO_DESC), theme.FOCUS
        return super().describe()

    def on_result(self, result):
        kind, key = result
        if kind == "changed":
            self.app.save_settings()
        elif kind == "activate" and key == "start":
            self.app.save_settings()
            from src.scenes.gameplay import GameScene
            st = self.app.settings
            self.app.scenes.push(GameScene(
                self.app, coop=st.get("endless", "players") == "coop" and self.coop_ok,
                difficulty=st.get("endless", "difficulty")))

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        r = self.form.rect.inflate(L.g(4), L.g(4))
        theme.panel(surface, r, accent=theme.FOCUS)
        self.form.draw(surface)
        self.draw_description(surface, r.bottom + L.g(2))
        if not self.coop_ok:
            T.draw(surface, (L.W // 2, r.bottom + L.g(4)), self.coop_reason, theme.DIM,
                   align="center")
        self.draw_footer(surface)
