"""Nemici: 6 archetipi leggibili per sagoma, muso a sinistra.

Misure in assets_src/archetypes.py (`ENEMIES`). Tutti hanno 2 frame a
tempo, la variante `:flash` (colpo) e `:elite` (scambio di rampa di
`ELITE_SWAP`, di base magenta -> arancio).

- **Drone** (ASCII, dal vertical slice A1): cuneo con visore magenta.
- **Weaver**: ali a manta viola con bordo magenta e doppia coda a nastro
  che ondeggia (frame 1: ali in scorcio e onda in controfase).
- **Diver**: freccia lunga e sottile con alette di coda; il propulsore
  pulsa.
- **Charger**: scafo a esagono con ariete d'acciaio e punte rosse; il
  bordo dell'ariete si scalda (frame 1).
- **Gunner**: disco volante tondo, senza alette, con anello di luci a
  segmenti che ruota, torretta centrale e canna lunga; la bocca si carica
  (frame 1).
- **Bulwark**: fortezza a piastre sovrapposte, scudi viola davanti, cannoni
  gemelli che sporgono dalla prua, nucleo magenta nelle feritoie che pulsa.

Le forme procedurali sono costruite col muso a destra (assets_src/forms.py)
e girate a sinistra alla fine.
"""

import math

from assets_src import archetypes as A
from assets_src import forms as F
from assets_src.legend import LEGEND
from tools import pixelkit as pk

#          0         1         2
#          012345678901234567890123
DRONE_A = """
........................
..............MpqQ......
.............Mmpq.......
........3444Mmp.........
......p345554mM.........
.....p34555544332.......
....p3455444443332mM....
...p344mmmmm443332mpq...
..p34mpqqqqQqm4332Bmpq..
.p34mpqQQQQQQqm332BBpqQ.
"""

DRONE_B = """
........................
..............MpqQ......
.............Mmpq.......
........3444Mmp.........
......p345554mM.........
.....p34555544332.......
....p3455444443332mM....
...p344mmmmm443332mp....
..p34mpqQqqqqm4332Bmpq..
.p34mpqQQQqqqqm332BBpqq.
"""

HULL = ("n1", "n2", "n3", "n4", "n5")
STEEL = ("n3", "n4", "n5", "n6")
VIO_PLATE = ("n1", "vi0", "vi1", "vi2")
MG_EDGE = ("mg3", "mg2")


def _drone(top_ascii):
    top = pk.from_ascii(top_ascii, LEGEND, width=24)
    return pk.mirror_half_v(top, shade_delta=-1)


def _flip(grid):
    return pk.mirror_h(grid)


# --------------------------------------------------------------------------
# Weaver
# --------------------------------------------------------------------------

def _weaver(k):
    w, h = A.ENEMIES["weaver"]["canvas"]
    s = F.Half(w, h)
    # doppia coda a nastro: onda che scorre all'indietro e si apre in coda
    for x in range(1, 13):
        amp = 0.4 + 1.3 * (12 - x) / 12
        u = 2 + round(amp * (1 + math.sin(x * 0.8 + k * math.pi)))
        s.px(x, u, "mg2" if x > 4 else "mg3")
        s.px(x, u + 1, "vi1")
    u_end = 2 + round(1.7 * (1 + math.sin(0.8 + k * math.pi)))
    s.px(0, u_end, "mg3")
    # ali a manta: bordo d'uscita a festoni
    wing = s.poly([(11, 2), (21, 2), (16, 8), (12, 10), (8, 11), (9, 8), (8, 6), (11, 4)])
    F.wing(s, None, plate=VIO_PLATE, edge=MG_EDGE, mask=wing)
    for x, u in ((12, 7), (13, 7), (11, 6), (14, 5), (15, 5)):
        if (x, u) in wing:
            s.px(x, u, "vi2")
    # corpo a goccia
    body = s.ellipse(18, 8, 3.6)
    F.dome(s, body, HULL)
    for x in range(21, 26):
        s.px(x, 0, "mg3" if x < 25 else "mg4")
    s.px(24, 1, "mg2")
    s.px(13, 0, "vi3")
    full = s.mirror()
    if k == 1:
        # battito d'ali: le punte salgono verso l'asse (scorcio)
        h2 = s.h2
        top = pk.squash_rows(full[:h2], drop=(1, 3), toward="down")
        bot = pk.squash_rows(full[h2:], drop=(h2 - 2, h2 - 4), toward="up")
        full = top + bot
    return _flip(full)


