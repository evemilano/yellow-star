"""Input astratto: azioni di gioco e di interfaccia da tastiera, gamepad e mouse.

Il gioco non legge piu' i tasti: chiede azioni a `InputManager`.
- Azioni di gioco: MOVE_UP/DOWN/LEFT/RIGHT e FIRE (tenute), MISSILE e BOMB
  (impulsi: valgono per il primo passo di simulazione dopo la pressione),
  PAUSE (impulso).
- Azioni di interfaccia: UI_UP/DOWN/LEFT/RIGHT, UI_CONFIRM, UI_BACK,
  UI_DELETE, UI_PREV/UI_NEXT (cambio scheda), UI_FULLSCREEN (impulsi).
- Eventi di interfaccia (`UIEvent`): puntatore del mouse (POINT, CLICK),
  testo digitato (TEXT), tasto o pulsante catturato per il rebinding
  (CAPTURED, CAPTURE_CANCEL).

Tastiera (default): frecce o WASD, Space/Z sparo, M/X missile, B/C bomba,
Esc/P pausa, Invio conferma, Esc indietro, Backspace cancella, F11 schermo
intero. Le azioni di gioco (`REBINDABLE`) si rimappano con `rebind_key`
(slot primario, conflitti risolti scambiando i tasti); la navigazione dei
menu usa tasti fissi (frecce, Invio, Esc, Backspace) e Esc mette sempre in
pausa: nessuna rimappatura puo' chiudere fuori il giocatore (anti-lockout).

Gamepad con `pygame._sdl2.controller` (layout Xbox: stick sinistro o croce
per muoversi, A sparo, X/RB missile, B/LB bomba, Start pausa; nei menu A
conferma, B indietro, LB/RB cambiano scheda), con ripiego su
`pygame.joystick` (pulsanti 0-7 letti come A, B, X, Y, LB, RB, Back,
Start). Sparo, missile e bomba si rimappano per nome di pulsante
(`rebind_pad`); Start, A e B nei menu restano fissi.

`game_actions()` restituisce il dict di azioni di una nave del World
(contratto di src/ai/controller.py). Con direzioni opposte tenute vincono
giu' e destra (precedenza storica): e' anche l'azione che registra
HumanRecorder, perche' e' quella che il World riceve.

`key_state` (default `pygame.key.get_pressed`) e' iniettabile: i test
headless passano tasti scriptati.
"""

from collections import namedtuple

import pygame

# ── Azioni ──
MOVE_UP = "move_up"
MOVE_DOWN = "move_down"
MOVE_LEFT = "move_left"
MOVE_RIGHT = "move_right"
FIRE = "fire"
MISSILE = "missile"
BOMB = "bomb"
PAUSE = "pause"
UI_UP = "ui_up"
UI_DOWN = "ui_down"
UI_LEFT = "ui_left"
UI_RIGHT = "ui_right"
UI_CONFIRM = "ui_confirm"
UI_BACK = "ui_back"
UI_DELETE = "ui_delete"
UI_PREV = "ui_prev"
UI_NEXT = "ui_next"
UI_FULLSCREEN = "ui_fullscreen"

GAME_ACTIONS = (MOVE_UP, MOVE_DOWN, MOVE_LEFT, MOVE_RIGHT, FIRE, MISSILE, BOMB, PAUSE)
UI_ACTIONS = (UI_UP, UI_DOWN, UI_LEFT, UI_RIGHT, UI_CONFIRM, UI_BACK, UI_DELETE,
              UI_PREV, UI_NEXT, UI_FULLSCREEN)

# Azioni rimappabili da tastiera (Options > Controls)
REBINDABLE = (MOVE_UP, MOVE_DOWN, MOVE_LEFT, MOVE_RIGHT, FIRE, MISSILE, BOMB, PAUSE)
# Azioni rimappabili sul gamepad (il movimento e' sempre stick e croce)
PAD_REBINDABLE = (FIRE, MISSILE, BOMB)

