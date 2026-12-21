"""Lint degli asset grafici: esce con 1 se trova problemi.

    venv/Scripts/python.exe tools/lint_assets.py

Controlli:
- **colori fuori palette**: ogni pixel opaco di sprites.png e sprites_e.png
  e' un colore della palette con alpha 255 (niente semitrasparenze); i layer
  del bioma City e le sue surface animate (insegne, auto) usano solo
  `palette.BACKGROUND` (meta' scura);
- **pagina emissiva coerente**: un pixel e' nella pagina emissiva se e solo
  se nella principale ha un tono emissivo (o uno degli `emissive_colors`
  dello sprite), con lo stesso colore;
- **pixel orfani**: nessun pixel opaco senza vicini (8-connessi) nei frame,
  salvo gli sprite con `allow_orphans` (scintille, font);
- **hitbox fuori sprite**: la hitbox sta nel canvas e, centrata come la usa
  il renderer, dentro il riquadro dei pixel opachi di ogni frame (niente
  colpi da zone invisibili);
- **atlas aggiornato**: assets/gfx corrisponde alle sorgenti
  (tools/build_assets.py --check).
"""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import init_headless  # noqa: E402


def _surface_colors(surf):
    """Insieme dei colori (r, g, b, a) di una surface, senza cicli per pixel."""
    import pygame

    raw = pygame.image.tobytes(surf, "RGBA")
    try:
        import numpy as np
    except ImportError:  # ripiego lento ma senza dipendenze
        return {tuple(raw[i:i + 4]) for i in range(0, len(raw), 4)}
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 4)
    return {tuple(int(v) for v in c) for c in np.unique(arr, axis=0)}


def lint_atlas(errors):
    import pygame

    from src import palette as pal
    from src.gfx.atlas import Atlas

    atlas = Atlas(convert=False)
    allowed = set(pal.RGB_TO_NAME)
    for label, surf in (("sprites.png", atlas.image), ("sprites_e.png", atlas.emissive_image)):
        for r, g, b, a in _surface_colors(surf):
            if a == 0:
                continue
            if a != 255:
                errors.append(f"{label}: alpha parziale {a} su ({r},{g},{b})")
            elif (r, g, b) not in allowed:
                errors.append(f"{label}: colore fuori palette #{r:02x}{g:02x}{b:02x}")
    from tools import build_assets

    defs = {k: d for k, (d, _f) in build_assets.expand(build_assets.load_defs()).items()}
    for key, spr in atlas.sprites.items():
        d = defs.get(key)
        if d is None:
            errors.append(f"{key}: nell'atlas ma non nelle sorgenti")
            continue
        for i, (f, e) in enumerate(zip(spr.frames, spr.emissive)):
            w, h = f.get_size()
            main = pygame.image.tobytes(f, "RGBA")
            emi = pygame.image.tobytes(e, "RGBA") if e is not None else bytes(w * h * 4)
            for p in range(0, len(main), 4):
                m, em = main[p:p + 4], emi[p:p + 4]
                name = pal.RGB_TO_NAME.get(tuple(m[:3])) if m[3] else None
                should = name is not None and d.is_emissive(name)
                if should and em != m:
                    errors.append(f"{key}[{i}]: pixel emissivo {name} assente dalla pagina emissiva "
                                  f"a {(p // 4) % w, (p // 4) // w}")
                    break
                if not should and em[3]:
                    errors.append(f"{key}[{i}]: pixel non emissivo nella pagina emissiva "
                                  f"a {(p // 4) % w, (p // 4) // w}")
                    break


