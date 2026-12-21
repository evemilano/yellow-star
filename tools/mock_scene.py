"""Scena di gioco finta per giudicare il look (cancello C1).

    venv/Scripts/python.exe tools/mock_scene.py [--frames-only] [--no-gif]

Scrive in build/art_preview/:
- `mock_scene.png` e `mock_scene_x3.png`: un frame 640x360 con bioma City
  (insegne, finestre e auto animate), nave giocatore al tier 6 e nave AI al
  tier 3, i 6 archetipi nemici (Drone in formazione, Weaver, Diver,
  Charger, Gunner in hit-flash, Bulwark), asteroidi di 4 taglie, missili,
  pickup, esplosioni S/M/L, particelle, bloom e HUD in font bitmap;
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
        self._hud_static = self._build_hud()
        self._hud_static.set_colorkey((255, 0, 255), pygame.RLEACCEL)
        self._life = self.atlas.get("hud_life").frames[0]

    # posizioni come funzioni del tick: la scena e' riproducibile da ogni tick
    def _player_y(self, t):
        return 170 + 46 * math.sin(t / 34)

    # esplosioni in ciclo: (sprite, x, y, frame, periodo in tick, sfasamento)
    EXPLOSIONS = (("explosion_l", 452, 214, 14, 54, 0),
                  ("explosion_m", 330, 120, 10, 40, 17),
                  ("explosion_s", 560, 300, 8, 24, 5),
                  ("explosion_s", 250, 260, 8, 30, 21))

    def items(self, t):
        R = self.pg.Rect
        out = []
        # asteroidi: campo che deriva lento, dal grande al piccolo
        for kind, x0, y, v, hb in (("asteroid_xl0", 700, 70, 0.35, 38),
                                   ("asteroid_l1", 900, 318, 0.5, 26),
                                   ("asteroid_m2", 560, 40, 0.7, 16),
                                   ("asteroid_m0", 820, 150, 0.6, 16),
                                   ("asteroid_s1", 600, 120, 0.9, 10),
                                   ("asteroid_s2", 760, 250, 1.0, 10)):
            x = 700 - ((700 - x0) + t * v) % 760
            out.append((kind, R(x - hb // 2, y - hb // 2, hb, hb), None, None))
        # pickup che derivano
        for i, (kind, y) in enumerate((("pickup_weapon", 118), ("pickup_shield", 292),
                                       ("pickup_missile", 206))):
            x = 640 - ((t * 0.6 + i * 210) % 680)
            out.append((kind, R(x - 6, y - 6, 12, 12), None, None))
        # Bulwark che avanza piano e Gunner fermo che spara
        bx = 560 - (t * 0.25) % 40
        out.append(("bulwark", R(bx - 19, 236 - 15, 38, 30), None, None))
        out.append(("gunner", R(540 - 11, 118 - 10, 22, 20),
                    "flash" if (t // 3) % 9 == 0 else None, None))
        for k in range(3):
            age = (t + k * 20) % 60
            out.append(("bullet_enemy", R(522 - age * 3 - 2, 118 - 2 + (k - 1) * age // 12, 4, 4),
                        None, None))
        # Drone in formazione a onda
        for i in range(4):
            x = 660 - ((t * 1.4 + i * 70) % 560)
            y = 150 + i * 30 + 18 * math.sin((t + i * 22) / 20)
            variant = "elite" if i == 3 else None
            out.append(("drone", R(x - 9, y - 7, 18, 14), variant, None))
            age = (t + i * 17) % 60
            bx = x - 12 - age * 2.6
            if bx > -10:
                out.append(("bullet_enemy", R(bx - 2, y - 2, 4, 4), None, None))
        # coppia di Weaver sinuosi
        for i in range(2):
            x = 680 - ((t * 1.1 + i * 36) % 720)
            y = 52 + 28 * math.sin((t + i * 30) / 16)
            out.append(("weaver", R(x - 10, y - 7, 20, 14), "elite" if i else None, None))
        # Diver in picchiata e Charger in carica
        dx = 700 - (t * 3.2) % 820
        out.append(("diver", R(dx - 11, 150 + (700 - dx) * 0.18 - 4, 22, 8), None, None))
        cx = 720 - (t * 2.2) % 840
        out.append(("charger", R(cx - 12, 316 - 8, 24, 16), None, None))
        # navi: giocatore al tier 6 (STAR) e AI al tier 3
        for kind, var, base_x, phase, off in (("ship_t6", None, 150, 0.0, 0),
                                              ("ship_t3", "ai", 96, 2.1, 70)):
            y = self._player_y(t + phase * 30) + off
            vy = y - (self._player_y(t - 1 + phase * 30) + off)
            frame = 1 if vy < -0.6 else (2 if vy > 0.6 else 0)
            out.append((kind, R(base_x - 11, y - 5, 22, 10), var, frame))
            lanes = (-12, -6, 0, 6, 12) if kind == "ship_t6" else (-5, 0, 5)
            for k in range(5):
                age = (t + k * 11 + (4 if var else 0)) % 54
                bx = base_x + 30 + age * 9
                if bx < 650:
                    for ly in lanes:
                        out.append(("bullet_player", R(bx - 4, y - 1 + ly * (1 + age / 40), 8, 2),
                                    None, None))
            # missile che parte ogni 40 tick
            age = (t + int(phase * 10)) % 40
            out.append(("missile", R(base_x + 14 + age * 7, y + 10 + age * 0.4 - 2, 10, 4),
                        None, None))
        # esplosioni di taglie diverse
        for kind, ex, ey, n, period, ph in self.EXPLOSIONS:
            cyc = (t + ph) % period
            fr = cyc * n // (period - 4)
            if fr < n:
                out.append((kind, R(ex, ey, 0, 0), None, fr))
        return out

    def step(self, t):
        """Fa avanzare gli effetti al tick t (scintille, scia, shake)."""
        fx = self.fx
        for kind, ex, ey, _n, period, ph in self.EXPLOSIONS:
            if (t + ph) % period == 0:
                big = kind == "explosion_l"
                fx.burst(ex, ey, 30 if big else 12, ramp="or", speed=(0.8, 3.6 if big else 2.4))
                fx.burst(ex, ey, 10 if big else 4, ramp="ye", speed=(0.4, 1.4), size=2)
                if big:
                    fx.burst(ex, ey, 14, ramp="vi", speed=(0.3, 1.2), life=(24, 40), size=2)
                    fx.shake(0.45)
        if t % 3 == 0:
            for base_x, off, ramp in ((150, 0, "cy"), (96, 70, "gr")):
                y = self._player_y(t + (2.1 * 30 if off else 0)) + off
                fx.trail(base_x - 34, y, ramp=ramp)
        fx.update()

    def overlay(self, surf):
        """HUD: le scritte fisse sono pre-renderizzate in `_hud_static`."""
        C = self.C
        surf.blit(self._hud_static, (0, 0))
        self.big.render_to(surf, (8, 17), f"{12450 + self.tick * 10:07d}", C["n7"], shadow=C["n0"])
        life = self._life
        for i in range(3):
            surf.blit(life, (8 + i * 15, 28))
        for i in range(10):
            surf.fill(C["n0"], (290 + i * 6, 18, 5, 5))
            surf.fill(C["ye3"] if i < 10 else C["n3"], (291 + i * 6, 19, 3, 3))

    def _build_hud(self):
        pg, C = self.pg, self.C
        s = pg.Surface((640, 360))
        s.fill((255, 0, 255))
        s.set_colorkey((255, 0, 255))
        big, small = self.big, self.small
        big.render_to(s, (8, 6), "SCORE", C["cy3"], shadow=C["n0"])
        big.render_to(s, (632, 6), "HI-SCORE", C["ye3"], shadow=C["n0"], align="right")
        big.render_to(s, (632, 17), "0098000", C["n7"], shadow=C["n0"], align="right")
        small.render_to(s, (320, 8), "WEAPON MAX - STAR", C["ye3"], shadow=C["n0"], align="center")
        small.render_to(s, (8, 350), "MISSILES 3   BOMBS 2", C["n6"], shadow=C["n0"])
        small.render_to(s, (632, 350), "STAGE 1  NEON CITY", C["mg3"], shadow=C["n0"], align="right")
        return s.convert() if pg.display.get_surface() is not None else s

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
