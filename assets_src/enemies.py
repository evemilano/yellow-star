"""Nemici. Vertical slice: Drone (canvas 24x20, hitbox 18x14), muso a sinistra.

Meta' alta disegnata a mano e specchiata. Il bordo d'attacco (a sinistra,
verso il giocatore) ha un filo magenta `mg2`/`mg1` non emissivo: con lo scafo
grigio scuro e l'outline nero il muso spariva sul cielo notturno. Due frame: l'occhio-visore scorre
e lo scarico posteriore pulsa. Varianti: `:flash` (colpo) e `:elite`
(magenta -> arancio, modificatore elite del piano).
"""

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


def _drone(top_ascii):
    top = pk.from_ascii(top_ascii, LEGEND, width=24)
    return pk.mirror_half_v(top, shade_delta=-1)


def sprites():
    return [
        pk.SpriteDef(
            name="drone",
            frames=[_drone(DRONE_A), _drone(DRONE_B)],
            hitbox=(18, 14),
            flash=True,
            fps=6,
            swaps={"elite": {"mg": "or"}},
        ),
    ]