# ── Eventi di interfaccia ──
UIEvent = namedtuple("UIEvent", "kind value")
POINT = "point"            # value = (x, y) logici
CLICK = "click"            # value = (x, y) logici
TEXT = "text"              # value = carattere digitato
CAPTURED = "captured"      # value = ('key', codice) o ('pad', nome pulsante)
CAPTURE_CANCEL = "capture_cancel"

DEFAULT_KEYS = {
    MOVE_UP: (pygame.K_UP, pygame.K_w),
    MOVE_DOWN: (pygame.K_DOWN, pygame.K_s),
    MOVE_LEFT: (pygame.K_LEFT, pygame.K_a),
    MOVE_RIGHT: (pygame.K_RIGHT, pygame.K_d),
    FIRE: (pygame.K_SPACE, pygame.K_z),
    MISSILE: (pygame.K_m, pygame.K_x),
    BOMB: (pygame.K_b, pygame.K_c),
    PAUSE: (pygame.K_p,),
    UI_UP: (pygame.K_UP, pygame.K_w),
    UI_DOWN: (pygame.K_DOWN, pygame.K_s),
    UI_LEFT: (pygame.K_LEFT, pygame.K_a),
    UI_RIGHT: (pygame.K_RIGHT, pygame.K_d),
    UI_CONFIRM: (pygame.K_RETURN, pygame.K_KP_ENTER),
    UI_BACK: (pygame.K_ESCAPE,),
    UI_DELETE: (pygame.K_BACKSPACE,),
    UI_PREV: (pygame.K_PAGEUP,),
    UI_NEXT: (pygame.K_PAGEDOWN,),
    UI_FULLSCREEN: (pygame.K_F11,),
}

# Tasti sempre attivi per un'azione, oltre alla mappatura (anti-lockout)
LOCKED_KEYS = {PAUSE: (pygame.K_ESCAPE,)}
# Tasti che non si possono assegnare alle azioni di gioco
RESERVED_KEYS = frozenset((pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER,
                           pygame.K_F11, pygame.K_BACKSPACE))
# In modalita' testo questi tasti restano azioni (il resto e' solo testo)
_TEXT_MODE_KEYS = frozenset((pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT,
                             pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE,
                             pygame.K_BACKSPACE, pygame.K_F11))

# Pulsanti del layout game controller (SDL GameController, layout Xbox)
_CB = {
    "a": getattr(pygame, "CONTROLLER_BUTTON_A", 0),
    "b": getattr(pygame, "CONTROLLER_BUTTON_B", 1),
    "x": getattr(pygame, "CONTROLLER_BUTTON_X", 2),
    "y": getattr(pygame, "CONTROLLER_BUTTON_Y", 3),
    "back": getattr(pygame, "CONTROLLER_BUTTON_BACK", 4),
    "start": getattr(pygame, "CONTROLLER_BUTTON_START", 6),
    "lb": getattr(pygame, "CONTROLLER_BUTTON_LEFTSHOULDER", 9),
    "rb": getattr(pygame, "CONTROLLER_BUTTON_RIGHTSHOULDER", 10),
    "up": getattr(pygame, "CONTROLLER_BUTTON_DPAD_UP", 11),
    "down": getattr(pygame, "CONTROLLER_BUTTON_DPAD_DOWN", 12),
    "left": getattr(pygame, "CONTROLLER_BUTTON_DPAD_LEFT", 13),
    "right": getattr(pygame, "CONTROLLER_BUTTON_DPAD_RIGHT", 14),
}
_CB_NAME = {v: k for k, v in _CB.items()}
_AXIS_LX = getattr(pygame, "CONTROLLER_AXIS_LEFTX", 0)
_AXIS_LY = getattr(pygame, "CONTROLLER_AXIS_LEFTY", 1)
_AXIS_RT = getattr(pygame, "CONTROLLER_AXIS_TRIGGERRIGHT", 5)

