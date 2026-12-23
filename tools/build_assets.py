"""Costruisce gli asset grafici in assets/gfx/ dalle sorgenti in assets_src/.

    venv/Scripts/python.exe tools/build_assets.py          # scrive gli asset
    venv/Scripts/python.exe tools/build_assets.py --check  # verifica che siano aggiornati

Passi per ogni `SpriteDef`:
1. outline n0 (se richiesto) su ogni frame;
2. varianti di palette (`swaps`) e frame di hit-flash (`:flash`: sagoma n7
   con il solo outline esterno n0); le SpriteDef con `variants` (fasi dei
   boss, assets_src/bosses.py) aggiungono `nome:<var>` con i propri swap
   (`nome:<var>_<swap>`) e flash (`nome:<var>_flash`). Nemici e boss
   hanno anche `<nome>_charge` (e `<nome>_charge:<var>`): solo il contorno
   acceso, che il renderer sovrappone allo sprite durante il telegraph;
3. impacchettamento a scaffali di tutti i frame in `sprites.png` (padding di
   1 px; i frame identici, come i due flash di uno sprite animato, occupano
   un posto solo), con la stessa disposizione in `sprites_e.png` che contiene solo i
   pixel dei toni emissivi (pagina emissiva per il bloom);
4. metadati in `sprites.json`: per ogni chiave (`nome` o `nome:variante`)
   dimensione del canvas, hitbox, posizione dei frame, fps, ancore, sprite
   agganciati, flag emissivo per frame; sezione `fonts` con le metriche.

Scrive anche `palette.png` e le icone `icon_16/32/48/256.png` + `icon.ico`.
L'uscita e' deterministica: `--check` ricostruisce in memoria e confronta.
"""

import dataclasses
import importlib
import io
import json
import os
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import ROOT, init_headless  # noqa: E402

OUT_DIR = os.path.join(ROOT, "assets", "gfx")
ATLAS_WIDTH = 512
PAD = 1
FORMAT_VERSION = 1
CHARGE_GROUPS = ("enemy", "boss")
CHARGE_COLOR = "rd3"


def load_defs():
    """Tutte le SpriteDef delle sorgenti, nell'ordine di assets_src.MODULES."""
    import assets_src

    defs = []
    for mod in assets_src.MODULES:
        m = importlib.import_module(f"assets_src.{mod}")
        defs.extend(m.sprites())
    names = [d.name for d in defs]
    dup = {n for n in names if names.count(n) > 1}
    if dup:
        raise ValueError(f"sprite duplicati: {sorted(dup)}")
    return defs


def expand(defs):
    """SpriteDef -> {chiave: (def, frame finali)} con outline, swap e flash."""
    from tools import pixelkit as pk

    out = {}
    for d in defs:
        w, h = d.size
        for i, f in enumerate(d.frames):
            if pk.size(f) != (w, h):
                raise ValueError(f"{d.name}: frame {i} {pk.size(f)} != canvas {(w, h)}")
        _expand_one(out, d, d.name, d.frames, d.swaps, "")
        # varianti a frame espliciti (fasi dei boss, assets_src/bosses.py):
        # `<nome>:<var>` con i propri swap (`<var>_<swap>`) e flash (`<var>_flash`)
        variants = getattr(d, "variants", None) or {}
        vswaps = getattr(d, "variant_swaps", None) or {}
        for var, frames in variants.items():
            for i, f in enumerate(frames):
                if pk.size(f) != (w, h):
                    raise ValueError(f"{d.name}:{var}: frame {i} {pk.size(f)} != canvas {(w, h)}")
            _expand_one(out, d, f"{d.name}:{var}", frames, vswaps.get(var, d.swaps), f"{var}_")
    return out


def _expand_one(out, d, key, raw, swaps, prefix):
    """Una serie di frame: base (outline), swap di palette e flash."""
    from tools import pixelkit as pk

    base = [pk.outline(f) if d.outline else pk.copy(f) for f in raw]
    out[key] = (d, base)
    for var, mapping in swaps.items():
        out[f"{d.name}:{prefix}{var}"] = (d, [pk.swap_ramps(f, mapping) for f in base])
    if d.flash:
        # sagoma piena n7 con il solo outline esterno: i pixel n0 interni
        # (dettagli scuri, toni specchiati) diventano bianchi anche loro
        if d.outline:
            flash = [pk.outline(pk.silhouette(f, "n7")) for f in raw]
        else:
            flash = [pk.silhouette(f, "n7") for f in base]
        out[f"{d.name}:{prefix}flash"] = (d, flash)
    if d.flash and d.outline and d.group in CHARGE_GROUPS:
        # contorno acceso da solo: niente hitbox, agganci o sagoma piena
        cd = dataclasses.replace(d, hitbox=(0, 0), anchors={}, attach=[], allow_orphans=True)
        ring = [[[CHARGE_COLOR if a is None and b is not None else None
                  for a, b in zip(ra, rb)] for ra, rb in zip(f, o)]
                for f, o in zip(raw, base)]
        out[f"{d.name}_charge" + (f":{prefix[:-1]}" if prefix else "")] = (cd, ring)


def pack(sizes, width=ATLAS_WIDTH, pad=PAD):
    """Impacchettamento a scaffali. `sizes`: lista di (id, w, h).

    Ordina per altezza decrescente (a parita', per id: deterministico) e
    ritorna ({id: (x, y)}, altezza totale).
    """
    order = sorted(sizes, key=lambda s: (-s[2], -s[1], s[0]))
    pos = {}
    x = y = shelf_h = 0
    for sid, w, h in order:
        if w + pad > width:
            raise ValueError(f"{sid}: largo {w} > atlas {width}")
        if x + w + pad > width:
            y += shelf_h
            x = shelf_h = 0
        pos[sid] = (x + pad, y + pad)
        x += w + pad
        shelf_h = max(shelf_h, h + pad)
    return pos, y + shelf_h + pad


