"""Primitive riusabili delle ondate: formazioni e movimenti.

Le formazioni sono funzioni pure: da (numero di nemici, quota di
riferimento) a una lista di `Slot` (ritardo in tick dallo spawn
dell'ondata, quota del centro, lato). Le usano l'EndlessDirector e, in M6,
le ondate scriptate della campagna (src/content/stages.py). Niente RNG qui:
il caso (quale formazione, quale quota) lo decide chi le chiama, con l'RNG
del World.

Formazioni (FORMATIONS):
    line     muro verticale: tutti insieme, uno sopra l'altro
    column   fila indiana nella stessa corsia, a intervalli regolari
    vee      a V: capofila sulla quota, poi coppie sopra/sotto piu' indietro
    stagger  a zig-zag attorno alla quota, a intervalli regolari
    pincer   tenaglia: meta' dal bordo alto e meta' dal basso (lato +1 entra
             dall'alto e scende, -1 dal basso e sale: lo usa il Diver)
"""

from collections import namedtuple

from settings import SCREEN_HEIGHT

# Una posizione di spawn: ritardo (tick), quota del centro (px), lato (+1/-1)
Slot = namedtuple("Slot", "delay y side")

# Margine verticale delle quote di spawn (px)
Y_MARGIN = 24
SPACING = 34        # distanza verticale tra due nemici della formazione (px)
GAP = 20            # tick tra due nemici consecutivi (column, vee, stagger, pincer)


def _clamp_y(y):
    return max(Y_MARGIN, min(SCREEN_HEIGHT - Y_MARGIN, int(round(y))))


def line(count, y, spacing=SPACING):
    top = y - (count - 1) * spacing / 2
    return [Slot(0, _clamp_y(top + i * spacing), 1) for i in range(count)]


def column(count, y, gap=GAP):
    return [Slot(i * gap, _clamp_y(y), 1) for i in range(count)]


def vee(count, y, spacing=SPACING, gap=GAP):
    slots = [Slot(0, _clamp_y(y), 1)]
    k = 1
    while len(slots) < count:
        slots.append(Slot(k * gap, _clamp_y(y - k * spacing * 0.6), 1))
        if len(slots) < count:
            slots.append(Slot(k * gap, _clamp_y(y + k * spacing * 0.6), 1))
        k += 1
    return slots


def stagger(count, y, spacing=SPACING, gap=GAP):
    half = spacing / 2
    return [Slot(i * gap, _clamp_y(y + (half if i % 2 else -half)), 1) for i in range(count)]


def pincer(count, y=None, spacing=SPACING, gap=GAP):
    """Meta' (arrotondata per eccesso) dall'alto, il resto dal basso."""
    slots = []
    for i in range(count):
        k = i // 2
        if i % 2 == 0:
            slots.append(Slot(k * gap, _clamp_y(Y_MARGIN + k * spacing * 0.5), 1))
        else:
            slots.append(Slot(k * gap, _clamp_y(SCREEN_HEIGHT - Y_MARGIN - k * spacing * 0.5), -1))
    return slots


FORMATIONS = {
    "line": line,
    "column": column,
    "vee": vee,
    "stagger": stagger,
    "pincer": pincer,
}


def formation(name, count, y):
    """Slot della formazione `name` per `count` nemici attorno alla quota `y`."""
    return FORMATIONS[name](count, y)


def formation_height(name, count):
    """Mezza altezza (px) occupata dalla formazione attorno alla quota.

    Serve a chi sceglie la quota per tenere la formazione dentro lo schermo.
    """
    if name == "line":
        return (count - 1) * SPACING / 2
    if name == "vee":
        return ((count - 1) // 2 + (count - 1) % 2) * SPACING * 0.6
    if name == "stagger":
        return SPACING / 2
    return 0
