"""Menu principale provvisorio (640x360, font bitmap, testi in inglese).

La UI definitiva (scene, Title con attract mode, Options...) arriva con M5:
qui c'e' solo l'adattamento del vecchio menu alla risoluzione logica, con
lo sfondo City, il logo dell'atlas e l'InputManager (tastiera e gamepad).
"""

import os
import pygame

from src import display
from src import input as inp
from src import palette as pal
from src.paths import user_path

BEST_GENOME_PATH = user_path("ai", "best_genome.pkl")

C = pal.COLORS


class MainMenu:
    """Menu all'avvio: 4 modalita' di gioco."""

    CHOICES = [
        ("PLAY", "play"),
        ("TRAIN AI", "train_headless"),
        ("WATCH AI TRAIN", "train_visual"),
        ("PLAY WITH AI", "coop"),
        ("QUIT", "quit"),
    ]
    DESCRIPTIONS = {
        "play": "Your games teach the AI by example",
        "train_headless": "Fast training in the background, stats only",
        "train_visual": "Watch the AI play and learn in real time",
        "coop": "Two ships, one world: fly with the trained AI",
        "quit": "Back to the desktop",
    }

    def __init__(self, screen, audio=None, input_manager=None, city=None):
        self.screen = screen
        self.logical = screen if screen.get_size() == display.LOGICAL_SIZE else \
            pygame.Surface(display.LOGICAL_SIZE, 0, screen)
        self.selected = 0
        self.audio = audio
        self.input = input_manager if input_manager is not None else inp.InputManager()
        self.has_saved_genome = os.path.exists(BEST_GENOME_PATH)

        from src.gfx.atlas import default_atlas
        from src.gfx.bitmap_font import BitmapFont
        from src.gfx.bloom import Bloom
        atlas = default_atlas()
        self.small = BitmapFont(atlas, "small")
        self.big = BitmapFont(atlas, "display")
        self.logo = atlas.get("logo")
        self.city = city
        if self.city is None:
            from src.gfx.city import CityBiome
            self.city = CityBiome(7).build().prepare()
        self.bloom = Bloom(display.LOGICAL_SIZE)
        self.emissive = pygame.Surface(display.LOGICAL_SIZE)
        self.scroll = 0.0

    def _enabled(self, key):
        return key != "coop" or self.has_saved_genome

    def handle_actions(self, actions):
        """Azioni premute -> scelta (o None per restare nel menu)."""
        if inp.UI_FULLSCREEN in actions:
            display.toggle_fullscreen()
        if inp.UI_UP in actions:
            self.selected = (self.selected - 1) % len(self.CHOICES)
        elif inp.UI_DOWN in actions:
            self.selected = (self.selected + 1) % len(self.CHOICES)
        elif inp.UI_CONFIRM in actions or inp.FIRE in actions:
            choice = self.CHOICES[self.selected][1]
            if self._enabled(choice):
                return choice
        elif inp.UI_BACK in actions:
            return "quit"
        return None

    def run(self):
        """Esegue il menu. Ritorna 'play', 'train_headless', 'train_visual', 'coop' o 'quit'."""
        clock = pygame.time.Clock()
        if self.audio is not None:
            self.audio.play_music("title")
        while True:
            self.input.begin_frame()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                choice = self.handle_actions(self.input.handle_event(event))
                if choice:
                    return choice
            choice = self.handle_actions(self.input.poll_stick_navigation())
            if choice:
                return choice
            if self.audio is not None:
                self.audio.update()
            self.scroll += 0.75
            self.draw()
            display.present(self.screen, self.logical)
            pygame.display.flip()
            clock.tick(60)

    def draw(self):
        s = self.logical
        self.city.draw(s, self.scroll)
        s.blit(self._dim(), (0, 0))
        w = s.get_width()
        cx = w // 2

        # Logo con bloom
        spr = self.logo
        lx = cx - spr.size[0] // 2
        ly = 52
        s.blit(spr.frames[0], (lx, ly))
        if spr.emissive[0] is not None:
            self.emissive.fill((0, 0, 0))
            self.emissive.blit(spr.emissive[0], (lx, ly))
            self.bloom.apply(self.emissive, s)

        shadow = C["n0"]
        for i, (label, key) in enumerate(self.CHOICES):
            y = 140 + i * 22
            if i == self.selected:
                color = C["ye3"]
                self.big.render_to(s, (cx - 82, y), ">", color, shadow=shadow)
            elif not self._enabled(key):
                color = C["n4"]
            else:
                color = C["n6"]
            self.big.render_to(s, (cx, y), label, color, shadow=shadow, align="center")

        key = self.CHOICES[self.selected][1]
        desc = self.DESCRIPTIONS[key]
        if key == "coop" and not self.has_saved_genome:
            desc = "Train the AI first: no compatible genome yet"
        self.small.render_to(s, (cx, 262), desc, C["cy3"], shadow=shadow, align="center")
        self.small.render_to(s, (cx, 330), "ARROWS / D-PAD  SELECT    ENTER / A  CONFIRM    F11  FULLSCREEN",
                             C["n5"], shadow=shadow, align="center")
        status = "AI GENOME FOUND" if self.has_saved_genome else "NO AI GENOME YET"
        self.small.render_to(s, (cx, 342), status,
                             C["gr3"] if self.has_saved_genome else C["or3"],
                             shadow=shadow, align="center")

    _dim_surface = None

    def _dim(self):
        if MainMenu._dim_surface is None:
            d = pygame.Surface(display.LOGICAL_SIZE, pygame.SRCALPHA)
            d.fill((0, 0, 0, 120))
            MainMenu._dim_surface = d
        return MainMenu._dim_surface
