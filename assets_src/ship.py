"""Nave del giocatore: 6 tier, muso a destra, hitbox logica sempre 22x10.

Il tier segue il livello dell'arma (`tier_for_weapon`, rules v3): un tier
per livello, 1 = livello 0 ... 6 = livello 5 ("STAR"). Cresce il canvas (da
48x24 a 64x32), non la hitbox: il renderer centra lo sprite sul rect.

Ogni tier e' costruito a parti sulla meta' alta e specchiato in basso con i
toni non emissivi scuriti di uno (luce dall'alto). Da un tier all'altro:
- le ali si allargano e si moltiplicano (delta, poi canard, poi derive e
  seconda ala), con piastre colorate ciano e bordo d'attacco acceso;
- i cannoni seguono i colpi dell'arma (1, 2, 3, 5, 5, 7 canne);
- i motori passano da 1 a 3 e le fiamme crescono (fuoco, fuoco caldo,
  plasma);
- dal tier 3 la spina dorsale e' un filo di energia; il tier 5 ("Lancer")
  cambia sagoma: doppia ala a freccia in tandem tra due gondole
  d'estremita' con i motori esterni, deriva a freccia in coda e finiture
  d'oro; il tier 6 ha piastre d'oro e una corona animata agganciata dietro
  lo scafo (`ship_aura_t6`).

Frame: 0 = in piano, 1 = sale (ala alta in scorcio, ventre schiarito),
2 = scende. Varianti automatiche: `:ai` (ciano -> lime) e `:flash`.
Le fiamme sono sprite a parte (`ship_flame_<taglia>`), agganciati alle
ancore `flame*` e animati a tempo dal renderer.
"""

import math

from assets_src import archetypes as A
from assets_src import forms as F
from assets_src.legend import LEGEND
from tools import pixelkit as pk

HITBOX = A.PLAYER["hitbox"]
CANVAS = A.PLAYER["tiers"]  # tier -> (w, h)
N_TIERS = len(CANVAS)
tier_for_weapon = A.tier_for_weapon

# Canne per tier: le stesse dei colpi dell'arma ai livelli del tier.
GUNS = {1: 1, 2: 2, 3: 3, 4: 5, 5: 5, 6: 7}


# --------------------------------------------------------------------------
# Fiamme dei motori
# --------------------------------------------------------------------------

FLAME_TONES = {
    # dal bordo freddo al nucleo
    "fire": ("or1", "or2", "or3", "ye3", "ye4"),
    "hot": ("rd2", "or2", "or3", "ye3", "ye4"),
    "plasma": ("bl1", "bl2", "bl3", "cy3", "cy4"),
}

# taglia -> (lunghezza, semi-altezza, tonalita')
FLAME_SIZES = {
    "s": (9, 1.6, "fire"),
    "m": (13, 2.2, "fire"),
    "l": (17, 2.6, "hot"),
    "pl": (14, 2.2, "plasma"),
    "xl": (22, 3.2, "plasma"),
}

_FLICKER = (1.0, 0.8, 0.93, 0.72)


