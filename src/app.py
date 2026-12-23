"""App: un solo ciclo, un solo pygame.event.get, un solo flip, scene a pila.

`App` possiede finestra, surface logica 640x360, InputManager,
AudioManager, Settings (settings.json), lo sfondo a biomi condiviso dei menu e
il WorldView condiviso delle partite. Ogni frame (`frame(dt)`):

1. `pump()`: l'unico `pygame.event.get()` del gioco. QUIT chiude, F11
   (UI_FULLSCREEN) alterna lo schermo intero ovunque; le azioni e gli
   UIEvent di ogni evento vanno alla scena in cima (`SceneManager.dispatch`);
2. `scenes.update(dt)`: solo la scena in cima avanza;
3. `audio.update()`, toast;
4. `draw_frame()`: le scene visibili (dalla prima opaca in su), la
   dissolvenza di 150 ms tra due scene, i toast;
5. `present()`: l'unico `pygame.display.flip()`.

Il trainer NEAT e' bloccante: durante il training la sua TrainerUI
(src/scenes/training.py) chiama gli stessi `pump()` e `present()`.

`Scene` e' l'interfaccia delle scene: `enter()`, `exit()`, `resume()`
(torna in cima), `handle(action)` (stringa di src/input.py o UIEvent),
`update(dt)` (ms), `draw(surface)`, `transparent` (si vede la scena sotto:
pausa, dialoghi) e `music` (brano della scena, None = quello della scena
sotto, '' = silenzio). La musica la sceglie l'App a ogni cambio di pila.

Suoni d'interfaccia: `App.ui_sound(evento)` e' l'aggancio unico (i widget
di src/ui/widgets.py lo chiamano con `feedback`); un UI_BACK che cambia la
scena in cima senza aver suonato niente suona `ui_back` (SceneManager.dispatch).
"""

import os

import pygame

from settings import FPS
from src import display
from src import input as inp
from src.ui import widgets
from src.ui.widgets import Toasts

FADE_MS = 150
MAX_FRAME_MS = 100      # un frame lungo (finestra trascinata) non recupera oltre


class Scene:
    """Interfaccia di una scena (vedi docstring del modulo)."""

    transparent = False
    music = None
    mouse = True          # cursore visibile

    def __init__(self, app):
        self.app = app
        self.active = False

    def enter(self):
        pass

    def exit(self):
        pass

    def resume(self):
        pass

    def handle(self, action):
        pass

    def update(self, dt):
        pass

    def draw(self, surface):
        pass


class SceneManager:
    """Pila di scene con push/pop/replace e dissolvenza di FADE_MS ms."""

    def __init__(self, app):
        self.app = app
        self.stack = []
        self.fade_ms = 0.0
        self._snap = None
        self.history = []    # nomi delle classi entrate (test di percorrenza)

    @property
    def top(self):
        return self.stack[-1] if self.stack else None

    def _transition(self):
        surf = self.app.logical
        if self._snap is None or self._snap.get_size() != surf.get_size():
            self._snap = pygame.Surface(surf.get_size())
        self._snap.blit(surf, (0, 0))
        self.fade_ms = FADE_MS

    def _enter(self, scene):
        scene.active = True
        self.history.append(type(scene).__name__)
        scene.enter()

    def _exit(self, scene):
        scene.active = False
        scene.exit()

    def push(self, scene):
        self._transition()
        self.stack.append(scene)
        self._enter(scene)
        self.app.on_stack_change()
        return scene

    def pop(self, scene=None):
        """Toglie la scena in cima (o `scene`, se e' in cima)."""
        if not self.stack or (scene is not None and self.stack[-1] is not scene):
            return None
        self._transition()
        old = self.stack.pop()
        self._exit(old)
        if self.stack:
            self.stack[-1].resume()
        self.app.on_stack_change()
        return old

    def replace(self, scene):
        self._transition()
        if self.stack:
            self._exit(self.stack.pop())
        self.stack.append(scene)
        self._enter(scene)
        self.app.on_stack_change()
        return scene

    def reset(self, scene):
        """Svuota la pila (dall'alto) e parte da `scene`."""
        self._transition()
        while self.stack:
            self._exit(self.stack.pop())
        self.stack.append(scene)
        self._enter(scene)
        self.app.on_stack_change()
        return scene

    def pop_to(self, cls):
        """Toglie le scene sopra la prima di classe `cls` (dall'alto)."""
        idx = next((i for i in range(len(self.stack) - 1, -1, -1)
                    if isinstance(self.stack[i], cls)), None)
        if idx is None or idx == len(self.stack) - 1:
            return self.top
        self._transition()
        while len(self.stack) > idx + 1:
            self._exit(self.stack.pop())
        self.stack[-1].resume()
        self.app.on_stack_change()
        return self.top

    def dispatch(self, actions):
        """Azioni di un evento alla scena in cima all'inizio dell'evento.

        Ogni azione arriva solo se la scena e' ancora in cima: Esc produce
        PAUSE e UI_BACK, e la pausa aperta da PAUSE non deve ricevere anche
        UI_BACK (che la chiuderebbe subito).
        """
        scene = self.top
        if scene is None:
            return
        for a in actions:
            if not scene.active or self.top is not scene:
                break
            if a == inp.UI_BACK:
                before = self.app.sound_marker()
                scene.handle(a)
                # indietro che chiude o cambia scena: ui_back, se la scena
                # non ha gia' suonato il suo (pause_out, dialogo, ...)
                if self.top is not scene and self.app.sound_marker() == before:
                    self.app.ui_sound("ui_back")
                continue
            scene.handle(a)

    def update(self, dt):
        if self.fade_ms > 0:
            self.fade_ms = max(0.0, self.fade_ms - dt)
        if self.top is not None:
            self.top.update(dt)

    def visible(self):
        """Scene da disegnare: dalla prima opaca dall'alto in su."""
        start = 0
        for i in range(len(self.stack) - 1, -1, -1):
            if not self.stack[i].transparent:
                start = i
                break
        return self.stack[start:]

    def draw(self, surface):
        for scene in self.visible():
            scene.draw(surface)
        if self.fade_ms > 0 and self._snap is not None:
            self._snap.set_alpha(int(255 * self.fade_ms / FADE_MS))
            surface.blit(self._snap, (0, 0))


