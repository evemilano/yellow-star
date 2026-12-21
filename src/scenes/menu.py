"""Main Menu: Campaign (in arrivo), Endless, AI Lab, Leaderboards, Options,
How to Play, Credits, Quit (con conferma)."""

from src import strings as S
from src.scenes.common import MenuScene, confirm
from src.ui import layout as L
from src.ui.widgets import Button, Menu


class MainMenuScene(MenuScene):
    music = "menu"

    ITEMS = (
        ("campaign", S.MENU_CAMPAIGN),
        ("endless", S.MENU_ENDLESS),
        ("ai_lab", S.MENU_AI_LAB),
        ("leaderboards", S.MENU_LEADERBOARDS),
        ("options", S.MENU_OPTIONS),
        ("how_to_play", S.MENU_HOW_TO_PLAY),
        ("credits", S.MENU_CREDITS),
        ("quit", S.MENU_QUIT),
    )

    def __init__(self, app):
        super().__init__(app)
        items = []
        for key, label in self.ITEMS:
            enabled = key != "campaign"
            items.append(Button(label, key, enabled=enabled,
                                reason=None if enabled else S.CAMPAIGN_REASON,
                                desc=S.MENU_DESC[key]))
        self.form = Menu(items, L.centered(30, 2 * len(items), row=12), focus=1)

    def on_back(self):
        confirm(self.app, S.QUIT_TITLE, S.QUIT_MESSAGE, self.app.quit)

    def on_result(self, result):
        kind, key = result
        if kind != "activate":
            return
        app = self.app
        if key == "endless":
            from src.scenes.endless import EndlessSetupScene
            app.scenes.push(EndlessSetupScene(app))
        elif key == "ai_lab":
            from src.scenes.ai_lab import AiLabScene
            app.scenes.push(AiLabScene(app))
        elif key == "leaderboards":
            from src.scenes.leaderboards import LeaderboardsScene
            app.scenes.push(LeaderboardsScene(app))
        elif key == "options":
            from src.scenes.options import OptionsScene
            app.scenes.push(OptionsScene(app))
        elif key == "how_to_play":
            from src.scenes.info import HowToPlayScene
            app.scenes.push(HowToPlayScene(app))
        elif key == "credits":
            from src.scenes.info import CreditsScene
            app.scenes.push(CreditsScene(app))
        elif key == "quit":
            self.on_back()

    def draw(self, surface):
        self.draw_background(surface)
        self.app.backdrop.draw_logo(surface, L.g(6))
        self.form.draw(surface)
        self.draw_description(surface, self.form.rect.bottom + L.g(2))
        self.draw_footer(surface)
