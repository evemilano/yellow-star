"""Proiettili: del giocatore (giallo, 12x6, hitbox 8x2) e nemico (magenta-rosa,
10x10 con l'outline, hitbox 4x4, 2 frame di pulsazione).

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

# Plasma dei livelli 7-10 dell'arma (campagna, 2 danni): dardo piu' lungo e
# spesso con nucleo bianco (stessa hitbox logica degli altri proiettili).
PLAYER_PLASMA = """
..................
.......juuuy......
....juuyyyyYYY....
.juuyyyYYY7777YY..
.juuyyyYYY7777YY..
....juuyyyyYYY....
.......juuuy......
..................
"""

# Pod ai lati della nave (livelli 6-10): da li' partono le ali di fuoco.
SHIP_POD = """
............
...4555.....
.J4566655c..
.Y4bCC665cC.
.Y4bCC665cC.
.J3455544c..
...3444.....
............
"""

# Colore dei proiettili per tier dell'arma: giallo, ciano, blu elettrico
BULLET_TIERS = {"t3": {"ye": "cy"}, "t4": {"ye": "cy"}, "t5": {"ye": "bl"}, "t6": {"ye": "bl"}}

# Perla tonda 8x8 visibile (canvas 10x10 con l'outline scuro) e nucleo
# bianco a croce (n7, non emissivo, resta nitido sopra l'alone): e' il pixel
# piu' chiaro della scena e nessuno sfondo lo usa. La sagoma resta la stessa
# nei 2 frame (pulsa la luce, non la taglia), cosi' a 1x il proiettile non
# "sparisce" mai a meta' e non si confonde con il visore allungato del
# Drone ne' con le insegne magenta della City, che sono rettangoli spenti.
ENEMY_BULLET = [
    """
..........
...pqqp...
..qQQQQq..
.pQQ77QQp.
.qQ7777Qq.
.qQ7777Qq.
.pQQ77QQp.
..qQQQQq..
...pqqp...
..........
""",
    """
..........
...pppp...
..pqQQqp..
.pqQ77Qqp.
.pQ7777Qp.
.pQ7777Qp.
.pqQ77Qqp.
..pqQQqp..
...pppp...
..........
""",
]


# Missile del giocatore (16x8, hitbox 10x4, muso a destra): corpo d'acciaio,
# alette blu (tono "amico" del pickup missile), ogiva arancio e scarico
# giallo che tremola nei 2 frame. Meta' alta, specchiata.
MISSILE_TOP = [
    """
................
................
....BbD.........
..Juydb5666667oF
""",
    """
................
................
....BbD.........
.jyYYdb5666667oF
""",
]


def _missile(top):
    g = pk.from_ascii(top, LEGEND, width=16)
    return pk.mirror_half_v(g, shade_delta=-1)


def sprites():
    return [
        pk.SpriteDef(
            name="missile",
            frames=[_missile(t) for t in MISSILE_TOP],
            hitbox=(10, 4),
            fps=12,
            group="projectile",
        ),
        pk.SpriteDef(
            name="bullet_player",
            frames=[pk.from_ascii(PLAYER_BULLET, LEGEND, width=12)],
            hitbox=(8, 2),
            outline=False,
            swaps=BULLET_TIERS,
        ),
        pk.SpriteDef(
            name="bullet_plasma",
            frames=[pk.from_ascii(PLAYER_PLASMA, LEGEND, width=18)],
            hitbox=(10, 4),
            outline=False,
            swaps={"t6": {"ye": "cy"}},
            group="projectile",
        ),
        pk.SpriteDef(
            name="ship_pod",
            frames=[pk.from_ascii(SHIP_POD, LEGEND, width=12)],
            hitbox=(0, 0),
            group="ship",
        ),
        pk.SpriteDef(
            name="bullet_enemy",
            frames=[pk.from_ascii(f, LEGEND, width=10) for f in ENEMY_BULLET],
            hitbox=(4, 4),
            fps=10,
        ),
    ]
