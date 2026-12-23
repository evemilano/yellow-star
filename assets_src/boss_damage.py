"""Danni visibili sugli scafi dei boss: ferite applicate ai frame gia' disegnati.

`damaged(frames, name, stage)` parte dai frame finiti di assets_src/bosses.py
(muso a sinistra, senza contorno) e vi incide le ferite di `WOUNDS[name]`:
niente sprite ridisegnati a mano, l'animazione delle luci continua dove lo
scafo e' intero. Ogni ferita compare a uno stadio (`since`) e in quello dopo
si allarga (`GROW`), quindi il danno peggiora negli stessi punti.

Ferite:
- `hole`: piastra sfondata: bruciatura attorno, orlo di metallo strappato,
  dentro il vuoto con travi e condotti spezzati;
- `bite`: pezzo mancante della sagoma, col bordo ancora caldo. Dentro la
  hitbox non si toglie niente (il pixel diventa cavita' scura): dove il
  boss si colpisce c'e' sempre scafo da vedere. `cut` toglie comunque
  (accanto a vuoti gia' presenti nella hitbox: angoli delle torri del
  fortress, lame dell'Eclipse);
- `crack`: frattura spezzata, scura con un filo chiaro;
- `burn`: sola bruciatura, le luci li' sono spente.

Leggibilita': i condotti sono tratti sottili e irregolari, quasi tutti in
toni non emissivi (rampa arancio, mai un disco pieno): non si confondono coi
colpi, tondi e pieni, ne' col nucleo, che pulsa ed e' l'unica forma piena
accesa. Attorno al nucleo (`KEEP_CORE`) e alle bocche non si tocca niente.

Le ferite con `smoke` danno le ancore `smoke<stadio>_<i>`: da li' il view
(src/gfx/view.py) fa uscire fumo e scintille.

Tutto e' deterministico: i bordi irregolari sono somme di seni con un seme.
"""

import math
from dataclasses import dataclass

from assets_src import archetypes as A
from src import palette as pal
from tools import pixelkit as pk

STAGES = (1, 2)
GROW = 1.3                 # raggio di una ferita allo stadio successivo
KEEP_CORE = 4              # px intorni al nucleo sempre intatti
KEEP_MUZZLE = 4            # raggio intatto attorno alle bocche


@dataclass(frozen=True)
class Wound:
    kind: str              # 'hole', 'bite', 'cut', 'crack', 'burn'
    x: float
    y: float
    rx: float              # crack: punto finale (x, y)
    ry: float
    seed: int = 0
    since: int = 1
    smoke: bool = False
    only: tuple = ()       # Eclipse: fasi in cui compare (vuoto = tutte)


def _hole(x, y, rx, ry, seed, since=1, smoke=True, only=()):
    return Wound("hole", x, y, rx, ry, seed, since, smoke, only)


def _bite(x, y, rx, ry, seed, since=1, smoke=False, only=()):
    return Wound("bite", x, y, rx, ry, seed, since, smoke, only)


def _cut(x, y, rx, ry, seed, since=1, only=()):
    return Wound("cut", x, y, rx, ry, seed, since, False, only)


def _crack(x, y, x1, y1, seed, since=1, only=()):
    return Wound("crack", x, y, x1, y1, seed, since, False, only)


def _burn(x, y, rx, ry, seed, since=1, only=()):
    return Wound("burn", x, y, rx, ry, seed, since, False, only)