# Ripiego joystick generico: indice del pulsante -> nome del layout Xbox
JOY_BUTTON_NAMES = {0: "a", 1: "b", 2: "x", 3: "y", 4: "lb", 5: "rb", 6: "back", 7: "start"}
JOY_FIRE_BUTTON = 0

# Azioni di gioco rimappabili sul gamepad, per nome di pulsante
DEFAULT_PAD = {
    FIRE: ("a",),
    MISSILE: ("x", "rb"),
    BOMB: ("b", "lb"),
}
# Pulsanti che si possono assegnare alle azioni del gamepad
PAD_ASSIGNABLE = ("a", "b", "x", "y", "lb", "rb")
# Pulsanti fissi: pausa e navigazione dei menu
_PAD_FIXED = {
    "start": (PAUSE,),
    "a": (UI_CONFIRM,),
    "b": (UI_BACK,),
    "back": (UI_BACK,),
    "lb": (UI_PREV,),
    "rb": (UI_NEXT,),
    "up": (UI_UP,), "down": (UI_DOWN,), "left": (UI_LEFT,), "right": (UI_RIGHT,),
}

# Compatibilita': impulsi dai pulsanti con la mappatura di default
DEFAULT_PAD_PRESS = {
    _CB["x"]: (MISSILE,), _CB["rb"]: (MISSILE,),
    _CB["b"]: (BOMB, UI_BACK), _CB["lb"]: (BOMB,),
    _CB["start"]: (PAUSE,),
    _CB["a"]: (UI_CONFIRM,),
    _CB["up"]: (UI_UP,), _CB["down"]: (UI_DOWN,),
    _CB["left"]: (UI_LEFT,), _CB["right"]: (UI_RIGHT,),
}

STICK_DEADZONE = 0.45   # frazione dell'escursione dello stick
TRIGGER_THRESHOLD = 0.5

# Etichette brevi dei tasti (glifi dell'interfaccia, font ASCII)
_KEY_LABELS = {
    "return": "ENTER", "escape": "ESC", "space": "SPACE", "backspace": "BKSP",
    "left shift": "LSHIFT", "right shift": "RSHIFT", "left ctrl": "LCTRL",
    "right ctrl": "RCTRL", "left alt": "LALT", "right alt": "RALT", "tab": "TAB",
    "page up": "PGUP", "page down": "PGDN", "keypad enter": "ENTER",
}


def key_label(key):
    """Etichetta breve di un tasto (es. 'SPACE', 'UP', 'M')."""
    if key is None:
        return "-"
    try:
        name = pygame.key.name(key)
    except (pygame.error, TypeError, ValueError):
        name = ""
    if not name:
        return f"#{key}"
    label = _KEY_LABELS.get(name)
    if label is None:
        label = name.upper().replace("KEYPAD ", "KP")
    return label[:6]


def pad_label(name):
    """Etichetta di un pulsante del gamepad per nome ('a' -> 'A')."""
    return {"lb": "LB", "rb": "RB", "start": "START", "back": "BACK"}.get(name, str(name).upper())


