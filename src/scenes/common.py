"""Pezzi comuni delle scene: sfondo dei menu, scena di menu, dialogo, AI.

- `Backdrop`: biomi che scorrono piano (a rotazione o quello chiesto dalla
  scena) con un velo scuro e il logo con bloom;
- `MenuScene`: scena con titolo, Form/Menu, descrizione della voce e
  barra dei comandi; il mouse segue hover = focus e click = conferma;
- `ConfirmScene`: dialogo si'/no trasparente sopra la scena corrente;
- `genome_status()` / `load_best_net()`: genoma allenato (ai/best_genome.pkl)
  disponibile e compatibile, rete compilata per coop e demo;
- `PolicyInput`: InputManager finto per le demo (azioni da una politica);
- `SilentSfx`: AudioManager senza effetti (attract mode: solo musica).
"""

import os

import pygame

from src import input as inp
from src import strings as S
from src.app import Scene
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import ConfirmDialog, draw_hints

SCROLL_PX_PER_MS = 0.045     # sfondo dei menu: ~2.7 px/s a 60 fps


ROTATE_TICKS = 40 * 60       # permanenza di un bioma nei menu (40 s)
ROTATE_FADE = 3 * 60         # dissolvenza della rotazione
PICK_FADE = 24               # dissolvenza verso il bioma scelto (0.4 s)
PICK_HOLD_MS = 160           # la scelta deve restare ferma prima della build


class Backdrop:
    """Sfondo animato dei menu: biomi, velo e logo (con bloom).

    Senza richieste i biomi ruotano piano; una scena legata a un bioma lo
    passa a `update` (`MenuScene.biome`). La richiesta parte solo se resta
    ferma per PICK_HOLD_MS e se non c'e' gia' una build o una dissolvenza:
    scorrendo in fretta gli stage si costruisce al massimo un bioma alla
    volta e alla fine resta quello giusto. Il seed e' quello di WorldView,
    quindi i biomi pronti passano dai menu alla partita e viceversa
    (`lend`, `show`) senza ricostruirli.
    """

    def __init__(self, threaded=True):
        from src.gfx.atlas import default_atlas
        from src.gfx.bloom import Bloom
        from src.parallax import BiomeBackground
        self.biomes = BiomeBackground(duration=ROTATE_TICKS, fade=ROTATE_FADE,
                                      threaded=threaded)
        self._want = None
        self._hold = 0.0
        self.scroll = 0.0
        self.tick = 0
        self.logo = default_atlas().get("logo")
        self.bloom = Bloom((L.W, L.H))
        self.emissive = pygame.Surface((L.W, L.H))

    def update(self, dt, biome=None):
        """Un frame: scorrimento e bioma (`biome` None = rotazione)."""
        self.scroll += SCROLL_PX_PER_MS * dt
        self.tick += 1
        bg = self.biomes
        if biome != self._want:
            self._want = biome
            self._hold = 0.0
        else:
            self._hold += dt
        if biome is None:
            if not bg.rotate:
                bg.set_fade(ROTATE_FADE)
                bg.rotating()
        else:
            if bg.rotate:
                bg.rotate = False
                bg.set_fade(PICK_FADE)
            if (self._hold >= PICK_HOLD_MS and bg.target != biome
                    and bg.next is None and not bg.building):
                bg.fixed(biome)
        bg.update()

    def lend(self, background, name):
        """Presta a `background` (la partita) il bioma `name` se e' gia' pronto."""
        for b in (self.biomes.current, self.biomes.next):
            if b is not None and b.name == name and background.seed == self.biomes.seed:
                background.adopt(b)
                return True
        return False

    def show(self, background):
        """Riprende subito il bioma della partita appena finita, senza dissolvenza."""
        if background is not None and background.seed == self.biomes.seed:
            self.biomes.adopt(background.current)

    def draw(self, surface, dim=120):
        self.biomes.draw(surface, self.scroll, tick=self.tick)
        theme.fill_alpha(surface, surface.get_rect(), theme.SHADOW, dim)

    def draw_logo(self, surface, cy):
        spr = self.logo
        x = L.W // 2 - spr.size[0] // 2
        y = cy - spr.size[1] // 2
        surface.blit(spr.frames[0], (x, y))
        if spr.emissive[0] is not None and self.bloom.enabled:
            self.emissive.fill((0, 0, 0))
            self.emissive.blit(spr.emissive[0], (x, y))
            self.bloom.apply(self.emissive, surface)
        return pygame.Rect(x, y, *spr.size)


def confirm_glyph(app):
    return app.input.glyph(inp.UI_CONFIRM)


def back_glyph(app):
    return app.input.glyph(inp.UI_BACK)


def arrows_glyph(app):
    return S.GLYPH_DPAD if app.input.last_device == "pad" else S.GLYPH_ARROWS


