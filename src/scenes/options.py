"""Options: Audio, Video, Controls, Gameplay, Data (schede).

La prima riga e' la barra delle schede (sinistra/destra o LB/RB la
cambiano); le altre righe sono i controlli della scheda. Ogni modifica si
applica subito (volumi, effetti, schermo intero, scala) e si salva in
settings.json all'uscita.

Controls: una riga per azione con tasto (colonna KEYBOARD) e pulsante
(colonna GAMEPAD). Conferma avvia la cattura del prossimo tasto o pulsante
(Esc annulla); un tasto gia' usato da un'altra azione viene scambiato
(toast "Swapped with ..."); i tasti dei menu sono riservati. Anti-lockout:
la navigazione dei menu usa sempre frecce, Invio ed Esc (gamepad: croce, A,
B) e Esc/Start mettono sempre in pausa (src/input.py).
"""

from src import input as inp
from src import strings as S
from src.scenes.common import MenuScene, arrows_glyph, back_glyph, confirm, confirm_glyph
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import (BindingRow, Button, Choice, Form, Label, Slider, Tabs, Toggle,
                            feedback, ui_sound)

TABS = ("audio", "video", "controls", "gameplay", "data")
TAB_LABELS = (S.TAB_AUDIO, S.TAB_VIDEO, S.TAB_CONTROLS, S.TAB_GAMEPLAY, S.TAB_DATA)
CAPTURE_TIMEOUT_MS = 6000


