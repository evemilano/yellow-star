"""Dopo la partita: Results -> Name Entry (solo top 10) -> Leaderboard.

- `ResultsScene`: score (conteggio da 0 in COUNT_MS con score_tick),
  livello, tempo, uccisioni, precisione, vite perse;
- `NameEntryScene`: selettore di lettere arcade (su/giu' cambia la
  lettera, sinistra/destra sposta il cursore, conferma avanza, OK salva;
  name_key a ogni lettera, ui_move sul cursore, ui_error sul nome vuoto),
  usabile da gamepad e da tastiera (si puo' anche scrivere il nome); propone
  l'ultimo nome usato (settings.json, profile.last_name);
- `LeaderboardScene`: la top 10 della tabella con la riga del giocatore
  evidenziata, poi PLAY AGAIN o MAIN MENU.

Stessa catena per la campagna (summary con mode 'campaign' e lo stage
raggiunto, tabella `campaign:<difficolta'>:solo`): PLAY AGAIN torna alla
selezione degli stage.
"""

import pygame

from src import input as inp
from src import scores
from src import strings as S
from src.scenes.common import MenuScene, confirm
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import Button, Menu, Table, ui_sound

NAME_SLOTS = 8
COUNT_MS = 700          # conteggio del punteggio nei Results
CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-. "


def _fmt_time(seconds):
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


def mode_label(summary_or_table):
    """'SOLO - NORMAL' da un riepilogo o da una chiave di tabella."""
    if isinstance(summary_or_table, dict):
        table = summary_or_table.get("table", "endless:normal:solo")
    else:
        table = summary_or_table
    try:
        mode, diff, players = table.split(":")
    except ValueError:
        return table.upper()
    if mode == "campaign":
        players = "campaign"
    return f"{S.MODE_LABELS.get(players, players.upper())} - " \
           f"{S.DIFFICULTY_LABELS.get(diff, diff.upper())}"


class ResultsScene(MenuScene):
    title = S.RESULTS_TITLE
    music = "menu"

    def __init__(self, app, summary, replay=None):
        super().__init__(app)
        self.summary = summary
        self.replay = replay or {}
        table = summary["table"]
        self.qualifies = scores.qualifies(summary["score"], table)
        self.new_record = summary["score"] > 0 and summary["score"] > summary.get("hi_score", 0)
        self.form = Menu([Button(S.RESULTS_CONTINUE, "continue")], L.centered(20, 2, row=31))
        self.count_ms = 0.0

    @property
    def shown_score(self):
        """Punteggio mostrato durante il conteggio (ease-out fino allo score)."""
        f = min(1.0, self.count_ms / COUNT_MS)
        return int(round(self.summary["score"] * (1.0 - (1.0 - f) ** 2)))

    def update(self, dt):
        super().update(dt)
        if self.count_ms < COUNT_MS:
            before = self.shown_score
            self.count_ms += dt
            # un tick a ogni cambio di cifra (l'AudioManager ne lascia
            # passare al massimo uno ogni 35 ms)
            if self.shown_score != before:
                ui_sound("score_tick")

    def on_back(self):
        self._continue()

    def on_result(self, result):
        if result[0] == "activate":
            self._continue()

    def _continue(self):
        app = self.app
        if self.qualifies:
            app.scenes.replace(NameEntryScene(app, self.summary, self.replay))
        else:
            app.scenes.replace(LeaderboardScene(app, self.summary["table"], -1,
                                                self.summary["score"], self.replay))

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        s = self.summary
        panel = L.centered(48, 21, row=7)
        theme.panel(surface, panel, accent=theme.ACCENT)
        cx = panel.centerx
        T.draw(surface, (cx, panel.y + L.g(1)), mode_label(s), theme.DIM, align="center")
        T.draw(surface, (cx, panel.y + L.g(2) + 4), S.RESULTS_SCORE, theme.MUTED, align="center")
        T.digits(surface, (cx, panel.y + L.g(4)), self.shown_score, 7, align="center",
                 scale=2)
        if self.new_record:
            T.draw(surface, (cx, panel.y + L.g(7)), S.RESULTS_NEW_RECORD, theme.ACCENT,
                   align="center")
        elif self.qualifies:
            T.draw(surface, (cx, panel.y + L.g(7)), S.RESULTS_TOP10, theme.GOOD,
                   align="center")
        acc = s.get("accuracy")
        if s.get("mode") == "campaign":
            level_row = (S.RESULTS_STAGE, S.RESULTS_STAGE_VALUE.format(
                n=s.get("stage", s["level"]), name=s.get("stage_name", "")))
        else:
            level_row = (S.RESULTS_LEVEL, str(s["level"]))
        rows = [
            level_row,
            (S.RESULTS_TIME, _fmt_time(s["seconds"])),
            (S.RESULTS_KILLS, str(s["kills"])),
            (S.RESULTS_ACCURACY, f"{acc * 100:.0f}%" if acc is not None else "-"),
            (S.RESULTS_LIVES, str(s["lives_lost"])),
        ]
        y = panel.y + L.g(10)
        x0, x1 = panel.x + L.g(8), panel.right - L.g(8)
        for label, value in rows:
            T.draw(surface, (x0, y), label, theme.MUTED)
            T.draw(surface, (x1, y), value, theme.TEXT, align="right")
            pygame.draw.line(surface, theme.LINE, (x0, y + 10), (x1, y + 10))
            y += L.g(2)
        self.form.draw(surface)
        self.draw_footer(surface)


