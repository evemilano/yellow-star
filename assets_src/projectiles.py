"""Proiettili: del giocatore (giallo, 12x6, hitbox 8x2) e nemico (magenta-rosa,
8x8, hitbox 4x4, 2 frame di pulsazione).

Il proiettile del giocatore non ha outline: e' tutto emissivo e il bloom gli
fa da alone. Quello nemico ha l'outline scuro, che lo stacca anche sopra le
insegne luminose degli sfondi (leggibilita' del pericolo prima di tutto).
"""

from assets_src.legend import LEGEND
from tools import pixelkit as pk

PLAYER_BULLET = """
............
......juuy..
.juuyyyYYYY.
.juuyyyYYYY.
......juuy..
............
"""

ENEMY_BULLET = [
    """
........
..pqqp..
.pqQQqp.
.qQQQQq.
.qQQQQq.
.pqQQqp.
..pqqp..
........
""",
    """
........
...pp...
..pqqp..
.pqQQqp.
.pqQQqp.
..pqqp..
...pp...
........
""",
]


def sprites():
    return [
        pk.SpriteDef(
            name="bullet_player",
            frames=[pk.from_ascii(PLAYER_BULLET, LEGEND, width=12)],
            hitbox=(8, 2),
            outline=False,
        ),
        pk.SpriteDef(
            name="bullet_enemy",
            frames=[pk.from_ascii(f, LEGEND, width=8) for f in ENEMY_BULLET],
            hitbox=(4, 4),
            fps=10,
        ),
    ]
