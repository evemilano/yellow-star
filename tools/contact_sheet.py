"""Contact sheet degli sprite: build/art_preview/contact_sheet.png.

    venv/Scripts/python.exe tools/contact_sheet.py [--out PATH]

Legge l'atlas costruito (assets/gfx) e, per ogni chiave, disegna su fondo
scuro i frame affiancati a x1 e ingranditi (x6, meno per gli sprite oltre
24 px); sugli ingranditi sovrappone la hitbox (verde lime) centrata come la
usa il renderer e il contorno del canvas. In fondo un campione dei due font
e la pagina emissiva sopra la principale.

Scrive anche, nella stessa cartella:
- `player_tiers.png`: i 6 tier della nave affiancati a x4 con fiamme e
  bloom, e sotto a x2 banking, variante AI e flash;
- `enemies_sheet.png`: i 6 archetipi (base, elite, flash), asteroidi,
  missile, pickup ed esplosioni a x4 con bloom.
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
        # gli sprite grandi (esplosione L, Bulwark) a scala ridotta
        sc = max(2, min(SCALE, 144 // max(w, h)))
        per_line = max(1, (MAX_W - 2 * MARGIN) // (w * sc + 8))
        lines = (n + per_line - 1) // per_line
        x1_h = h + 14
        row_h = 12 + x1_h + lines * (h * sc + 8) + 8

        def draw(surf, y, key=key, spr=spr, w=w, h=h, n=n, per_line=per_line, SCALE=sc):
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

    # `render` e' piu' alto di `size`: ombra (1 px) e discendenti
    font_h = (36 + (font.size(sample)[1] + 1 + font.descent) * 3 + 12
              + 40 + (big.size("A\nB")[1] + 1 + big.descent) * 3 + 20)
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


def _sky(surf, C):
    """Fondo delle tavole: cielo notturno a bande (come la City, senza palazzi)."""
    w, h = surf.get_size()
    bands = ("n0", "n1", "bl0", "vi0", "n1")
    for i, c in enumerate(bands):
        surf.fill(C[c], (0, h * i // len(bands), w, h // len(bands) + 1))


def _cell(atlas, items, size, tick=0, bloom=True):
    """Una vignetta a risoluzione logica: sprite (con agganci) e bloom."""
    import pygame

    from src import palette as pal
    from src.gfx.renderer import Renderer

    r = Renderer(atlas, size=size, bloom=bloom)
    surf = pygame.Surface(size)
    _sky(surf, pal.COLORS)
    r.emissive.fill((0, 0, 0))
    for kind, rect, variant, frame in items:
        r.draw_item(surf, kind, rect, variant, frame, tick, emit=bloom)
    if bloom:
        r.bloom.apply(r.emissive, surf)
    return surf


def player_tiers_sheet(scale=4):
    """Tavola dei 6 tier della nave: in alto a x`scale` con fiamme e bloom,
    sotto a x2 i 3 frame di banking, la variante AI e il flash."""
    init_headless()
    import pygame

    from assets_src.ship import CANVAS, N_TIERS
    from src import palette as pal
    from src.gfx.atlas import Atlas
    from src.gfx.bitmap_font import BitmapFont

    atlas = Atlas()
    C = pal.COLORS
    font = BitmapFont(atlas, "small")
    cw, ch = 100, 48
    lv = {1: "0-1", 2: "2-3", 3: "4-5", 4: "6-7", 5: "8-9", 6: "10 STAR"}
    top_h = ch * scale
    small = 2
    rows_v = [(None, 0), (None, 1), (None, 2), ("ai", 0), ("flash", 0)]
    det_h = ch * small * len(rows_v)
    sheet = pygame.Surface((N_TIERS * cw * scale + 2 * MARGIN, MARGIN + 14 + top_h + 20 + det_h + MARGIN))
    sheet.fill(C["n1"])
    for t in range(1, N_TIERS + 1):
        x0 = MARGIN + (t - 1) * cw * scale
        rect = pygame.Rect(cw // 2 + 8 - 11, ch // 2 - 5, 22, 10)
        cell = _cell(atlas, [(f"ship_t{t}", rect, None, 0)], (cw, ch), tick=7)
        sheet.blit(pygame.transform.scale_by(cell, scale), (x0, MARGIN + 14))
        w, h = CANVAS[t]
        font.render_to(sheet, (x0 + 4, MARGIN), f"TIER {t}  WEAPON {lv[t]}  {w}x{h}", C["n6"])
        for j, (var, fr) in enumerate(rows_v):
            c2 = _cell(atlas, [(f"ship_t{t}", rect, var, fr)], (cw, ch), tick=3 + j * 2)
            yy = MARGIN + 14 + top_h + 20 + j * ch * small
            sheet.blit(pygame.transform.scale_by(c2, small), (x0 + (cw * scale - cw * small) // 2, yy))
    labels = ("level", "climb", "dive", "ai", "flash")
    for j, lab in enumerate(labels):
        font.render_to(sheet, (MARGIN, MARGIN + 14 + top_h + 24 + j * ch * small), lab, C["n5"])
    return sheet


def enemies_sheet(scale=4):
    """Tavola dei nemici e degli oggetti: archetipi (base, elite, flash),
    asteroidi, missile, pickup ed esplosioni, a x`scale` con bloom."""
    init_headless()
    import pygame

    from assets_src import archetypes as A
    from src import palette as pal
    from src.gfx.atlas import Atlas
    from src.gfx.bitmap_font import BitmapFont

    atlas = Atlas()
    C = pal.COLORS
    font = BitmapFont(atlas, "small")
    blocks = []  # (titolo, [(kind, variant, frame)], dimensione cella)
    for kind, spec in A.ENEMIES.items():
        cw, ch = spec["canvas"][0] + 12, spec["canvas"][1] + 8
        blocks.append((f"{kind.upper()}  hitbox {spec['hitbox'][0]}x{spec['hitbox'][1]}",
                       [(kind, v, f) for v in (None, "elite", "flash") for f in (0, 1)], (cw, ch)))
    for size, spec in A.ASTEROIDS.items():
        cw = ch = spec["canvas"][0] + 6
        blocks.append((f"ASTEROID {size.upper()}",
                       [(f"asteroid_{size}{s}", None, f) for s in range(3) for f in (0, 2, 4, 6)],
                       (cw, ch)))
    blocks.append(("MISSILE / PICKUPS",
                   [("missile", None, 0), ("missile", None, 1)]
                   + [(f"pickup_{p}", None, f) for p in A.PICKUPS for f in (0, 2)], (24, 22)))
    for name, spec in A.EXPLOSIONS.items():
        n = spec["frames"]
        sz = spec["canvas"][0]
        step = max(1, n // 6)
        blocks.append((name.upper(), [(name, None, f) for f in range(0, n, step)], (sz, sz)))
    width = 1800
    rows = []
    for title, cells, (cw, ch) in blocks:
        sc = scale if ch * scale <= 220 else max(1, 220 // ch)
        per_line = max(1, (width - 2 * MARGIN) // (cw * sc + 4))
        lines = (len(cells) + per_line - 1) // per_line
        rows.append((title, cells, cw, ch, sc, per_line, 14 + lines * (ch * sc + 4) + 6))
    sheet = pygame.Surface((width, MARGIN * 2 + sum(r[-1] for r in rows)))
    sheet.fill(C["n1"])
    y = MARGIN
    for title, cells, cw, ch, sc, per_line, rh in rows:
        font.render_to(sheet, (MARGIN, y), title, C["n6"])
        for i, (kind, var, fr) in enumerate(cells):
            if kind not in atlas:
                continue
            spr = atlas.get(kind)
            hw, hh = spr.hitbox
            rect = pygame.Rect(cw // 2 - hw // 2, ch // 2 - hh // 2, hw, hh)
            cell = _cell(atlas, [(kind, rect, var, fr)], (cw, ch), tick=fr * 5)
            lx, ly = i % per_line, i // per_line
            sheet.blit(pygame.transform.scale_by(cell, sc),
                       (MARGIN + lx * (cw * sc + 4), y + 14 + ly * (ch * sc + 4)))
        y += rh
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
    d = os.path.dirname(out)
    tiers = player_tiers_sheet()
    pygame.image.save(tiers, os.path.join(d, "player_tiers.png"))
    print(f"player tiers {tiers.get_size()} -> {os.path.join(d, 'player_tiers.png')}")
    try:
        enemies = enemies_sheet()
    except ImportError as e:  # prima che esistano gli archetipi
        print("enemies sheet saltata:", e)
    else:
        pygame.image.save(enemies, os.path.join(d, "enemies_sheet.png"))
        print(f"enemies sheet {enemies.get_size()} -> {os.path.join(d, 'enemies_sheet.png')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