class NameEntryScene(MenuScene):
    title = S.NAME_TITLE
    music = "menu"

    def __init__(self, app, summary, replay=None):
        super().__init__(app)
        self.summary = summary
        self.replay = replay or {}
        last = app.settings.get("profile", "last_name").upper()[:NAME_SLOTS]
        chars = [c if c in CHARSET else " " for c in last]
        self.slots = (chars + [" "] * NAME_SLOTS)[:NAME_SLOTS]
        # Cursore sull'OK se c'e' gia' un nome proposto, se no sulla prima lettera
        self.cursor = NAME_SLOTS if last.strip() else 0
        self.t = 0.0

    def enter(self):
        self.app.input.text_mode = True

    def exit(self):
        self.app.input.text_mode = False

    @property
    def name(self):
        return "".join(self.slots).strip()

    def _cycle(self, d):
        if self.cursor >= NAME_SLOTS:
            ui_sound("ui_error")
            return
        i = CHARSET.index(self.slots[self.cursor])
        self.slots[self.cursor] = CHARSET[(i + d) % len(CHARSET)]
        ui_sound("name_key")

    def _move_cursor(self, d):
        cursor = max(0, min(NAME_SLOTS, self.cursor + d))
        ui_sound("ui_move" if cursor != self.cursor else "ui_error")
        self.cursor = cursor

    def _slot_rects(self):
        w = L.g(3)
        total = NAME_SLOTS * w + L.g(1) + L.g(5)
        x = L.W // 2 - total // 2
        y = L.g(17)
        rects = [pygame.Rect(x + i * w, y, w - 2, L.g(3)) for i in range(NAME_SLOTS)]
        rects.append(pygame.Rect(x + NAME_SLOTS * w + L.g(1), y, L.g(5), L.g(3)))
        return rects

    def handle(self, action):
        if isinstance(action, inp.UIEvent):
            if action.kind == inp.TEXT:
                ch = action.value.upper()
                if ch in CHARSET and self.cursor < NAME_SLOTS:
                    self.slots[self.cursor] = ch
                    self.cursor = min(NAME_SLOTS, self.cursor + 1)
                    ui_sound("name_key")
            elif action.kind in (inp.CLICK, inp.POINT):
                for i, r in enumerate(self._slot_rects()):
                    if r.collidepoint(action.value):
                        if i != self.cursor:
                            ui_sound("ui_move")
                        self.cursor = i
                        if action.kind == inp.CLICK and i == NAME_SLOTS:
                            self.submit()
            return
        if action == inp.UI_UP:
            self._cycle(1)
        elif action == inp.UI_DOWN:
            self._cycle(-1)
        elif action == inp.UI_LEFT:
            self._move_cursor(-1)
        elif action == inp.UI_RIGHT:
            self._move_cursor(1)
        elif action == inp.UI_CONFIRM:
            if self.cursor >= NAME_SLOTS:
                self.submit()
            else:
                self.cursor += 1
                ui_sound("ui_move")
        elif action == inp.PAUSE:
            self.submit()
        elif action in (inp.UI_DELETE, inp.UI_BACK):
            if not self.name:
                if action == inp.UI_BACK:
                    confirm(self.app, S.NAME_DISCARD_TITLE, S.NAME_DISCARD_MESSAGE,
                            self.discard)
                else:
                    ui_sound("ui_error")
                return
            self._erase()
            ui_sound("ui_back")

    def _erase(self):
        """Cancella la lettera sotto il cursore, o se e' vuota quella prima
        (dall'OK: l'ultima scritta)."""
        p = self.cursor
        if p < NAME_SLOTS and self.slots[p] != " ":
            self.slots[p] = " "
            return
        if p >= NAME_SLOTS:
            p = len("".join(self.slots).rstrip())
        if p > 0:
            p -= 1
            self.slots[p] = " "
        self.cursor = p

    def submit(self):
        name = self.name
        if not name:
            self.cursor = 0
            ui_sound("ui_error")
            return
        ui_sound("ui_accept")
        app = self.app
        s = self.summary
        rank = scores.save_score(name, s["score"], s["table"])
        app.settings.set("profile", "last_name", name)
        app.save_settings()
        app.scenes.replace(LeaderboardScene(app, s["table"], rank, s["score"], self.replay))

    def discard(self):
        s = self.summary
        self.app.scenes.replace(LeaderboardScene(self.app, s["table"], -1, s["score"],
                                                 self.replay))

    def hints(self):
        return [(self.app.input.glyph(inp.UI_CONFIRM), S.CONFIRM),
                (self.app.input.glyph(inp.UI_BACK), S.BACK)]

    def update(self, dt):
        super().update(dt)
        self.t += dt

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        s = self.summary
        cx = L.W // 2
        T.draw(surface, (cx, L.g(8)), mode_label(s), theme.DIM, align="center")
        T.digits(surface, (cx, L.g(10)), s["score"], 7, align="center", scale=2)
        rects = self._slot_rects()
        blink = int(self.t // 300) % 2 == 0
        for i, r in enumerate(rects):
            cur = i == self.cursor
            theme.panel(surface, r, focused=cur)
            if i < NAME_SLOTS:
                ch = self.slots[i]
                T.draw(surface, (r.centerx + 1, r.y + 8), ch if ch != " " else "_",
                       theme.ACCENT if cur else (theme.TEXT if ch != " " else theme.FAINT),
                       "big", align="center")
                if cur and blink:
                    T.draw(surface, (r.centerx, r.y - L.g(1)), "^", theme.FOCUS, align="center")
                    T.draw(surface, (r.centerx, r.bottom + 2), "v", theme.FOCUS, align="center")
            else:
                T.draw(surface, (r.centerx, r.y + 8), S.NAME_OK,
                       theme.ACCENT if cur else theme.GOOD, "big", align="center")
        help_text = S.NAME_HELP_PAD if self.app.input.last_device == "pad" else S.NAME_HELP_KEYS
        T.draw(surface, (cx, L.g(23)), help_text, theme.MUTED, align="center")
        self.draw_footer(surface)


class LeaderboardScene(MenuScene):
    """Classifica dopo la partita, con la riga del giocatore evidenziata."""

    title = S.LEADERBOARD_TITLE
    music = "menu"

    def __init__(self, app, table, highlight=-1, your_score=None, replay=None):
        super().__init__(app)
        self.table = table
        self.highlight = highlight
        self.your_score = your_score
        self.replay = replay or {}
        self.rows = scores.load_scores(table)
        self.form = Menu([Button(S.PLAY_AGAIN, "again"), Button(S.MAIN_MENU, "menu")],
                         L.centered(24, 4, row=35))

    def on_back(self):
        self._menu()

    def _menu(self):
        from src.scenes.menu import MainMenuScene
        self.app.scenes.pop_to(MainMenuScene)
        if not isinstance(self.app.scenes.top, MainMenuScene):
            self.app.scenes.reset(MainMenuScene(self.app))

    def on_result(self, result):
        kind, key = result
        if kind != "activate":
            return
        if key == "again":
            if self.replay.get("mode") == "campaign":
                # campagna: di nuovo dalla selezione degli stage
                from src.scenes.campaign import CampaignSelectScene
                if not isinstance(self.app.scenes.pop_to(CampaignSelectScene),
                                  CampaignSelectScene):
                    self.app.scenes.replace(CampaignSelectScene(self.app))
                return
            from src.scenes.gameplay import GameScene
            self.app.scenes.replace(GameScene(self.app, **self.replay))
        else:
            self._menu()

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        T.draw(surface, (L.W // 2, L.g(6)), mode_label(self.table), theme.DIM, align="center")
        draw_score_table(surface, L.centered(40, 24, row=8), self.rows, self.highlight)
        if self.highlight < 0 and self.your_score is not None:
            T.draw(surface, (L.W // 2, L.g(32) + 4),
                   S.LEADERBOARD_YOUR_SCORE.format(score=T.thousands(self.your_score)),
                   theme.MUTED, align="center")
        self.form.draw(surface)
        self.draw_footer(surface)


SCORE_TABLE = Table([(S.LEADERBOARD_RANK, L.g(2), "left"),
                     (S.LEADERBOARD_NAME, L.g(6), "left"),
                     (S.LEADERBOARD_SCORE, L.g(34), "right")])


def draw_score_table(surface, rect, rows, highlight=-1):
    """Top 10 in un pannello: posizione, nome, score."""
    theme.panel(surface, rect, accent=theme.ACCENT)
    inner = L.inset(rect, 1)
    cells = [(f"{i + 1}", e["name"].upper()[:12], T.thousands(e["score"]))
             for i, e in enumerate(rows[:scores.MAX_SCORES])]
    SCORE_TABLE.draw(surface, (inner.x, inner.y + 2, inner.width, inner.height), cells,
                     highlight, empty=S.LEADERBOARD_EMPTY)