# --------------------------------------------------------------------------
# Diver
# --------------------------------------------------------------------------

def _diver(k):
    w, h = A.ENEMIES["diver"]["canvas"]
    s = F.Half(w, h)
    F.wing(s, [(2, 2), (11, 2), (5, 7), (0, 7)], plate=F.DARK_PLATE, edge=MG_EDGE)
    F.wing(s, [(17, 2), (22, 2), (18, 4), (16, 4)], plate=STEEL, edge=("mg2", None))
    shaft = s.poly([(3, 0), (3, 2), (21, 2), (30, 0)])
    for (x, u) in shaft:
        c = "n4" if u == 0 else ("n3" if F.edge_up(shaft, x, u) else "n2")
        if x > 24:
            c = "n5" if u == 0 else "n4"
        s.px(x, u, c)
    s.px(29, 0, "n6")
    for x in range(19, 24):
        s.px(x, 1, "mg3")
    s.px(23, 1, "mg4")
    # propulsore
    s.px(3, 0, "mg3")
    s.px(4, 0, "mg2")
    s.px(3, 1, "mg2")
    if k == 1:
        s.px(2, 0, "mg4")
        s.px(1, 0, "mg3")
        s.px(0, 0, "mg2")
    else:
        s.px(2, 0, "mg2")
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Charger
# --------------------------------------------------------------------------

def _charger(k):
    w, h = A.ENEMIES["charger"]["canvas"]
    s = F.Half(w, h)
    # motori posteriori
    for u in (6, 2):
        for x in range(1, 6):
            s.px(x, u, "n3")
            s.px(x, u + 1, "n4")
        s.px(1, u, "mg3" if k == 0 else "mg4")
        s.px(1, u + 1, "mg2")
        s.px(0, u, "mg2" if k == 0 else "mg3")
    # scafo esagonale a piastre
    hull = s.poly([(4, 0), (4, 7), (9, 10), (22, 10), (25, 7), (25, 0)])
    F.wing(s, None, plate=("n1", "n2", "n3", "n4"), edge=None, mask=hull)
    for x in range(8, 22):
        s.px(x, 5, "n1")                                    # giuntura
    for x in (10, 15, 20):
        s.px(x, 8, "n5")                                    # rivetti
    for x in range(7, 18):
        s.px(x, 1, "mg2" if x % 3 else "mg3")               # luci di carica
    # ariete
    ram = s.poly([(23, 0), (23, 9), (28, 7), (34, 0)])
    F.wing(s, None, plate=STEEL, edge=("rd3" if k == 0 else "rd4", "rd2"), mask=ram)
    for x in range(25, 31):
        s.px(x, 3, "n6")
    # punte
    for (x, u) in ((26, 8), (27, 8), (27, 9), (28, 9), (29, 6), (30, 6), (30, 7), (31, 7)):
        s.px(x, u, "rd2")
    s.px(28, 10, "rd3")
    s.px(31, 8, "rd3")
    # occhio
    s.px(22, 0, "mg4")
    s.px(21, 0, "mg3")
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Gunner
# --------------------------------------------------------------------------

def _gunner(k):
    # Sagoma "disco volante + asta": tonda e senza alette, l'unica cosi' tra
    # gli archetipi (il Drone e' un cuneo con alette, il Bulwark e' grande
    # il doppio). Il bordo del disco e' un anello di luci a segmenti che
    # ruota tra i due frame; la canna lunga sporge oltre il bordo.
    w, h = A.ENEMIES["gunner"]["canvas"]
    s = F.Half(w, h)
    cx = 13.5
    disc = s.ellipse(cx, 12.6, 10.6)
    F.dome(s, disc, ("n1", "n2", "n3", "n4", "n5"))
    # anello di luci sul bordo: segmenti accesi alterni per frame
    for (x, u) in disc:
        if all(p in disc for p in ((x - 1, u), (x + 1, u), (x, u + 1))):
            continue
        a = math.atan2(u + 0.5, x + 0.5 - cx)                 # 0..pi
        seg = int(a / math.pi * 7)
        s.px(x, u, "mg3" if (seg + k) % 2 == 0 else "mg1")
    # cupola interna scura (zoccolo della torretta) con filo magenta
    sock = s.ellipse(cx + 3, 6.2, 6.0)
    for (x, u) in sock:
        edge = not all(p in sock for p in ((x - 1, u), (x + 1, u), (x, u + 1)))
        s.px(x, u, "mg2" if edge else "n1")
    tur = s.ellipse(cx + 3, 4.4, 4.2)
    F.dome(s, tur, ("n3", "n4", "n5", "n6"))
    # canna lunga (2 righe sull'asse, 3 px di spessore) oltre il disco
    root = int(cx) + 4
    for x in range(root, 31):
        s.px(x, 0, "n6" if x % 3 else "n5")
        if x < 28:
            s.px(x, 1, "n3")
    s.px(27, 1, "n4")
    s.px(31, 0, "mg3" if k == 0 else "mg4")
    if k == 1:                                            # bocca in carica
        s.px(30, 0, "mg3")
        s.px(29, 0, "mg2")
    s.px(root - 1, 1, "mg4" if k == 1 else "mg3")         # occhio del puntatore
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Bulwark
# --------------------------------------------------------------------------

