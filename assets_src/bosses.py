"""Kit dei boss (A4): 4 telai piu' il finale Eclipse, muso a sinistra.

Misure, hitbox consigliate, punti deboli e bocche di fuoco sono in
assets_src/archetypes.py (`BOSSES`), la fonte per M6. Ogni telaio e'
costruito come i nemici: meta' alta in coordinate (x, u) col muso a destra
(`forms.Half`), specchiata in basso (toni non emissivi scuriti di uno) e
girata a sinistra alla fine. Stile degli archetipi: scafi a piastre neutre
con bordi chiari, contorno n0, emissivi solo su fili, luci e nuclei (il bloom
non satura), sagome leggibili a 1x.

Sprite (kind = chiave dell'atlas):
- `boss_frigate`: nave da guerra lunga, prua affilata, ponte con torretta
  dorsale e ventrale, reattore magenta sull'asse; 2 frame (luci di
  navigazione che scorrono);
- `boss_carrier`: portaerei piatta, hangar aperto a prua (da li' escono i
  droni), ponte con luci di pista, isola di comando con torretta; 2 frame;
- `boss_serpent` (testa a fauci aperte), `boss_serpent_segment` (anello
  corazzato), `boss_serpent_tail` (coda a pinna): 2 frame ciascuno;
- `boss_fortress`: cittadella a gradoni con due torri, cinque cannoni e
  grande reattore arancio; 2 frame;
- `boss_eclipse`: sfera eclissata con corona e lame a mezzaluna, tre fasi
  (base = fase 1, varianti `phase2`, `phase3`); 1 frame per fase.

Varianti: `flash` (sagoma chiara del colpo, dalla pipeline) ed `enrage`
(scambio di rampa verso il rosso, `BOSSES[...]["enrage"]`); per l'Eclipse
anche `phase2_flash`, `phase2_enrage`, `phase3_flash`, `phase3_enrage`.

Parti della simulazione (sprite propri, disegnati dal renderer sul rect della
parte, con `flash`, `enrage` e `mk2`):
- `boss_<telaio>_core`: nucleo pulsante, 4 frame; sta sull'alloggiamento
  scuro dello scafo all'ancora `core`;
- `boss_<telaio>_turret`: cannoni (torretta corazzata a doppia canna; per
  l'Eclipse il cannone in orbita), 2 frame; il serpent usa i segmenti.
Varianti `mk2`: palette degli incontri ripetuti (GLACIER, SKYHOLD, HYDRA).

Danni (scafi, testa, segmenti e coda; nucleo e cannoni restano intatti):
varianti `d1` e `d2` (`d1_flash`, `d1_enrage`, `d1_mk2`...), generate da
assets_src/boss_damage.py sui frame qui sotto. L'Eclipse combina danno e fase
come le percorre il combattimento: `d1`, `phase2_d1`, `phase2_d2`,
`phase3_d2` (soglie in src/gfx/view.py `DAMAGE_STEPS`).

Parti agganciate (animate a tempo dal renderer, ereditano la variante):
- `boss_flame_m` / `boss_flame_l`: fiamme dei motori (magenta, escono a
  destra) alle ancore `flame<i>`.
Ancore `muzzle<i>` = bocche di fuoco consigliate per M6.
"""

import math
from dataclasses import dataclass, field

from assets_src import archetypes as A
from assets_src import boss_damage as D
from assets_src import forms as F
from assets_src import ship as ship_src
from tools import pixelkit as pk

B = A.BOSSES

HULL = ("n1", "n2", "n3", "n4", "n5")
DARK = ("n1", "n2", "n3", "n4")
PLATE = ("n2", "n3", "n4", "n5")
LIGHT = ("n3", "n4", "n5", "n6")
DOME = ("n2", "n3", "n4", "n5", "n6")

FLAME_TONES = ("mg0", "mg1", "mg2", "mg3", "mg4")
FLAMES = {"m": (10, 2.2), "l": (15, 3.2)}


@dataclass
class BossDef(pk.SpriteDef):
    """SpriteDef con varianti a frame espliciti (le fasi dell'Eclipse).

    `variants`: {nome: frame} (stessa dimensione del canvas); la pipeline
    (tools/build_assets.py) applica outline, gli `swaps` (o quelli di
    `variant_swaps[nome]`) come `<nome>_<swap>` e il flash come
    `<nome>_flash`.
    """
    variants: dict = field(default_factory=dict)
    variant_swaps: dict = field(default_factory=dict)


# --------------------------------------------------------------------------
# Utilita' comuni
# --------------------------------------------------------------------------

def _anchor(w, h, x, u, bottom=False):
    """(x, u) della meta' alta col muso a destra -> canvas girato a sinistra."""
    h2 = h // 2
    y = h2 + u if bottom else h2 - 1 - u
    return (w - 1 - x, y)


