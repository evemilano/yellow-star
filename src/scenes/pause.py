"""Pausa: Resume, Restart, Options, How to Play, Quit to Menu (con conferma).

Trasparente sopra la partita (mondo fermo: Game.set_paused). PAUSE o
indietro riprendono; Restart e Quit chiedono conferma. Options e How to Play
si aprono sopra la pausa, con la partita velata sotto.
"""

from src import input as inp
from src import strings as S
from src.scenes.common import MenuScene, confirm
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import Button, Menu


class PauseScene(MenuScene):
    transparent = True
    music = None

    def __init__(self, app, game_scene, demo=False):
        super().__init__(app)
        self.game_scene = game_scene
        items = [Button(S.PAUSE_RESUME, "resume"), Button(S.PAUSE_RESTART, "restart")]
        if not demo:
            items += [Button(S.PAUSE_OPTIONS, "options"),
                      Button(S.PAUSE_HOW_TO_PLAY, "how_to_play")]
        items.append(Button(S.PAUSE_QUIT, "quit"))
        self.demo = demo
        self.panel = L.centered(32, 2 * len(items) + 7)
        self.form = Menu(items, L.centered(26, 2 * len(items), row=self.panel.y // L.GRID + 5))

    def resume_game(self):
        self.app.scenes.pop(self)
        self.game_scene.game.set_paused(False)

    def on_back(self):
        self.resume_game()

    def handle(self, action):
        if action == inp.PAUSE:
            self.resume_game()
            return
        super().handle(action)

    def on_result(self, result):
        kind, key = result
        if kind != "activate":
            return
        app = self.app
        if key == "resume":
            self.resume_game()
        elif key == "restart":
            if self.demo:
                self._restart()
            elif getattr(self.game_scene.game, "campaign", False):
                # campagna: lo stage riparte dall'ultimo checkpoint
                confirm(app, S.RESTART_STAGE_TITLE, S.RESTART_STAGE_MESSAGE, self._restart)
            else:
                confirm(app, S.RESTART_TITLE, S.RESTART_MESSAGE, self._restart)
        elif key == "options":
            from src.scenes.options import OptionsScene
            app.scenes.push(OptionsScene(app, overlay=True))
        elif key == "how_to_play":
            from src.scenes.info import HowToPlayScene
            app.scenes.push(HowToPlayScene(app, overlay=True))
        elif key == "quit":
            if self.demo:
                self._quit()
            else:
                confirm(app, S.QUIT_RUN_TITLE, S.QUIT_RUN_MESSAGE, self._quit)

    def _restart(self):
        self.app.scenes.pop(self)
        self.game_scene.restart()

    def _quit(self):
        self.app.scenes.pop(self)
        self.game_scene.quit_to_menu()

    def update(self, dt):
        pass

    def draw(self, surface):
        theme.veil(surface, 160)
        r = self.panel
        theme.panel(surface, r, accent=theme.ACCENT, alpha=240)
        T.draw(surface, (r.centerx, r.y + L.g(1) + 4), S.PAUSE_TITLE, theme.FOCUS, "big",
               align="center")
        theme.glow_line(surface, r.x + L.g(2), r.right - L.g(2), r.y + L.g(3) + 4)
        self.form.draw(surface)
        self.draw_footer(surface)