class OptionsScene(MenuScene):
    title = S.OPTIONS_TITLE

    def __init__(self, app, overlay=False, tab=0):
        super().__init__(app)
        self.overlay = overlay
        self.transparent = overlay
        self.music = None if overlay else "menu"
        self.tabs = Tabs(TAB_LABELS, tab)
        self.capture_row = None
        self.capture_ms = 0.0
        self.form = Form([self.tabs], L.cell_rect(8, 6, 64, 30), row_h=L.g(2), gap=2)
        self._build()

    # ── righe delle schede ──

    def _set(self, section, key):
        st = self.app.settings
        return lambda v: (st.set(section, key, v), self._apply(section))

    def _get(self, section, key):
        st = self.app.settings
        return lambda: st.get(section, key)

    def _apply(self, section):
        app = self.app
        if section == "audio":
            app.apply_settings(audio=True, controls=False)
        elif section == "video":
            app.apply_settings(audio=False, controls=False, video=True)

    def _rows(self, tab):
        if tab == "audio":
            return [Slider(S.OPT_MASTER, "master", self._get("audio", "master"),
                           self._set("audio", "master")),
                    Slider(S.OPT_MUSIC, "music", self._get("audio", "music"),
                           self._set("audio", "music")),
                    Slider(S.OPT_SFX, "sfx", self._get("audio", "sfx"),
                           self._set("audio", "sfx"))]
        if tab == "video":
            scales = [(0, S.OPT_SCALE_AUTO)] + [(i, f"{i}X") for i in (1, 2, 3, 4)]
            return [Toggle(S.OPT_FULLSCREEN, "fullscreen", self._get("video", "fullscreen"),
                           self._set("video", "fullscreen")),
                    Choice(S.OPT_SCALE, "scale", scales, self._get("video", "scale"),
                           self._set("video", "scale")),
                    Toggle(S.OPT_VSYNC, "vsync", self._get("video", "vsync"),
                           self._set("video", "vsync"), desc=S.OPT_VSYNC_NOTE),
                    Toggle(S.OPT_SHAKE, "screen_shake", self._get("video", "screen_shake"),
                           self._set("video", "screen_shake")),
                    Toggle(S.OPT_REDUCED_FLASHES, "reduced_flashes",
                           self._get("video", "reduced_flashes"),
                           self._set("video", "reduced_flashes")),
                    Toggle(S.OPT_HIGH_CONTRAST, "high_contrast",
                           self._get("video", "high_contrast"),
                           self._set("video", "high_contrast"), desc=S.OPT_HIGH_CONTRAST_DESC),
                    Toggle(S.OPT_BLOOM, "bloom", self._get("video", "bloom"),
                           self._set("video", "bloom"))]
        if tab == "controls":
            im = self.app.input
            rows = [_ControlsHeader()]
            for action in inp.REBINDABLE:
                pad_ok = action in inp.PAD_REBINDABLE
                rows.append(BindingRow(
                    S.ACTION_LABELS[action], action,
                    (lambda a=action: self._keys_text(a)),
                    (lambda a=action: im.pad_glyph(a) if a in inp.PAD_REBINDABLE or a == inp.PAUSE
                     else S.CONTROLS_STICK),
                    pad_enabled=pad_ok, desc=S.CONTROLS_NOTE))
            rows.append(Button(S.OPT_RESET_BINDINGS, "reset_bindings"))
            return rows
        if tab == "gameplay":
            return [Toggle(S.OPT_RECORD, "record_sessions", self._get("gameplay", "record_sessions"),
                           self._set("gameplay", "record_sessions"), desc=S.OPT_RECORD_DESC)]
        if tab == "data":
            from src import scores
            from src.paths import user_root
            return [Button(S.OPT_RESET_SCORES, "reset_scores"),
                    Button(S.OPT_RESET_SETTINGS, "reset_settings"),
                    Label(""),
                    Label(S.DATA_SCORES_INFO.format(count=scores.count_scores())),
                    Label(T.fit(S.DATA_PATH_INFO.format(path=user_root()), L.g(62)))]
        return []

    def _keys_text(self, action):
        """Tasto primario e alternativi; ESC per la pausa (fisso)."""
        keys = list(self.app.input.keys.get(action, ())) + list(inp.LOCKED_KEYS.get(action, ()))
        return [inp.key_label(k) for k in keys] or ["-"]

    def _build(self):
        rows = self._rows(TABS[self.tabs.index])
        self.form.set_items([self.tabs] + rows)

    # ── input ──

    def handle(self, action):
        if self.capture_row is not None:
            self._handle_capture(action)
            return
        item = self.form.focused
        if item is self.tabs and action in (inp.UI_LEFT, inp.UI_RIGHT):
            if feedback(self.tabs.handle(action)):
                self._build()
            return
        if action in (inp.UI_PREV, inp.UI_NEXT):
            feedback(self.tabs.handle(action))
            self._build()
            return
        if isinstance(action, inp.UIEvent) and action.kind == inp.CLICK \
                and self.tabs.rect.collidepoint(action.value):
            self.form.focus = 0
            if feedback(self.tabs.handle(action)):
                self._build()
            return
        super().handle(action)

    def on_back(self):
        self.app.save_settings()
        self.app.scenes.pop(self)

    def on_result(self, result):
        kind, key = result
        app = self.app
        if kind == "capture":
            action, col = key
            row = self.form.focused
            row.capturing = col
            self.capture_row = row
            self.capture_ms = 0.0
            app.input.capture = "key" if col == 0 else "pad"
        elif kind == "activate":
            if key == "reset_bindings":
                app.input.reset_bindings()
                app.save_settings()
                app.toast(S.BINDINGS_RESET_DONE, theme.GOOD)
            elif key == "reset_scores":
                confirm(app, S.RESET_SCORES_TITLE, S.RESET_SCORES_MESSAGE, self._reset_scores)
            elif key == "reset_settings":
                confirm(app, S.RESET_SETTINGS_TITLE, S.RESET_SETTINGS_MESSAGE,
                        self._reset_settings)

    def _reset_scores(self):
        from src import scores
        scores.clear_scores()
        self.app.toast(S.SCORES_RESET_DONE, theme.GOOD)
        self._build()

    def _reset_settings(self):
        app = self.app
        last = app.settings.get("profile", "last_name")
        for section in ("audio", "video", "controls", "gameplay"):
            app.settings.reset_section(section)
        app.settings.set("profile", "last_name", last)
        app.apply_settings(video=True)
        app.save_settings()
        app.toast(S.SETTINGS_RESET_DONE, theme.GOOD)
        self._build()

    def _end_capture(self):
        if self.capture_row is not None:
            self.capture_row.capturing = None
        self.capture_row = None
        self.app.input.capture = None

    def _handle_capture(self, action):
        if not isinstance(action, inp.UIEvent):
            return
        row = self.capture_row
        app = self.app
        if action.kind == inp.CAPTURE_CANCEL:
            self._end_capture()
            ui_sound("ui_back")
        elif action.kind == inp.CAPTURED:
            device, code = action.value
            if device == "key" and row.capturing == 0:
                result, other = app.input.rebind_key(row.action, code)
                reserved = S.CONTROLS_RESERVED_KEY
            elif device == "pad" and row.capturing == 1:
                result, other = app.input.rebind_pad(row.action, code)
                reserved = S.CONTROLS_RESERVED_BUTTON
            else:
                return
            self._end_capture()
            ui_sound("ui_error" if result == "reserved" else "ui_accept")
            if result == "swapped":
                app.toast(S.CONTROLS_SWAPPED.format(other=S.ACTION_LABELS[other]), theme.WARN)
            elif result == "reserved":
                app.toast(reserved, theme.BAD)
            app.save_settings()

    def update(self, dt):
        if not self.overlay:
            super().update(dt)
        if self.capture_row is not None:
            self.capture_ms += dt
            if self.capture_ms > CAPTURE_TIMEOUT_MS:
                self._end_capture()

    def exit(self):
        self._end_capture()

    # ── disegno ──

    def hints(self):
        if self.capture_row is not None:
            return [(back_glyph(self.app), S.CANCEL)]
        return [(arrows_glyph(self.app), S.ADJUST), (confirm_glyph(self.app), S.SELECT),
                (back_glyph(self.app), S.BACK)]

    def draw(self, surface):
        if self.overlay:
            theme.veil(surface, 220)
        else:
            self.draw_background(surface)
        self.draw_title(surface)
        panel = self.form.rect.inflate(L.g(2), L.g(2))
        theme.panel(surface, panel, alpha=246 if self.overlay else theme.PANEL_ALPHA)
        self.form.draw(surface)
        if self.capture_row is not None:
            msg = S.CONTROLS_PRESS_KEY if self.capture_row.capturing == 0 \
                else S.CONTROLS_PRESS_BUTTON
            T.draw(surface, (L.W // 2, panel.bottom + L.g(1)), msg, theme.ACCENT, align="center")
        else:
            self.draw_description(surface, panel.bottom + L.g(1))
        self.draw_footer(surface)


class _ControlsHeader(Label):
    """Intestazione delle colonne della scheda Controls."""

    def __init__(self):
        super().__init__("")

    def draw(self, surface, rect, focused):
        T.draw(surface, (rect.x + L.g(1), rect.y + 6), S.TAB_CONTROLS, theme.DIM)
        T.draw(surface, (rect.x + L.g(22), rect.y + 6), S.CONTROLS_KEYBOARD, theme.DIM)
        T.draw(surface, (rect.x + L.g(46), rect.y + 6), S.CONTROLS_GAMEPAD, theme.DIM)