def _spec_anchor(spec, dx, dy):
    w, h = spec["canvas"]
    return (w // 2 + dx, h // 2 + dy)


def _spec_anchors(spec):
    """Ancore `core` e `muzzle<i>` dalla spec (coordinate del canvas)."""
    out = {"core": _spec_anchor(spec, *spec["core"][:2])}
    for i, (dx, dy) in enumerate(spec["muzzles"]):
        out[f"muzzle{i}"] = _spec_anchor(spec, dx, dy)
    return out


def _half_pos(spec, dx, dy):
    """Centro (x, u) nella meta' alta di un punto della spec sull'asse."""
    w, _h = spec["canvas"]
    return w - 1 - (w // 2 + dx)


def _seams(s, mask, xs, c="n1", u0=1):
    """Giunture verticali delle piastre (solo dentro la maschera)."""
    for x in xs:
        for u in range(u0, s.h2):
            if (x, u) in mask and (x, u + 1) in mask:
                s.px(x, u, c)


def _rivets(s, mask, pts, c="n5"):
    for x, u in pts:
        if (x, u) in mask:
            s.px(x, u, c)


def _lights(s, x0, x1, u, k, on, off, step=3):
    """Fila di luci che scorrono verso la prua (fase `k`)."""
    for i, x in enumerate(range(x0, x1 + 1, step)):
        s.px(x, u, on if (i + k) % 2 == 0 else off)


def _nozzle(s, x, u, size=2, tones=("n2", "n3", "n4")):
    """Ugello posteriore (blocco scuro con bocca magenta)."""
    for du in range(-size, size + 1):
        uu = u + du
        if uu < 0:
            continue
        s.px(x, uu, "mg2")
        for xx in range(x + 1, x + 4):
            s.px(xx, uu, tones[0] if abs(du) == size else tones[1])
        s.px(x + 4, uu, tones[2])


def _socket(s, cx, rx, ru, c0="n0", c1="n1"):
    """Alloggiamento scuro del nucleo sull'asse (sotto lo sprite agganciato)."""
    m = s.ellipse(cx, rx, ru)
    for (x, u) in m:
        edge = not all(p in m for p in ((x - 1, u), (x + 1, u), (x, u + 1)))
        s.px(x, u, c1 if edge else c0)
    return m


def _flip(grid):
    return pk.mirror_h(grid)


def _engines(spec, pts):
    """Ancore e agganci delle fiamme per ugelli (x, u, taglia) della meta' alta."""
    w, h = spec["canvas"]
    anchors, attach = {}, []
    for i, (x, u, size) in enumerate(pts):
        if u == 0:
            # ugello sull'asse: la fiamma sta a cavallo delle due righe centrali
            rows = [(_anchor(w, h, x, 0, True), f"flame{i}")]
        else:
            # la fiamma ha l'origine sotto la mezzeria del suo canvas: in alto
            # si scende di una riga, come per la nave
            rows = [(_anchor(w, h, x, u - 1), f"flame{i}"), (_anchor(w, h, x, u, True), f"flame{i}b")]
        for (ax, ay), name in rows:
            anchors[name] = (ax + 1, ay)
            attach.append({"sprite": f"boss_flame_{size}", "anchor": name, "behind": True})
    return anchors, attach


# --------------------------------------------------------------------------
# Frigate
# --------------------------------------------------------------------------

NOZZLES_FRIGATE = ((2, 0, "l"), (2, 8, "m"))


def _frigate(k):
    spec = B["frigate"]
    w, h = spec["canvas"]
    s = F.Half(w, h)
    # pinna posteriore a freccia e canard di prua (dietro lo scafo)
    F.wing(s, [(8, 11), (12, 27), (24, 27), (40, 13)], plate=DARK, edge=("mg3", "mg2"))
    for x in range(14, 22):
        s.px(x, 24, "n1")
    F.wing(s, [(60, 10), (64, 17), (70, 17), (78, 9)], plate=PLATE, edge=("mg2", None))
    # blocco motori
    eng = s.poly([(2, 0), (2, 11), (12, 13), (12, 0)])
    F.wing(s, None, plate=DARK, edge=None, mask=eng)
    for x, u, _size in NOZZLES_FRIGATE:
        _nozzle(s, x, u, size=2 if u else 3)
    # scafo principale a cuneo
    hull = s.poly([(8, 0), (8, 11), (14, 14), (58, 14), (70, 10), (86, 5), (96, 0)])
    F.wing(s, None, plate=PLATE, edge=None, mask=hull)
    for (x, u) in hull:
        if u == 0 and x > 60:
            s.px(x, u, "n5")
        if F.edge_up(hull, x, u) and x > 58:
            s.px(x, u, "n6")
    _seams(s, hull, (24, 40, 56, 72))
    _rivets(s, hull, [(18, 10), (30, 11), (46, 11), (64, 8), (78, 5)])
    # luci di navigazione lungo il fianco
    _lights(s, 16, 56, 6, k, "mg3", "mg1", step=4)
    # cannone di prua sull'asse
    for x in range(84, 96):
        s.px(x, 1, "n3")
        s.px(x, 0, "n6" if x % 2 else "n5")
    s.px(95, 0, "mg4" if k else "mg3")
    # ponte di comando con vetrata blu
    br = s.poly([(34, 13), (38, 20), (54, 20), (60, 14)])
    F.wing(s, None, plate=DARK, edge=("n6", None), mask=br)
    for x in range(42, 53, 2):
        s.px(x, 17, "bl3")
        s.px(x + 1, 17, "bl1")
    # le torrette dorsale e ventrale sono parti separate (boss_frigate_turret)
    # alloggiamento del reattore sull'asse (il nucleo e' agganciato)
    _socket(s, _half_pos(spec, *spec["core"][:2]), 7, 5)
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Carrier
# --------------------------------------------------------------------------

NOZZLES_CARRIER = ((0, 6, "l"), (2, 24, "l"))


def _carrier(k):
    """Portaerei a catamarano: due scafi lunghi uniti a poppa, con l'hangar
    aperto tra le due prue (la fessura da cui escono i droni)."""
    spec = B["carrier"]
    w, h = spec["canvas"]
    s = F.Half(w, h)
    # corpo centrale: finisce all'hangar, lasciando la fessura tra le prue
    core = s.poly([(0, 0), (0, 13), (8, 17), (84, 17), (88, 10), (90, 0)])
    F.wing(s, None, plate=DARK, edge=None, mask=core)
    _seams(s, core, (20, 36, 52, 68), u0=1)
    for x in range(10, 84):
        if (x, 9) in core:
            s.px(x, 9, "n1")
            s.px(x, 10, "n3")
    # porta dell'hangar: luci arancio a scorrimento sulla bocca
    for u in range(0, 12):
        s.px(88 if u < 10 else 87, u, "or3" if (u // 2 + k) % 2 == 0 else "or2")
        s.px(87 if u < 10 else 86, u, "n0")
    # scafi laterali (le prue a forcella)
    hull = s.poly([(4, 13), (4, 31), (12, 35), (98, 35), (112, 29), (126, 19), (128, 14),
                   (96, 14), (90, 16)])
    F.wing(s, None, plate=PLATE, edge=None, mask=hull)
    for (x, u) in hull:
        if F.edge_down(hull, x, u) and x > 86:
            s.px(x, u, "or3" if x % 4 else "or2")      # rotaia di lancio accesa
        elif F.edge_up(hull, x, u):
            s.px(x, u, "n5")
    # ponte di volo: banda chiara con luci di pista che scorrono
    for x in range(14, 112):
        for u in (23, 24):
            if (x, u) in hull and (x, u + 1) in hull:
                s.px(x, u, "n4" if u == 24 else "n2")
    for i, x in enumerate(range(16, 110, 6)):
        if (x, 24) in hull:
            s.px(x, 24, "or3" if (i + k) % 3 == 0 else "or1")
    _seams(s, hull, (30, 50, 70, 90), u0=15)
    _rivets(s, hull, [(20, 18), (40, 18), (60, 18), (80, 18), (100, 18), (20, 30), (60, 30),
                      (100, 30)])
    # isola di comando sul bordo esterno, con torretta
    isl = s.poly([(44, 33), (48, 36), (62, 36), (68, 33)])
    F.wing(s, None, plate=LIGHT, edge=("n6", None), mask=isl)
    for x in range(48, 60, 2):
        s.px(x, 34, "mg3")
    # (la torretta dell'isola e' una parte separata, boss_carrier_turret)
    # fondo dell'hangar tra le prue: il reattore (punto debole) sta li' dentro
    for x in range(89, 112):
        for u in range(0, 14):
            if (x, u) not in hull:
                s.px(x, u, "n1" if u < 12 and x > 90 else "n2")
    for u in range(0, 12, 3):
        s.px(108, u, "or2" if (u // 3 + k) % 2 else "or1")
    _socket(s, _half_pos(spec, *spec["core"][:2]), 8, 5)
    for x, u, _size in NOZZLES_CARRIER:
        _nozzle(s, x, u, size=3)
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Serpent
# --------------------------------------------------------------------------

def _serpent_head(k):
    """Testa a vipera meccanica: cranio corazzato, due mandibole a tenaglia
    (aperte, con le zanne verso l'asse) e l'energia della bocca sull'asse."""
    spec = B["serpent"]
    w, h = spec["canvas"]
    s = F.Half(w, h)
    # creste all'indietro
    for pts in ([(4, 8), (0, 15), (3, 15), (10, 11)], [(12, 11), (9, 15), (12, 15), (18, 12)]):
        F.wing(s, pts, plate=DARK, edge=("vi2", None))
    # collare del collo
    for x in range(0, 6):
        for u in range(0, 7):
            s.px(x, u, "n2" if u < 6 else "n1")
    for u in range(0, 6, 2):
        s.px(2, u, "vi3" if (u // 2 + k) % 2 == 0 else "vi1")
    # cranio
    skull = s.poly([(4, 0), (4, 9), (10, 13), (22, 13), (28, 9), (31, 4), (31, 0)])
    F.wing(s, None, plate=PLATE, edge=None, mask=skull)
    for (x, u) in skull:
        if F.edge_up(skull, x, u):
            s.px(x, u, "vi2" if x < 24 else "n5")
    for x in range(8, 22):
        s.px(x, 5, "n2")
    # mandibola a tenaglia
    jaw = s.poly([(21, 4), (21, 11), (30, 11), (36, 8), (40, 3), (37, 2), (31, 5), (26, 4)])
    F.wing(s, None, plate=LIGHT, edge=None, mask=jaw)
    for (x, u) in jaw:
        if F.edge_down(jaw, x, u) and x > 27:
            s.px(x, u, "n3")
    s.px(38, 2, "n7")
    s.px(37, 2, "n6")
    s.px(33, 4, "n7")
    # bocca: energia sull'asse tra le mandibole
    for x in range(26, 34):
        s.px(x, 0, "mg2")
        if x < 31:
            s.px(x, 1, "mg1")
    # occhio
    s.px(22, 8, "rd2")
    s.px(23, 8, "rd3")
    s.px(24, 8, "rd4" if k else "rd3")
    s.px(23, 9, "n1")
    s.px(24, 9, "n1")
    return _flip(s.mirror())


def _serpent_segment(k):
    w, h = B["serpent"]["segment"]["canvas"]
    s = F.Half(w, h)
    # giunti di collegamento
    for x in list(range(0, 3)) + list(range(21, 24)):
        for u in range(0, 3):
            s.px(x, u, "n2" if u < 2 else "n1")
    # pinne laterali all'indietro
    F.wing(s, [(4, 6), (2, 10), (7, 10), (11, 7)], plate=DARK, edge=("vi2", None))
    ring = s.ellipse(12, 9.5, 7.6)
    F.dome(s, ring, HULL)
    for (x, u) in ring:
        if F.edge_up(ring, x, u):
            s.px(x, u, "n3")
    # fascia di luce viola che pulsa
    for u in range(0, 6):
        s.px(12, u, "vi3" if (u + k) % 3 else "vi4")
        s.px(11, u, "vi1")
    for x in (6, 17):
        s.px(x, 3, "n5")
    return _flip(s.mirror())


def _serpent_tail(k):
    w, h = B["serpent"]["tail"]["canvas"]
    s = F.Half(w, h)
    F.wing(s, [(0, 2), (0, 8), (5, 8), (10, 4)], plate=DARK, edge=("vi3" if k else "vi2", None))
    body = s.poly([(2, 0), (2, 2), (16, 5), (20, 3), (20, 0)])
    F.wing(s, None, plate=PLATE, edge=None, mask=body)
    s.px(1, 0, "vi3")
    s.px(0, 0, "vi4" if k else "vi2")
    s.px(14, 2, "vi2")
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Fortress
# --------------------------------------------------------------------------

NOZZLES_FORTRESS = ((0, 6, "l"), (0, 18, "l"))


def _fortress(k):
    """Cittadella: mastio esagonale con reattore, due torri merlate che
    sporgono in alto e in basso, bastione di prua col cannone principale."""
    spec = B["fortress"]
    w, h = spec["canvas"]
    s = F.Half(w, h)
    # blocco motori di poppa
    eng = s.poly([(0, 2), (0, 26), (10, 28), (10, 2)])
    F.wing(s, None, plate=DARK, edge=None, mask=eng)
    # torri: blocchi alti e chiari con merli sul bordo esterno
    tower = s.poly([(22, 20), (22, 44), (68, 44), (74, 38), (74, 20)])
    F.wing(s, None, plate=PLATE, edge=("mg3", "mg2"), mask=tower)
    for x in range(22, 70):
        if (x // 4) % 2 == 0:
            s.px(x, 44, "n4")
            s.px(x, 45, "n5")
            s.px(x, 46, "n6" if x % 4 == 1 else "n5")
    for (x, u) in tower:
        if F.edge_up(tower, x, u):
            s.px(x, u, "n6")
    for x in (34, 50, 62):
        for u in range(28, 44):
            if (x, u) in tower:
                s.px(x, u, "n2")
    for u in (32, 37):
        for x in range(26, 70, 4):
            if (x, u) in tower and (x + 1, u) in tower:
                s.px(x, u, "mg3" if (x // 4 + u + k) % 3 == 0 else "mg1")
                s.px(x + 1, u, "mg1")
    # mastio: mura scure a fronte piatta
    keep = s.poly([(8, 0), (8, 22), (16, 28), (82, 28), (92, 18), (94, 0)])
    F.wing(s, None, plate=DARK, edge=None, mask=keep)
    for (x, u) in keep:
        if F.edge_up(keep, x, u):
            s.px(x, u, "n5")
        elif (x + 1, u) not in keep:
            s.px(x, u, "n5")
    _seams(s, keep, (20, 34, 76), u0=2)
    for x in range(12, 88):
        if (x, 21) in keep and (x, 22) in keep:
            s.px(x, 21, "n1")
            s.px(x, 22, "n3")
    _rivets(s, keep, [(14, 18), (24, 25), (40, 25), (56, 25), (70, 25), (86, 14), (14, 6)])
    _lights(s, 16, 76, 24, k, "or3", "or1", step=4)
    # bastione di prua corto e cannone principale (doppia canna sull'asse)
    bast = s.poly([(90, 0), (90, 12), (100, 8), (106, 0)])
    F.wing(s, None, plate=LIGHT, edge=("mg3", "mg2"), mask=bast)
    # (cannoni e torrette delle torri sono parti separate, boss_fortress_turret)
    # portello chiuso al centro del mastio
    for x in range(40, 56):
        for u in range(0, 7):
            s.px(x, u, "n1" if (x in (40, 55) or u == 6) else ("n3" if (x + u) % 4 else "n2"))
    # reattore nel bastione (punto debole, si apre e si chiude a ciclo)
    cx = _half_pos(spec, *spec["core"][:2])
    ring = s.ellipse(cx, 12.5, 12.5)
    for (x, u) in ring:
        s.px(x, u, "n1")
    _socket(s, cx, 10.5, 10.5, c0="n0", c1="or1")
    # cannone principale sull'asse, davanti al reattore
    for x in range(102, 112):
        s.px(x, 0, "n6" if x % 2 else "n5")
        s.px(x, 1, "n2")
    s.px(111, 0, "or4" if k else "or3")
    for x, u, _size in NOZZLES_FORTRESS:
        _nozzle(s, x, u, size=3)
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Eclipse (3 fasi)
# --------------------------------------------------------------------------

# centro della sfera nella meta' alta (muso a destra): sul punto debole della spec
ECL_CX = _half_pos(B["eclipse"], *B["eclipse"]["core"][:2])
ECL_R = 40


def _ecl_blades(s, broken=False):
    """Mezzaluna corazzata dietro la sfera, divisa in tre lame (la sagoma
    dell'eclissi); in fase 3 le lame sono spezzate."""
    m = set()
    for (x, u) in s.ellipse(ECL_CX - 4, 78, 63):
        if ((x + 0.5 - (ECL_CX + 14)) / 72) ** 2 + ((u + 0.5) / 58) ** 2 <= 1.0:
            continue
        if x > ECL_CX + 6:
            continue
        a = math.degrees(math.atan2(u + 0.5, ECL_CX - x))       # 0 dietro, 90 in alto
        if any(abs(a - g) < 1.6 for g in (32, 62)):
            continue                                            # fessure tra le lame
        if broken and (40 < a < 52 or (a > 70 and (x + 2 * u) % 9 < 4)):
            continue                                            # lame spezzate
        m.add((x, u))
    F.wing(s, None, plate=DARK, edge=None, mask=m)
    for (x, u) in m:
        a = math.degrees(math.atan2(u + 0.5, ECL_CX - x))
        dout = ((x + 0.5 - (ECL_CX - 4)) / 78) ** 2 + ((u + 0.5) / 63) ** 2
        if dout > 0.93:
            s.px(x, u, "vi2")                                   # filo esterno
        elif (x + 1, u) not in m and (x + 1, u + 1) not in m and a < 80:
            s.px(x, u, "mg3" if not broken else "rd3")          # bordo interno acceso
    for (x, u) in m:
        if (x, u + 1) not in m and (x, u - 1) in m and (x - 1, u) in m:
            s.px(x, u, "n3")
    return m


def _ecl_sphere(s, tones=("n0", "n1", "n2", "n3")):
    m = s.ellipse(ECL_CX, ECL_R, ECL_R)
    # luce radente dal bordo alto-anteriore: la sfera e' quasi tutta in ombra
    for (x, u) in m:
        nx = (x + 0.5 - ECL_CX) / ECL_R
        nu = (u + 0.5) / ECL_R
        v = 0.15 + 0.55 * max(0.0, nx * 0.45 + nu * 0.75)
        s.px(x, u, pk.quantize(v, tones, x, u, dither=True))
    for (x, u) in m:
        if F.edge_up(m, x, u) or (x + 1, u) not in m or (x - 1, u) not in m:
            s.px(x, u, "vi1")
    return m


def _ecl_corona(s, k_on, ramp_on, ramp_off, gap=4, r=ECL_R + 5, flares=0, flare_c=None):
    """Anello di corona a segmenti attorno alla sfera; `k_on` segmenti accesi
    su 12 (gli altri spenti), `flares` lingue di fuoco verso l'esterno."""
    seg = 0
    for a10 in range(0, 1800, 4):
        a = math.radians(a10 / 10)
        x = ECL_CX + r * math.cos(a)
        u = r * math.sin(a)
        seg = int(a10 / 150)
        if (a10 // 4) % (150 // 4) < gap:
            continue
        c = ramp_on if seg % 12 < k_on else ramp_off
        s.px(int(round(x - 0.5)), int(round(u - 0.5)), c)
    for i in range(flares):
        a = math.radians(15 + i * 150 / max(1, flares - 1)) if flares > 1 else math.radians(90)
        for t in range(0, 6):
            rr = r + 1 + t
            x = ECL_CX + rr * math.cos(a)
            u = rr * math.sin(a)
            s.px(int(round(x - 0.5)), int(round(u - 0.5)), flare_c if t < 4 else ramp_on)


def _eclipse(phase):
    spec = B["eclipse"]
    w, h = spec["canvas"]
    s = F.Half(w, h)
    _ecl_blades(s, broken=phase == 3)
    sphere = _ecl_sphere(s)
    if phase == 1:
        _ecl_corona(s, 5, "vi3", "vi1")
        # corazza frontale a mezzaluna
        front = {(x, u) for (x, u) in s.ellipse(ECL_CX + 2, ECL_R + 2, ECL_R + 2)
                 if ((x + 0.5 - (ECL_CX - 12)) / (ECL_R + 2)) ** 2
                 + ((u + 0.5) / (ECL_R + 2)) ** 2 > 1.0}
        F.wing(s, None, plate=PLATE, edge=("mg3", "mg2"), mask=front)
        for (x, u) in front:
            if F.edge_up(front, x, u):
                s.px(x, u, "n6")
        for u in (10, 22, 32):
            row = [x for (x, uu) in front if uu == u]
            if row:
                for x in range(min(row), max(row)):
                    s.px(x, u, "n1")
        # palpebra chiusa: fessura magenta sull'asse
        for x in range(ECL_CX - 18, ECL_CX + 22):
            if (x, 0) in sphere:
                s.px(x, 0, "mg2" if abs(x - ECL_CX) > 12 else "mg3")
    elif phase == 2:
        _ecl_corona(s, 9, "mg3", "or2", gap=3, flares=3, flare_c="or3")
        # corazza strappata: monconi frastagliati e cuciture incandescenti
        for (x, u) in sphere:
            if x > ECL_CX + 26 and (u * 7 + x * 3) % 11 < 4 and u > 6:
                s.px(x, u, "n3")
        for a in (20, 50, 75):
            r0 = ECL_R - 14
            for t in range(14):
                rr = r0 + t
                aa = math.radians(a + t * 1.5)
                s.px(int(ECL_CX + rr * math.cos(aa)), int(rr * math.sin(aa)),
                     "or3" if t % 4 else "mg3")
        for x in range(ECL_CX - 22, ECL_CX + 26):
            if (x, 0) in sphere:
                s.px(x, 0, "mg3")
                if abs(x - ECL_CX) < 16:
                    s.px(x, 1, "mg2")
    else:
        _ecl_corona(s, 12, "rd3", "rd3", gap=1, flares=5, flare_c="ye3")
        # crepe incandescenti ramificate
        cracks = [((ECL_CX + 4, 14), (-0.6, 1.0), 22), ((ECL_CX + 14, 4), (1.0, 0.7), 20),
                  ((ECL_CX - 10, 6), (-1.0, 0.5), 22), ((ECL_CX + 2, 26), (0.5, 0.8), 12)]
        for (x0, u0), (dx, du), n in cracks:
            x, u = float(x0), float(u0)
            for t in range(n):
                xi, ui = int(x), int(u)
                if (xi, ui) in sphere:
                    s.px(xi, ui, "ye3" if t < n // 2 else "rd3")
                    if t < n // 3 and (xi + 1, ui) in sphere:
                        s.px(xi + 1, ui, "rd2")
                x += dx + 0.35 * math.sin(t * 1.7)
                u += du
        for x in range(ECL_CX - 24, ECL_CX + 28):
            if (x, 0) in sphere:
                s.px(x, 0, "ye3" if abs(x - ECL_CX) < 18 else "rd3")
                s.px(x, 1, "rd3" if abs(x - ECL_CX) < 14 else "rd2")
    # lancia anteriore sull'asse: piastra a cuneo con la bocca
    x0 = ECL_CX + ECL_R - 6
    spear = s.poly([(x0, 0), (x0, 4), (x0 + 8, 3), (x0 + 22, 0)])
    F.wing(s, None, plate=LIGHT, edge=None, mask=spear)
    tip = "mg3" if phase == 1 else ("or3" if phase == 2 else "ye3")
    for x in range(x0 + 4, x0 + 20):
        s.px(x, 0, tip if x > x0 + 16 else ("n6" if x % 2 else "n5"))
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Cannoni (parti separate della simulazione)
# --------------------------------------------------------------------------

def _gun_turret(w, h, accent, k):
    """Torretta corazzata vista dall'alto: base a piastre, cupola con la
    luce del telaio e doppia canna verso la prua (destra, poi girata)."""
    s = F.Half(w, h)
    r = h / 2 - 1
    cx = w * 0.38
    base = s.ellipse(cx, r + 0.5, r)
    F.wing(s, None, plate=DARK, edge=None, mask=base)
    for (x, u) in base:
        if F.edge_up(base, x, u):
            s.px(x, u, "n4")
    # canne sull'asse
    x0 = int(cx + r * 0.5)
    for x in range(x0, w - 1):
        s.px(x, 1, "n6" if x % 2 else "n5")
        s.px(x, 0, "n2")
    s.px(w - 1, 1, f"{accent}4" if k else f"{accent}3")
    # cupola con l'occhio acceso
    dome_m = s.ellipse(cx, r * 0.6, r * 0.6)
    F.dome(s, dome_m, DOME)
    s.px(int(cx), 0, f"{accent}4" if k else f"{accent}3")
    s.px(int(cx) - 1, 0, f"{accent}2")
    return _flip(s.mirror())


def _orbit_pod(w, h, accent, k):
    """Cannone in orbita dell'Eclipse: sfera scura con anello e lama di prua."""
    s = F.Half(w, h)
    cx = w / 2
    r = h / 2 - 2
    pod = s.ellipse(cx, r, r)
    F.dome(s, pod, ("n1", "n2", "n3", "n4"))
    ring = s.ellipse(cx, r + 1.5, r + 1.5) - pod
    for (x, u) in ring:
        if u in (0, 1) or (x + u + k) % 3 == 0:
            s.px(x, u, f"{accent}2")
    for x in range(int(cx + r - 1), w):
        s.px(x, 0, "n5")
    s.px(w - 1, 0, "mg4" if k else "mg3")
    s.px(int(cx), 0, "mg3" if k else "mg2")
    s.px(int(cx) - 1, 0, "mg2")
    return _flip(s.mirror())


# --------------------------------------------------------------------------
# Nuclei
# --------------------------------------------------------------------------

def _core_frames(w, h, ramp, scale=1.0, eye=False):
    """4 frame di un nucleo pulsante (`ramp`), centrato nel canvas w x h."""
    cx, cy = w / 2, h / 2
    rx, ry = (w / 2 - 1) * scale, (h / 2 - 1) * scale
    out = []
    for k, p in enumerate((0.0, 0.5, 1.0, 0.5)):
        g = pk.new(w, h)
        for y in range(h):
            for x in range(w):
                d = math.hypot((x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry)
                if d > 1.0:
                    continue
                v = 1.0 - d + 0.25 * p
                c = pk.quantize(v, (f"{ramp}1", f"{ramp}2", f"{ramp}3", f"{ramp}4"), x + k, y)
                if eye and abs(x + 0.5 - cx) < 1.2 * (0.6 + 0.4 * p) and d < 0.9:
                    c = "n0"
                g[y][x] = c
        out.append(g)
    return out


def _eclipse_core_frames(phase):
    w = h = 28
    if phase == 1:
        return _core_frames(w, h, "mg", scale=0.45)
    if phase == 2:
        return _core_frames(w, h, "or", scale=0.75, eye=True)
    return _core_frames(w, h, "ye", scale=0.95, eye=True)


# --------------------------------------------------------------------------
# Fiamme
# --------------------------------------------------------------------------

def _flame(size):
    length, half = FLAMES[size]
    frames, (ox, oy) = ship_src._flame_frames(length, half, FLAME_TONES)
    frames = [pk.mirror_h(f) for f in frames]
    w = len(frames[0][0])
    return frames, (w - 1 - ox, oy)


# --------------------------------------------------------------------------
# SpriteDef
# --------------------------------------------------------------------------

def _swaps(spec):
    """Varianti di palette di un telaio: `enrage` e, per gli incontri
    ripetuti, `mk2` (il mk2 infuriato usa l'`enrage` base: stesso rosso)."""
    out = {"enrage": spec["enrage"]}
    if "mk2" in spec:
        out["mk2"] = spec["mk2"]
    return out


def _body(name, frames, spec, fps, attach=(), anchors=None, hitbox=None, **kw):
    an = dict(_spec_anchors(spec)) if anchors is None else dict(anchors)
    return BossDef(name=name, frames=frames, hitbox=hitbox or spec["hitbox"], flash=True,
                   fps=fps, swaps=_swaps(spec), anchors=an,
                   attach=list(attach), group="boss", **kw)


def _damage(name, frames, hitbox):
    """Varianti `d<stadio>` di uno sprite a fase unica."""
    return {f"d{s}": D.damaged(frames, name, s, hitbox) for s in D.STAGES}


def _hull(name, frames, spec, fps, attach=(), anchors=None):
    """Scafo con le varianti di danno e le ancore del fumo."""
    an = {**(_spec_anchors(spec) if anchors is None else anchors), **D.smoke_anchors(name)}
    return _body(name, frames, spec, fps, attach, an,
                 variants=_damage(name, frames, spec["hitbox"]))


def _serpent_part(name, frames, part, spec):
    """Segmento o coda del serpent, coi danni."""
    return BossDef(name=name, frames=frames, hitbox=part["hitbox"], flash=True, fps=5,
                   swaps=_swaps(spec), group="boss", anchors=D.smoke_anchors(name),
                   variants=_damage(name, frames, part["hitbox"]))


def _core_def(name, frames, spec, **kw):
    w, h = len(frames[0][0]), len(frames[0])
    return BossDef(name=name, frames=frames, hitbox=(0, 0), flash=True, fps=8, outline=False,
                   swaps=_swaps(spec), anchors={"origin": (w // 2, h // 2)},
                   group="boss", allow_orphans=True, **kw)


def _turret_def(frame, spec, accent):
    t = spec["turret"]
    w, h = t["canvas"]
    draw = _orbit_pod if frame == "eclipse" else _gun_turret
    return BossDef(name=f"boss_{frame}_turret", frames=[draw(w, h, accent, 0), draw(w, h, accent, 1)],
                   hitbox=t["hitbox"], flash=True, fps=4, swaps=_swaps(spec), group="boss")


def sprites():
    out = []
    # le fiamme prendono la variante dello scafo: servono anche i nomi col danno
    # (stessi pixel, l'atlas li tiene una volta sola)
    flame_swaps = {"enrage": {"mg": "rd"}, "mk2": {"mg": "cy"}}
    flame_swaps.update({f"d{s}_{v}": m for s in D.STAGES for v, m in tuple(flame_swaps.items())})
    for size in FLAMES:
        frames, origin = _flame(size)
        out.append(pk.SpriteDef(name=f"boss_flame_{size}", frames=frames, hitbox=(0, 0),
                                outline=False, fps=15, anchors={"origin": origin},
                                allow_orphans=True,
                                swaps=flame_swaps,
                                group="fx"))
    # Il nucleo (`_core`) e i cannoni (`_turret`) non sono agganciati allo
    # scafo: sono parti della simulazione e il renderer li disegna sui loro
    # rect (lampeggiano da soli quando vengono colpiti)

    # Frigate
    spec = B["frigate"]
    fa, fatt = _engines(spec, NOZZLES_FRIGATE)
    an = {**_spec_anchors(spec), **fa}
    out.append(_hull("boss_frigate", [_frigate(0), _frigate(1)], spec, 4, fatt, an))
    out.append(_core_def("boss_frigate_core", _core_frames(*spec["core"][2:], "mg"), spec))
    out.append(_turret_def("frigate", spec, "mg"))
    # Carrier
    spec = B["carrier"]
    fa, fatt = _engines(spec, NOZZLES_CARRIER)
    an = {**_spec_anchors(spec), **fa}
    out.append(_hull("boss_carrier", [_carrier(0), _carrier(1)], spec, 3, fatt, an))
    out.append(_core_def("boss_carrier_core", _core_frames(*spec["core"][2:], "or"), spec))
    out.append(_turret_def("carrier", spec, "or"))
    # Serpent (i cannoni sono i segmenti del corpo)
    spec = B["serpent"]
    out.append(_hull("boss_serpent", [_serpent_head(0), _serpent_head(1)], spec, 5))
    out.append(_core_def("boss_serpent_core", _core_frames(*spec["core"][2:], "mg"), spec))
    out.append(_serpent_part("boss_serpent_segment", [_serpent_segment(0), _serpent_segment(1)],
                             spec["segment"], spec))
    out.append(_serpent_part("boss_serpent_tail", [_serpent_tail(0), _serpent_tail(1)],
                             spec["tail"], spec))
    # Fortress
    spec = B["fortress"]
    fa, fatt = _engines(spec, NOZZLES_FORTRESS)
    an = {**_spec_anchors(spec), **fa}
    out.append(_hull("boss_fortress", [_fortress(0), _fortress(1)], spec, 3, fatt, an))
    out.append(_core_def("boss_fortress_core", _core_frames(*spec["core"][2:], "or"), spec))
    out.append(_turret_def("fortress", spec, "or"))
    # Eclipse: fase 1 base, fasi 2 e 3 come varianti
    spec = B["eclipse"]
    vswaps = {p: {"enrage": m} for p, m in spec["phase_enrage"].items()}
    looks = {"phase2": [_eclipse(2)], "phase3": [_eclipse(3)]}
    for var, phase, stage in (("d1", 1, 1), ("phase2_d1", 2, 1), ("phase2_d2", 2, 2),
                              ("phase3_d2", 3, 2)):
        looks[var] = D.damaged([_eclipse(phase)], "boss_eclipse", stage, spec["hitbox"], phase)
        if phase > 1:
            vswaps[var] = vswaps[f"phase{phase}"]
    out.append(_body("boss_eclipse", [_eclipse(1)], spec, 0,
                     anchors={**_spec_anchors(spec), **D.smoke_anchors("boss_eclipse")},
                     variants=looks, variant_swaps=vswaps))
    out.append(_turret_def("eclipse", spec, "vi"))
    out.append(_core_def("boss_eclipse_core", _eclipse_core_frames(1), spec,
                         variants={"phase2": _eclipse_core_frames(2),
                                   "phase3": _eclipse_core_frames(3)},
                         variant_swaps=vswaps))
    return out
