"""Palette master di Yellow Star ("neon moderno"): 48 colori.

Struttura:
- 8 neutri freddi `n0`..`n7` (dal quasi nero blu al bianco ghiaccio);
- 8 rampe da 5 toni, dal piu' scuro (0) al piu' caldo/chiaro (4):
  `cy` ciano, `bl` blu, `vi` viola, `mg` magenta, `rd` rosso, `or` arancio,
  `ye` giallo, `gr` verde lime. Il nome di un colore e' `<rampa><tono>`,
  per esempio `cy3`.

I toni 3 e 4 delle rampe sono **emissivi**: la pipeline (tools/build_assets.py)
li copia nella pagina emissiva dell'atlas, che il renderer passa al bloom.
I neutri non sono mai emissivi: gli scafi scuri non brillano, i bordi si'.

Semantica (vedi `SEMANTIC`): nave giocatore ciano + giallo, nave AI verde
lime, nemici magenta/rosso/arancio, proiettili nemici magenta-rosa, proiettili
del giocatore gialli, asteroidi neutri con rim viola; gli sfondi usano solo la
meta' scura (toni 0-2 delle rampe e neutri n0-n3), cosi' il primo piano
emissivo resta leggibile.

Il modulo non dipende da pygame salvo `export_png`.
"""

NEUTRALS = (
    ("n0", (0x07, 0x08, 0x10)),
    ("n1", (0x0E, 0x11, 0x21)),
    ("n2", (0x18, 0x1C, 0x31)),
    ("n3", (0x26, 0x2B, 0x46)),
    ("n4", (0x3C, 0x43, 0x64)),
    ("n5", (0x5D, 0x66, 0x88)),
    ("n6", (0x93, 0x9C, 0xBA)),
    ("n7", (0xE6, 0xEC, 0xFF)),
)

# Ordine delle rampe: e' anche l'ordine delle righe di palette.png.
RAMP_NAMES = ("cy", "bl", "vi", "mg", "rd", "or", "ye", "gr")

RAMPS = {
    "cy": ((0x06, 0x2A, 0x3A), (0x0B, 0x52, 0x66), (0x11, 0x8A, 0x9E),
           (0x22, 0xE3, 0xF0), (0xB8, 0xFB, 0xFF)),
    "bl": ((0x0A, 0x12, 0x44), (0x14, 0x24, 0x7A), (0x24, 0x44, 0xC2),
           (0x40, 0x7C, 0xFF), (0xB3, 0xCC, 0xFF)),
    "vi": ((0x1A, 0x0B, 0x3D), (0x33, 0x15, 0x70), (0x5A, 0x24, 0xB0),
           (0x94, 0x50, 0xFF), (0xD4, 0xB8, 0xFF)),
    "mg": ((0x33, 0x0A, 0x33), (0x65, 0x0F, 0x5E), (0xA6, 0x17, 0x9A),
           (0xFF, 0x2B, 0xD6), (0xFF, 0xB8, 0xF2)),
    "rd": ((0x3A, 0x07, 0x10), (0x6E, 0x0D, 0x1E), (0xB3, 0x17, 0x2F),
           (0xFF, 0x3B, 0x4E), (0xFF, 0xBD, 0xC0)),
    "or": ((0x3D, 0x15, 0x05), (0x7A, 0x2C, 0x08), (0xC2, 0x50, 0x0C),
           (0xFF, 0x8A, 0x1F), (0xFF, 0xD0, 0xA0)),
    "ye": ((0x3A, 0x2D, 0x05), (0x74, 0x59, 0x0A), (0xB8, 0x95, 0x12),
           (0xFF, 0xE0, 0x2E), (0xFF, 0xF7, 0xB8)),
    "gr": ((0x0D, 0x2A, 0x08), (0x1D, 0x54, 0x10), (0x36, 0x8F, 0x18),
           (0x7D, 0xFF, 0x3A), (0xD6, 0xFF, 0xB8)),
}

