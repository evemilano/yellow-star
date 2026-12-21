"""Kit di forme per gli sprite procedurali (navi e nemici).

Navi e nemici sono simmetrici rispetto all'asse orizzontale: si disegna la
meta' alta (`Half`, coordinate (x, u) con u = distanza dall'asse) a parti,
dal fondo al primo piano, e la si specchia in basso con `mirror` (toni non
emissivi scuriti di uno: luce dall'alto). Si costruisce sempre col muso a
destra; i nemici vengono girati a sinistra alla fine (`pk.mirror_h`).

Materiali: piastre piatte con bordo esterno chiaro e ombra sulla radice
(`wing`), niente dithering sugli scafi (bande pulite, leggibili a 1x).
"""

from tools import pixelkit as pk

PLATE = ("n2", "n3", "n4", "n5")
DARK_PLATE = ("n1", "n2", "n3", "n4")


class Half:
    """Meta' alta del canvas in coordinate (x, u): u = 0 e' la riga sull'asse."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.h2 = h // 2
        self.g = pk.new(w, self.h2)
        self.engines = []  # (x ugello, u centro, taglia fiamma)

    def yy(self, u):
        return self.h2 - 1 - u

    def get(self, x, u):
        y = self.yy(u)
        if 0 <= y < self.h2 and 0 <= x < self.w:
            return self.g[y][x]
        return None

    def px(self, x, u, c):
        pk.put(self.g, x, self.yy(u), c)

    def poly(self, pts):
        """Maschera {(x, u)} di un poligono dato in (x, u); u fino al bordo
        superiore della riga (u = 3 copre le righe 0, 1, 2)."""
        g = pk.new(self.w, self.h2)
        pk.polygon(g, [(x, self.h2 - u) for x, u in pts], 1)
        return {(x, self.h2 - 1 - y) for (x, y) in pk.mask_of(g)}

    def ellipse(self, cx, rx, ry, cu=0.0):
        """Maschera di un'ellisse centrata sull'asse (o a quota `cu`)."""
        m = set()
        for u in range(self.h2):
            for x in range(self.w):
                if ((x + 0.5 - cx) / rx) ** 2 + ((u + 0.5 - cu) / ry) ** 2 <= 1.0:
                    m.add((x, u))
        return m

    def fill(self, mask, c):
        for (x, u) in mask:
            self.px(x, u, c)

    def mirror(self, shade_delta=-1):
        return pk.mirror_half_v(self.g, shade_delta=shade_delta)


def edge_up(m, x, u):
    return (x, u + 1) not in m


def edge_down(m, x, u):
    return (x, u - 1) not in m


def wing(s, pts, plate=PLATE, edge=("cy3", "cy2"), panel=None, mask=None):
    """Piastra piatta: bordo esterno chiaro, ombra lungo la radice, bordo
    d'attacco (lato destro) acceso, inserto colorato opzionale (`panel`:
    tono dell'inserto, tono del filo parallelo al bordo d'attacco)."""
    m = s.poly(pts) if mask is None else mask
    for (x, u) in m:
        c = plate[2]
        if edge_up(m, x, u):
            c = plate[3]
        elif edge_down(m, x, u):
            c = plate[1]
        s.px(x, u, c)
    if panel:
        for (x, u) in m:
            if all(p in m for p in ((x - 1, u), (x + 1, u), (x, u - 1), (x, u + 1),
                                    (x + 2, u), (x - 2, u))):
                s.px(x, u, panel[0])
        for (x, u) in m:
            if ((x + 3, u) not in m and (x + 2, u) in m and (x - 2, u) in m
                    and (x, u + 1) in m and (x, u - 1) in m):
                s.px(x, u, panel[1])
    if edge:
        for (x, u) in m:
            if (x + 1, u) not in m:
                s.px(x, u, edge[0])
                if edge[1] and (x - 1, u) in m:
                    s.px(x - 1, u, edge[1])
    return m


def dome(s, mask, tones, light=(0.4, 0.8)):
    """Volume arrotondato: tono dal prodotto con la luce (di default in alto a
    destra nel disegno, cioe' in alto a sinistra sui nemici girati), bande
    senza dithering."""
    if not mask:
        return mask
    xs = [p[0] for p in mask]
    us = [p[1] for p in mask]
    cx = (min(xs) + max(xs) + 1) / 2
    rx = max(1.0, (max(xs) - min(xs) + 1) / 2)
    ru = max(1.0, max(us) + 1.0)
    lx, lu = light
    n = len(tones)
    for (x, u) in mask:
        nx = (x + 0.5 - cx) / rx
        nu = (u + 0.5) / ru
        v = 0.55 + 0.45 * (nx * lx + nu * lu)
        if edge_up(mask, x, u):
            v -= 0.25
        s.px(x, u, tones[max(0, min(n - 1, int(v * n)))])
    return mask