def _flame_frames(length, half, tones):
    """4 frame di una fiamma che esce a sinistra dall'origine (bordo destro).

    Sagoma a goccia (piena all'ugello, punta in coda), toni a bande dal
    nucleo al bordo; la lunghezza tremola frame per frame.
    """
    w = length + 2
    h = int(math.ceil(half)) * 2 + 2
    cy = h / 2
    frames = []
    for k, fl in enumerate(_FLICKER):
        g = pk.new(w, h)
        L = length * fl
        for y in range(h):
            for x in range(w):
                dx = (w - 1 - x) + 0.5
                dy = abs(y + 0.5 - cy)
                if dx > L:
                    continue
                t = dx / L
                rad = half * (1 - t ** 1.5)
                if dy > rad + 0.15:
                    continue
                v = (1 - t) * 0.75 + (1 - dy / max(0.6, rad)) * 0.4 - 0.1
                g[y][x] = pk.quantize(v, tones, x + k, y, dither=True)
        frames.append(g)
    return frames, (w - 1, h // 2)


# --------------------------------------------------------------------------
# Meta' alta
# --------------------------------------------------------------------------

_Half = F.Half
_edge_up = F.edge_up
_edge_down = F.edge_down


def _fuselage(s, x0, x1, thick, nose_len, spine=None, tones=None):
    """Fusoliera convessa: spina chiara sull'asse, fianco scuro, coda scura."""
    tones = tones or ("n1", "n2", "n3", "n4", "n5", "n6")
    m = s.poly([(x0, 0), (x0, thick - 1), (x0 + 3, thick), (x1 - nose_len, thick),
                (x1 + 1, 0)])
    m |= s.poly([(x1 - nose_len, 0), (x1 - nose_len, 1), (x1 + 1, 0)])
    for (x, u) in m:
        idx = 4 - (2 * u) // max(1, thick - 1)
        if _edge_up(m, x, u):
            idx = 2
        if x < x0 + (x1 - x0) // 5:
            idx -= 1
        if x > x1 - nose_len // 2 and u == 0:
            idx += 1
        s.px(x, u, tones[max(0, min(5, idx))])
    if spine:
        for x in range(x0 + 4, x1 - nose_len + 2):
            s.px(x, 0, spine)
    # giunture dei pannelli
    for x in range(x0 + 6, x1 - nose_len, 7):
        if (x, 1) in m and spine is None:
            s.px(x, 1, tones[2])
    return m


_wing = F.wing


def _gun(s, x0, x1, u, muzzle=("ye3", "ye4")):
    """Canna sottile (1 riga) con attacco scuro e bocca gialla."""
    s.px(x0, u, "n2")
    s.px(x0 + 1, u, "n3")
    s.px(x0, u + 1, "n2")
    for x in range(x0 + 2, x1):
        s.px(x, u, "n6" if x % 2 else "n5")
    s.px(x1 - 1, u, muzzle[0])
    s.px(x1, u, muzzle[1])


def _engine(s, x0, x1, u_c, size, r=1, ring="or3"):
    """Gondola: cofano chiaro in alto, ugello acceso a sinistra."""
    for u in range(max(0, u_c - r), u_c + r + 1):
        for x in range(x0, x1 + 1):
            top = u == u_c + r
            s.px(x, u, "n5" if top else ("n3" if u == u_c else "n2"))
        s.px(x0, u, ring)
        s.px(x0 + 1, u, "n1")
    s.px(x1, u_c, "n4")
    s.px(x1 + 1, u_c, "n3")
    s.engines.append((x0, u_c, size))


def _canopy(s, x0, x1, thick=2, gold=False):
    """Abitacolo a goccia sull'asse: vetro giallo acceso, coda scura, riflesso
    bianco davanti (oro piu' caldo dal tier 5)."""
    rear, body, glint = ("ye2", "ye3", "ye4") if not gold else ("or3", "ye3", "n7")
    for x in range(x0, x1 + 1):
        t = (x - x0) / max(1, x1 - x0)
        rows = thick if 0.2 < t < 0.8 else max(1, thick - 1)
        for u in range(rows):
            s.px(x, u, rear if t < 0.3 or u == rows - 1 and t < 0.6 else body)
    s.px(x1 - 2, 0, glint)
    s.px(x1 - 3, 0, glint)


def _nose_muzzle(s, x_tip, hot="ye4"):
    """Canna centrale: bocca accesa sulla punta del muso."""
    s.px(x_tip, 0, hot)
    s.px(x_tip - 1, 0, "ye3")
    s.px(x_tip - 2, 0, "n6")


# --------------------------------------------------------------------------
# I 6 tier
# --------------------------------------------------------------------------

# Inserto delle ali: teal medio con filo acceso parallelo al bordo d'attacco.
# Con ("cy1", "cy2") il tier 2 risultava piu' spento del tier 1 (piastra
# quasi nera): il primo potenziamento deve sembrare un passo avanti.
CY = ("cy2", "cy3")
SILVER = ("n3", "n4", "n5", "n6")
SILVER_PANEL = ("n4", "ye2")


def _tier1(s):
    # intercettore: delta singola, motore unico, una canna a prua
    _wing(s, [(16, 3), (31, 3), (21, 9), (15, 9)])
    _engine(s, 8, 11, 0, "m", r=1)
    _fuselage(s, 10, 44, 3, 10)
    _canopy(s, 28, 35)
    _nose_muzzle(s, 44)


def _tier2(s):
    # delta piu' ampia con piastra ciano, derive di coda, 2 canne d'ala
    _wing(s, [(9, 3), (15, 3), (11, 7), (8, 7)], edge=("cy2", "cy1"))      # deriva
    _wing(s, [(17, 3), (34, 3), (22, 11), (15, 11)], panel=CY)
    _gun(s, 27, 36, 5)
    _engine(s, 8, 12, 0, "m", r=1)
    _fuselage(s, 10, 47, 3, 11)
    _canopy(s, 30, 38)


def _tier3(s):
    # delta + canard, 2 gondole + motore centrale, 3 canne
    _wing(s, [(8, 3), (15, 3), (10, 9), (6, 9)], edge=("cy2", "cy1"))
    _wing(s, [(17, 3), (36, 3), (23, 12), (15, 12)], panel=CY)
    _wing(s, [(37, 3), (43, 3), (38, 6), (36, 6)])                         # canard
    _engine(s, 6, 13, 5, "s", r=1)
    _gun(s, 26, 34, 7)
    _engine(s, 8, 12, 0, "m", r=1)
    _fuselage(s, 10, 49, 3, 11, spine="cy3")
    _canopy(s, 32, 40)
    _nose_muzzle(s, 49)


def _tier4(s):
    # doppia delta a freccia, canne in punta d'ala, scie luminose sulle ali
    _wing(s, [(7, 3), (15, 3), (9, 11), (5, 11)], edge=("cy2", "cy1"))
    _wing(s, [(16, 4), (40, 4), (24, 13), (15, 13)], panel=CY)
    _wing(s, [(26, 4), (34, 4), (30, 8), (27, 8)], plate=("n2", "n3", "n4", "n6"))
    _wing(s, [(40, 4), (47, 4), (42, 8), (39, 8)])                         # canard
    _engine(s, 5, 14, 6, "m", r=1)
    _gun(s, 20, 30, 12)                                                    # punta d'ala
    _gun(s, 32, 43, 7)
    _engine(s, 7, 12, 0, "l", r=2)
    _fuselage(s, 10, 54, 4, 12, spine="cy3")
    _canopy(s, 36, 45)
    _nose_muzzle(s, 54)
    for x in range(19, 31, 3):
        s.px(x, 10, "cy3")                                                 # luci d'ala


def _pod(s, x0, x1, u_c, size, gun_to):
    """Gondola d'estremita' d'ala (tier 5): fuso lungo con fascia d'oro,
    motore caldo in coda e canna in punta."""
    for x in range(x0, x1 + 1):
        nose = x > x1 - 4
        for u in (u_c - 1, u_c, u_c + 1):
            if nose and u != u_c and x > x1 - 2:
                continue
            c = "n6" if u == u_c + 1 else ("n4" if u == u_c else "n2")
            s.px(x, u, c)
    for x in range(x0 + 4, x1 - 5):
        s.px(x, u_c, "ye3" if x % 4 == 0 else "ye2")                       # fascia d'oro
    s.px(x1 - 4, u_c, "cy3")                                               # sensore
    s.px(x0, u_c - 1, "or3")
    s.px(x0, u_c, "or3")
    s.px(x0, u_c + 1, "or3")
    s.px(x0 + 1, u_c, "n1")
    s.engines.append((x0, u_c, size))
    _gun(s, x1 - 1, gun_to, u_c)


def _tier5(s):
    # "Lancer": doppia ala a freccia in tandem tra due gondole d'estremita'
    # con i motori esterni, deriva a freccia in coda al posto del motore
    # centrale, prua lunga con canopy d'oro (5 canne: prua, ali, gondole)
    _wing(s, [(9, 4), (21, 4), (14, 12), (8, 12)], panel=CY, edge=("ye3", "ye2"))   # ala posteriore
    _wing(s, [(25, 4), (44, 4), (33, 11), (24, 11)], panel=CY, edge=("cy3", "ye3"))  # ala anteriore
    _pod(s, 6, 36, 12, "l", 44)
    _gun(s, 36, 47, 7)
    _fuselage(s, 9, 58, 4, 14, spine="cy3")
    # deriva a freccia oltre la coda (sull'asse)
    for x, top in ((3, 0), (4, 1), (5, 1), (6, 2), (7, 2), (8, 3), (9, 3), (10, 3), (11, 3)):
        for u in range(top + 1):
            s.px(x, u, "n4" if u == top else "n3")
    for x in range(3, 12):
        s.px(x, 0, "ye3" if x % 3 == 0 else "ye2")                         # bordo d'uscita
    for x in range(22, 40):
        s.px(x, 3, "ye2")                                                  # filo d'oro
    _canopy(s, 41, 50, gold=True)
    _nose_muzzle(s, 58)
    for x in (16, 30, 34):
        s.px(x, 9, "cy3")                                                  # luci d'ala


def _tier6(s):
    # STAR: ali a stella con piastre d'oro, gondole al plasma, 7 canne
    _wing(s, [(4, 4), (13, 4), (4, 15), (1, 15)], plate=SILVER, edge=("ye3", "ye2"))
    _wing(s, [(14, 4), (46, 4), (24, 16), (13, 16)], plate=SILVER, panel=SILVER_PANEL,
          edge=("ye3", "ye2"))
    _wing(s, [(30, 4), (40, 4), (33, 10), (29, 10)], plate=("n3", "n4", "n5", "n6"),
          edge=("cy3", "cy2"))
    _wing(s, [(46, 4), (55, 4), (49, 10), (45, 10)], plate=SILVER, edge=("ye3", "ye2"))
    _engine(s, 2, 16, 8, "pl", r=1, ring="cy3")
    _gun(s, 20, 30, 15, muzzle=("ye4", "n7"))
    _gun(s, 36, 49, 9, muzzle=("ye4", "n7"))
    _engine(s, 5, 11, 0, "xl", r=2, ring="cy3")
    _fuselage(s, 8, 61, 4, 13, spine="ye2")
    for x in range(14, 46):
        s.px(x, 3, "ye2")
    for x in range(14, 46, 4):
        s.px(x, 0, "ye3")                                                  # spina a impulsi
    for x in range(18, 40):
        s.px(x, 1, "cy3" if x % 5 == 0 else "cy2")
    _canopy(s, 42, 52, gold=True)
    _gun(s, 52, 59, 4, muzzle=("ye4", "n7"))
    _nose_muzzle(s, 61, hot="n7")
    for x in range(18, 40, 3):
        s.px(x, 12, "cy4")


_TIER_FN = {1: _tier1, 2: _tier2, 3: _tier3, 4: _tier4, 5: _tier5, 6: _tier6}


def _bank_frames(top):
    """Frame 0/1/2 dalla meta' alta (vedi docstring del modulo)."""
    h2 = len(top)
    neutral = pk.mirror_half_v(top, shade_delta=-1)
    bottom = neutral[h2:]
    # righe esterne dell'ala tolte per lo scorcio (lontane dalla fusoliera)
    drop = sorted({int(h2 * f) for f in (0.12, 0.25, 0.38)})
    top_up = pk.squash_rows(top, drop=drop, toward="down")
    bottom_lit = pk.shift_tones(bottom, +1, keep_emissive=True)
    up = [r[:] for r in top_up] + bottom_lit
    bottom_sq = pk.squash_rows(bottom, drop=[h2 - 1 - d for d in drop], toward="up")
    top_dark = pk.shift_tones(top, -1, keep_emissive=True)
    down = [r[:] for r in top_dark] + bottom_sq
    return [neutral, up, down]


def _aura_frames(w=64, h=36, n=8):
    """Corona del tier 6: arco d'oro davanti al muso (scudo di prua) e tre
    stelline a 4 punte che orbitano attorno alla nave su un'ellisse."""
    frames = []
    cx, cy = w / 2, h / 2
    for k in range(n):
        g = pk.new(w, h)
        # arco frontale a pattern, che respira
        breathe = 0.9 + 0.1 * math.cos(2 * math.pi * k / n)
        for y in range(h):
            for x in range(w):
                dx = (x + 0.5 - cx) / (w / 2)
                dy = (y + 0.5 - cy) / (h / 2)
                d = math.hypot(dx, dy)
                if dx < 0.25:
                    continue
                front = (dx - 0.25) / 0.75          # 0 ai lati, 1 sul muso
                ring = 1 - abs(d - 0.93 * breathe) / 0.07
                v = ring * (0.35 + 0.65 * front)
                if v <= 0:
                    continue
                if v > 0.55:
                    g[y][x] = "ye2" if v < 0.85 else "ye3"
                elif v > pk.bayer(x, y) * 0.55 + 0.1:
                    g[y][x] = "ye1"
        # stelline in orbita
        for j in range(3):
            a = 2 * math.pi * (k / n + j / 3)
            sx = int(cx + math.cos(a) * (w / 2 - 4))
            sy = int(cy + math.sin(a) * (h / 2 - 3))
            big = (k + j) % 2 == 0
            pk.put(g, sx, sy, "n7" if big else "ye4")
            for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pk.put(g, sx + ddx, sy + ddy, "ye3")
            if big:
                for ddx, ddy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                    pk.put(g, sx + ddx, sy + ddy, "ye2")
        frames.append(g)
    return frames


def build_tier(tier):
    """Frame e metadati di un tier: (frames, anchors, attach)."""
    w, h = CANVAS[tier]
    s = _Half(w, h)
    _TIER_FN[tier](s)
    frames = _bank_frames(s.g)
    anchors, attach = {}, []
    for i, (ex, u, size) in enumerate(s.engines):
        # l'origine della fiamma (riga h//2 del suo canvas) sta sotto la
        # mezzeria: sulle gondole a righe dispari si scende di una riga
        if u > 0:
            rows = [(s.h2 - u, f"flame{i}"), (s.h2 + u + 1, f"flame{i}b")]
        else:
            rows = [(s.h2, f"flame{i}")]
        for y, name in rows:
            anchors[name] = (ex, y)
            attach.append({"sprite": f"ship_flame_{size}", "anchor": name, "behind": True})
    if tier == 6:
        anchors["aura"] = (w // 2 + 2, h // 2)
        attach.insert(0, {"sprite": "ship_aura_t6", "anchor": "aura", "behind": True})
    return frames, anchors, attach


# Icona della vita per l'HUD (14x7): la nave vista dall'alto in miniatura.
HUD_LIFE = """
..............
....kc........
...234kc......
.uyY3444455c..
...234kc......
....kc........
..............
"""


def sprites():
    out = []
    for tier in range(1, N_TIERS + 1):
        frames, anchors, attach = build_tier(tier)
        out.append(pk.SpriteDef(
            name=f"ship_t{tier}",
            frames=frames,
            hitbox=HITBOX,
            flash=True,
            swaps={"ai": {"cy": "gr"}},
            anchors=anchors,
            attach=attach,
            group="ship",
        ))
    for size, (length, half, tone) in FLAME_SIZES.items():
        frames, origin = _flame_frames(length, half, FLAME_TONES[tone])
        out.append(pk.SpriteDef(
            name=f"ship_flame_{size}",
            frames=frames,
            hitbox=(0, 0),
            outline=False,
            fps=15,
            anchors={"origin": origin},
            allow_orphans=True,
            swaps={"ai": {"cy": "gr", "bl": "gr"}} if tone == "plasma" else {},
            group="fx",
        ))
    aura = _aura_frames()
    out.append(pk.SpriteDef(
        name="ship_aura_t6",
        frames=aura,
        hitbox=(0, 0),
        outline=False,
        fps=12,
        allow_orphans=True,
        anchors={"origin": (len(aura[0][0]) // 2, len(aura[0]) // 2)},
        swaps={"ai": {"ye": "gr"}},
        group="fx",
    ))
    # alias del vertical slice A1: la fiamma media
    m_frames, m_origin = _flame_frames(*FLAME_SIZES["m"][:2], FLAME_TONES["fire"])
    out.append(pk.SpriteDef(
        name="ship_flame",
        frames=m_frames,
        hitbox=(0, 0),
        outline=False,
        fps=15,
        anchors={"origin": m_origin},
        allow_orphans=True,
        group="fx",
    ))
    out.append(pk.SpriteDef(
        name="hud_life",
        frames=[pk.from_ascii(HUD_LIFE, LEGEND, width=14)],
        hitbox=(0, 0),
        swaps={"ai": {"cy": "gr"}},
        group="ui",
    ))
    return out
