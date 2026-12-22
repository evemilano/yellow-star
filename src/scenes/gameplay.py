"""Scene di gioco: partita (Game), attract mode del Title e WATCH AI PLAY.

`GameScene` possiede una sessione `src.game.Game` (senza ciclo proprio): le
passa il tempo del frame e le azioni, la disegna. PAUSE (Esc, P, Start)
apre la scena di pausa; dopo il game over (2 s di effetti) passa ai risultati.
La partita usa il WorldView condiviso dell'App (City, effetti con le
impostazioni video) e l'AudioManager dell'App.

`AttractScene`: demo muta (solo musica) guidata dal genoma allenato o dalla
politica a soglie; qualsiasi input torna al Title. `WatchScene`: la stessa
demo con l'audio, dall'AI Lab; a game over riparte con un altro seed, e
Quit dalla pausa torna all'AI Lab.
"""

from src import input as inp
from src import strings as S
from src.app import Scene
from src.scenes.common import PolicyInput, SilentSfx, best_policy
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme

GAME_OVER_HOLD_STEPS = 120     # passi di soli effetti prima dei risultati


class GameScene(Scene):
    mouse = False

    @property
    def music(self):
        """Il brano scelto da GameAudio (Endless: quello del bioma corrente),
        cosi' pausa e opzioni non lo riportano a quello di partenza; '' dopo
        il game over (musica gia' sfumata)."""
        game = self.game
        if game is None:
            return None
        audio = game.audio
        if audio.track:
            return audio.track
        return "" if audio.stopped else None

    def __init__(self, app, coop=False, difficulty="normal", seed=None, record=None):
        super().__init__(app)
        self.coop = coop
        self.difficulty = difficulty
        self.seed = seed
        self.record = record
        self.game = None

    # ── sessione ──

    def make_game(self):
        from src.game import Game
        app = self.app
        record = self.record
        if record is None:
            record = (not self.coop) and app.settings.get("gameplay", "record_sessions")
        game = Game(screen=app.logical, record_for_ai=record, coop_ai=self.coop,
                    sound=app.audio, input_manager=app.input, view=app.world_view(),
                    seed=self.seed, difficulty=self.difficulty)
        game.flashes = not app.settings.get("video", "reduced_flashes")
        return game

    def enter(self):
        self.game = self.make_game()
        self.game.audio.start_music()

    def resume(self):
        if self.game is not None:
            self.game.flashes = not self.app.settings.get("video", "reduced_flashes")
            self.app.world_view()

    def exit(self):
        if self.game is not None and self.game.running:
            self.game.quit()

    def restart(self):
        self.game._restart()

    def quit_to_menu(self):
        from src.scenes.menu import MainMenuScene
        self.game.quit()
        self.app.scenes.pop_to(MainMenuScene)

    def open_pause(self):
        from src.scenes.pause import PauseScene
        self.game.set_paused(True)
        self.app.scenes.push(PauseScene(self.app, self))

    # ── scena ──

    def handle(self, action):
        game = self.game
        if game.game_over:
            return
        # Solo PAUSE: Esc la produce sempre (tasto fisso), Start sul gamepad.
        # UI_BACK no: il pulsante B del gamepad e' anche BOMB, e ogni bomba
        # aprirebbe la pausa
        if action == inp.PAUSE:
            self.open_pause()

    def update(self, dt):
        game = self.game
        game.update(dt)
        if not game.running:
            self.quit_to_menu()
            return
        if game.game_over and game.game_over_steps >= GAME_OVER_HOLD_STEPS:
            self.on_game_over()

    def on_game_over(self):
        from src.scenes.results import ResultsScene
        self.app.scenes.replace(ResultsScene(self.app, self.game.summary(),
                                             replay=self.replay_args()))

    def replay_args(self):
        return {"coop": self.coop, "difficulty": self.difficulty}

    def draw(self, surface):
        self.game.draw(surface)


class WatchScene(GameScene):
    """WATCH AI PLAY: la nave 0 la guida la rete (o la politica a soglie)."""

    demo_label = S.HUD_DEMO

    def __init__(self, app, seed=None, silent=False):
        super().__init__(app, seed=seed, record=False)
        self.silent = silent
        self.runs = 0

    def make_game(self):
        from src.game import Game
        app = self.app
        policy, self.uses_genome = best_policy()
        pinput = PolicyInput(policy, glyph_source=app.input)
        sound = SilentSfx(app.audio) if self.silent else app.audio
        game = Game(screen=app.logical, record_for_ai=False, sound=sound,
                    input_manager=pinput, view=app.world_view(), seed=self.seed,
                    demo=True)
        pinput.game = game
        game.flashes = not app.settings.get("video", "reduced_flashes")
        return game

    def on_game_over(self):
        self.runs += 1
        self.game._restart()

    def quit_to_menu(self):
        """Uscita dalla demo: si torna alla scena che l'ha aperta (AI Lab)."""
        self.game.quit()
        self.app.scenes.pop(self)

    def open_pause(self):
        from src.scenes.pause import PauseScene
        self.game.set_paused(True)
        self.app.scenes.push(PauseScene(self.app, self, demo=True))


class AttractScene(WatchScene):
    """Attract mode del Title: demo muta, qualsiasi input torna al Title."""

    music = None          # resta quella del Title
    MAX_MS = 45000

    def __init__(self, app, seed=None):
        super().__init__(app, seed=seed, silent=True)
        self.t = 0.0

    def enter(self):
        self.game = self.make_game()

    def exit(self):
        if self.game is not None:
            self.game.running = False

    def handle(self, action):
        if isinstance(action, inp.UIEvent) and action.kind != inp.CLICK:
            return
        self.app.scenes.pop(self)

    def update(self, dt):
        self.t += dt
        self.game.update(dt)
        done = self.game.game_over and self.game.game_over_steps >= GAME_OVER_HOLD_STEPS // 2
        if done or self.t >= self.MAX_MS:
            self.app.scenes.pop(self)

    def draw(self, surface):
        self.game.draw(surface)
        cx = L.W // 2
        theme.fill_alpha(surface, (0, L.g(34), L.W, L.g(5)), theme.SHADOW, 140)
        T.draw(surface, (cx, L.g(35)), S.DEMO_PLAY, theme.FOCUS, align="center")
        if int(self.t // 500) % 2 == 0:
            T.draw(surface, (cx, L.g(36) + 4), S.DEMO_HINT, theme.ACCENT, "big", align="center")
