"""Widget dell'interfaccia: Menu e Form con focus, voci disabilitate con motivo.

Contratto comune:
- `handle(action)` riceve un'azione di src/input.py (stringa) o un
  `UIEvent` (mouse) e ritorna None o un esito `(tipo, chiave)`:
  `('activate', key)`, `('changed', key)`, `('blocked', motivo)`,
  `('capture', (azione, colonna))` (BindingRow);
- `draw(surface, rect, focused)` disegna il widget nel rect assegnato dal
  contenitore (Form/Menu calcolano i rect sulla griglia di 8 px);
- il mouse segue la regola hover = focus, click = conferma.

Widget: Button, Toggle, Slider, Choice, BindingRow, Tabs (riga), Form
(lista verticale di righe etichetta/valore), Menu (lista di pulsanti
grandi), ConfirmDialog, Table (colonne ad ancore), KeyGlyph
(`draw_glyph`, `draw_hints`) e Toasts.

Suoni d'interfaccia: un solo aggancio, `set_ui_sound(fn)` (lo imposta
l'App con `App.ui_sound`). `feedback(esito)` traduce l'esito di un widget
nel suono: 'moved' e 'changed' -> ui_move (focus, scheda, valore, slider),
'activate' e 'capture' -> ui_accept, 'blocked' -> ui_error. Form e
ConfirmDialog lo chiamano da soli; chi usa un widget fuori da un Form (le
schede di Options) passa l'esito a `feedback`. L'indietro (ui_back) lo
suona la pila delle scene (src/app.py).
"""

import pygame

from src import input as inp
from src import strings as S
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme

ROW_H = L.g(2)          # riga di un Form: 16 px
MENU_ROW_H = L.g(2)     # voce di un Menu


# ── suoni d'interfaccia ────────────────────────────────────

UI_SOUND_FOR = {"moved": "ui_move", "changed": "ui_move", "activate": "ui_accept",
                "capture": "ui_accept", "blocked": "ui_error"}

_ui_sound = None


def set_ui_sound(fn):
    """Funzione evento -> None che suona i feedback dei widget (None: muti)."""
    global _ui_sound
    _ui_sound = fn


def ui_sound(event):
    if _ui_sound is not None:
        _ui_sound(event)


def feedback(result):
    """Suona il feedback dell'esito di un widget e lo ritorna invariato."""
    if result is not None and _ui_sound is not None:
        event = UI_SOUND_FOR.get(result[0])
        if event is not None:
            _ui_sound(event)
    return result


def _is_ui(action, kind):
    return isinstance(action, inp.UIEvent) and action.kind == kind


# ── glifi ──────────────────────────────────────────────────

GLYPH_H = 11


def glyph_width(label):
    return T.width(label) + 6


def draw_glyph(surface, x, y, label, color=theme.TEXT, align="left"):
    """Tasto o pulsante disegnato come un tasto: riquadro con l'etichetta."""
    w = glyph_width(label)
    if align == "right":
        x -= w
    elif align == "center":
        x -= w // 2
    r = pygame.Rect(x, y, w, GLYPH_H)
    surface.fill(theme.C["n2"], r)
    pygame.draw.rect(surface, theme.DIM, r, 1)
    surface.fill(theme.FAINT, (r.x + 1, r.bottom - 2, r.width - 2, 1))
    T.draw(surface, (r.x + 3, r.y + 2), label, color, shadow=False)
    return w


def draw_hints(surface, rect, hints, align="right"):
    """Barra dei comandi: [(glifo, testo), ...] allineata a destra o al centro."""
    rect = pygame.Rect(rect)
    gap = L.g(2)
    parts = [(glyph_width(g), T.width(t), g, t) for g, t in hints]
    total = sum(gw + 4 + tw for gw, tw, _g, _t in parts) + gap * (len(parts) - 1)
    if align == "right":
        x = rect.right - total
    elif align == "center":
        x = rect.centerx - total // 2
    else:
        x = rect.x
    y = rect.y + (rect.height - GLYPH_H) // 2
    for gw, tw, g, t in parts:
        draw_glyph(surface, x, y, g)
        T.draw(surface, (x + gw + 4, y + 2), t, theme.MUTED)
        x += gw + 4 + tw + gap


