"""Title: logo, PRESS START e attract mode dopo 20 s senza input."""

from src import input as inp
from src import strings as S
from src.app import Scene
from src.scenes.common import confirm
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme

IDLE_MS = 20000
BLINK_MS = 500


class TitleScene(Scene):
    music = "title"

    def __init__(self, app):
        super().__init__(app)
        self.idle = 0.0
        self.t = 0.0

    def enter(self):
        self.idle = 0.0

    def resume(self):
        self.idle = 0.0

    def handle(self, action):
        self.idle = 0.0
        if action == inp.UI_BACK:
            confirm(self.app, S.QUIT_TITLE, S.QUIT_MESSAGE, self.app.quit)
            return
        if action in (inp.UI_CONFIRM, inp.PAUSE, inp.FIRE) or (
                isinstance(action, inp.UIEvent) and action.kind == inp.CLICK):
            from src.scenes.menu import MainMenuScene
            self.app.scenes.replace(MainMenuScene(self.app))

    def update(self, dt):
        self.app.backdrop.update(dt)
        self.t += dt
        self.idle += dt
        if self.idle >= IDLE_MS:
            self.idle = 0.0
            from src.scenes.gameplay import AttractScene
            self.app.scenes.push(AttractScene(self.app))

    def draw(self, surface):
        bd = self.app.backdrop
        bd.draw(surface, 90)
        logo = bd.draw_logo(surface, L.g(17))
        T.draw(surface, (L.W // 2, logo.bottom + L.g(2)), S.TITLE_TAGLINE, theme.FOCUS,
               align="center")
        if (int(self.t // BLINK_MS) % 2) == 0:
            T.draw(surface, (L.W // 2, L.g(31)), S.PRESS_START, theme.ACCENT, "big",
                   align="center")
        from src.version import __version__
        fr = L.FOOTER
        T.draw(surface, (L.W // 2, fr.y - L.g(1)), S.TITLE_FULLSCREEN, theme.MUTED, align="center")
        T.draw(surface, (fr.x, fr.y + 4), S.TITLE_FOOTER, theme.MUTED)
        T.draw(surface, (fr.right, fr.y + 4), f"v{__version__}", theme.MUTED, align="right")