# Ferite per sprite, in pixel del canvas (muso a sinistra), volutamente
# asimmetriche tra alto e basso.
WOUNDS = {
    "boss_frigate": (
        _bite(83, 3, 8, 5, 1),
        _hole(67, 20, 6, 4, 2),
        _crack(61, 24, 47, 37, 3),
        _hole(51, 37, 5, 3, 4),
        _burn(24, 42, 7, 5, 5),
        _bite(76, 54, 10, 7, 6, since=2, smoke=True),
        _bite(25, 45, 7, 4, 7, since=2),
        _bite(56, 8, 4, 4, 11, since=2),
        _hole(79, 34, 6, 4, 8, since=2),
        _hole(20, 25, 4, 2.6, 9, since=2, smoke=False),
        _crack(80, 28, 92, 20, 10, since=2),
    ),
    "boss_carrier": (
        _bite(27, 3, 8, 4, 1),
        _hole(86, 13, 9, 5, 2),
        _hole(64, 58, 7, 5, 3),
        _crack(78, 17, 62, 33, 4),
        _burn(108, 60, 9, 6, 5),
        _bite(122, 66, 10, 7, 6, since=2),
        _bite(17, 66, 9, 6, 7, since=2),
        _bite(103, 2, 9, 4, 12, since=2),
        _hole(104, 34, 9, 7, 8, since=2),
        _hole(46, 14, 5, 4, 9, since=2, smoke=False),
        _hole(62, 38, 7, 4, 10, since=2, smoke=False),
        _crack(92, 42, 72, 53, 11, since=2),
    ),
    "boss_serpent": (
        _hole(26, 8, 4, 2.8, 1),
        _bite(35, 30, 5, 3, 2),
        _crack(22, 11, 31, 14, 3),
        _hole(28, 23, 4.5, 3, 4, since=2),
        _bite(28, 1, 6, 3, 5, since=2),
        _bite(3, 23, 3, 3, 6, since=2),
    ),
    "boss_serpent_segment": (
        _hole(15, 7, 3.4, 2.6, 1),
        _bite(14, 19, 4, 3, 2),
        _hole(7, 13, 2.8, 2.4, 3, since=2, smoke=False),
        _bite(17, 1, 4, 2.5, 4, since=2),
    ),
    "boss_serpent_tail": (
        _hole(8, 5, 2.6, 1.8, 1),
        _bite(18, 14, 3, 3, 2),
        _bite(17, 1, 3, 2.5, 3, since=2),
        _burn(6, 9, 4, 2, 4, since=2),
    ),
    "boss_fortress": (
        _bite(79, 1, 7, 4, 1),
        _hole(57, 12, 7, 5, 2),
        _hole(83, 60, 8, 6, 3),
        _crack(75, 55, 52, 34, 4),
        _burn(50, 86, 8, 5, 5),
        _bite(105, 72, 8, 8, 6, since=2),
        _bite(48, 95, 9, 4, 7, since=2),
        _hole(74, 82, 8, 5, 8, since=2),
        _hole(46, 63, 7, 5, 9, since=2, smoke=False),
        _hole(87, 33, 8, 6, 10, since=2),
        _cut(89, 6, 9, 7, 13, since=2),
        _cut(40, 90, 7, 6, 14, since=2),
        _crack(48, 66, 58, 76, 11, since=2),
        _crack(42, 23, 48, 37, 12, since=2),
    ),
    # fase 1: guscio frontale; fasi 2 e 3: sfera e lame
    "boss_eclipse": (
        _hole(45, 39, 6, 7, 1, only=(1,)),
        _hole(42, 87, 5, 6, 2, only=(1,)),
        _crack(50, 48, 37, 56, 3, only=(1,)),
        _cut(36, 80, 5, 6, 13, only=(1,)),
        _hole(143, 49, 6, 8, 4),
        _cut(71, 2, 8, 6, 5),
        _hole(53, 85, 7, 6, 6, only=(2, 3)),
        _crack(144, 60, 136, 76, 7),
        _cut(118, 16, 8, 8, 8, since=2),
        _cut(124, 113, 10, 8, 9, since=2),
        _hole(143, 83, 7, 8, 10, since=2),
        _hole(94, 38, 8, 6, 11, since=2),
        _cut(153, 64, 8, 8, 12, since=2),
    ),
}


# --------------------------------------------------------------------------
# Forme
# --------------------------------------------------------------------------

def _blob(x, y, rx, ry, seed, reach=1.0):
    """{(px, py): distanza} di uno strappo a schegge: distanza 1 sul bordo (un
    poligono di 9 vertici alterni, dentro e fuori), fino a `reach`."""
    out = {}
    n = 9
    rad = [(1.22 if i % 2 else 0.84) + 0.14 * math.sin(i * 2.3 + seed * 1.9) for i in range(n)]
    turn = seed * 0.7
    for py in range(int(y - ry * reach * 1.5) - 1, int(y + ry * reach * 1.5) + 2):
        for px in range(int(x - rx * reach * 1.5) - 1, int(x + rx * reach * 1.5) + 2):
            dx, dy = (px + 0.5 - x) / rx, (py + 0.5 - y) / ry
            a = math.atan2(dy, dx)
            t = ((a + turn) / (2 * math.pi) % 1.0) * n
            i = int(t) % n
            edge = rad[i] + (rad[(i + 1) % n] - rad[i]) * (t - int(t))
            d = math.hypot(dx, dy) / edge
            if d <= reach:
                out[(px, py)] = d
    return out