# ── widget di base ─────────────────────────────────────────

class Widget:
    focusable = True

    def __init__(self, label="", key=None, enabled=True, reason=None, desc=None):
        self.label = label
        self.key = key if key is not None else label
        self.enabled = enabled
        self.reason = reason
        self.desc = desc
        self.rect = pygame.Rect(0, 0, 0, 0)

    def handle(self, action):
        return None

    def draw(self, surface, rect, focused):
        pass

    def label_color(self, focused):
        if not self.enabled:
            return theme.FAINT
        return theme.ACCENT if focused else theme.MUTED


class Label(Widget):
    """Riga di solo testo (titoletti nei Form), non focalizzabile."""
    focusable = False

    def __init__(self, label, color=theme.DIM):
        super().__init__(label)
        self.color = color

    def draw(self, surface, rect, focused):
        T.draw(surface, (rect.x + L.g(1), rect.y + 4), self.label, self.color)


class Button(Widget):
    def handle(self, action):
        if action == inp.UI_CONFIRM or _is_ui(action, inp.CLICK):
            if not self.enabled:
                return ("blocked", self.reason)
            return ("activate", self.key)
        return None

    def draw(self, surface, rect, focused):
        col = self.label_color(focused)
        if focused:
            theme.fill_alpha(surface, rect, theme.FOCUS_DARK, 120)
            surface.fill(theme.FOCUS, (rect.x, rect.y, 2, rect.height))
        T.draw(surface, (rect.x + L.g(1), rect.y + 4), self.label, col)
        if not self.enabled and self.reason:
            T.draw(surface, (rect.right - L.g(1), rect.y + 4), T.fit(self.reason, rect.width // 2),
                   theme.FAINT, align="right")


class _ValueRow(Widget):
    """Riga etichetta + valore (Toggle, Slider, Choice)."""

    label_w = L.g(28)

    def value_rect(self, rect):
        return pygame.Rect(rect.x + self.label_w, rect.y, rect.width - self.label_w, rect.height)

    def draw(self, surface, rect, focused):
        if focused:
            theme.fill_alpha(surface, rect, theme.FOCUS_DARK, 120)
            surface.fill(theme.FOCUS, (rect.x, rect.y, 2, rect.height))
        T.draw(surface, (rect.x + L.g(1), rect.y + 4), self.label, self.label_color(focused))
        self.draw_value(surface, self.value_rect(rect), focused)

    def draw_value(self, surface, rect, focused):
        pass


class Toggle(_ValueRow):
    def __init__(self, label, key, get, set, **kw):
        super().__init__(label, key, **kw)
        self.get, self.set = get, set

    def handle(self, action):
        if action in (inp.UI_CONFIRM, inp.UI_LEFT, inp.UI_RIGHT) or _is_ui(action, inp.CLICK):
            if not self.enabled:
                return ("blocked", self.reason)
            self.set(not self.get())
            return ("changed", self.key)
        return None

    def draw_value(self, surface, rect, focused):
        on = bool(self.get())
        x = rect.x
        for label, active in ((S.ON, on), (S.OFF, not on)):
            col = (theme.ACCENT if focused else theme.TEXT) if active else theme.FAINT
            T.draw(surface, (x, rect.y + 4), label, col)
            if active:
                surface.fill(col, (x, rect.y + 13, T.width(label), 1))
            x += L.g(5)


class Slider(_ValueRow):
    """Valore 0..1 a `steps` passi; sinistra/destra o click sulla barra."""

    def __init__(self, label, key, get, set, steps=10, **kw):
        super().__init__(label, key, **kw)
        self.get, self.set = get, set
        self.steps = steps

    def _bar(self, rect):
        return pygame.Rect(rect.x, rect.y + 5, self.steps * L.g(1) + self.steps, 6)

    def handle(self, action):
        step = 1.0 / self.steps
        if action in (inp.UI_LEFT, inp.UI_RIGHT):
            v = self.get() + (step if action == inp.UI_RIGHT else -step)
            self.set(round(max(0.0, min(1.0, v)) * self.steps) / self.steps)
            return ("changed", self.key)
        if _is_ui(action, inp.CLICK):
            bar = self._bar(self.value_rect(self.rect))
            x = action.value[0]
            if bar.inflate(8, 8).collidepoint(action.value):
                frac = (x - bar.x) / max(1, bar.width)
                self.set(round(max(0.0, min(1.0, frac)) * self.steps) / self.steps)
                return ("changed", self.key)
        return None

    def draw_value(self, surface, rect, focused):
        bar = self._bar(rect)
        n = int(round(self.get() * self.steps))
        for i in range(self.steps):
            seg = pygame.Rect(bar.x + i * (L.g(1) + 1), bar.y, L.g(1), bar.height)
            if i < n:
                surface.fill(theme.FOCUS if focused else theme.INFO, seg)
            else:
                pygame.draw.rect(surface, theme.LINE, seg, 1)
        T.draw(surface, (bar.right + L.g(1), rect.y + 4), f"{n * 100 // self.steps}%",
               theme.TEXT if focused else theme.MUTED)


class Choice(_ValueRow):
    """Una scelta tra opzioni [(valore, testo, abilitata, motivo)] mostrate in riga."""

    def __init__(self, label, key, options, get, set, **kw):
        super().__init__(label, key, **kw)
        self.options = [tuple(o) + (True, None)[len(o) - 2:] if len(o) < 4 else tuple(o)
                        for o in options]
        self.get, self.set = get, set
        self._hit = []

    def _index(self):
        v = self.get()
        for i, o in enumerate(self.options):
            if o[0] == v:
                return i
        return 0

    def _choose(self, i):
        value, _text, enabled, reason = self.options[i]
        if not enabled:
            return ("blocked", reason)
        if value != self.get():
            self.set(value)
            return ("changed", self.key)
        return None

    def handle(self, action):
        if not self.enabled and (action in (inp.UI_LEFT, inp.UI_RIGHT, inp.UI_CONFIRM)
                                 or _is_ui(action, inp.CLICK)):
            return ("blocked", self.reason)
        n = len(self.options)
        if action in (inp.UI_LEFT, inp.UI_RIGHT, inp.UI_CONFIRM):
            d = -1 if action == inp.UI_LEFT else 1
            i = self._index()
            for _ in range(n):
                i = (i + d) % n
                if self.options[i][2]:
                    return self._choose(i)
                if action != inp.UI_CONFIRM:
                    # opzione disabilitata subito accanto: si spiega perche'
                    return ("blocked", self.options[i][3])
            return None
        if _is_ui(action, inp.CLICK):
            for i, r in enumerate(self._hit):
                if r.collidepoint(action.value):
                    return self._choose(i)
        return None

    def draw_value(self, surface, rect, focused):
        cur = self._index()
        x = rect.x
        self._hit = []
        for i, (_v, label, enabled, _r) in enumerate(self.options):
            w = T.width(label)
            if i == cur:
                col = theme.ACCENT if focused else theme.TEXT
            else:
                col = theme.MUTED if enabled else theme.FAINT
            T.draw(surface, (x, rect.y + 4), label, col)
            if i == cur:
                surface.fill(col, (x, rect.y + 13, w, 1))
            self._hit.append(pygame.Rect(x - 2, rect.y, w + 4, rect.height))
            x += w + L.g(2)


class BindingRow(Widget):
    """Azione con il tasto (colonna 0) e il pulsante del gamepad (colonna 1)."""

    def __init__(self, label, action, key_text, pad_text, pad_enabled=True, **kw):
        super().__init__(label, action, **kw)
        self.action = action
        self.key_text = key_text        # funzione -> testo
        self.pad_text = pad_text
        self.pad_enabled = pad_enabled
        self.column = 0
        self.capturing = None           # colonna in cattura
        self.col_x = (L.g(22), L.g(46))

    def handle(self, action):
        if action == inp.UI_LEFT:
            self.column = 0
            return ("changed", self.key)
        if action == inp.UI_RIGHT:
            self.column = 1
            return ("changed", self.key)
        if action == inp.UI_CONFIRM:
            return self._capture(self.column)
        if _is_ui(action, inp.CLICK):
            col = 1 if action.value[0] >= self.rect.x + self.col_x[1] - L.g(1) else 0
            self.column = col
            return self._capture(col)
        return None

    def _capture(self, col):
        if col == 1 and not self.pad_enabled:
            return ("blocked", S.RESERVED if self.action == inp.PAUSE else S.CONTROLS_STICK)
        return ("capture", (self.action, col))

    def draw(self, surface, rect, focused):
        if focused:
            theme.fill_alpha(surface, rect, theme.FOCUS_DARK, 120)
            surface.fill(theme.FOCUS, (rect.x, rect.y, 2, rect.height))
        T.draw(surface, (rect.x + L.g(1), rect.y + 4), self.label,
               theme.ACCENT if focused else theme.MUTED)
        for col, (x, fn) in enumerate(zip(self.col_x, (self.key_text, self.pad_text))):
            xx = rect.x + x
            if self.capturing == col:
                T.draw(surface, (xx, rect.y + 4), "...", theme.ACCENT)
                continue
            labels = fn()
            if isinstance(labels, str):
                labels = [labels]
            enabled = col == 0 or self.pad_enabled
            sel = focused and self.column == col
            if not enabled:
                T.draw(surface, (xx, rect.y + 4), " ".join(labels), theme.FAINT)
                continue
            # Il primo glifo e' quello rimappabile, gli altri (alternativi) attenuati
            x = xx
            for i, label in enumerate(labels):
                if i == 0:
                    col_rgb = theme.ACCENT if sel else theme.TEXT
                else:
                    col_rgb = theme.DIM
                w = draw_glyph(surface, x, rect.y + 2, label, col_rgb)
                if i == 0 and sel:
                    pygame.draw.rect(surface, theme.FOCUS, (x - 2, rect.y, w + 4, rect.height), 1)
                x += w + L.g(1)


class Tabs(Widget):
    """Riga di schede; sinistra/destra (o LB/RB) cambiano scheda."""

    def __init__(self, labels, index=0, key="tabs"):
        super().__init__("", key)
        self.labels = list(labels)
        self.index = index
        self._hit = []

    def handle(self, action):
        n = len(self.labels)
        if action in (inp.UI_LEFT, inp.UI_PREV):
            self.index = (self.index - 1) % n
            return ("changed", self.key)
        if action in (inp.UI_RIGHT, inp.UI_NEXT):
            self.index = (self.index + 1) % n
            return ("changed", self.key)
        if _is_ui(action, inp.CLICK):
            for i, r in enumerate(self._hit):
                if r.collidepoint(action.value) and i != self.index:
                    self.index = i
                    return ("changed", self.key)
        return None

    def draw(self, surface, rect, focused):
        x = rect.x
        self._hit = []
        for i, label in enumerate(self.labels):
            w = T.width(label) + L.g(2)
            r = pygame.Rect(x, rect.y, w, rect.height)
            cur = i == self.index
            if cur:
                theme.fill_alpha(surface, r, theme.FOCUS_DARK if focused else theme.C["n2"], 200)
                pygame.draw.rect(surface, theme.FOCUS if focused else theme.DIM, r, 1)
                surface.fill(theme.ACCENT if focused else theme.TEXT,
                             (r.x + 1, r.bottom - 2, r.width - 2, 1))
            col = (theme.ACCENT if focused else theme.TEXT) if cur else theme.DIM
            T.draw(surface, (r.centerx, r.y + (r.height - 7) // 2), label, col, align="center")
            self._hit.append(r)
            x += w + L.g(1)


# ── contenitori ────────────────────────────────────────────

class Form:
    """Lista verticale di righe con focus (su/giu' con salto delle non focalizzabili).

    `style='menu'` disegna pulsanti grandi centrati (Menu); 'form' righe
    etichetta/valore. Il widget col focus riceve le altre azioni.
    """

    def __init__(self, items, rect, row_h=ROW_H, gap=0, style="form", focus=0):
        self.items = list(items)
        self.rect = pygame.Rect(rect)
        self.row_h = row_h
        self.gap = gap
        self.style = style
        self.focus = focus
        self.focus_visible = True
        self._normalize_focus(1)
        self.layout()

    def layout(self):
        for item, r in zip(self.items, L.stack(self.rect, len(self.items), self.row_h, self.gap)):
            item.rect = r

    def set_items(self, items):
        key = self.focused.key if self.focused is not None else None
        self.items = list(items)
        self.layout()
        self.focus = next((i for i, it in enumerate(self.items) if it.key == key and it.focusable),
                          min(self.focus, len(self.items) - 1))
        self._normalize_focus(1)

    def _normalize_focus(self, d):
        n = len(self.items)
        for _ in range(n):
            if 0 <= self.focus < n and self.items[self.focus].focusable:
                return
            self.focus = (self.focus + d) % n

    @property
    def focused(self):
        if 0 <= self.focus < len(self.items) and self.items[self.focus].focusable:
            return self.items[self.focus]
        return None

    def move(self, d):
        n = len(self.items)
        for _ in range(n):
            self.focus = (self.focus + d) % n
            if self.items[self.focus].focusable:
                return

    def focus_key(self, key):
        for i, it in enumerate(self.items):
            if it.key == key and it.focusable:
                self.focus = i
                return True
        return False

    def handle(self, action):
        return feedback(self._handle(action))

    def _handle(self, action):
        if action == inp.UI_UP:
            self.move(-1)
            return ("moved", self.focused.key if self.focused else None)
        if action == inp.UI_DOWN:
            self.move(1)
            return ("moved", self.focused.key if self.focused else None)
        if isinstance(action, inp.UIEvent) and action.kind in (inp.POINT, inp.CLICK):
            for i, it in enumerate(self.items):
                if it.focusable and it.rect.collidepoint(action.value):
                    moved = i != self.focus
                    self.focus = i
                    if action.kind == inp.CLICK:
                        return it.handle(action)
                    return ("moved", it.key) if moved else None
            return None
        item = self.focused
        return item.handle(action) if item is not None else None

    def draw(self, surface):
        for i, it in enumerate(self.items):
            focused = i == self.focus and self.focus_visible
            if self.style == "menu" and isinstance(it, Button):
                _draw_menu_button(surface, it, focused)
            else:
                it.draw(surface, it.rect, focused)


def Menu(items, rect, row_h=MENU_ROW_H, gap=0, focus=0):
    """Form di pulsanti grandi centrati (menu principale, pausa, AI lab)."""
    return Form(items, rect, row_h=row_h, gap=gap, style="menu", focus=focus)


def _draw_menu_button(surface, it, focused):
    r = it.rect
    if not it.enabled:
        col = theme.FAINT
    else:
        col = theme.ACCENT if focused else theme.MUTED
    if focused:
        theme.fill_alpha(surface, r, theme.FOCUS_DARK, 110)
        pygame.draw.line(surface, theme.FOCUS, (r.x, r.y), (r.x, r.bottom - 1))
        pygame.draw.line(surface, theme.FOCUS, (r.right - 1, r.y), (r.right - 1, r.bottom - 1))
        w = T.width(it.label, "big")
        T.draw(surface, (r.centerx - w // 2 - L.g(2), r.y + 4), ">", theme.FOCUS, "big")
        T.draw(surface, (r.centerx + w // 2 + L.g(1) + 2, r.y + 4), "<", theme.FOCUS, "big")
    T.draw(surface, (r.centerx, r.y + 4), it.label, col, "big", align="center")


class ConfirmDialog:
    """Dialogo si'/no: sinistra/destra spostano il focus, indietro = no."""

    def __init__(self, title, message, yes=S.YES, no=S.NO, default_yes=False):
        self.title = title
        self.message = message
        self.rect = L.centered(44, 13)
        bw = L.g(12)
        by = self.rect.bottom - L.g(4)
        cx = self.rect.centerx
        self.buttons = [Button(yes, "yes"), Button(no, "no")]
        self.buttons[0].rect = pygame.Rect(cx - bw - L.g(1), by, bw, L.g(2))
        self.buttons[1].rect = pygame.Rect(cx + L.g(1), by, bw, L.g(2))
        self.focus = 0 if default_yes else 1

    def handle(self, action):
        if action in (inp.UI_LEFT, inp.UI_RIGHT):
            self.focus = 1 - self.focus
            ui_sound("ui_move")
            return None
        if action == inp.UI_CONFIRM:
            ui_sound("ui_accept" if self.buttons[self.focus].key == "yes" else "ui_back")
            return ("activate", self.buttons[self.focus].key)
        if action in (inp.UI_BACK, inp.PAUSE):
            ui_sound("ui_back")
            return ("activate", "no")
        if isinstance(action, inp.UIEvent) and action.kind in (inp.POINT, inp.CLICK):
            for i, b in enumerate(self.buttons):
                if b.rect.collidepoint(action.value):
                    moved = i != self.focus
                    self.focus = i
                    if action.kind == inp.CLICK:
                        ui_sound("ui_accept" if b.key == "yes" else "ui_back")
                        return ("activate", b.key)
                    if moved:
                        ui_sound("ui_move")
        return None

    def draw(self, surface):
        theme.veil(surface, 120)
        r = self.rect
        theme.panel(surface, r, accent=theme.ACCENT, alpha=250)
        theme.glow_line(surface, r.x + L.g(1), r.right - L.g(1) - 1, r.y + L.g(3) + 4)
        T.draw(surface, (r.centerx, r.y + L.g(1) + 4), self.title, theme.ACCENT, "big",
               align="center")
        T.draw_wrapped(surface, (r.x + L.g(2), r.y + L.g(5), r.width - L.g(4)), self.message,
                       theme.MUTED, align="center")
        for i, b in enumerate(self.buttons):
            f = i == self.focus
            br = b.rect
            theme.panel(surface, br, focused=f)
            T.draw(surface, (br.centerx, br.y + 4), b.label, theme.ACCENT if f else theme.MUTED,
                   align="center")


class Table:
    """Tabella con colonne ad ancore: [(intestazione, x relativa, allineamento)]."""

    def __init__(self, columns, row_h=L.g(2) - 2):
        self.columns = columns
        self.row_h = row_h

    def draw(self, surface, rect, rows, highlight=-1, empty=None):
        rect = pygame.Rect(rect)
        for header, x, align in self.columns:
            T.draw(surface, (rect.x + x, rect.y), header, theme.DIM, align=align)
        y0 = rect.y + L.g(2)
        pygame.draw.line(surface, theme.LINE, (rect.x, y0 - 4), (rect.right - 1, y0 - 4))
        if not rows and empty:
            T.draw(surface, (rect.centerx, y0 + L.g(2)), empty, theme.DIM, align="center")
            return
        for i, row in enumerate(rows):
            y = y0 + i * self.row_h
            hl = i == highlight
            if hl:
                band = pygame.Rect(rect.x - 4, y - 3, rect.width + 8, self.row_h)
                theme.fill_alpha(surface, band, theme.ACCENT_DARK, 160)
                pygame.draw.rect(surface, theme.ACCENT, band, 1)
            elif i % 2:
                theme.fill_alpha(surface, (rect.x - 4, y - 3, rect.width + 8, self.row_h),
                                 theme.C["n2"], 110)
            for (header, x, align), cell in zip(self.columns, row):
                col = theme.ACCENT if hl else theme.TEXT
                T.draw(surface, (rect.x + x, y), str(cell), col, align=align)


class Toasts:
    """Messaggi brevi in basso al centro, sopra la barra dei comandi."""

    DURATION_MS = 2200

    def __init__(self):
        self.items = []   # [testo, colore, ms rimasti]

    def push(self, text, color=theme.TEXT):
        if not text:
            return
        self.items = [i for i in self.items if i[0] != text][-2:]
        self.items.append([text, color, self.DURATION_MS])

    def update(self, dt):
        for i in self.items:
            i[2] -= dt
        self.items = [i for i in self.items if i[2] > 0]

    def draw(self, surface):
        y = L.FOOTER.y - L.g(3)
        for text, color, _left in reversed(self.items):
            w = T.width(text) + L.g(3)
            r = pygame.Rect(L.W // 2 - w // 2, y, w, L.g(2) + 2)
            theme.panel(surface, r, accent=color, alpha=230)
            T.draw(surface, (r.centerx, r.y + 5), text, color, align="center")
            y -= L.g(3)
