"""Pagine informative: How to Play (a schede), Credits, How it works.

I numeri dei testi di How to Play vengono da `howto_facts()`, che li legge
dalle costanti del gioco; le affermazioni senza numero le controlla
tests/test_menu_biomes.py.
"""

from src import input as inp
from src import strings as S
from src.scenes.common import MenuScene, arrows_glyph, back_glyph, confirm_glyph
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import Tabs, draw_glyph, feedback, ui_sound

PICKUPS = ("pickup_weapon", "pickup_engine", "pickup_shield", "pickup_bomb", "pickup_missile")
ENEMIES = ("drone", "weaver", "diver", "charger", "gunner", "bulwark")
LINE_H = 13             # passo delle righe di testo nei pannelli


def howto_facts():
    """Numeri dei testi di How to Play, dalle costanti del gioco."""
    import settings as C
    from src import upgrades as U
    from src.scenes.campaign import CONTINUES
    from src.content.stages import STAGES
    from src.sim.difficulty import EASY, HARD, NORMAL
    from src.sim.director import RANK_SECONDS
    up = U.UpgradeManager()

    def first_level(attr):
        """Primo livello bomba con l'effetto `attr`."""
        for lv in range(U.MAX_UPGRADE_LEVEL + 1):
            up.levels["bomb"] = lv
            if getattr(up, attr):
                return lv

    shots = U.WEAPON_SHOTS
    return {
        "lives_easy": EASY.lives, "lives_normal": NORMAL.lives, "lives_hard": HARD.lives,
        "safe_s": C.PLAYER_INVINCIBLE_TIME // 1000,
        "life_1": T.thousands(C.EXTRA_LIFE_SCORES[0]),
        "life_2": T.thousands(C.EXTRA_LIFE_SCORES[1]),
        "life_step": T.thousands(C.EXTRA_LIFE_STEP),
        "lives_cap": C.LIVES_CAP,
        "shield_max": max(U.SHIELD_POINTS), "bombs_max": max(U.BOMB_CAPACITY),
        "missiles_max": C.MISSILE_CAP, "missile_dmg": C.MISSILE_DAMAGE,
        "missile_s": C.MISSILE_POWERUP_INTERVAL // C.FPS,
        "pity": C.POWERUP_PITY_KILLS,
        "cap": U.MAX_UPGRADE_LEVEL, "weapon_cap": max(s.weapon_cap for s in STAGES),
        "shots_max": len(shots[U.MAX_UPGRADE_LEVEL]),
        "wings_level": next(i for i, r in enumerate(shots) if any(vy for _y, vy, _d in r)),
        "plasma_level": next(i for i, r in enumerate(shots) if any(d > 1 for _y, _vy, d in r)),
        "freeze_level": first_level("bomb_freeze_spawn"),
        "double_level": first_level("bomb_double_score"),
        "field_level": first_level("bomb_shield_field"),
        "field_s": C.BOMB_FIELD_DURATION // 1000,
        "rank_s": RANK_SECONDS,
        "ast_s": C.ASTEROID_HP["s"], "ast_m": C.ASTEROID_HP["m"], "ast_l": C.ASTEROID_HP["l"],
        "stages": len(STAGES), "continues": CONTINUES,
    }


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
    """Quattro pagine a schede: comandi e vite, potenziamenti, nemici, boss.

    Sinistra/destra (o LB/RB, o un click sulla scheda) cambiano pagina,
    conferma va alla successiva e sull'ultima chiude.
    """

    title = S.HOWTO_TITLE
    backdrop_dim = 170

    def __init__(self, app, overlay=False, page=0):
        super().__init__(app, overlay)
        self.tabs = Tabs(S.HOWTO_TABS, page)
        self.facts = howto_facts()

    @property
    def last_page(self):
        return self.tabs.index == len(self.tabs.labels) - 1

    def handle(self, action):
        result = self.tabs.handle(action)
        if result is not None:
            feedback(result)
        elif isinstance(action, inp.UIEvent) and action.kind == inp.CLICK and any(
                r.collidepoint(action.value) for r in self.tabs._hit):
            pass                            # click sulla scheda gia' aperta
        elif not self.last_page and (action == inp.UI_CONFIRM or (
                isinstance(action, inp.UIEvent) and action.kind == inp.CLICK)):
            self.tabs.index += 1
            feedback(("changed", self.tabs.key))
        else:
            super().handle(action)

    def hints(self):
        return [(arrows_glyph(self.app), S.HOWTO_PAGES),
                (confirm_glyph(self.app), S.HOWTO_DONE if self.last_page else S.HOWTO_NEXT),
                (back_glyph(self.app), S.BACK)]

    # ── pezzi ──

    def _panel(self, surface, row, rows, title, col=2, cols=76):
        r = L.cell_rect(col, row, cols, rows)
        theme.panel(surface, r)
        T.draw(surface, (r.x + L.g(1), r.y + L.g(1)), title, theme.ACCENT)
        return r

    def _text(self, surface, x, y, width, text, color=theme.TEXT):
        """Testo coi numeri del gioco, a capo in `width` px; ritorna la y dopo."""
        for line in T.wrap(text.format(**self.facts), width):
            T.draw(surface, (x, y), line, color)
            y += LINE_H
        return y

    def _lines(self, surface, r, y, lines, gap=3):
        """Elenco puntato nel pannello `r`."""
        for line in lines:
            surface.fill(theme.FOCUS, (r.x + L.g(1), y + 2, 3, 3))
            y = self._text(surface, r.x + L.g(2), y, r.width - L.g(3), line) + gap
        return y

    def _sprite(self, surface, cx, cy, key):
        from src.gfx.atlas import default_atlas
        img = default_atlas().get(key).frames[0]
        surface.blit(img, img.get_rect(center=(cx, cy)))

    # ── pagine ──

    def draw_page(self, surface):
        self.tabs.draw(surface, L.cell_rect(2, 5, 76, 2), True)
        (self._page_basics, self._page_pickups, self._page_threats,
         self._page_bosses)[self.tabs.index](surface)

    def _page_basics(self, surface):
        im = self.app.input
        r = self._panel(surface, 8, 15, S.HOWTO_CONTROLS)
        kx, px = r.x + L.g(18), r.x + L.g(50)
        T.draw(surface, (kx, r.y + L.g(1)), S.HOWTO_KEYBOARD, theme.DIM)
        T.draw(surface, (px, r.y + L.g(1)), S.HOWTO_GAMEPAD, theme.DIM)
        rows = [
            (S.HOWTO_MOVE, [im.key_glyph(a) for a in (inp.MOVE_UP, inp.MOVE_DOWN, inp.MOVE_LEFT,
                                                      inp.MOVE_RIGHT)], S.CONTROLS_STICK),
            (S.HOWTO_FIRE, [im.key_glyph(inp.FIRE)], im.pad_glyph(inp.FIRE)),
            (S.HOWTO_MISSILE, [im.key_glyph(inp.MISSILE)], im.pad_glyph(inp.MISSILE)),
            (S.HOWTO_BOMB, [im.key_glyph(inp.BOMB)], im.pad_glyph(inp.BOMB)),
            # Esc mette sempre in pausa, anche con PAUSE rimappata
            (S.HOWTO_PAUSE, [im.key_glyph(inp.PAUSE), "ESC"], im.pad_glyph(inp.PAUSE)),
        ]
        y = r.y + L.g(3)
        for label, keys, pad in rows:
            T.draw(surface, (r.x + L.g(1), y + 2), label, theme.TEXT)
            x = kx
            for g in keys:
                x += draw_glyph(surface, x, y, g) + 3
            draw_glyph(surface, px, y, pad, theme.FOCUS)
            y += L.g(2) + 2
        r = self._panel(surface, 24, 17, S.HOWTO_ALIVE)
        self._lines(surface, r, r.y + L.g(3), S.HOWTO_ALIVE_LINES)

    def _page_pickups(self, surface):
        r = self._panel(surface, 8, 18, S.HOWTO_UPGRADES)
        y = r.y + L.g(3)
        for i, key in enumerate(PICKUPS):
            x = r.x + L.g(1) + (i % 2) * L.g(37)
            self._sprite(surface, x + L.g(1), y + 4, key)
            name, desc = S.HOWTO_PICKUP_TEXT[key]
            T.draw(surface, (x + L.g(3), y), name, theme.FOCUS)
            self._text(surface, x + L.g(10), y, L.g(26), desc)
            if i % 2 or i == len(PICKUPS) - 1:
                y += L.g(2) + 4
        self._lines(surface, r, y + 2, S.HOWTO_UPGRADE_LINES)
        r = self._panel(surface, 27, 14, S.HOWTO_WEAPONS)
        y = r.y + L.g(3)
        for name, desc in S.HOWTO_WEAPON_TEXT:
            T.draw(surface, (r.x + L.g(1), y), name, theme.FOCUS)
            y = self._text(surface, r.x + L.g(9), y, r.width - L.g(10), desc) + 2

    def _page_threats(self, surface):
        r = self._panel(surface, 8, 9, S.HOWTO_WARNINGS)
        # la stessa linea rossa tratteggiata che si vede in partita
        x0 = r.x + L.g(3) + T.width(S.HOWTO_WARNINGS)
        for x in range(x0, r.right - L.g(1), 10):
            surface.fill(theme.BAD, (x, r.y + L.g(1) + 3, 6, 1))
        self._lines(surface, r, r.y + L.g(3), S.HOWTO_WARNING_LINES)
        r = self._panel(surface, 18, 15, S.HOWTO_ENEMIES)
        T.draw(surface, (r.right - L.g(1), r.y + L.g(1)), S.HOWTO_ELITE, theme.WARN,
               align="right")
        for i, key in enumerate(ENEMIES):
            x = r.x + L.g(1) + (i % 2) * L.g(37)
            y = r.y + 30 + (0, 26, 61)[i // 2]      # il Bulwark e' il piu' alto
            self._sprite(surface, x + L.g(2) + 4, y + 4, key)
            name, desc = S.HOWTO_ENEMY_TEXT[key]
            T.draw(surface, (x + L.g(6), y - 3), name, theme.FOCUS)
            self._text(surface, x + L.g(6), y + 8, L.g(30), desc)
        r = self._panel(surface, 34, 7, S.HOWTO_ASTEROIDS)
        self._lines(surface, r, r.y + L.g(3), S.HOWTO_ASTEROID_LINES)

    def _page_bosses(self, surface):
        r = self._panel(surface, 8, 21, S.HOWTO_BOSS)
        self._lines(surface, r, r.y + L.g(3) + 2, S.HOWTO_BOSS_LINES, gap=5)
        r = self._panel(surface, 30, 11, S.HOWTO_CAMPAIGN)
        self._lines(surface, r, r.y + L.g(3) + 2, S.HOWTO_CAMPAIGN_LINES, gap=5)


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

