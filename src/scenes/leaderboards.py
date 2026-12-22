"""Leaderboards: classifiche locali con schede per modalita' e difficolta'.

Sinistra/destra (o LB/RB) cambiano difficolta', su/giu' la modalita'
(Solo, Co-op, Campaign); click sulle schede. La campagna ha le tabelle
`campaign:<difficolta'>:solo`.
"""

from src import input as inp
from src import scores
from src import strings as S
from src.scenes.common import MenuScene, arrows_glyph, back_glyph
from src.scenes.results import draw_score_table
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import Tabs, feedback

MODES = ("solo", "coop", "campaign")
DIFFICULTIES = ("easy", "normal", "hard")


class LeaderboardsScene(MenuScene):
    title = S.MENU_LEADERBOARDS

    def __init__(self, app):
        super().__init__(app)
        players = app.settings.get("endless", "players")
        diff = app.settings.get("endless", "difficulty")
        self.mode_tabs = Tabs([S.MODE_LABELS[m] for m in MODES],
                              MODES.index(players) if players in MODES else 0, key="mode")
        self.diff_tabs = Tabs([S.DIFFICULTY_LABELS[d] for d in DIFFICULTIES],
                              DIFFICULTIES.index(diff) if diff in DIFFICULTIES else 1,
                              key="difficulty")
        self.mode_tabs.rect = L.cell_rect(20, 6, 40, 2)
        self.diff_tabs.rect = L.cell_rect(20, 9, 40, 2)
        self._load()

    @property
    def table(self):
        mode = MODES[self.mode_tabs.index]
        if mode == "campaign":
            return scores.table_key("campaign", DIFFICULTIES[self.diff_tabs.index], "solo")
        return scores.table_key("endless", DIFFICULTIES[self.diff_tabs.index], mode)

    def _load(self):
        self.rows = scores.load_scores(self.table)

    def handle(self, action):
        if action == inp.UI_BACK:
            self.on_back()
            return
        changed = None
        if action in (inp.UI_LEFT, inp.UI_RIGHT, inp.UI_PREV, inp.UI_NEXT):
            changed = self.diff_tabs.handle(action)
        elif action in (inp.UI_UP, inp.UI_DOWN):
            changed = self.mode_tabs.handle(inp.UI_LEFT if action == inp.UI_UP else inp.UI_RIGHT)
        elif isinstance(action, inp.UIEvent) and action.kind == inp.CLICK:
            changed = self.mode_tabs.handle(action) or self.diff_tabs.handle(action)
        if feedback(changed):
            self._load()

    def hints(self):
        return [(arrows_glyph(self.app), S.TABS), (back_glyph(self.app), S.BACK)]

    def _draw_tabs(self, surface, tabs):
        w = sum(T.width(lab) + L.g(3) for lab in tabs.labels) - L.g(1)
        tabs.rect.x = L.W // 2 - w // 2
        tabs.draw(surface, tabs.rect, True)

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        self._draw_tabs(surface, self.mode_tabs)
        self._draw_tabs(surface, self.diff_tabs)
        draw_score_table(surface, L.centered(40, 24, row=12), self.rows)
        T.draw(surface, (L.W // 2, L.g(37) + 4), S.LEADERBOARDS_HELP, theme.DIM, align="center")
        self.draw_footer(surface)