class App:
    """Applicazione: finestra, input, audio, impostazioni e scene."""

    # Biomi dei menu costruiti in un thread; test e screenshot lo spengono
    # (tour.make_headless_app): build sincrone, frame deterministici
    threaded_backdrop = True

    def __init__(self, screen=None, settings=None, audio=None, input_manager=None):
        from src.user_settings import Settings
        if screen is None:
            screen = display.set_mode()
        self.screen = screen
        size = display.LOGICAL_SIZE
        self.logical = screen if screen.get_size() == size else pygame.Surface(size)
        self.settings = settings if settings is not None else Settings.load()
        if audio is None:
            from src.sounds import get_audio
            audio = get_audio()
        self.audio = audio
        self.input = input_manager if input_manager is not None else inp.InputManager()
        self.scenes = SceneManager(self)
        self.toasts = Toasts()
        self.clock = pygame.time.Clock()
        self.running = True
        self.frame_count = 0
        self.ui_sounds = 0          # suoni d'interfaccia richiesti (test, dispatch)
        widgets.set_ui_sound(self.ui_sound)
        self._backdrop = None
        self._view = None
        self.apply_settings()
        self.apply_video(initial=True)

    # ── risorse condivise ──

    @property
    def backdrop(self):
        """Sfondo dei menu (src/scenes/common.py), costruito al primo uso."""
        if self._backdrop is None:
            from src.scenes.common import Backdrop
            self._backdrop = Backdrop(threaded=self.threaded_backdrop)
            self._backdrop.bloom.enabled = self.settings.data["video"]["bloom"]
        return self._backdrop

    def wait_backgrounds(self):
        """Attende le build dei biomi in corso (uscita pulita: un thread non
        deve disegnare su surface dopo pygame.quit)."""
        if self._backdrop is not None:
            self._backdrop.biomes.wait()
        bg = getattr(self._view, "background", None)
        if bg is not None:
            bg.wait()

    def world_view(self):
        """WorldView condiviso delle partite, con gli effetti delle impostazioni."""
        if self._view is None:
            from src.gfx.view import WorldView
            # sfondo: i 7 biomi (src/parallax.py), che seguono biome_change
            self._view = WorldView()
            self._flash = self._view.fx.flash
        v = self.settings.data["video"]
        view = self._view
        view.bloom = v["bloom"]
        view.fx.shake_enabled = v["screen_shake"]
        view.fx.flash_enabled = True
        view.reduced_flashes = v["reduced_flashes"]
        view.high_contrast = v["high_contrast"]
        base = self._flash
        if v["reduced_flashes"]:
            # Flash ridotti: stessa durata, intensita' a un terzo
            view.fx.flash = lambda color="n7", frames=6, strength=0.5: \
                base(color, frames, strength * 0.3)
        else:
            view.fx.flash = base
        return view

    # ── impostazioni ──

    def apply_settings(self, audio=True, controls=True, video=False):
        data = self.settings.data
        if audio and hasattr(self.audio, "set_volume"):
            for bus in ("master", "music", "sfx"):
                self.audio.set_volume(bus, data["audio"][bus])
        if controls and hasattr(self.input, "load_bindings"):
            self.input.load_bindings(data["controls"])
        if video:
            self.apply_video()
        if self._view is not None:
            self.world_view()
        if self._backdrop is not None:
            self._backdrop.bloom.enabled = data["video"]["bloom"]

    def apply_video(self, initial=False):
        """Schermo intero e scala della finestra dalle impostazioni.

        All'avvio la scala automatica resta quella scelta da SDL; il vsync
        si applica solo all'apertura della finestra (main.py).
        """
        v = self.settings.data["video"]
        if bool(v["fullscreen"]) != display.is_fullscreen():
            display.toggle_fullscreen()
        if not display.is_fullscreen() and not (initial and v["scale"] == 0):
            self._apply_scale(v["scale"])

    @staticmethod
    def auto_scale():
        """Scala intera piu' grande che entra nel desktop (con margine)."""
        try:
            dw, dh = pygame.display.get_desktop_sizes()[0]
        except (pygame.error, IndexError, AttributeError):
            return 2
        w, h = display.LOGICAL_SIZE
        return max(1, min((dw - 64) // w, (dh - 96) // h))

    def _apply_scale(self, scale):
        if os.environ.get("SDL_VIDEODRIVER") == "dummy":
            return
        try:
            from pygame._sdl2.video import Window
            win = Window.from_display_module()
        except (ImportError, pygame.error, AttributeError):
            return
        s = scale or self.auto_scale()
        w, h = display.LOGICAL_SIZE
        try:
            win.size = (w * s, h * s)
            win.position = pygame.WINDOWPOS_CENTERED
        except (pygame.error, AttributeError, TypeError):
            pass

    def save_settings(self):
        if hasattr(self.input, "bindings"):
            self.settings.data["controls"] = self.input.bindings()
        self.settings.save()

    def ui_sound(self, event):
        """Suono d'interfaccia (ui_move, ui_accept, ui_back, ui_error, ...)."""
        self.ui_sounds += 1
        play = getattr(self.audio, "play", None)
        if play is not None:
            play(event)

    def sound_marker(self):
        """Contatore che cambia a ogni suono richiesto (dall'App o da altri,
        come pause_out di GameAudio, sull'AudioManager)."""
        stats = getattr(self.audio, "stats", None)
        total = sum(stats.values()) if isinstance(stats, dict) else 0
        return self.ui_sounds + total

    def toast(self, text, color=None):
        from src.ui import theme
        self.toasts.push(text, color or theme.TEXT)

    # ── pila ──

    def on_stack_change(self):
        """Musica e cursore della scena in cima."""
        track = None
        for scene in reversed(self.scenes.stack):
            if scene.music is not None:
                track = scene.music
                break
        if track:
            self.audio.play_music(track)
        elif track == "":
            self.audio.stop_music()
        top = self.scenes.top
        try:
            pygame.mouse.set_visible(bool(top is None or top.mouse))
        except pygame.error:
            pass

    # ── ciclo ──

    def pump(self):
        """L'unico pygame.event.get: ritorna [(evento, azioni)] del frame."""
        im = self.input
        im.begin_frame()
        out = []
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                continue
            actions = im.translate(event)
            if inp.UI_FULLSCREEN in actions:
                self.toggle_fullscreen()
                actions = tuple(a for a in actions if a != inp.UI_FULLSCREEN)
            out.append((event, actions))
        nav = im.poll_stick_navigation()
        if nav:
            out.append((None, nav))
        return out

    def toggle_fullscreen(self):
        display.toggle_fullscreen()
        self.settings.set("video", "fullscreen", display.is_fullscreen())

    def dispatch(self, actions):
        """Azioni sintetiche (test, screenshot) come se venissero da un evento."""
        if isinstance(actions, (str, inp.UIEvent)):
            actions = (actions,)
        self.scenes.dispatch(tuple(actions))

    def frame(self, dt):
        """Un frame completo: eventi, update, disegno e flip."""
        dt = min(MAX_FRAME_MS, dt)
        for _event, actions in self.pump():
            if actions:
                self.scenes.dispatch(actions)
        self.tick(dt)
        self.present()

    def tick(self, dt):
        """Update e disegno senza eventi ne' flip (test e screenshot)."""
        self.frame_count += 1
        self.scenes.update(dt)
        self.toasts.update(dt)
        if hasattr(self.audio, "update"):
            self.audio.update()
        self.draw_frame()

    def draw_frame(self):
        surf = self.logical
        self.scenes.draw(surf)
        self.toasts.draw(surf)

    def present(self):
        """L'unico flip del gioco."""
        display.present(self.screen, self.logical)
        pygame.display.flip()

    def quit(self):
        self.running = False

    def run(self, first=None):
        """Ciclo principale fino a QUIT (o a Quit dal menu)."""
        if first is None:
            from src.scenes.title import TitleScene
            first = TitleScene(self)
        self.scenes.reset(first)
        self.clock.tick()
        try:
            while self.running and self.scenes.top is not None:
                self.frame(self.clock.tick(FPS))
        finally:
            for scene in reversed(self.scenes.stack):
                scene.active = False
                scene.exit()
            self.wait_backgrounds()
            self.save_settings()
