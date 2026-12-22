"""Pagine informative: How to Play (glifi del binding attivo), Credits, How it works."""

from src import input as inp
from src import strings as S
from src.scenes.common import MenuScene, back_glyph
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import draw_glyph, ui_sound

PICKUPS = ("pickup_weapon", "pickup_engine", "pickup_shield", "pickup_bomb", "pickup_missile")


class _InfoScene(MenuScene):
    """Pagina senza voci: indietro (o conferma) torna alla scena precedente."""

    def __init__(self, app, overlay=False):
        super().__init__(app)
        self.overlay = overlay
        self.transparent = overlay
        self.music = None if overlay else "menu"

    def handle(self, action):
        if action in (inp.UI_BACK, inp.UI_CONFIRM) or (
                isinstance(action, inp.UIEvent) and action.kind == inp.CLICK):
            ui_sound("ui_back")
            self.on_back()

    def hints(self):
        return [(back_glyph(self.app), S.BACK)]

    def update(self, dt):
        if not self.overlay:
            super().update(dt)

    def draw_page(self, surface):
        pass

    def draw(self, surface):
        if self.overlay:
            theme.veil(surface, 210)
        else:
            self.draw_background(surface)
        self.draw_title(surface)
        self.draw_page(surface)
        self.draw_footer(surface)


class HowToPlayScene(_InfoScene):
    title = S.HOWTO_TITLE

    def draw_background(self, surface):
        self.app.backdrop.draw(surface, 170)

    def _glyph_row(self, surface, x, y, label, kb, pad):
        T.draw(surface, (x, y + 2), label, theme.MUTED)
        gx = x + L.g(10)
        for g in kb:
            gx += draw_glyph(surface, gx, y, g) + 3
        gx = max(gx + L.g(1), x + L.g(27))
        for g in pad:
            gx += draw_glyph(surface, gx, y, g, theme.FOCUS) + 3

    def draw_page(self, surface):
        im = self.app.input
        from src.gfx.atlas import default_atlas
        atlas = default_atlas()
        left = L.cell_rect(2, 6, 38, 20)
        right = L.cell_rect(42, 6, 36, 20)
        bottom = L.cell_rect(2, 27, 76, 11)
        for r, title in ((left, S.HOWTO_CONTROLS), (right, S.HOWTO_PICKUPS),
                         (bottom, S.HOWTO_WEAPONS)):
            theme.panel(surface, r)
            T.draw(surface, (r.x + L.g(1), r.y + L.g(1)), title, theme.ACCENT)

        kb = lambda a: im.key_glyph(a)  # noqa: E731
        rows = [
            (S.HOWTO_MOVE, [kb(inp.MOVE_UP), kb(inp.MOVE_DOWN), kb(inp.MOVE_LEFT),
                            kb(inp.MOVE_RIGHT)], [S.CONTROLS_STICK_SHORT]),
            (S.HOWTO_FIRE, [kb(inp.FIRE)], [im.pad_glyph(inp.FIRE)]),
            (S.HOWTO_MISSILE, [kb(inp.MISSILE)], [im.pad_glyph(inp.MISSILE)]),
            (S.HOWTO_BOMB, [kb(inp.BOMB)], [im.pad_glyph(inp.BOMB)]),
            (S.HOWTO_PAUSE, [kb(inp.PAUSE), "ESC"], ["START"]),
        ]
        y = left.y + L.g(3)
        for label, k, p in rows:
            self._glyph_row(surface, left.x + L.g(1), y, label, k, p)
            y += L.g(2) + 2

        y = right.y + L.g(3)
        for key in PICKUPS:
            spr = atlas.get(key)
            surface.blit(spr.frames[0], (right.x + L.g(1), y - 4))
            name, _, desc = S.HOWTO_PICKUP_TEXT[key].partition("  ")
            T.draw(surface, (right.x + L.g(4), y), name, theme.TEXT)
            T.draw(surface, (right.x + L.g(12), y), desc, theme.MUTED)
            y += L.g(2) + 2

        y = bottom.y + L.g(3)
        for line in S.HOWTO_WEAPON_LINES:
            T.draw(surface, (bottom.x + L.g(1), y), line, theme.MUTED)
            y += L.g(1) + 3


class CreditsScene(_InfoScene):
    title = S.CREDITS_TITLE

    def draw_page(self, surface):
        cx = L.W // 2
        theme.panel(surface, L.centered(50, 32, row=6))
        y = L.g(8)
        for role, who in S.CREDITS_LINES:
            T.draw(surface, (cx, y), role, theme.DIM, align="center")
            T.draw(surface, (cx, y + L.g(1) + 2), who, theme.TEXT, "big", align="center")
            y += L.g(4)
        T.draw(surface, (cx, y + L.g(1)), S.CREDITS_THANKS, theme.ACCENT, "big", align="center")


class HowItWorksScene(_InfoScene):
    title = S.HOW_TITLE

    def draw_page(self, surface):
        r = L.cell_rect(6, 6, 68, 27)
        theme.panel(surface, r)
        y = r.y + L.g(1) + 2
        for line in S.HOW_LINES:
            if line:
                T.draw(surface, (r.x + L.g(2), y), line, theme.TEXT)
            y += L.g(1) + 6

