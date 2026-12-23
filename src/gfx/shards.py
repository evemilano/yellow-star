"""Frammenti dei nemici e varianti delle esplosioni, derivati dall'atlas.

Niente sprite nuovi negli asset: al primo `WorldView` `install(atlas)`
ritaglia dal frame 0 di ogni nemico i suoi pezzi riconoscibili (l'ariete del
Charger, le ali a manta del Weaver, gli archi del disco del Gunner...) e li
aggiunge all'atlas in memoria come sprite `shard_<kind>_<i>` (variante
`elite` per i nemici), gruppo `debris`. Gli asteroidi danno schegge di roccia.

Ogni frammento ha `STAGES` x `STEPS` frame (`frame = stadio * STEPS + passo`):
- `STEPS` = 8 rotazioni di 45 gradi pre-renderizzate, a pixel netti
  (Scale2x, rotazione e riduzione nearest: nessun colore interpolato);
- stadi della palette al posto dell'alpha: bordo incandescente (viola sulla
  roccia), metallo freddo, scuro, quasi nero. La dissolvenza scende sempre
  e non lampeggia mai, quindi vale anche coi flash ridotti.

I frammenti non sono emissivi (i toni 3-4 scendono al 2): niente alone
magenta come i colpi nemici, niente anello ciano come i pickup. Solo gli
elite tengono accesi i bordi arancio: bruciano mentre volano.

Per le esplosioni aggiunge le varianti `explosion_<taglia>:f0..f3` (quattro
orientamenti dello stesso scoppio) e `dust_s`/`dust_m`, la nuvola di polvere
degli asteroidi (stessa forma, rampa del fuoco sostituita da grigi e viola).

`DEBRIS` e' il carattere del volo per tipo: massa, slancio, gravita', durata.
"""

import functools
import math

import pygame

from src import palette as pal
from src.gfx.atlas import KEY, Sprite

STEPS = 8
HOT, COLD, DARK, DYING = range(4)
STAGES = 4
HOT_TICKS = 6           # passi col bordo incandescente
FLIPS = ("f0", "f1", "f2", "f3")


