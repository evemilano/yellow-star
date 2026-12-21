"""Nave del giocatore, tier 1: canvas 48x24, hitbox 22x10, muso a destra.

Si disegna solo la meta' alta (12 righe): `mirror_half_v` la specchia in basso
scurendo di un tono i colori non emissivi (luce dall'alto). Il banking
(frame 1 = sale, frame 2 = scende) accorcia per scorcio l'ala dal lato verso
cui la nave si inclina e schiarisce quella opposta.

La fiamma del motore e' uno sprite a parte (`ship_flame`, 4 frame a 15 fps)
agganciato all'ancora `flame` dietro lo scafo: il renderer la anima a tempo.
La variante `:ai` (nave AI in coop) scambia il ciano col lime.
"""

from assets_src.legend import LEGEND
from tools import pixelkit as pk

#        0         1         2         3         4
#        012345678901234567890123456789012345678901234567
TOP = """
................................................
...........jYc..................................
...........u45kc................................
...........244455kc.............................
...........23444455kc...........................
...........2334444455kc.........................
...........23334444445kc....aCCa................
...........2B33344444445kc.akCCkka..............
........J45BBBBBBBBBBBBBB55aakkkkaaz5...........
......Juy44444444444444444445aaaaaaa5555........
.....JuyY333333uyyyyyy33333344zzzz444445566.....
.....uyYC2BBBBccccccccccccccBBB3333333344445C...
"""

FLAME_FRAMES = [
    """
................
................
..........hhooo.
......hhHoooFFY.
....hHHooFFYYYY.
......hhHoooFFY.
..........hhooo.
................
""",
    """
................
................
............hoo.
.......hHHooFFY.
..hhhHHooFFFYYY.
.......hHHooFFY.
............hoo.
................
""",
    """
................
................
...........hHoo.
.....hhHHooFFFY.
...hHHoooFFYYYY.
.....hhHHooFFFY.
...........hHoo.
................
""",
    """
................
................
.............oo.
........hHooFFY.
.hhhhHHHooFFYYY.
........hHooFFY.
.............oo.
................
""",
]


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


def _ship_frames():
    top = pk.from_ascii(TOP, LEGEND, width=48)
    neutral = pk.mirror_half_v(top, shade_delta=-1)
    bottom = pk.mirror_half_v(top, shade_delta=-1)[12:]

    # Ala alta: righe 1..7. In salita (frame 1) la nave mostra il ventre:
    # ala alta accorciata di 2 righe, ala bassa schiarita.
    top_up = pk.squash_rows(top, drop=(2, 3, 5), toward="down")
    bottom_lit = pk.shift_tones(bottom, +1, keep_emissive=True)
    up = [r[:] for r in top_up] + bottom_lit

    # In discesa (frame 2) e' l'ala bassa a scorciare e la alta a scurirsi.
    # La riga r della meta' alta corrisponde alla riga 11 - r della bassa.
    bottom_sq = pk.squash_rows(bottom, drop=(11 - 2, 11 - 3, 11 - 5), toward="up")
    top_dark = pk.shift_tones(top, -1, keep_emissive=True)
    down = [r[:] for r in top_dark] + bottom_sq
    return [neutral, up, down]


def sprites():
    flame = [pk.from_ascii(f, LEGEND, width=16) for f in FLAME_FRAMES]
    return [
        pk.SpriteDef(
            name="ship_t1",
            frames=_ship_frames(),
            hitbox=(22, 10),
            flash=True,
            swaps={"ai": {"cy": "gr"}},
            anchors={"flame": (5, 12)},
            attach=[{"sprite": "ship_flame", "anchor": "flame", "behind": True}],
        ),
        pk.SpriteDef(
            name="ship_flame",
            frames=flame,
            hitbox=(0, 0),
            outline=False,
            fps=15,
            # l'ancora della fiamma e' il suo bordo destro, al centro
            anchors={"origin": (15, 4)},
        ),
        pk.SpriteDef(
            name="hud_life",
            frames=[pk.from_ascii(HUD_LIFE, LEGEND, width=14)],
            hitbox=(0, 0),
            swaps={"ai": {"cy": "gr"}},
            group="ui",
        ),
    ]
