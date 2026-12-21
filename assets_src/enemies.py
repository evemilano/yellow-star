"""Nemici. Vertical slice: Drone (canvas 24x20, hitbox 18x14), muso a sinistra.

Meta' alta disegnata a mano e specchiata. Due frame: l'occhio-visore scorre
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
......2345554mM.........
.....234555544332.......
....23455444443332mM....
...2344mmmmm443332mpq...
..234mpqqqqQqm4332Bmpq..
.234mpqQQQQQQqm332BBpqQ.
"""

DRONE_B = """
........................
..............MpqQ......
.............Mmpq.......
........3444Mmp.........
......2345554mM.........
.....234555544332.......
....23455444443332mM....
...2344mmmmm443332mp....
..234mpqQqqqqm4332Bmpq..
.234mpqQQQqqqqm332BBpqq.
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
