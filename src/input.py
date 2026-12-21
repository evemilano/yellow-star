"""Input astratto: azioni di gioco e di interfaccia da tastiera e gamepad.

Il gioco non legge piu' i tasti: chiede azioni a `InputManager`.
- Azioni di gioco: MOVE_UP/DOWN/LEFT/RIGHT e FIRE (tenute), MISSILE e BOMB
  (impulsi: valgono per il primo passo di simulazione dopo la pressione),
  PAUSE (impulso).
- Azioni di interfaccia: UI_UP/DOWN/LEFT/RIGHT, UI_CONFIRM, UI_BACK,
  UI_FULLSCREEN (impulsi) e il testo digitato (`text`, inserimento nome).

Tastiera (default, rimappabile con `bind`): frecce o WASD, Space/Z sparo,
M/X missile, B/C bomba, Esc/P pausa, Invio conferma, Esc indietro, F11
schermo intero. Gamepad con `pygame._sdl2.controller` (layout Xbox: stick
sinistro o croce per muoversi, A sparo, X/RB missile, B/LB bomba, Start
pausa; nei menu A conferma e B indietro), con ripiego su `pygame.joystick`
(pulsanti 0-3 come A/B/X/Y, 7 Start, assi 0-1 e hat 0) se il modulo
controller non c'e' o il dispositivo non e' un game controller.

`game_actions()` restituisce il dict di azioni di una nave del World
(contratto di src/ai/controller.py). Con direzioni opposte tenute vincono
giu' e destra (precedenza storica): e' anche l'azione che registra
HumanRecorder, perche' e' quella che il World riceve.

`key_state` (default `pygame.key.get_pressed`) e' iniettabile: i test
headless passano tasti scriptati.
"""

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
UI_FULLSCREEN = "ui_fullscreen"

GAME_ACTIONS = (MOVE_UP, MOVE_DOWN, MOVE_LEFT, MOVE_RIGHT, FIRE, MISSILE, BOMB, PAUSE)
UI_ACTIONS = (UI_UP, UI_DOWN, UI_LEFT, UI_RIGHT, UI_CONFIRM, UI_BACK, UI_FULLSCREEN)

DEFAULT_KEYS = {
    MOVE_UP: (pygame.K_UP, pygame.K_w),
    MOVE_DOWN: (pygame.K_DOWN, pygame.K_s),
    MOVE_LEFT: (pygame.K_LEFT, pygame.K_a),
    MOVE_RIGHT: (pygame.K_RIGHT, pygame.K_d),
    FIRE: (pygame.K_SPACE, pygame.K_z),
    MISSILE: (pygame.K_m, pygame.K_x),
    BOMB: (pygame.K_b, pygame.K_c),
    PAUSE: (pygame.K_ESCAPE, pygame.K_p),
    UI_UP: (pygame.K_UP, pygame.K_w),
    UI_DOWN: (pygame.K_DOWN, pygame.K_s),
    UI_LEFT: (pygame.K_LEFT, pygame.K_a),
    UI_RIGHT: (pygame.K_RIGHT, pygame.K_d),
    UI_CONFIRM: (pygame.K_RETURN, pygame.K_KP_ENTER),
    UI_BACK: (pygame.K_ESCAPE,),
    UI_FULLSCREEN: (pygame.K_F11,),
}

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
_AXIS_LX = getattr(pygame, "CONTROLLER_AXIS_LEFTX", 0)
_AXIS_LY = getattr(pygame, "CONTROLLER_AXIS_LEFTY", 1)
_AXIS_RT = getattr(pygame, "CONTROLLER_AXIS_TRIGGERRIGHT", 5)

# Impulsi dai pulsanti del controller
DEFAULT_PAD_PRESS = {
    _CB["x"]: (MISSILE,), _CB["rb"]: (MISSILE,),
    _CB["b"]: (BOMB, UI_BACK), _CB["lb"]: (BOMB,),
    _CB["start"]: (PAUSE,),
    _CB["a"]: (UI_CONFIRM,),
    _CB["up"]: (UI_UP,), _CB["down"]: (UI_DOWN,),
    _CB["left"]: (UI_LEFT,), _CB["right"]: (UI_RIGHT,),
}
# Ripiego joystick generico: 0=A 1=B 2=X 3=Y 4=LB 5=RB 7=Start
DEFAULT_JOY_PRESS = {
    2: (MISSILE,), 5: (MISSILE,),
    1: (BOMB, UI_BACK), 4: (BOMB,),
    7: (PAUSE,),
    0: (UI_CONFIRM,),
}
JOY_FIRE_BUTTON = 0

STICK_DEADZONE = 0.45   # frazione dell'escursione dello stick
TRIGGER_THRESHOLD = 0.5


class InputManager:
    """Stato degli input del frame e azioni astratte."""

    def __init__(self, key_state=None, gamepad=True):
        self.key_state = key_state or pygame.key.get_pressed
        self.keys = {a: tuple(k) for a, k in DEFAULT_KEYS.items()}
        self._pressed = set()        # impulsi del frame (UI, pausa)
        self._pulse_missile = False  # impulsi di gioco non ancora consumati
        self._pulse_bomb = False
        self.text = ""               # testo digitato nel frame
        self._controllers = {}       # instance_id -> Controller
        self._joysticks = {}         # instance_id -> Joystick (ripiego)
        self._pad_nav = {}           # direzioni dello stick gia' segnalate (menu)
        self._ctrl_mod = None
        if gamepad:
            self._init_gamepads()

    # ── configurazione ──

    def bind(self, action, *keys):
        """Rimappa i tasti di un'azione."""
        self.keys[action] = tuple(keys)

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

    def handle_event(self, event):
        """Aggiorna lo stato con un evento pygame; ritorna le azioni premute."""
        etype = event.type
        actions = ()
        if etype == pygame.KEYDOWN:
            actions = tuple(a for a, keys in self.keys.items() if event.key in keys)
            ch = getattr(event, "unicode", "")
            if ch and ch.isprintable():
                self.text += ch
        elif etype == getattr(pygame, "CONTROLLERBUTTONDOWN", -1):
            actions = DEFAULT_PAD_PRESS.get(event.button, ())
        elif etype == pygame.JOYBUTTONDOWN and event.instance_id in self._joysticks:
            actions = DEFAULT_JOY_PRESS.get(event.button, ())
        elif etype == pygame.JOYHATMOTION and event.instance_id in self._joysticks:
            hx, hy = event.value
            actions = ((UI_LEFT,) if hx < 0 else (UI_RIGHT,) if hx > 0 else ()) + \
                      ((UI_UP,) if hy > 0 else (UI_DOWN,) if hy < 0 else ())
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
        return actions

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
            self._press(new)
        return tuple(new)

    def pressed(self, action):
        """True se `action` e' stata premuta in questo frame."""
        return action in self._pressed

    # ── stato tenuto ──

    def _held_keys(self, action, state):
        for k in self.keys.get(action, ()):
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
        for c in self._controllers.values():
            try:
                if c.get_button(_CB["a"]) or c.get_axis(_AXIS_RT) / 32767.0 > TRIGGER_THRESHOLD:
                    return True
            except pygame.error:
                continue
        for j in self._joysticks.values():
            try:
                if j.get_numbuttons() > JOY_FIRE_BUTTON and j.get_button(JOY_FIRE_BUTTON):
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
