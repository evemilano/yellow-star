"""Anteprime dei 7 biomi neon (A3) in build/art_preview/.

    venv/Scripts/python.exe tools/biome_preview.py [--only NOME] [--no-gif] [--tiles]

Scrive:
- `biomes_sheet.png`: i 7 biomi uno sotto l'altro a 1x (frame 640x360) con
  una nave, due nemici, proiettili del giocatore (gialli) e nemici (rosa e
  bianchi) in scena, per giudicare il contrasto;
- `biome_<nome>_x3.png`: un frame di gioco x3 per bioma, con la giuntura
  della tile del primo piano a meta' schermo;
- `biome_<nome>_tile.png` (con `--tiles`): la tile 1280x360 ruotata di 640
  (giunture a meta') e sotto i layer separati;
- `biomes_crossfade.gif` (o i frame PNG in `biomes_crossfade/` senza
  Pillow): il gestore src/parallax.py che dissolve city -> desert -> sea.

Stampa i tempi di build (ms, media di 3) e di draw (ms per frame, media su
240 frame) per bioma: il budget e' 50 ms di build e 2 ms di draw.
"""

import os
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import ROOT, init_headless  # noqa: E402

PREVIEW_DIR = os.path.join(ROOT, "build", "art_preview")
SCROLL = 1280 - 320   # giuntura del primo piano (velocita' 1) a x = 320


def measure(name, seed=1, frames=240):
    """(build ms medio su 3, draw ms medio, draw ms p95) del bioma."""
    import pygame

    from src.gfx import biomes

    builds = []
    for k in range(3):
        t0 = time.perf_counter()
        b = biomes.make(name, seed + k).build()
        builds.append((time.perf_counter() - t0) * 1000)
    b.prepare()
    target = pygame.Surface((640, 360)).convert()
    times = []
    for t in range(frames + 20):
        t0 = time.perf_counter()
        b.draw(target, t * 1.5, (0, 0), t)
        if t >= 20:
            times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    return sum(builds) / 3, sum(times) / len(times), times[int(len(times) * 0.95) - 1]


def _scene_items(pg):
    R = pg.Rect
    return [
        ("drone", R(420, 150, 18, 14), None, 0),
        ("gunner", R(520, 236, 22, 20), None, 0),
        ("bullet_enemy", R(380, 158, 4, 4), None, None),
        ("bullet_enemy", R(330, 166, 4, 4), None, None),
        ("bullet_enemy", R(470, 230, 4, 4), None, None),
        ("bullet_enemy", R(420, 252, 4, 4), None, None),
        ("bullet_enemy", R(250, 300, 4, 4), None, None),
        ("bullet_player", R(190, 197, 8, 2), "t3", None),
        ("bullet_player", R(250, 191, 8, 2), "t3", None),
        ("bullet_player", R(310, 203, 8, 2), "t3", None),
        ("ship_t3", R(120, 192, 22, 10), None, 0),
    ]


def scene_frame(renderer, biome, scroll, tick, with_items=True):
    import pygame

    surf = pygame.Surface((640, 360)).convert()
    items = _scene_items(pygame) if with_items else []
    renderer.draw(surf, items, background=biome, scroll=scroll, tick=tick)
    return surf


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    init_headless()
    import pygame

    from src.gfx import biomes
    from src.gfx.atlas import Atlas
    from src.gfx.bitmap_font import BitmapFont
    from src.gfx.renderer import Renderer

    os.makedirs(PREVIEW_DIR, exist_ok=True)
    names = biomes.NAMES
    if "--only" in argv:
        names = (argv[argv.index("--only") + 1],)
    atlas = Atlas()
    font = BitmapFont(atlas, "small")
    renderer = Renderer(atlas)
    C = __import__("src.palette", fromlist=["COLORS"]).COLORS

    sheet = pygame.Surface((640 + 150, 360 * len(names) + 4 * (len(names) - 1)))
    sheet.fill(C["n2"])
    for row, name in enumerate(names):
        b = biomes.make(name, 1).build().prepare()
        frame = scene_frame(renderer, b, SCROLL, 100)
        y = row * 364
        sheet.blit(frame, (0, y))
        build, draw, p95 = measure(name)
        font.render_to(sheet, (648, y + 8), name.upper(), C["n7"])
        font.render_to(sheet, (648, y + 20), getattr(b, "title", name.upper()), C["cy3"])
        font.render_to(sheet, (648, y + 40), f"BUILD {build:.1f} MS", C["n6"])
        font.render_to(sheet, (648, y + 50), f"DRAW {draw:.2f} MS", C["n6"])
        print(f"{name:9s} build {build:6.1f} ms   draw {draw:5.2f} ms (p95 {p95:5.2f})")
        pygame.image.save(pygame.transform.scale_by(frame, 3),
                          os.path.join(PREVIEW_DIR, f"biome_{name}_x3.png"))
        if "--tiles" in argv:
            full = b.render_full(tick=100)
            hs = [L.surface.get_height() for L in b.layers]
            tile = pygame.Surface((1280, 360 + sum(hs) + 6 * len(hs)))
            tile.fill(C["n3"])
            tile.blit(full, (-640, 0))
            tile.blit(full, (640, 0))
            yy = 366
            for L in b.layers:
                tile.fill((40, 0, 40), (0, yy, 1280, L.surface.get_height()))
                for bx in range(0, 1280, L.width):
                    tile.blit(L.surface, (bx, yy))
                yy += L.surface.get_height() + 6
            pygame.image.save(tile, os.path.join(PREVIEW_DIR, f"biome_{name}_tile.png"))
    if len(names) == len(biomes.NAMES):
        pygame.image.save(sheet, os.path.join(PREVIEW_DIR, "biomes_sheet.png"))

    if "--no-gif" not in argv and len(names) > 1:
        _crossfade(renderer, pygame)
    print(f"anteprime in {PREVIEW_DIR}")
    return 0


def _crossfade(renderer, pygame):
    """GIF del gestore: city -> desert -> sea con dissolvenze accorciate."""
    from src.parallax import BiomeBackground

    bg = BiomeBackground(seed=1, duration=90, fade=60, lead=40, threaded=False)
    frames = []
    scroll = 0.0
    for t in range(330):
        bg.update()
        scroll += 1.5
        if t % 3 == 0:
            s = scene_frame(renderer, bg, scroll, t, with_items=False)
            frames.append(pygame.image.tobytes(s, "RGB"))
    size = (640, 360)
    try:
        from PIL import Image
    except ImportError:
        d = os.path.join(PREVIEW_DIR, "biomes_crossfade")
        os.makedirs(d, exist_ok=True)
        for i, b in enumerate(frames):
            pygame.image.save(pygame.image.frombytes(b, size, "RGB"), os.path.join(d, f"{i:03d}.png"))
        print(f"{len(frames)} frame PNG -> {d}")
        return
    imgs = [Image.frombytes("RGB", size, b).quantize(colors=255, method=Image.Quantize.MEDIANCUT,
                                                      dither=Image.Dither.NONE) for b in frames]
    path = os.path.join(PREVIEW_DIR, "biomes_crossfade.gif")
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=50, loop=0,
                 optimize=False, disposal=1)
    # tre fotogrammi chiave in PNG (prima, durante e dopo una dissolvenza)
    for k, idx in (("a", 25), ("b", 40), ("c", 55)):
        pygame.image.save(pygame.image.frombytes(frames[idx], size, "RGB"),
                          os.path.join(PREVIEW_DIR, f"biomes_crossfade_{k}.png"))
    print(f"GIF {len(imgs)} frame -> {path}")


if __name__ == "__main__":
    sys.exit(main())