def _box(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


# Pezzi per tipo: poligoni sul canvas dello sprite (muso a sinistra), dal piu'
# riconoscibile: quando i frammenti sono meno (bomba) si tengono i primi.
# Il Gunner ha in piu' un foro: (cx, cy, r) toglie il disco interno.
PIECES = {
    "drone": (
        _box(0, 4, 8, 16),                                   # prua
        _box(16, 5, 24, 15),                                 # coda col fanale
        ((8, 2), (13, 2), (20, 0), (20, 4), (15, 8), (8, 8)),    # fianco e aletta
        ((8, 12), (15, 12), (20, 16), (20, 20), (13, 18), (8, 18)),
    ),
    "weaver": (
        ((8, 9), (8, 5), (15, 0), (21, 0), (21, 5), (17, 10)),   # ali a manta
        ((8, 13), (17, 12), (21, 17), (21, 22), (15, 22), (8, 17)),
        _box(1, 6, 9, 15),                                   # testa
        _box(20, 3, 28, 10),                                 # nastri di coda
        _box(20, 12, 28, 19),
    ),
    "diver": (
        _box(0, 5, 11, 11),                                  # punta della lancia
        _box(11, 5, 21, 11),                                 # asta
        ((19, 7), (24, 0), (30, 0), (30, 7)),                # alette di coda
        ((19, 9), (30, 9), (30, 16), (24, 16)),
    ),
    "charger": (
        _box(0, 0, 11, 24),                                  # ariete con le punte
        _box(11, 1, 20, 10),                                 # piastre dello scafo
        _box(20, 14, 29, 23),
        _box(28, 3, 34, 12),                                 # motori
        _box(11, 14, 20, 23),
        _box(20, 1, 28, 10),
    ),
    "gunner": (
        _box(0, 11, 17, 17),                                 # canna lunga
        (_box(4, 1, 18, 14), (18, 14, 6.5)),                 # archi del disco
        (_box(18, 14, 32, 27), (18, 14, 6.5)),
        (_box(18, 1, 32, 14), (18, 14, 6.5)),
        (_box(4, 15, 18, 27), (18, 14, 6.5)),
        ((13, 9), (19, 9), (21, 12), (21, 17), (19, 20), (13, 20)),  # torretta
    ),
    "bulwark": (
        ((2, 19), (2, 14), (8, 6), (12, 3), (18, 3), (18, 19)),      # scudi viola
        ((2, 21), (18, 21), (18, 37), (12, 37), (8, 34), (2, 26)),
        ((28, 0), (41, 0), (48, 8), (48, 19), (28, 19)),     # piastre di poppa
        ((28, 21), (48, 21), (48, 32), (41, 40), (28, 40)),
        _box(18, 0, 28, 18),                                 # corazza centrale
        _box(18, 22, 28, 40),
        _box(0, 5, 14, 10),                                  # cannoni gemelli
        _box(0, 30, 14, 35),
    ),
}

ROCKS = {"asteroid_s": 3, "asteroid_m": 5, "asteroid_l": 7}


class Debris:
    """Come vola e quanto scoppia un tipo di bersaglio.

    speed/spread: velocita' radiale (px a passo) e sua variazione; push:
    slancio proprio (x, y); drag, gravity: per passo; life: passi (min, max);
    spin: passi di simulazione per ogni scatto di 45 gradi (min, max); sway:
    ampiezza dello svolazzo in px; sparks: raffiche (n, rampa, velocita',
    vita, lato); pops: scoppi piccoli in ritardo; shake: scossa.
    """

    __slots__ = ("speed", "spread", "push", "drag", "gravity", "life", "spin",
                 "sway", "sparks", "pops", "shake")

    def __init__(self, speed, push=(0.0, 0.0), drag=0.95, gravity=0.0, life=(30, 44),
                 spin=(4, 7), sway=0.0, sparks=(), pops=0, shake=0.1, spread=0.3):
        self.speed, self.spread, self.push = speed, spread, push
        self.drag, self.gravity, self.life, self.spin = drag, gravity, life, spin
        self.sway, self.sparks, self.pops, self.shake = sway, sparks, pops, shake


DEBRIS = {
    # leggero: schizza via in fretta e si ferma presto
    "drone": Debris(2.9, drag=0.91, life=(20, 30), spin=(2, 4),
                    sparks=((14, "or", (0.8, 3.2), (10, 22), 1),
                            (4, "ye", (0.3, 1.2), (10, 20), 2))),
    # ali che planano come foglie
    "weaver": Debris(1.5, drag=0.95, gravity=0.022, life=(44, 62), spin=(8, 12), sway=5.0,
                     sparks=((10, "or", (0.5, 2.0), (14, 28), 1),
                             (10, "vi", (0.4, 1.8), (18, 34), 1))),
    # la lancia si spezza e prosegue in avanti, stretta e veloce
    "diver": Debris(1.1, push=(-2.2, 0.0), drag=0.965, life=(26, 38), spin=(5, 9),
                    sparks=((14, "or", (0.6, 3.4), (10, 20), 1),)),
    # tutto lo slancio della carica finisce in avanti
    "charger": Debris(1.3, push=(-3.0, 0.0), drag=0.968, gravity=0.012, life=(38, 54),
                      spin=(6, 10), pops=1, shake=0.14,
                      sparks=((16, "or", (0.6, 2.8), (14, 30), 1),
                              (8, "rd", (0.8, 2.4), (14, 26), 2))),
    # il disco si apre in spicchi regolari che ruotano in fuori
    "gunner": Debris(2.0, drag=0.95, life=(36, 50), spin=(3, 5), spread=0.12, pops=1, shake=0.14,
                     sparks=((20, "ye", (1.4, 2.6), (12, 24), 1),
                             (6, "or", (0.3, 1.2), (14, 28), 2))),
    # piastre pesanti: lente, cadono
    "bulwark": Debris(1.5, drag=0.975, gravity=0.03, life=(62, 88), spin=(12, 18), pops=3,
                      shake=0.3,
                      sparks=((26, "or", (0.5, 3.4), (18, 40), 2),
                              (14, "ye", (0.3, 1.6), (14, 32), 2))),
    # roccia: niente fuoco, schegge e polvere
    "asteroid_s": Debris(1.7, drag=0.96, gravity=0.02, life=(22, 34), spin=(3, 6),
                         sparks=((7, "vi", (0.5, 2.0), (12, 24), 1),
                                 (5, "n", (0.4, 1.6), (12, 24), 1))),
    "asteroid_m": Debris(1.5, drag=0.965, gravity=0.022, life=(30, 46), spin=(5, 8),
                         sparks=((9, "vi", (0.5, 2.0), (14, 28), 1),
                                 (8, "n", (0.4, 1.8), (14, 30), 1))),
    "asteroid_l": Debris(1.6, drag=0.97, gravity=0.025, life=(38, 58), spin=(6, 10),
                         shake=0.15,
                         sparks=((10, "vi", (0.5, 2.2), (14, 30), 1),
                                 (12, "n", (0.4, 2.0), (16, 34), 2))),
}
DEFAULT_DEBRIS = DEBRIS["drone"]


# ── costruzione ──

def _rock_pieces(kind, size):
    """Spicchi irregolari della roccia attorno a un punto fuori centro."""
    n = ROCKS[kind]
    w, h = size
    cx, cy, r = w * 0.46, h * 0.54, w
    ang = [2 * math.pi * (i + 0.28 * math.sin(i * 2.4)) / n for i in range(n + 1)]
    ang[-1] = ang[0] + 2 * math.pi
    return tuple(((cx, cy), (cx + r * math.cos(a), cy + r * math.sin(a)),
                  (cx + r * math.cos((a + b) / 2), cy + r * math.sin((a + b) / 2)),
                  (cx + r * math.cos(b), cy + r * math.sin(b)))
                 for a, b in zip(ang, ang[1:]))


def _inside(px, py, poly):
    inside = False
    x0, y0 = poly[-1]
    for x1, y1 in poly:
        if (y0 > py) != (y1 > py) and px < (x1 - x0) * (py - y0) / (y1 - y0) + x0:
            inside = not inside
        x0, y0 = x1, y1
    return inside


def _pixels(frame):
    """[(x, y, nome del colore)] del frame, senza trasparenti e outline n0."""
    w, h = frame.get_size()
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.blit(frame, (0, 0))        # il colorkey diventa trasparente
    raw = pygame.image.tobytes(surf, "RGBA")
    out = []
    for i in range(0, len(raw), 4):
        if raw[i + 3]:
            name = pal.RGB_TO_NAME[tuple(raw[i:i + 3])]
            if name != "n0":
                out.append(((i // 4) % w, (i // 4) // w, name))
    return out


def _cut(pixels, piece):
    """{(x, y): nome del colore} dei pixel del frame dentro il pezzo."""
    hole = None
    if len(piece) == 2 and len(piece[1]) == 3:
        piece, hole = piece
    x0, x1 = min(p[0] for p in piece), max(p[0] for p in piece)
    y0, y1 = min(p[1] for p in piece), max(p[1] for p in piece)
    out = {}
    for x, y, name in pixels:
        px, py = x + 0.5, y + 0.5
        if not (x0 < px < x1 and y0 < py < y1 and _inside(px, py, piece)):
            continue
        if hole and math.hypot(px - hole[0], py - hole[1]) < hole[2]:
            continue
        out[(x, y)] = name
    return out


def _tone(name, stage, elite, rock):
    """Colore di un pixel del frammento allo stadio dato."""
    ramp, t = pal.split(name)
    if ramp == "n":
        # gli scafi sono quasi neri: il metallo a brandelli prende luce (la
        # roccia e' gia' chiara di suo)
        lift = (1, 0, 0, -1) if rock else (2, 1, 1, 0)
        return f"n{max(1, min(6, t + lift[stage]))}"
    if elite and ramp == "or" and t >= 3:
        return ("or4", "or3", "or3", "or2")[stage]
    return f"{ramp}{max(0, min(2, t) - (0, 0, 1, 2)[stage])}"


# Superfici di lavoro a 8 bit: indice = posizione in NAMES + 1, 0 trasparente,
# EDGE il bordo; ogni stadio e' la stessa rotazione con un'altra palette
EDGE = len(pal.NAMES) + 1
INDEX = {name: i + 1 for i, name in enumerate(pal.NAMES)}
GREYS = [(i, i, i) for i in range(EDGE + 1)]


def _indexed(n):
    s = pygame.Surface((n, n), 0, 8)
    s.set_palette(GREYS)
    s.set_colorkey((0, 0, 0))
    return s


def _rotated(surf, step):
    """Rotazione a pixel netti: Scale2x due volte, rotazione, riduzione."""
    if step == 0:
        return surf
    if step % 2 == 0:
        return pygame.transform.rotate(surf, 45 * step)
    n = surf.get_width()
    big = pygame.transform.scale2x(pygame.transform.scale2x(surf))
    rot = pygame.transform.rotate(big, 45 * step)
    d = (rot.get_width() - n * 4) // 2
    return pygame.transform.scale(rot.subsurface((d, d, n * 4, n * 4)), (n, n))


def _keyed(surf, key):
    s = pygame.Surface(surf.get_size())
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        s = s.convert()
    s.fill(key)
    s.blit(surf, (0, 0))
    s.set_colorkey(key, pygame.RLEACCEL)
    return s


@functools.lru_cache(maxsize=None)
def _palettes(stage, elite, rock):
    """(palette dei colori, palette dei soli toni accesi) di uno stadio."""
    edge = "n0"
    if stage == HOT:
        edge = "vi2" if rock else "or3"
    names = [_tone(n, stage, elite, rock) for n in pal.NAMES]
    black = (0, 0, 0)
    main, lit = [KEY] * (EDGE + 1), [black] * (EDGE + 1)
    for i, name in ((EDGE, edge), *enumerate(names, 1)):
        main[i] = pal.COLORS[name]
        if elite and pal.is_emissive(name):
            lit[i] = main[i]
    return main, lit


def _shard_sprite(key, pixels, elite, rock):
    """(Sprite, scostamento dal centro del canvas in pixel)."""
    xs = [p[0] for p in pixels]
    ys = [p[1] for p in pixels]
    cx, cy = (min(xs) + max(xs) + 1) // 2, (min(ys) + max(ys) + 1) // 2
    r = max(math.hypot(x + 0.5 - cx, y + 0.5 - cy) for x, y in pixels)
    n = 2 * (int(r) + 2)
    base = _indexed(n)
    for (x, y), name in pixels.items():
        base.set_at((x - cx + n // 2, y - cy + n // 2), GREYS[INDEX[name]])
    turns = []
    for step in range(STEPS):
        rot = _rotated(base, step)
        rot.set_colorkey((0, 0, 0))
        rim = pygame.mask.from_surface(rot).to_surface(_indexed(n), setcolor=GREYS[EDGE],
                                                       unsetcolor=None)
        out = _indexed(n)
        out.blits([(rim, d) for d in ((1, 0), (-1, 0), (0, 1), (0, -1))])
        out.blit(rot, (0, 0))
        out.set_colorkey(None)
        turns.append(out)
    # pezzi elite senza orli arancio: accesi solo finche' brucia il bordo
    glow = elite and any(name in ("or3", "or4") for name in pixels.values())
    frames, emissive = [], []
    for stage in range(STAGES):
        main, lit = _palettes(stage, elite, rock)
        for out in turns:
            out.set_palette(main)
            frames.append(_keyed(out, KEY))
            if (elite and stage == HOT) or (glow and stage < DYING):
                out.set_palette(lit)
                emissive.append(_keyed(out, (0, 0, 0)))
            else:
                emissive.append(None)
    return _sprite(key, frames, emissive, "debris"), cx, cy


def _sprite(key, frames, emissive, group):
    spr = Sprite.__new__(Sprite)
    spr.key, spr.size, spr.hitbox, spr.fps = key, frames[0].get_size(), (0, 0), 0.0
    spr.anchors, spr.attach, spr.group = {}, [], group
    spr.half = (spr.size[0] // 2, spr.size[1] // 2)
    spr.frames, spr.emissive = frames, emissive
    return spr


# Fuoco -> polvere: mai emissiva, piu' grigia dove il fuoco era caldo
DUST = {"rd1": "vi0", "rd2": "vi1", "or2": "n3", "or3": "n4", "ye3": "n5", "ye4": "n6",
        "vi2": "vi1"}


def _install_blasts(sprites):
    flip = pygame.transform.flip
    turns = tuple(zip(FLIPS, ((False, False), (True, False), (False, True), (True, True))))
    for size in "sml":
        src = sprites[f"explosion_{size}"]
        dusty = None
        if size != "l":
            dusty = []
            for f in src.frames:
                s = pygame.Surface(src.size, pygame.SRCALPHA)
                s.blit(f, (0, 0))
                px = pygame.PixelArray(s)
                for a, b in DUST.items():
                    px.replace(s.map_rgb(pal.COLORS[a]), s.map_rgb(pal.COLORS[b]))
                px.close()
                dusty.append(_keyed(s, KEY))
        for var, (hx, vy) in turns:
            key = f"explosion_{size}:{var}"
            sprites[key] = _sprite(
                key, [flip(f, hx, vy) for f in src.frames],
                [flip(e, hx, vy) if e is not None else None for e in src.emissive], "fx")
            if dusty:
                key = f"dust_{size}:{var}"
                sprites[key] = _sprite(key, [flip(f, hx, vy) for f in dusty],
                                       [None] * len(dusty), "fx")
        if dusty:
            sprites[f"dust_{size}"] = sprites[f"dust_{size}:f0"]


def install(atlas):
    """Aggiunge all'atlas frammenti e varianti (una volta sola).

    Ritorna {(kind, elite): ((sprite, variante, dx, dy), ...)} con lo
    scostamento di ogni pezzo dal centro del nemico, per `Fx.shatter`.
    """
    table = getattr(atlas, "debris", None)
    if table is not None:
        return table
    sprites = atlas.sprites
    table = {}
    for kind in (*PIECES, *ROCKS):
        rock = kind in ROCKS
        for variant in ((None,) if rock else (None, "elite")):
            src = atlas.get(f"{kind}0" if rock else kind, variant)
            w, h = src.size
            pieces = _rock_pieces(kind, src.size) if rock else PIECES[kind]
            pixels = _pixels(src.frames[0])
            row = []
            for i, piece in enumerate(pieces):
                name = f"shard_{kind}_{i}"
                key = f"{name}:{variant}" if variant else name
                spr, cx, cy = _shard_sprite(key, _cut(pixels, piece), variant is not None, rock)
                sprites[key] = spr
                row.append((name, variant, cx - w // 2, cy - h // 2))
            table[(kind, variant is not None)] = tuple(row)
    _install_blasts(sprites)
    atlas.debris = table
    return table
