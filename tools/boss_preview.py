"""Anteprima del kit dei boss (A4): build/art_preview/bosses_sheet.png.

    venv/Scripts/python.exe tools/boss_preview.py [--out PATH] [--biomes city,space]

Per ciascuno di due biomi diversi: una scena di gioco a 1x (640x360, tutti
i boss in campo con la nave del giocatore e qualche nemico per la scala),
poi la stessa scena ingrandita x3 a pezzi (un boss per riquadro, con bloom
e fiamme). In fondo, su fondo scuro a x2, tutte le varianti di ogni boss
(base, flash, enrage, fasi dell'Eclipse) con la hitbox consigliata (lime),
il punto debole (ciano) e le bocche di fuoco (giallo).
"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import ROOT, init_headless  # noqa: E402

PREVIEW_DIR = os.path.join(ROOT, "build", "art_preview")
MARGIN = 12
LOGICAL = (640, 360)

# (kind, centro x, centro y, variante) della scena a 1x
SCENE = [
    ("boss_eclipse", 548, 96, None),
    ("boss_fortress", 410, 250, None),
    ("boss_carrier", 300, 74, None),
    ("boss_frigate", 196, 190, None),
    ("boss_serpent", 120, 300, None),
    ("boss_serpent_segment", 146, 302, None),
    ("boss_serpent_segment", 162, 306, None),
    ("boss_serpent_segment", 178, 312, None),
    ("boss_serpent_tail", 194, 318, None),
    ("ship_t2", 40, 180, None),
    ("drone", 250, 140, None),
    ("gunner", 120, 90, None),
    ("bulwark", 560, 300, None),
]

# riquadri x3: (titolo, kind al centro, larghezza, altezza) in pixel logici
ZOOMS = [
    ("ECLIPSE", "boss_eclipse", 172, 140),
    ("FORTRESS", "boss_fortress", 128, 104),
    ("CARRIER", "boss_carrier", 144, 80),
    ("FRIGATE", "boss_frigate", 108, 64),
    ("SERPENT", "boss_serpent_segment", 128, 52),
]


def _zoom_rect(kind, w, h):
    import pygame

    cx, cy = next((x, y) for k, x, y, _v in SCENE if k == kind)
    r = pygame.Rect(0, 0, w, h)
    r.center = (cx, cy)
    return r.clamp(pygame.Rect(0, 0, *LOGICAL))


def _rect(atlas, kind, cx, cy):
    import pygame

    hw, hh = atlas.get(kind).hitbox
    r = pygame.Rect(0, 0, max(1, hw), max(1, hh))
    r.center = (cx, cy)
    return r


def scene(atlas, biome, tick=40, variants=None):
    """Frame 640x360 del bioma con i boss della SCENE (render reale, bloom)."""
    import pygame

    from src.gfx import biomes
    from src.gfx.renderer import Renderer

    b = biomes.make(biome, 3).build().prepare()
    surf = pygame.Surface(LOGICAL).convert()
    b.draw(surf, 900.0, (0, 0), tick)
    r = Renderer(atlas)
    r.emissive.fill((0, 0, 0))
    for kind, cx, cy, var in SCENE:
        if variants:
            var = variants.get(kind, var)
        r.draw_item(surf, kind, _rect(atlas, kind, cx, cy), var, None, tick)
    r.bloom.apply(r.emissive, surf)
    return surf


def variants_of(atlas, kind):
    keys = [kind] + sorted(k.split(":", 1)[1] for k in atlas.sprites if k.startswith(kind + ":"))
    return [None if k == kind else k for k in keys]


def variant_block(atlas, font, kind, scale=2):
    """Riga di varianti di un boss a x`scale` con hitbox, nucleo e bocche."""
    import pygame

    from assets_src import archetypes as A
    from src import palette as pal
    from src.gfx.renderer import Renderer

    C = pal.COLORS
    spr = atlas.get(kind)
    w, h = spr.size
    vars_ = variants_of(atlas, kind)
    cell_w = max(w * scale + 10, 150)
    width = MARGIN * 2 + cell_w * len(vars_)
    height = h * scale + 30
    out = pygame.Surface((width, height)).convert()
    out.fill(C["n1"])
    name = kind.replace("boss_", "")
    spec = A.BOSSES.get(name, {})
    for i, var in enumerate(vars_):
        cell = pygame.Surface((w + 8, h + 8)).convert()
        cell.fill(C["n2"])
        r = Renderer(atlas, size=cell.get_size())
        r.emissive.fill((0, 0, 0))
        rr = pygame.Rect(0, 0, *spr.hitbox)
        rr.center = (4 + w // 2, 4 + h // 2)
        r.draw_item(cell, kind, rr, var, 0, 0)
        r.bloom.apply(r.emissive, cell)
        big = pygame.transform.scale_by(cell, scale)
        x0 = MARGIN + i * cell_w
        out.blit(big, (x0, 18))
        ox, oy = x0 + 4 * scale, 18 + 4 * scale
        hb = spr.hitbox
        if var and var.startswith("phase") and "phases" in spec:
            ph = spec["phases"].get(var.split("_")[0])
            hb = ph["hitbox"] if ph else hb
        hx, hy = w // 2 - hb[0] // 2, h // 2 - hb[1] // 2
        pygame.draw.rect(out, C["gr3"], (ox + hx * scale, oy + hy * scale,
                                         hb[0] * scale, hb[1] * scale), 1)
        if spec.get("core") and kind == f"boss_{name}":
            core = spec["core"]
            if var and var.startswith("phase") and "phases" in spec:
                core = spec["phases"][var.split("_")[0]]["core"]
            dx, dy, cw, ch = core
            cx, cy = w // 2 + dx, h // 2 + dy
            pygame.draw.rect(out, C["cy3"], (ox + (cx - cw // 2) * scale, oy + (cy - ch // 2) * scale,
                                             cw * scale, ch * scale), 1)
        for key, (ax, ay) in spr.anchors.items():
            if key.startswith("muzzle"):
                pygame.draw.circle(out, C["ye3"], (ox + ax * scale + 1, oy + ay * scale + 1), 3, 1)
        font.render_to(out, (x0, 4), f"{kind}{':' + var if var else ''}", C["n6"])
    return out


def build_sheet(biomes_=("city", "space")):
    init_headless()
    import pygame

    from src import palette as pal
    from src.gfx.atlas import Atlas
    from src.gfx.bitmap_font import BitmapFont

    C = pal.COLORS
    atlas = Atlas()
    font = BitmapFont(atlas, "small")
    parts = []
    for bi, biome in enumerate(biomes_):
        # nel secondo bioma: boss in enrage e l'Eclipse in fase 2/3
        variants = None
        if bi == 1:
            variants = {"boss_eclipse": "phase3", "boss_fortress": "enrage", "boss_carrier": "enrage",
                        "boss_frigate": "enrage", "boss_serpent": "enrage",
                        "boss_serpent_segment": "enrage", "boss_serpent_tail": "enrage"}
        frame = scene(atlas, biome, tick=40 + bi * 7, variants=variants)
        title = f"{biome.upper()}  1x" + ("  (enrage, eclipse phase3)" if variants else "")
        parts.append(("label", title))
        parts.append(("surf", frame))
        x3 = []
        for name, kind, zw, zh in ZOOMS:
            rect = _zoom_rect(kind, zw, zh)
            x3.append((name, pygame.transform.scale_by(frame.subsurface(rect), 3)))
        parts.append(("row", x3))
    parts.append(("label", "VARIANTS x2  (lime: hitbox, cyan: weak point, yellow: muzzles)"))
    from assets_src import archetypes as A
    for kind in A.BOSS_KINDS:
        parts.append(("surf", variant_block(atlas, font, kind)))
    # impaginazione
    width = 0
    height = MARGIN
    for kind, p in parts:
        if kind == "label":
            height += 14
        elif kind == "surf":
            width = max(width, p.get_width())
            height += p.get_height() + 8
        else:
            width = max(width, sum(s.get_width() + 8 for _n, s in p))
            height += max(s.get_height() for _n, s in p) + 22
    width += 2 * MARGIN
    sheet = pygame.Surface((width, height)).convert()
    sheet.fill(C["n0"])
    y = MARGIN
    for kind, p in parts:
        if kind == "label":
            font.render_to(sheet, (MARGIN, y), p, C["ye3"])
            y += 14
        elif kind == "surf":
            sheet.blit(p, (MARGIN, y))
            y += p.get_height() + 8
        else:
            x = MARGIN
            for n, s in p:
                font.render_to(sheet, (x, y), f"{n} x3", C["n6"])
                sheet.blit(s, (x, y + 12))
                x += s.get_width() + 8
            y += max(s.get_height() for _n, s in p) + 22
    return sheet


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = os.path.join(PREVIEW_DIR, "bosses_sheet.png")
    biomes_ = ("city", "space")
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
    if "--biomes" in argv:
        biomes_ = tuple(argv[argv.index("--biomes") + 1].split(","))
    sheet = build_sheet(biomes_)
    import pygame

    os.makedirs(os.path.dirname(out), exist_ok=True)
    pygame.image.save(sheet, out)
    print(f"bosses sheet {sheet.get_size()} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