class InputManager:
    """Stato degli input del frame e azioni astratte."""

    def __init__(self, key_state=None, gamepad=True):
        self.key_state = key_state or pygame.key.get_pressed
        self.keys = {a: tuple(k) for a, k in DEFAULT_KEYS.items()}
        self.pad = {a: tuple(b) for a, b in DEFAULT_PAD.items()}
        self._pressed = set()        # impulsi del frame (UI, pausa)
        self._pulse_missile = False  # impulsi di gioco non ancora consumati
        self._pulse_bomb = False
        self.text = ""               # testo digitato nel frame
        self.text_mode = False       # True: i tasti stampabili sono solo testo
        self.capture = None          # None, 'key' o 'pad': cattura per il rebinding
        self.last_device = "keyboard"  # 'keyboard' o 'pad': glifi dell'interfaccia
        self._controllers = {}       # instance_id -> Controller
        self._joysticks = {}         # instance_id -> Joystick (ripiego)
        self._pad_nav = {}           # direzioni dello stick gia' segnalate (menu)
        self._ctrl_mod = None
        self._rebuild_lookup()
        if gamepad:
            self._init_gamepads()

    # ── configurazione ──

    def _rebuild_lookup(self):
        """Tabella tasto -> azioni (mappatura + tasti fissi)."""
        lookup = {}
        for action, keys in self.keys.items():
            for k in keys + LOCKED_KEYS.get(action, ()):
                acts = lookup.setdefault(k, [])
                if action not in acts:
                    acts.append(action)
        self._key_lookup = {k: tuple(v) for k, v in lookup.items()}

    def bind(self, action, *keys):
        """Rimappa i tasti di un'azione (senza controlli: test e strumenti)."""
        self.keys[action] = tuple(keys)
        self._rebuild_lookup()

    def rebind_key(self, action, key):
        """Assegna `key` come tasto primario di `action`.

        Ritorna (esito, altra azione): esito 'ok', 'swapped' (il tasto era
        di un'altra azione, che riceve il vecchio tasto primario), 'reserved'
        (tasto di sistema) o 'invalid'. Ogni azione di gioco resta con
        almeno un tasto.
        """
        if action not in REBINDABLE:
            return "invalid", None
        if key in RESERVED_KEYS:
            return "reserved", None
        old = self.keys.get(action, ())
        old_primary = old[0] if old else None
        other = None
        for a in REBINDABLE:
            if a != action and key in self.keys.get(a, ()):
                other = a
                was_primary = self.keys[a][0] == key
                rest = tuple(k for k in self.keys[a] if k != key)
                if (was_primary or not rest) and old_primary is not None \
                        and old_primary != key and old_primary not in rest:
                    # Era il tasto primario (o l'unico): scambio dei tasti
                    rest = (old_primary,) + rest
                self.keys[a] = rest
        self.keys[action] = (key,) + tuple(k for k in old[1:] if k != key)
        self._ensure_bound()
        self._rebuild_lookup()
        return ("swapped" if other else "ok"), other

    def rebind_pad(self, action, button):
        """Assegna il pulsante `button` (nome) come primario di `action`.

        Stessi esiti di `rebind_key`; Start e i pulsanti della croce non si
        assegnano ('reserved').
        """
        if action not in PAD_REBINDABLE:
            return "invalid", None
        if button not in PAD_ASSIGNABLE:
            return "reserved", None
        old = self.pad.get(action, ())
        old_primary = old[0] if old else None
        other = None
        for a in PAD_REBINDABLE:
            if a != action and button in self.pad.get(a, ()):
                other = a
                rest = tuple(b for b in self.pad[a] if b != button)
                if (not rest or self.pad[a][0] == button) and old_primary \
                        and old_primary != button and old_primary not in rest:
                    rest = (old_primary,) + rest
                self.pad[a] = rest
        self.pad[action] = (button,) + tuple(b for b in old[1:] if b != button)
        return ("swapped" if other else "ok"), other

    def _ensure_bound(self):
        """Anti-lockout: un'azione di gioco senza tasti torna al default."""
        for a in REBINDABLE:
            if not self.keys.get(a):
                used = {k for b in REBINDABLE if b != a for k in self.keys.get(b, ())}
                self.keys[a] = tuple(k for k in DEFAULT_KEYS[a] if k not in used) \
                    or DEFAULT_KEYS[a][:1]

    def reset_bindings(self):
        """Mappatura di default di tastiera e gamepad."""
        self.keys = {a: tuple(k) for a, k in DEFAULT_KEYS.items()}
        self.pad = {a: tuple(b) for a, b in DEFAULT_PAD.items()}
        self._rebuild_lookup()

    def bindings(self):
        """Mappatura rimappabile in forma serializzabile (settings.json)."""
        return {
            "keys": {a: list(self.keys.get(a, ())) for a in REBINDABLE},
            "pad": {a: list(self.pad.get(a, ())) for a in PAD_REBINDABLE},
        }

    def load_bindings(self, data):
        """Applica una mappatura salvata, ignorando le voci non valide."""
        self.reset_bindings()
        if not isinstance(data, dict):
            return
        keys = data.get("keys")
        if isinstance(keys, dict):
            for a in REBINDABLE:
                codes = keys.get(a)
                if isinstance(codes, list):
                    valid = tuple(c for c in codes if isinstance(c, int)
                                  and not isinstance(c, bool) and c not in RESERVED_KEYS)
                    if valid:
                        self.keys[a] = valid[:2]
        pad = data.get("pad")
        if isinstance(pad, dict):
            for a in PAD_REBINDABLE:
                names = pad.get(a)
                if isinstance(names, list):
                    valid = tuple(n for n in names if n in PAD_ASSIGNABLE)
                    if valid:
                        self.pad[a] = valid[:2]
        self._ensure_bound()
        self._rebuild_lookup()

    # ── glifi ──

    def key_glyph(self, action):
        """Etichetta del tasto primario di un'azione."""
        keys = self.keys.get(action) or LOCKED_KEYS.get(action, ())
        return key_label(keys[0]) if keys else "-"

    def pad_glyph(self, action):
        if action == PAUSE:
            return "START"
        if action in (UI_CONFIRM,):
            return "A"
        if action in (UI_BACK,):
            return "B"
        buttons = self.pad.get(action, ())
        return pad_label(buttons[0]) if buttons else "-"

    def glyph(self, action):
        """Glifo dell'azione per l'ultimo dispositivo usato."""
        if self.last_device == "pad":
            return self.pad_glyph(action)
        return self.key_glyph(action)

    # ── dispositivi ──

    def _init_gamepads(self):
        try:
            from pygame._sdl2 import controller as ctrl
            ctrl.init()
            self._ctrl_mod = ctrl
        except (ImportError, pygame.error, AttributeError):
            self._ctrl_mod = None
        try:
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            count = pygame.joystick.get_count()
        except pygame.error:
            return
        for i in range(count):
            self._add_device(i)

    def _add_device(self, index):
        """Apre il dispositivo `index` come controller, o come joystick."""
        ctrl = self._ctrl_mod
        try:
            if ctrl is not None and ctrl.is_controller(index):
                c = ctrl.Controller(index)
                self._controllers[c.as_joystick().get_instance_id()] = c
                return
            j = pygame.joystick.Joystick(index)
            self._joysticks[j.get_instance_id()] = j
        except (pygame.error, AttributeError, IndexError):
            pass

    @property
    def gamepads(self):
        """Numero di gamepad aperti (controller + joystick)."""
        return len(self._controllers) + len(self._joysticks)

    # ── eventi ──

    def begin_frame(self):
        """Azzera gli impulsi di interfaccia e il testo del frame precedente."""
        self._pressed.clear()
        self.text = ""

    def _press(self, actions):
        for a in actions:
            self._pressed.add(a)
            if a == MISSILE:
                self._pulse_missile = True
            elif a == BOMB:
                self._pulse_bomb = True

    def _pad_actions(self, name):
        """Azioni di un pulsante (per nome): mappatura di gioco + pulsanti fissi."""
        acts = [a for a in PAD_REBINDABLE if name in self.pad.get(a, ())]
        for a in _PAD_FIXED.get(name, ()):
            if a not in acts:
                acts.append(a)
        return tuple(acts)

    def handle_event(self, event):
        """Aggiorna lo stato con un evento pygame; ritorna le azioni premute.

        Gli eventi di interfaccia (mouse, testo, cattura) sono in
        `translate`; qui solo le azioni (stringhe).
        """
        return tuple(a for a in self.translate(event) if isinstance(a, str))

    def translate(self, event):
        """Azioni e UIEvent di un evento pygame (aggiorna anche lo stato)."""
        etype = event.type
        out = []
        actions = ()
        if etype == pygame.KEYDOWN:
            self.last_device = "keyboard"
            key = event.key
            ch = getattr(event, "unicode", "")
            if self.capture == "key":
                if key == pygame.K_ESCAPE:
                    out.append(UIEvent(CAPTURE_CANCEL, None))
                else:
                    out.append(UIEvent(CAPTURED, ("key", key)))
                return tuple(out)
            if self.capture == "pad" and key == pygame.K_ESCAPE:
                out.append(UIEvent(CAPTURE_CANCEL, None))
                return tuple(out)
            printable = bool(ch) and ch.isprintable()
            if printable:
                self.text += ch
                out.append(UIEvent(TEXT, ch))
            if self.text_mode and printable and key not in _TEXT_MODE_KEYS:
                return tuple(out)
            actions = self._key_lookup.get(key, ())
        elif etype == getattr(pygame, "CONTROLLERBUTTONDOWN", -1):
            self.last_device = "pad"
            name = _CB_NAME.get(event.button)
            if self.capture == "pad" and name is not None:
                out.append(UIEvent(CAPTURED, ("pad", name)))
                return tuple(out)
            actions = self._pad_actions(name) if name else ()
        elif etype == pygame.JOYBUTTONDOWN and getattr(event, "instance_id", None) in self._joysticks:
            self.last_device = "pad"
            name = JOY_BUTTON_NAMES.get(event.button)
            if self.capture == "pad" and name is not None:
                out.append(UIEvent(CAPTURED, ("pad", name)))
                return tuple(out)
            actions = self._pad_actions(name) if name else ()
        elif etype == pygame.JOYHATMOTION and getattr(event, "instance_id", None) in self._joysticks:
            self.last_device = "pad"
            hx, hy = event.value
            actions = ((UI_LEFT,) if hx < 0 else (UI_RIGHT,) if hx > 0 else ()) + \
                      ((UI_UP,) if hy > 0 else (UI_DOWN,) if hy < 0 else ())
        elif etype == pygame.MOUSEMOTION:
            out.append(UIEvent(POINT, tuple(event.pos)))
        elif etype == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            out.append(UIEvent(CLICK, tuple(event.pos)))
        elif etype == getattr(pygame, "CONTROLLERDEVICEADDED", -1):
            self._add_device(event.device_index)
        elif etype == pygame.JOYDEVICEADDED:
            # I game controller arrivano anche da CONTROLLERDEVICEADDED: qui
            # solo i joystick generici (il dict per instance_id evita doppioni)
            ctrl = self._ctrl_mod
            try:
                is_ctrl = ctrl is not None and ctrl.is_controller(event.device_index)
            except (pygame.error, AttributeError):
                is_ctrl = False
            if not is_ctrl:
                self._add_device(event.device_index)
        elif etype in (getattr(pygame, "CONTROLLERDEVICEREMOVED", -1), pygame.JOYDEVICEREMOVED):
            iid = getattr(event, "instance_id", None)
            self._controllers.pop(iid, None)
            self._joysticks.pop(iid, None)
        if actions:
            self._press(actions)
            out.extend(actions)
        return tuple(out)

    def poll_stick_navigation(self):
        """Impulsi UI_* dallo stick sinistro (una volta per inclinazione).

        Ritorna le azioni nuove di questo frame.
        """
        if not self._controllers and not self._joysticks:
            return ()
        h, v = self._pad_axes()
        new = []
        for name, active, action in (("l", h < 0, UI_LEFT), ("r", h > 0, UI_RIGHT),
                                     ("u", v < 0, UI_UP), ("d", v > 0, UI_DOWN)):
            if active and not self._pad_nav.get(name):
                new.append(action)
            self._pad_nav[name] = active
        if new:
            self.last_device = "pad"
            self._press(new)
        return tuple(new)

    def pressed(self, action):
        """True se `action` e' stata premuta in questo frame."""
        return action in self._pressed

    # ── stato tenuto ──

    def _held_keys(self, action, state):
        for k in self.keys.get(action, ()) + LOCKED_KEYS.get(action, ()):
            try:
                if state[k]:
                    return True
            except IndexError:
                continue
        return False

    def _pad_axes(self):
        """(orizzontale, verticale) in -1/0/1 da stick e croce dei gamepad."""
        h = v = 0
        for c in self._controllers.values():
            try:
                x = c.get_axis(_AXIS_LX) / 32767.0
                y = c.get_axis(_AXIS_LY) / 32767.0
                if c.get_button(_CB["left"]):
                    x = -1.0
                if c.get_button(_CB["right"]):
                    x = 1.0
                if c.get_button(_CB["up"]):
                    y = -1.0
                if c.get_button(_CB["down"]):
                    y = 1.0
            except pygame.error:
                continue
            h = h or (-1 if x < -STICK_DEADZONE else 1 if x > STICK_DEADZONE else 0)
            v = v or (-1 if y < -STICK_DEADZONE else 1 if y > STICK_DEADZONE else 0)
        for j in self._joysticks.values():
            try:
                x = j.get_axis(0) if j.get_numaxes() > 0 else 0.0
                y = j.get_axis(1) if j.get_numaxes() > 1 else 0.0
                if j.get_numhats() > 0:
                    hx, hy = j.get_hat(0)
                    x = hx or x
                    y = -hy or y
            except pygame.error:
                continue
            h = h or (-1 if x < -STICK_DEADZONE else 1 if x > STICK_DEADZONE else 0)
            v = v or (-1 if y < -STICK_DEADZONE else 1 if y > STICK_DEADZONE else 0)
        return h, v

    def _pad_fire(self):
        fire = self.pad.get(FIRE, ())
        for c in self._controllers.values():
            try:
                if any(c.get_button(_CB[b]) for b in fire) \
                        or c.get_axis(_AXIS_RT) / 32767.0 > TRIGGER_THRESHOLD:
                    return True
            except pygame.error:
                continue
        joy_fire = [i for i, n in JOY_BUTTON_NAMES.items() if n in fire]
        for j in self._joysticks.values():
            try:
                n = j.get_numbuttons()
                if any(i < n and j.get_button(i) for i in joy_fire):
                    return True
            except pygame.error:
                continue
        return False

    def game_actions(self, consume=True):
        """Dict di azioni della nave per il prossimo passo di simulazione.

        Missile e bomba valgono come impulso: `consume` li azzera, cosi' un
        frame con piu' passi li applica solo al primo.
        """
        state = self.key_state()
        vertical = 0
        if self._held_keys(MOVE_UP, state):
            vertical = -1
        if self._held_keys(MOVE_DOWN, state):
            vertical = 1
        horizontal = 0
        if self._held_keys(MOVE_LEFT, state):
            horizontal = -1
        if self._held_keys(MOVE_RIGHT, state):
            horizontal = 1
        if self._controllers or self._joysticks:
            ph, pv = self._pad_axes()
            vertical = vertical or pv
            horizontal = horizontal or ph
            shoot = self._held_keys(FIRE, state) or self._pad_fire()
        else:
            shoot = self._held_keys(FIRE, state)
        actions = {
            'vertical': vertical,
            'horizontal': horizontal,
            'shoot': bool(shoot),
            'missile': self._pulse_missile,
            'bomb': self._pulse_bomb,
        }
        if consume:
            self._pulse_missile = False
            self._pulse_bomb = False
        return actions

    def clear_pulses(self):
        """Scarta gli impulsi di gioco non consumati (pausa, game over)."""
        self._pulse_missile = False
        self._pulse_bomb = False

    def set_pulses(self, missile=False, bomb=False):
        """Impulsi di gioco impostati da codice (test, replay)."""
        self._pulse_missile = bool(missile)
        self._pulse_bomb = bool(bomb)