class MenuScene(Scene):
    """Scena di menu: sfondo, titolo, form, descrizione e comandi."""

    title = ""
    music = "menu"
    backdrop_dim = 160      # testi leggibili anche sui biomi piu' chiari (arctic, desert)
    biome = None            # bioma dello sfondo (None = rotazione dei menu)

    def __init__(self, app):
        super().__init__(app)
        self.form = None

    # sottoclassi: on_result(esito) per le voci attivate
    def on_result(self, result):
        pass

    def on_back(self):
        self.app.scenes.pop(self)

    def describe(self):
        """Testo sotto il form per la voce col focus (desc o motivo)."""
        item = self.form.focused if self.form is not None else None
        if item is None:
            return None, theme.MUTED
        if not item.enabled and item.reason:
            return item.reason, theme.WARN
        return item.desc, theme.FOCUS

    def hints(self):
        return [(confirm_glyph(self.app), S.SELECT), (back_glyph(self.app), S.BACK)]

    def handle(self, action):
        if action == inp.UI_BACK:
            self.on_back()
            return
        if self.form is None:
            return
        result = self.form.handle(action)
        if result is None:
            return
        if result[0] == "blocked":
            if result[1]:
                self.app.toast(result[1], theme.WARN)
            return
        self.on_result(result)

    def update(self, dt):
        self.app.backdrop.update(dt, self.biome)

    def draw_background(self, surface):
        self.app.backdrop.draw(surface, self.backdrop_dim)

    def draw_title(self, surface, title=None):
        title = self.title if title is None else title
        hr = L.HEADER
        T.draw(surface, (hr.centerx, hr.y + L.g(1)), title, theme.ACCENT, "big", align="center")
        w = T.width(title, "big")
        y = hr.y + L.g(3)
        theme.glow_line(surface, hr.centerx - w // 2 - L.g(4), hr.centerx + w // 2 + L.g(4), y)

    def draw_footer(self, surface):
        fr = L.FOOTER
        if self.transparent:
            # Sopra la partita: fascia scura, i comandi non si mescolano all'HUD
            theme.fill_alpha(surface, (0, fr.y - L.g(1), L.W, L.H - fr.y + L.g(1)),
                             theme.SHADOW, 230)
        pygame.draw.line(surface, theme.LINE, (fr.x, fr.y - 2), (fr.right - 1, fr.y - 2))
        draw_hints(surface, fr, self.hints())

    def draw_description(self, surface, y):
        text, color = self.describe()
        if text:
            T.draw(surface, (L.W // 2, y), text, color, align="center")

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        if self.form is not None:
            self.form.draw(surface)
        self.draw_footer(surface)


class ConfirmScene(Scene):
    """Dialogo si'/no sopra la scena corrente; `on_yes`/`on_no` dopo il pop."""

    transparent = True

    def __init__(self, app, title, message, on_yes, on_no=None, default_yes=False):
        super().__init__(app)
        self.dialog = ConfirmDialog(title, message, default_yes=default_yes)
        self.on_yes = on_yes
        self.on_no = on_no

    def handle(self, action):
        result = self.dialog.handle(action)
        if result and result[0] == "activate":
            self.app.scenes.pop(self)
            cb = self.on_yes if result[1] == "yes" else self.on_no
            if cb is not None:
                cb()

    def draw(self, surface):
        self.dialog.draw(surface)


def confirm(app, title, message, on_yes, on_no=None, default_yes=False):
    """Apre un ConfirmScene."""
    return app.scenes.push(ConfirmScene(app, title, message, on_yes, on_no, default_yes))


# ── genoma e politiche ─────────────────────────────────────

_status_cache = {}


def genome_status():
    """(ok, motivo) del genoma allenato per coop e demo, in cache per mtime."""
    from src import neat_trainer
    path = neat_trainer.BEST_GENOME_PATH
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return False, S.COOP_NO_GENOME
    key = (path, mtime)
    if key not in _status_cache:
        _status_cache.clear()
        _status_cache[key] = (True, None) if load_best_net() is not None \
            else (False, S.COOP_BAD_GENOME)
    return _status_cache[key]


def load_best_net():
    """Rete compilata di ai/best_genome.pkl compatibile, o None."""
    import pickle
    import neat
    from src import neat_trainer
    from src.sim.obs import OBS_SIZE, OBS_VERSION
    try:
        config = neat.Config(neat.DefaultGenome, neat.DefaultReproduction,
                             neat.DefaultSpeciesSet, neat.DefaultStagnation,
                             neat_trainer.CONFIG_PATH)
        with open(neat_trainer.BEST_GENOME_PATH, "rb") as f:
            genome = pickle.load(f)
        if getattr(genome, "obs_version", 1) != OBS_VERSION:
            return None
        net = neat_trainer.compile_network(genome, config)
        if len(net([0.0] * OBS_SIZE)) != config.genome_config.num_outputs:
            return None
    except Exception:   # pickle e neat sollevano quasi ogni eccezione
        return None
    return net


def best_policy():
    """(politica obs -> azioni, usa_genoma): il genoma se c'e', se no la soglia."""
    from src.ai.controller import NetworkController, threshold_policy
    net = load_best_net()
    if net is not None:
        return NetworkController(net), True
    return threshold_policy, False


class PolicyInput:
    """InputManager finto: le azioni della nave 0 vengono da una politica."""

    def __init__(self, policy, glyph_source=None):
        self.policy = policy
        self.game = None
        self._glyphs = glyph_source

    def game_actions(self, consume=True):
        return self.policy(self.game.world.observation(0))

    def clear_pulses(self):
        pass

    def glyph(self, action):
        return self._glyphs.glyph(action) if self._glyphs is not None else "-"


class SilentSfx:
    """AudioManager senza effetti ne' cambi di musica (la musica resta quella
    della scena sotto, il Title); il resto e' delegato."""

    def __init__(self, am):
        self.am = am

    def events(self):
        return []

    def play(self, *a, **k):
        return None

    def play_music(self, *a, **k):
        return False

    def stop_music(self, *a, **k):
        pass

    def stop(self, *a, **k):
        return 0

    def __getattr__(self, name):
        return getattr(self.am, name)
