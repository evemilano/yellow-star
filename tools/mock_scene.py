"""Scena di gioco finta per giudicare il look (cancello C1).

    venv/Scripts/python.exe tools/mock_scene.py [--frames-only] [--no-gif]

Scrive in build/art_preview/:
- `mock_scene.png` e `mock_scene_x3.png`: un frame 640x360 con bioma City,
  nave giocatore e nave AI, Drone (uno in hit-flash, uno elite), proiettili,
  esplosione M, pickup, particelle, bloom e HUD in font bitmap;
- `mock_animation.gif` (~2 s a 30 fps, x2) e i frame PNG in
  `mock_animation/` se Pillow non c'e' (o con `--frames-only`);
- `city_biome.png`: la tile completa 1280x360 e, sotto, i 5 layer separati;
- `logo.png`: logo con bloom su fondo scuro, x3.

`measure_draw(n)` misura il tempo medio di `Renderer.draw` sulla scena
(usata da tests/test_assets.py).
"""

import math
import os
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import ROOT, init_headless  # noqa: E402

PREVIEW_DIR = os.path.join(ROOT, "build", "art_preview")
STILL_TICK = 100


class MockScene:
    """Stato del mondo finto in funzione del tick, piu' il renderer."""

    def __init__(self, seed=3, bloom=True):
        init_headless()
        import pygame

        from src import palette as pal
        from src.gfx.atlas import Atlas
        from src.gfx.bitmap_font import BitmapFont
        from src.gfx.city import CityBiome
        from src.gfx.fx import Fx
        from src.gfx.renderer import Renderer

        self.pg = pygame
        self.C = pal.COLORS
        self.atlas = Atlas()
        self.renderer = Renderer(self.atlas, bloom=bloom)
        self.city = CityBiome(seed).build().prepare()
        self.fx = Fx(seed)
        self.small = BitmapFont(self.atlas, "small")
        self.big = BitmapFont(self.atlas, "display")
        self.surface = pygame.Surface((640, 360)).convert()
        self.tick = 0

    # posizioni come funzioni del tick: la scena e' riproducibile da ogni tick
    def _player_y(self, t):
        return 170 + 46 * math.sin(t / 34)

    def items(self, t):
        R = self.pg.Rect
        out = []
        # pickup che deriva
        out.append(("pickup_power", R(470 - (t * 0.6) % 520, 118, 12, 12), None, None))
        out.append(("pickup_power", R(560 - (t * 0.6 + 260) % 520, 292, 12, 12), "missile", None))
        # nemici in formazione a onda
        for i in range(6):
            x = 660 - ((t * 1.4 + i * 70) % 560)
            y = 120 + i * 26 + 18 * math.sin((t + i * 22) / 20)
            variant = "elite" if i == 4 else None
            if i == 2 and (t // 3) % 6 == 0:
                variant = "flash"
            out.append(("drone", R(x - 9, y - 7, 18, 14), variant, None))
            # proiettili nemici sparati dal drone
            for k in range(2):
                age = (t + i * 17 + k * 30) % 60
                bx = x - 12 - age * 2.6
                by = y + (k * 2 - 1) * age * 0.35
                if bx > -10:
                    out.append(("bullet_enemy", R(bx - 2, by - 2, 4, 4), None, None))
        # navi: giocatore e AI, frame di banking dalla velocita' verticale
        for kind_var, base_x, phase in ((None, 150, 0.0), ("ai", 104, 2.1)):
            y = self._player_y(t + phase * 30) + (60 if kind_var else 0)
            vy = y - (self._player_y(t - 1 + phase * 30) + (60 if kind_var else 0))
            frame = 1 if vy < -0.6 else (2 if vy > 0.6 else 0)
            out.append(("ship_t1", R(base_x - 11, y - 5, 22, 10), kind_var, frame))
            # raffica di proiettili
            for k in range(6):
                age = (t + k * 9 + (4 if kind_var else 0)) % 54
                bx = base_x + 26 + age * 9
                if bx < 650:
                    out.append(("bullet_player", R(bx - 4, y - 1, 8, 2), None, None))
        # esplosione in ciclo (10 frame a 20 fps = 30 tick)
        cyc = t % 36
        if cyc < 30:
            ex = 420 + 40 * math.sin(t // 36)
            out.append(("explosion_m", R(ex, 196, 0, 0), None, cyc // 3))
        return out

    def step(self, t):
        """Fa avanzare gli effetti al tick t (scintille, scia, shake)."""
        fx = self.fx
        if t % 36 == 0:
            ex = 420 + 40 * math.sin(t // 36)
            fx.burst(ex, 196, 22, ramp="or", speed=(0.8, 3.2))
            fx.burst(ex, 196, 8, ramp="ye", speed=(0.4, 1.4), size=2)
            fx.shake(0.35)
        if t % 3 == 0:
            for base_x, off in ((150, 0), (104, 60)):
                y = self._player_y(t + (2.1 * 30 if off else 0)) + off
                fx.trail(base_x - 26, y, ramp="or" if not off else "gr")
        fx.update()

    def overlay(self, surf):
        C = self.C
        big, small = self.big, self.small
        big.render_to(surf, (8, 6), "SCORE", C["cy3"], shadow=C["n0"])
        big.render_to(surf, (8, 17), f"{12450 + self.tick * 10:07d}", C["n7"], shadow=C["n0"])
        big.render_to(surf, (632, 6), "HI-SCORE", C["ye3"], shadow=C["n0"], align="right")
        big.render_to(surf, (632, 17), "0098000", C["n7"], shadow=C["n0"], align="right")
        # vite
        life = self.atlas.get("hud_life").frames[0]
        for i in range(3):
            surf.blit(life, (8 + i * 15, 28))
        small.render_to(surf, (320, 8), "WEAPON", C["n6"], shadow=C["n0"], align="center")
        for i in range(10):
            c = C["ye3"] if i < 4 else C["n3"]
            surf.fill(C["n0"], (290 + i * 6, 18, 5, 5))
            surf.fill(c, (291 + i * 6, 19, 3, 3))
        small.render_to(surf, (8, 350), "MISSILES 3   BOMBS 2", C["n6"], shadow=C["n0"])
        small.render_to(surf, (632, 350), "STAGE 1  NEON CITY", C["mg3"], shadow=C["n0"], align="right")

    def render(self, t):
        self.tick = t
        self.renderer.draw(self.surface, self.items(t), background=self.city,
                           scroll=t * 2.0, fx=self.fx, tick=t, overlay=self.overlay)
        return self.surface

    def run_to(self, t):
        for k in range(t + 1):
            self.step(k)
        return self.render(t)


def measure_draw(n=240, warmup=30):
    """Tempo medio (ms) di un frame completo della scena (sfondo, sprite,
    particelle, bloom, HUD). Ritorna (media, p95)."""
    scene = MockScene()
    times = []
    for t in range(warmup + n):
        scene.step(t)
        t0 = time.perf_counter()
        scene.render(t)
        if t >= warmup:
            times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    return sum(times) / len(times), times[int(len(times) * 0.95) - 1]


def _save_biome(scene, out):
    pg = scene.pg
    city = scene.city
    full = city.render_full()
    gap = 6
    hs = [L.surface.get_height() for L in city.layers]
    sheet = pg.Surface((1280, 360 + sum(hs) + gap * (len(hs) + 1)))
    sheet.fill(scene.C["n3"])
    sheet.blit(full, (0, 0))
    y = 360 + gap
    for L in city.layers:
        sheet.fill((40, 0, 40), (0, y, 1280, L.surface.get_height()))
        sheet.blit(L.surface, (0, y))
        y += L.surface.get_height() + gap
    pg.image.save(sheet, out)


def _save_logo(scene, out):
    pg = scene.pg
    from src.gfx.bloom import Bloom

    spr = scene.atlas.get("logo")
    w, h = spr.size
    size = (w + 40, h + 40)
    surf = pg.Surface(size)
    surf.fill(scene.C["n0"])
    em = pg.Surface(size)
    em.fill((0, 0, 0))
    surf.blit(spr.frames[0], (20, 20))
    if spr.emissive[0] is not None:
        em.blit(spr.emissive[0], (20, 20))
    Bloom(size).apply(em, surf)  # stessi parametri del renderer di gioco
    scene.small.render_to(surf, (size[0] // 2, h + 26), "PRESS START", scene.C["cy3"],
                          shadow=scene.C["n0"], align="center")
    pg.image.save(pg.transform.scale_by(surf, 3), out)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    scene = MockScene()
    pg = scene.pg
    still = scene.run_to(STILL_TICK)
    pg.image.save(still, os.path.join(PREVIEW_DIR, "mock_scene.png"))
    pg.image.save(pg.transform.scale_by(still, 3), os.path.join(PREVIEW_DIR, "mock_scene_x3.png"))
    _save_biome(scene, os.path.join(PREVIEW_DIR, "city_biome.png"))
    _save_logo(scene, os.path.join(PREVIEW_DIR, "logo.png"))

    if "--no-gif" not in argv:
        anim = MockScene()
        frames = []
        for t in range(120):
            anim.step(t)
            if t % 2 == 0:
                s = anim.render(t)
                frames.append(pg.image.tobytes(pg.transform.scale_by(s, 2), "RGB"))
        size = (1280, 720)
        try:
            if "--frames-only" in argv:
                raise ImportError
            from PIL import Image
        except ImportError:
            d = os.path.join(PREVIEW_DIR, "mock_animation")
            os.makedirs(d, exist_ok=True)
            for i, b in enumerate(frames):
                pg.image.save(pg.image.frombytes(b, size, "RGB"), os.path.join(d, f"{i:03d}.png"))
            print(f"{len(frames)} frame PNG -> {d}")
        else:
            imgs = [Image.frombytes("RGB", size, b).quantize(colors=255, method=Image.Quantize.MEDIANCUT,
                                                              dither=Image.Dither.NONE)
                    for b in frames]
            path = os.path.join(PREVIEW_DIR, "mock_animation.gif")
            imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=33, loop=0,
                         optimize=False, disposal=1)
            print(f"GIF {len(imgs)} frame -> {path}")

    mean, p95 = measure_draw()
    print(f"draw mock scene: media {mean:.2f} ms, p95 {p95:.2f} ms")
    print(f"anteprime in {PREVIEW_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