RAMP_LEN = 5
EMISSIVE_TONES = (3, 4)

# Nome -> RGB, nell'ordine canonico (neutri, poi rampe tono per tono).
COLORS = dict(NEUTRALS)
for _r in RAMP_NAMES:
    for _i, _rgb in enumerate(RAMPS[_r]):
        COLORS[f"{_r}{_i}"] = _rgb

NAMES = tuple(COLORS)
assert len(NAMES) == 48, len(NAMES)

EMISSIVE = frozenset(f"{r}{t}" for r in RAMP_NAMES for t in EMISSIVE_TONES)

# Toni ammessi negli sfondi (meta' scura).
BACKGROUND = frozenset(
    [f"n{i}" for i in range(4)]
    + [f"{r}{t}" for r in RAMP_NAMES for t in range(3)]
)

RGB_TO_NAME = {rgb: name for name, rgb in COLORS.items()}
assert len(RGB_TO_NAME) == 48, "colori duplicati nella palette"

# Semantica dei colori: quale rampa usa cosa. Le rampe dei nemici sono in
# ordine di "pericolo" (base, elite, boss).
SEMANTIC = {
    "player": ("cy", "ye"),
    "ai": ("gr", "ye"),
    "enemy": ("mg", "rd", "or"),
    "enemy_bullet": ("mg",),
    "player_bullet": ("ye",),
    "asteroid": ("n", "vi"),
    "pickup_power": ("ye", "cy"),
    "pickup_missile": ("or", "bl"),
    "background": ("dark",),
}


def rgb(name):
    """RGB di un colore della palette per nome (`'cy3'`)."""
    return COLORS[name]


def ramp(name):
    """Nomi dei 5 toni di una rampa, o degli 8 neutri con `'n'`."""
    if name == "n":
        return tuple(n for n, _ in NEUTRALS)
    return tuple(f"{name}{i}" for i in range(RAMP_LEN))


def split(name):
    """`'cy3'` -> (`'cy'`, 3); `'n5'` -> (`'n'`, 5)."""
    if name[0] == "n":
        return "n", int(name[1:])
    return name[:2], int(name[2:])


def shift(name, delta):
    """Sposta un colore di `delta` toni lungo la propria rampa (con clamp)."""
    r, t = split(name)
    top = 7 if r == "n" else RAMP_LEN - 1
    t = max(0, min(top, t + delta))
    return f"n{t}" if r == "n" else f"{r}{t}"


def swap(name, mapping):
    """Scambio di rampa: `mapping` e' {rampa_da: rampa_a}, tono conservato."""
    r, t = split(name)
    if r in mapping and r != "n":
        return f"{mapping[r]}{t}"
    return name


def is_emissive(name):
    return name in EMISSIVE


def export_png(path, swatch=16):
    """Scrive palette.png (vedi `palette_surface`) e ritorna la surface."""
    import pygame

    surf = palette_surface(swatch)
    pygame.image.save(surf, path)
    return surf


def palette_surface(swatch=16):
    """Riga dei neutri, poi una riga per rampa.

    I campioni emissivi hanno un punto bianco nell'angolo in alto a destra.
    """
    import pygame

    cols = 8
    rows = 1 + len(RAMP_NAMES)
    surf = pygame.Surface((cols * swatch, rows * swatch))
    surf.fill(COLORS["n0"])
    for i, (name, c) in enumerate(NEUTRALS):
        surf.fill(c, (i * swatch, 0, swatch, swatch))
    for row, r in enumerate(RAMP_NAMES, start=1):
        for t in range(RAMP_LEN):
            x, y = t * swatch, row * swatch
            surf.fill(RAMPS[r][t], (x, y, swatch, swatch))
            if t in EMISSIVE_TONES:
                surf.fill(COLORS["n7"], (x + swatch - 3, y + 1, 2, 2))
    return surf