def build():
    """Costruisce tutto in memoria: ritorna {nome_file: bytes} e il json."""
    init_headless()
    import pygame

    from assets_src import font as font_src
    from assets_src import logo as logo_src
    from src import palette as pal
    from tools import pixelkit as pk

    defs = load_defs()
    entries = expand(defs)
    keys = list(entries)

    # frame identici (stessi pixel e stessi toni emissivi): una sola copia
    sizes = []
    first = {}
    slot = {}
    for ki, key in enumerate(keys):
        d, frames = entries[key]
        w, h = d.size
        for fi, f in enumerate(frames):
            same = (d.emissive_colors, tuple(map(tuple, f)))
            if same not in first:
                first[same] = (ki, fi)
                sizes.append(((ki, fi), w, h))
            slot[(ki, fi)] = first[same]
    pos, height = pack(sizes)
    height = max(8, height)

    main = pygame.Surface((ATLAS_WIDTH, height), pygame.SRCALPHA)
    emis = pygame.Surface((ATLAS_WIDTH, height), pygame.SRCALPHA)
    main.fill((0, 0, 0, 0))
    emis.fill((0, 0, 0, 0))
    meta = {"version": FORMAT_VERSION, "image": "sprites.png",
            "emissive": "sprites_e.png", "size": [ATLAS_WIDTH, height],
            "sprites": {}, "fonts": {}}
    for ki, key in enumerate(keys):
        d, frames = entries[key]
        rects, emissive = [], []
        for fi, f in enumerate(frames):
            x, y = pos[slot[(ki, fi)]]
            main.blit(pk.to_surface(f), (x, y))
            e = pk.emissive_only(f, d.is_emissive)
            has_e = bool(pk.mask_of(e))
            if has_e:
                emis.blit(pk.to_surface(e), (x, y))
            rects.append([x, y])
            emissive.append(has_e)
        entry = {"size": list(d.size), "hitbox": list(d.hitbox), "frames": rects,
                 "emissive": emissive, "fps": d.fps, "group": d.group}
        if d.anchors:
            entry["anchors"] = {k: list(v) for k, v in d.anchors.items()}
        if d.attach:
            entry["attach"] = d.attach
        meta["sprites"][key] = entry
    for fname, f in font_src.FONTS.items():
        meta["fonts"][fname] = {"sprite": f["sprite"], "cell": list(f["cell"]),
                                "advance": f["advance"], "line": f["line"],
                                "descent": f.get("descent", 0),
                                "first": font_src.FIRST, "last": font_src.LAST}

    files = {
        "sprites.png": _png_bytes(main),
        "sprites_e.png": _png_bytes(emis),
        "palette.png": _png_bytes(pal.palette_surface()),
    }
    icon_png = {}
    for s, grid in logo_src.icons().items():
        icon_png[s] = _png_bytes(pk.to_surface(grid))
        files[f"icon_{s}.png"] = icon_png[s]
    files["icon.ico"] = _ico_bytes(icon_png)
    files["sprites.json"] = (json.dumps(meta, indent=1, sort_keys=True) + "\n").encode()
    return files, meta


def _png_bytes(surf):
    import pygame

    buf = io.BytesIO()
    pygame.image.save(surf, buf, "x.png")
    return buf.getvalue()


def _ico_bytes(pngs):
    """ICO con le immagini PNG incorporate (formato accettato da Windows Vista+)."""
    sizes = sorted(pngs)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    dirs, data = b"", b""
    for s in sizes:
        blob = pngs[s]
        dim = 0 if s >= 256 else s
        dirs += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset + len(data))
        data += blob
    return header + dirs + data


def _decode(blob):
    """PNG -> (dimensione, bytes RGBA): confronto indipendente dal compressore."""
    import pygame

    surf = pygame.image.load(io.BytesIO(blob), "x.png")
    return surf.get_size(), pygame.image.tobytes(surf, "RGBA")


def write(files, out_dir=OUT_DIR):
    os.makedirs(out_dir, exist_ok=True)
    for name, blob in files.items():
        path = os.path.join(out_dir, name)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(blob)
        os.replace(tmp, path)


def check(files, out_dir=OUT_DIR):
    """Lista dei file mancanti o diversi da quelli appena costruiti."""
    stale = []
    for name, blob in files.items():
        path = os.path.join(out_dir, name)
        if not os.path.isfile(path):
            stale.append(name)
            continue
        with open(path, "rb") as f:
            disk = f.read()
        if disk == blob:
            continue
        if name.endswith(".png") and _decode(disk) == _decode(blob):
            continue
        # con core.autocrlf=true il checkout scrive il json con CRLF
        if name.endswith(".json") and disk.replace(b"\r\n", b"\n") == blob:
            continue
        stale.append(name)
    return stale


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    files, meta = build()
    if "--check" in argv:
        stale = check(files)
        if stale:
            print("asset non aggiornati:", ", ".join(stale))
            return 1
        print(f"asset aggiornati ({len(meta['sprites'])} sprite)")
        return 0
    write(files)
    n_frames = sum(len(s["frames"]) for s in meta["sprites"].values())
    print(f"{len(meta['sprites'])} sprite, {n_frames} frame, atlas {meta['size']} -> {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