def _bulwark(k):
    w, h = A.ENEMIES["bulwark"]["canvas"]
    s = F.Half(w, h)
    # piastre esterne a strati, dal retro verso il muso
    F.wing(s, [(2, 0), (2, 12), (8, 18), (20, 18), (20, 0)], plate=("n1", "n2", "n3", "n4"),
           edge=None)
    F.wing(s, [(14, 0), (14, 16), (18, 19), (32, 19), (36, 14), (36, 0)],
           plate=("n2", "n3", "n4", "n5"), edge=None)
    F.wing(s, [(30, 0), (30, 15), (38, 13), (44, 8), (46, 0)], plate=VIO_PLATE, edge=MG_EDGE)
    # torrette laterali
    for x in range(24, 30):
        s.px(x, 15, "n5")
        s.px(x, 14, "n3")
    s.px(30, 15, "mg3")
    # giunture e rivetti
    for u in range(1, 18):
        if s.get(20, u):
            s.px(20, u, "n1")
        if s.get(36, u) and u < 14:
            s.px(36, u, "n1")
    for (x, u) in ((6, 10), (10, 14), (17, 6), (24, 17), (32, 17), (26, 4), (33, 9)):
        s.px(x, u, "n6")
    # feritoie del nucleo
    # nucleo: solo la feritoia centrale e' emissiva (alone contenuto), le
    # laterali sono tubi spenti con una scintilla che pulsa
    hot = ("mg3", "mg4") if k == 0 else ("mg4", "mg4")
    for x in range(20, 30):
        s.px(x, 0, hot[0] if 21 < x < 28 else "mg2")
    s.px(24, 0, hot[1])
    s.px(25, 0, hot[1])
    for u, (x0, x1) in ((3, (21, 29)), (6, (23, 28))):
        for x in range(x0, x1 + 1):
            s.px(x, u, "mg1")
        s.px((x0 + x1) // 2 + (k * 2 - 1), u, "mg3")
    for x in range(18, 32):
        s.px(x, 1, "n1")
    # cannoni gemelli che sporgono dallo scudo di prua: rompono la sagoma
    # a "bidone" e dicono "fortezza armata" anche in silhouette
    for x in range(33, 47):
        s.px(x, 13, "n6" if x % 2 else "n5")
        s.px(x, 12, "n3")
    for u in (11, 12, 13, 14):
        for x in (33, 34, 35):
            s.px(x, u, "n4" if u != 14 else "n5")
    s.px(46, 13, "mg3" if k == 0 else "mg4")
    s.px(46, 12, "mg2")
    # sensore frontale
    s.px(44, 0, "mg4")
    s.px(43, 0, "mg3")
    s.px(43, 1, "mg2")
    return _flip(s.mirror())


_BUILDERS = {"weaver": _weaver, "diver": _diver, "charger": _charger,
             "gunner": _gunner, "bulwark": _bulwark}


def sprites():
    out = [
        pk.SpriteDef(
            name="drone",
            frames=[_drone(DRONE_A), _drone(DRONE_B)],
            hitbox=A.ENEMIES["drone"]["hitbox"],
            flash=True,
            fps=6,
            swaps={"elite": A.ELITE_SWAP["drone"]},
            group="enemy",
        ),
    ]
    fps = {"weaver": 5, "diver": 10, "charger": 6, "gunner": 4, "bulwark": 3}
    for kind, fn in _BUILDERS.items():
        out.append(pk.SpriteDef(
            name=kind,
            frames=[fn(0), fn(1)],
            hitbox=A.ENEMIES[kind]["hitbox"],
            flash=True,
            fps=fps[kind],
            swaps={"elite": A.ELITE_SWAP[kind]},
            group="enemy",
        ))
    return out
