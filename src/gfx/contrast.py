"""Alto contrasto del campo di gioco (opzione "High contrast" di Options).

Due interventi, entrambi solo grafici (il World non cambia):

- `PlayfieldContrast.dim(target)`: lo sfondo appena disegnato viene scurito e
  in parte desaturato, prima degli sprite;
- `PlayfieldContrast.outlines`: contorno pronto per ogni frame degli sprite
  che contano, che il Renderer disegna sotto lo sprite. Il ruolo si legge
  dalla forma, non solo dal colore:
    colpi nemici    anello bianco staccato dallo sprite (bersaglio);
    nemici e boss   bordo arancio continuo;
    punto debole    bordo giallo doppio;
    navi            bordo ghiaccio (giocatore) o verde chiaro (AI);
    pickup          quattro angoli di cornice, mai un bordo continuo;
    asteroidi       bordo grigio.
  Fuori dal bordo colorato c'e' 1 px scuro, che lo stacca da esplosioni e
  bloom. I colpi del giocatore non hanno contorno: restano in secondo piano.

Contorni e buffer si preparano una volta, quando si accende l'opzione:
nessuna allocazione per frame. I contorni non lampeggiano (vanno bene con
"Reduced flashes") e non sono emissivi (identici con o senza bloom).

`Underlay` e' lo strato sotto gli sprite: sfondo, scurimento e lastre
dell'HUD, con lo stesso contratto di un bioma per il Renderer.
"""

import pygame

from src import palette as pal
from src.dims import ASTEROID, BOSS, ENEMY
from src.gfx import LOGICAL_SIZE

C = pal.COLORS

# Sfondo ad alto contrasto = colore * KEEP + grigio * GRAY (su 255)
KEEP = (64, 64, 70)
GRAY = (38, 40, 50)

KEY = (255, 0, 255)         # colorkey, fuori palette
PAD = 3                     # margine del contorno attorno al frame


def _role(name):
    """Ruolo di uno sprite dell'atlas (`kind` o `kind:variante`), o None."""
    kind, _, variant = name.partition(":")
    if kind == "bullet_enemy":
        return "threat"
    if kind in ENEMY:
        return "enemy"
    if kind in BOSS or kind in ("boss_serpent_segment", "boss_serpent_tail"):
        return "core" if kind.endswith("_core") else "enemy"
    if kind.startswith("ship_t") and kind[6:].isdigit():
        return "ally" if variant == "ai" else "player"
    if kind.startswith("pickup_"):
        return "pickup"
    if kind.startswith("asteroid_") and kind[9:].rstrip("012") in tuple(ASTEROID) + ("xl",):
        return "asteroid"
    return None


# Anelli dal piu' largo: (raggio, colore)
RINGS = {
    "threat": ((3, "n0"), (2, "n7"), (1, "n0")),
    "enemy": ((2, "n0"), (1, "or3")),
    "core": ((3, "n0"), (2, "ye3")),
    "player": ((2, "n0"), (1, "cy4")),
    "ally": ((2, "n0"), (1, "gr4")),
    "asteroid": ((2, "n0"), (1, "n6")),
}


def _disc(radius):
    """Scostamenti di un disco: la silhouette spostata li' si allarga di `radius`."""
    r2 = radius * radius + 1
    return [(dx, dy) for dx in range(-radius, radius + 1) for dy in range(-radius, radius + 1)
            if dx * dx + dy * dy <= r2]


def _blank(size):
    s = pygame.Surface(size)
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        s = s.convert()
    s.fill(KEY)
    s.set_colorkey(KEY, pygame.RLEACCEL)
    return s


def _outline(frame, role):
    """Contorno di un frame, allargato di PAD px per lato."""
    w, h = frame.get_size()
    out = _blank((w + 2 * PAD, h + 2 * PAD))
    mask = pygame.mask.from_surface(frame)
    if role == "pickup":
        # cornice ad angoli (scura sotto, chiara sopra) attorno al pickup
        box = mask.get_bounding_rects()
        r = box[0].unionall(box[1:]) if box else pygame.Rect(0, 0, w, h)
        r = r.move(PAD, PAD).inflate(4, 4)
        x0, y0, x1, y1 = r.left, r.top, r.right - 1, r.bottom - 1
        for col, grow in ((C["n0"], 1), (C["gr4"], 0)):
            for x, y, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1),
                                 (x1, y1, -1, -1)):
                a = pygame.Rect(min(x, x + 5 * dx), y, 6, 1).inflate(2 * grow, 2 * grow)
                b = pygame.Rect(x, min(y, y + 5 * dy), 1, 6).inflate(2 * grow, 2 * grow)
                out.fill(col, a)
                out.fill(col, b)
        return out
    for radius, name in RINGS[role]:
        grown = pygame.mask.Mask(out.get_size())
        for dx, dy in _disc(radius):
            grown.draw(mask, (PAD + dx, PAD + dy))
        grown.to_surface(out, setcolor=C[name], unsetcolor=None)
    return out


class PlayfieldContrast:
    """Contorni pronti e scurimento dello sfondo (vedi docstring del modulo)."""

    def __init__(self, atlas, size=LOGICAL_SIZE):
        # chiave dello sprite -> (margine, un contorno per frame)
        self.outlines = {}
        for name, spr in atlas.sprites.items():
            role = _role(name)
            if role is not None:
                self.outlines[name] = (PAD, tuple(_outline(f, role) for f in spr.frames))
        self._gray = pygame.Surface(size)
        if pygame.display.get_init() and pygame.display.get_surface() is not None:
            self._gray = self._gray.convert()

    def dim(self, target):
        """Scurisce e desatura `target` (lo sfondo, prima degli sprite)."""
        gray = self._gray
        if gray.get_size() != target.get_size() or gray.get_bitsize() != target.get_bitsize():
            self._gray = gray = pygame.Surface(target.get_size(), 0, target)
        pygame.transform.grayscale(target, gray)
        gray.fill(GRAY, special_flags=pygame.BLEND_RGB_MULT)
        target.fill(KEEP, special_flags=pygame.BLEND_RGB_MULT)
        target.blit(gray, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


class Underlay:
    """Tutto quello che sta sotto gli sprite: sfondo, scurimento, `under`."""

    __slots__ = ("background", "under", "contrast")

    def __init__(self):
        self.setup(None, None, None)

    def setup(self, background, under, contrast):
        self.background, self.under, self.contrast = background, under, contrast
        return self

    def draw(self, target, scroll, offset=(0, 0)):
        if self.background is not None:
            self.background.draw(target, scroll, offset)
        else:
            target.fill(C["n0"])
        if self.contrast is not None:
            self.contrast.dim(target)
        if self.under is not None:
            self.under(target)
