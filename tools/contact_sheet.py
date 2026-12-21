"""Contact sheet degli sprite: build/art_preview/contact_sheet.png.

    venv/Scripts/python.exe tools/contact_sheet.py [--out PATH]

Legge l'atlas costruito (assets/gfx) e, per ogni chiave, disegna su fondo
scuro i frame affiancati a x1 e a x6; sui frame x6 sovrappone la hitbox
(verde lime) centrata come la usa il renderer e il contorno del canvas.
In fondo un campione dei due font e la pagina emissiva sopra la principale.
"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import ROOT, init_headless  # noqa: E402

PREVIEW_DIR = os.path.join(ROOT, "build", "art_preview")
SCALE = 6
MAX_W = 1800
MARGIN = 12


def build_sheet():
    init_headless()
    import pygame

    from src import palette as pal
    from src.gfx.atlas import Atlas
    from src.gfx.bitmap_font import BitmapFont

    atlas = Atlas()
    font = BitmapFont(atlas, "small")
    big = BitmapFont(atlas, "display")
    C = pal.COLORS
    rows = []  # (altezza, funzione di disegno)

    for key, spr in atlas.sprites.items():
        if spr.group == "font":
            continue
        w, h = spr.size
        n = len(spr)
        per_line = max(1, (MAX_W - 2 * MARGIN) // (w * SCALE + 8))
        lines = (n + per_line - 1) // per_line
        x1_h = h + 14
        row_h = 12 + x1_h + lines * (h * SCALE + 8) + 8

        def draw(surf, y, key=key, spr=spr, w=w, h=h, n=n, per_line=per_line):
            label = f"{key}  {w}x{h}  hitbox {spr.hitbox[0]}x{spr.hitbox[1]}  {n} frame"
            if spr.fps:
                label += f"  {spr.fps:g} fps"
            font.render_to(surf, (MARGIN, y), label, C["n6"])
            yy = y + 12
            for i, f in enumerate(spr.frames):
                surf.blit(f, (MARGIN + i * (w + 4), yy))
            yy += h + 14
            for i, f in enumerate(spr.frames):
                lx, ly = i % per_line, i // per_line
                px = MARGIN + lx * (w * SCALE + 8)
                py = yy + ly * (h * SCALE + 8)
                pygame.draw.rect(surf, C["n2"], (px - 1, py - 1, w * SCALE + 2, h * SCALE + 2), 1)
                surf.blit(pygame.transform.scale_by(f, SCALE), (px, py))
                hw, hh = spr.hitbox
                if hw:
                    hx = px + (w // 2 - hw // 2) * SCALE
                    hy = py + (h // 2 - hh // 2) * SCALE
                    pygame.draw.rect(surf, C["gr3"], (hx, hy, hw * SCALE, hh * SCALE), 1)
                font.render_to(surf, (px + 2, py + 2), str(i), C["n4"])

        rows.append((row_h, draw))

    sample = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789\n"
              "abcdefghijklmnopqrstuvwxyz !\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")

    def draw_fonts(surf, y):
        font.render_to(surf, (MARGIN, y), "font_5x7 (x1 / x3)", C["n6"])
        font.render_to(surf, (MARGIN, y + 12), sample, C["n7"])
        s = font.render(sample, C["cy3"], shadow=C["n0"])
        surf.blit(pygame.transform.scale_by(s, 3), (MARGIN, y + 36))
        y2 = y + 36 + s.get_height() * 3 + 12
        font.render_to(surf, (MARGIN, y2), "font_8x8 display (x1 / x3)", C["n6"])
        big.render_to(surf, (MARGIN, y2 + 12), sample, C["ye3"])
        s2 = big.render("YELLOW STAR  SCORE 012345  HI-SCORE\nPRESS START  GAME OVER  STAGE 1", C["ye3"], shadow=C["or1"])
        surf.blit(pygame.transform.scale_by(s2, 3), (MARGIN, y2 + 40))

    font_h = 36 + font.size(sample)[1] * 3 + 12 + 40 + big.size("A\nB")[1] * 3 + 20
    rows.append((font_h, draw_fonts))

    ah = atlas.image.get_height()

    def draw_atlas(surf, y):
        font.render_to(surf, (MARGIN, y), "atlas sprites.png / sprites_e.png (x2)", C["n6"])
        a = pygame.transform.scale_by(atlas.image, 2)
        e = pygame.transform.scale_by(atlas.emissive_image, 2)
        surf.blit(a, (MARGIN, y + 12))
        surf.blit(e, (MARGIN + a.get_width() + 16, y + 12))

    rows.append((12 + ah * 2 + 16, draw_atlas))

    total_h = MARGIN + sum(h for h, _ in rows) + MARGIN
    sheet = pygame.Surface((MAX_W, total_h))
    sheet.fill(C["n1"])
    y = MARGIN
    for h, fn in rows:
        fn(sheet, y)
        y += h
    return sheet


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = os.path.join(PREVIEW_DIR, "contact_sheet.png")
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
    import pygame

    sheet = build_sheet()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    pygame.image.save(sheet, out)
    print(f"contact sheet {sheet.get_size()} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