def lint_defs(errors, defs=None):
    from tools import build_assets
    from tools import pixelkit as pk

    defs = build_assets.load_defs() if defs is None else defs
    for key, (d, frames) in build_assets.expand(defs).items():
        w, h = d.size
        hw, hh = d.hitbox
        if hw > w or hh > h or hw < 0 or hh < 0:
            errors.append(f"{key}: hitbox {d.hitbox} fuori dal canvas {d.size}")
            continue
        hx, hy = w // 2 - hw // 2, h // 2 - hh // 2
        for i, f in enumerate(frames):
            if not d.allow_orphans:
                orph = pk.orphans(f)
                if orph:
                    errors.append(f"{key}[{i}]: {len(orph)} pixel orfani, es. {orph[:3]}")
            if hw and hh:
                bb = pk.bbox(f)
                if bb is None:
                    errors.append(f"{key}[{i}]: frame vuoto con hitbox {d.hitbox}")
                    continue
                bx, by, bw, bh = bb
                if hx < bx or hy < by or hx + hw > bx + bw or hy + hh > by + bh:
                    errors.append(f"{key}[{i}]: hitbox ({hx},{hy},{hw},{hh}) fuori dai pixel "
                                  f"opachi {bb}")


BIOME_MEAN_LUMA = 0.12
BIOME_BRIGHT_LUMA = 0.35
BIOME_BRIGHT_FRACTION = 0.02


def _luma_stats(surf):
    """(luma media, frazione di pixel oltre BIOME_BRIGHT_LUMA) di una surface."""
    import pygame

    raw = pygame.image.tobytes(surf, "RGB")
    try:
        import numpy as np
    except ImportError:
        n = len(raw) // 3
        tot = bright = 0.0
        for i in range(0, len(raw), 3):
            v = (0.299 * raw[i] + 0.587 * raw[i + 1] + 0.114 * raw[i + 2]) / 255
            tot += v
            bright += v > BIOME_BRIGHT_LUMA
        return tot / n, bright / n
    a = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.float32) / 255
    luma = a @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    return float(luma.mean()), float((luma > BIOME_BRIGHT_LUMA).mean())


def lint_biome(errors, biome):
    """Colori e luminanza di un bioma costruito (non preparato)."""
    from src import palette as pal
    from src.gfx.biomes.base import KEY

    allowed = {pal.COLORS[n] for n in pal.BACKGROUND}
    name = biome.name
    surfaces = list(biome.layer_surfaces())
    surfaces += [(f"animazione {i}", s, True) for i, s in enumerate(biome.anim_surfaces())]
    for label, surf, keyed in surfaces:
        for r, g, b, _a in _surface_colors(surf):
            if (r, g, b) == KEY and keyed:
                continue
            if (r, g, b) not in allowed:
                cname = pal.RGB_TO_NAME.get((r, g, b), "fuori palette")
                errors.append(f"{name} {label}: colore #{r:02x}{g:02x}{b:02x} ({cname}) "
                              "non ammesso negli sfondi")
    mean, bright = _luma_stats(biome.render_full(tick=50))
    if mean > BIOME_MEAN_LUMA:
        errors.append(f"{name}: luma media {mean:.3f} oltre {BIOME_MEAN_LUMA}")
    if bright > BIOME_BRIGHT_FRACTION:
        errors.append(f"{name}: {bright:.1%} di pixel oltre il {BIOME_BRIGHT_LUMA:.0%} di luma "
                      f"(massimo {BIOME_BRIGHT_FRACTION:.0%})")


def lint_biomes(errors, seed=0):
    from src.gfx import biomes

    for name in biomes.NAMES:
        lint_biome(errors, biomes.make(name, seed).build())


def lint_fresh(errors):
    from tools import build_assets

    files, _meta = build_assets.build()
    stale = build_assets.check(files)
    if stale:
        errors.append("asset non aggiornati (rilanciare tools/build_assets.py): " + ", ".join(stale))


def run_lint():
    init_headless()
    errors = []
    lint_fresh(errors)
    lint_atlas(errors)
    lint_defs(errors)
    lint_biomes(errors)
    return errors


def main():
    errors = run_lint()
    for e in errors:
        print("ERRORE", e)
    print("lint asset:", "OK" if not errors else f"{len(errors)} problemi")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