def _polyline(x0, y0, x1, y1, seed):
    """Punti di una frattura a zig-zag tra due estremi."""
    n = max(3, int(math.hypot(x1 - x0, y1 - y0) / 4))
    nx, ny = y0 - y1, x1 - x0
    norm = math.hypot(nx, ny) or 1.0
    pts = []
    for i in range(n + 1):
        t = i / n
        k = 0 if i in (0, n) else 1.8 * math.sin(i * 2.4 + seed * 1.3)
        pts.append((round(x0 + (x1 - x0) * t + nx / norm * k),
                    round(y0 + (y1 - y0) * t + ny / norm * k)))
    return pts


class _Hull:
    """Un frame da rovinare, con le zone intoccabili."""

    def __init__(self, grid, keep, hitbox):
        self.g = pk.copy(grid)
        self.src = grid
        self.w, self.h = pk.size(grid)
        self.keep = keep
        hw, hh = hitbox
        self.x0, self.y0 = self.w // 2 - hw // 2, self.h // 2 - hh // 2
        self.x1, self.y1 = self.x0 + hw, self.y0 + hh

    def solid(self, p):
        """Pixel di scafo modificabile."""
        x, y = p
        return (0 <= x < self.w and 0 <= y < self.h and self.g[y][x] is not None
                and p not in self.keep)

    def px(self, p, c):
        if self.solid(p):
            self.g[p[1]][p[0]] = c

    def in_hitbox(self, p):
        return self.x0 <= p[0] < self.x1 and self.y0 <= p[1] < self.y1

    # ── ferite ──

    def burn(self, blob, start=1.0, reach=1.8):
        """Bruciatura: neutri scuriti e luci spente, sfumata a trama."""
        for p, d in blob.items():
            if not self.solid(p):
                continue
            k = 1.0 - (d - start) / (reach - start)
            if d > start and k < pk.bayer(*p):
                continue
            c = self.g[p[1]][p[0]]
            if c[0] == "n":
                self.g[p[1]][p[0]] = pal.shift(c, -2 if k > 0.65 and c > "n3" else -1) if c > "n1" else c
            else:
                self.g[p[1]][p[0]] = c[:2] + "0"

    def hole(self, w, rx, ry):
        self.burn(_blob(w.x, w.y, rx, ry, w.seed, 1.7), reach=1.7)
        blob = _blob(w.x, w.y, rx, ry, w.seed, 1.0)
        for p in blob:
            self.px(p, "n0")
        # orlo strappato: piu' chiaro della piastra sul lato in luce (alto e
        # muso), scuro sotto
        for (x, y) in blob:
            for q, up in (((x, y - 1), True), ((x - 1, y), True), ((x, y + 1), False),
                          ((x + 1, y), False)):
                if q in blob or not self.solid(q):
                    continue
                jag = (q[0] * 5 + q[1] * 3 + w.seed) % 7
                self.px(q, self.rim(q, (2 if jag < 4 else 1) if up else (1 if jag < 2 else -1)))
        # travi spezzate dentro la cavita'
        for i, t in enumerate((-0.5, 0.0, 0.5) if rx >= 6 else (0.1,)):
            bx = round(w.x + rx * t)
            for y in range(int(w.y - ry * 1.2), int(w.y + ry * 1.2) + 1):
                off = (y - int(w.y)) // 2
                if (y + 2 * i + w.seed) % 6 > 1:
                    if (bx + off, y) in blob:
                        self.px((bx + off, y), "n3")
        # condotti: uno o due tratti sottili e spezzati, caldi solo al centro
        rows = (0.1,) if ry < 3.5 else (-0.35, 0.4)
        for i, t in enumerate(rows):
            y0 = w.y + ry * t
            for x in range(int(w.x - rx), int(w.x + rx) + 1):
                y = int(y0 + 0.9 * math.sin(x * 0.8 + w.seed + i * 2))
                d = blob.get((x, y), 9)
                k = (x + w.seed + i * 4) % 7
                if d < 0.85 and k < 5:
                    self.px((x, y), "or3" if k in (1, 2, 3) and d < 0.6 else "or2")
                    if d < 0.6 and k in (1, 2, 3):
                        self.px((x, y + 1), "or1")

    def rim(self, p, delta):
        """Tono dell'orlo: quello della piastra di partenza spostato di `delta`
        (mai oltre n6: i bordi non diventano piu' accesi delle luci)."""
        c = self.src[p[1]][p[0]]
        k = int(c[1]) if c[0] == "n" else 3
        return f"n{max(1, min(6, k + delta))}"

    def bite(self, w, rx, ry, force):
        self.burn(_blob(w.x, w.y, rx, ry, w.seed, 1.5), reach=1.5)
        blob = _blob(w.x, w.y, rx, ry, w.seed, 1.0)
        gone = [p for p in blob if self.solid(p)]
        for p in gone:
            if force or not self.in_hitbox(p):
                self.g[p[1]][p[0]] = None
            else:
                self.g[p[1]][p[0]] = "n0"
        # bordo del taglio: metallo caldo e denti chiari
        for (x, y) in gone:
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q not in blob and self.solid(q):
                    jag = (q[0] * 3 + q[1] * 5 + w.seed) % 6
                    self.px(q, "or2" if jag == 0 else (self.rim(q, 1) if jag < 5 else "or1"))

    def crack(self, w):
        pts = _polyline(w.x, w.y, w.rx, w.ry, w.seed)
        tmp = pk.new(self.w, self.h)
        for a, b in zip(pts, pts[1:]):
            pk.line(tmp, *a, *b, "n0")
        line = pk.mask_of(tmp)
        for (x, y) in line:
            if (x, y + 1) not in line:
                self.px((x, y + 1), "n5")
        for p in line:
            self.px(p, "n0")

    def drop_crumbs(self, smallest=6):
        """Toglie le schegge staccate dai tagli (niente pixel orfani)."""
        todo = pk.mask_of(self.g)
        before = pk.mask_of(self.src)
        while todo:
            stack = [todo.pop()]
            comp = set(stack)
            while stack:
                x, y = stack.pop()
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        q = (x + dx, y + dy)
                        if q in todo:
                            todo.discard(q)
                            comp.add(q)
                            stack.append(q)
            if len(comp) < smallest:
                near = any((x + dx, y + dy) in before and self.g[y + dy][x + dx] is None
                           for x, y in comp for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                if near:
                    for x, y in comp:
                        self.g[y][x] = None


# --------------------------------------------------------------------------
# Uso da bosses.py
# --------------------------------------------------------------------------

def _keep(name, w, h):
    """Pixel intoccabili: alloggiamento del nucleo e bocche di fuoco."""
    spec = A.BOSSES.get(name[len("boss_"):])
    out = set()
    if spec is None:
        return out
    dx, dy, cw, ch = spec["core"]
    if "phases" in spec:
        cw, ch = max(p["core"][2:] for p in spec["phases"].values())
    cx, cy = w // 2 + dx, h // 2 + dy
    rx, ry = cw / 2 + KEEP_CORE, ch / 2 + KEEP_CORE
    for y in range(h):
        for x in range(w):
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0:
                out.add((x, y))
            elif any(math.hypot(x - w // 2 - mx, y - h // 2 - my) < KEEP_MUZZLE
                     for mx, my in spec["muzzles"][:1]):
                out.add((x, y))
    return out


def damaged(frames, name, stage, hitbox, phase=1):
    """Copia dei `frames` di `name` rovinata allo stadio `stage`."""
    w, h = pk.size(frames[0])
    keep = _keep(name, w, h)
    out = []
    for f in frames:
        hull = _Hull(f, keep, hitbox)
        for wd in WOUNDS[name]:
            if wd.since > stage or (wd.only and phase not in wd.only):
                continue
            k = GROW ** (stage - wd.since)
            if wd.kind == "crack":
                hull.crack(wd)
            elif wd.kind == "burn":
                hull.burn(_blob(wd.x, wd.y, wd.rx * k, wd.ry * k, wd.seed, 1.3), 0.3, 1.3)
            elif wd.kind == "hole":
                hull.hole(wd, wd.rx * k, wd.ry * k)
            else:
                hull.bite(wd, wd.rx * k, wd.ry * k, wd.kind == "cut")
        hull.drop_crumbs()
        out.append(hull.g)
    return out


def smoke_anchors(name):
    """Ancore `smoke<stadio>_<i>` delle ferite che fumano."""
    out = {}
    for wd in WOUNDS[name]:
        if wd.smoke:
            i = sum(k.startswith(f"smoke{wd.since}_") for k in out)
            out[f"smoke{wd.since}_{i}"] = (int(wd.x), int(wd.y))
    return out
