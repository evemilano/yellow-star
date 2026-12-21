"""Bioma Desert: tramonto synthwave, mesas e griglia retro' in prospettiva.

Layer (dal fondo): cielo caldo con il grande sole a fasce dai tagli che
scendono (animato), mesas lontane viola, mesas e guglie vicine a strati,
pavimento a griglia fisso sullo schermo (le linee di fuga si disegnano al
volo dal punto di fuga al centro, sfasate con lo scorrimento: il pavimento
scorre in prospettiva esatta, piu' veloce in basso), cactus e rocce in
primo piano.
"""

import pygame

from src.gfx.biomes.base import H, W, Biome, C, Layer

HZ = 262            # orizzonte (y schermo)
FLOOR_W = 656       # pavimento: 640 + margine per lo shake
GRID_STEP = 48      # passo delle linee di fuga sulla riga piu' bassa
GRID_SPEED = 1.1    # velocita' della griglia sulla riga piu' bassa
GRID_T0 = 0.18      # le linee partono poco sotto l'orizzonte (niente grumo)


class DesertBiome(Biome):
    name = "desert"
    title = "SUNSET GRID"

    def _layers(self):
        self.custom_layers = frozenset({3})
        return [self._sky(), self._far(), self._near(), self._floor(), self._front()]

    def _sky(self):
        s = pygame.Surface((W, H))
        self.gradient(s, [(0, "n0"), (46, "vi0"), (110, "mg0"), (170, "rd0"), (224, "or0"),
                          (HZ, "rd1")])
        s.fill(C["n0"], (0, HZ, W, H - HZ))
        self.stars(s, 90, 0, 90, ("n2", "n3", "vi1", "mg1"), crosses=5,
                   cross_colors=("vi1", "n3"))
        cx, cy, r = 640, 238, 92
        self.halo(s, cx, cy, r, C["or0"], rings=((44, 0.2), (26, 0.32)))
        self.halo(s, cx, cy, r, C["rd1"], rings=((12, 0.3), (5, 0.5)))
        # arancio solo in cima: sul disco i proiettili gialli del giocatore
        # devono staccare (giallo su rosso/magenta, non giallo su arancio)
        bands = [("or2", 0.0), ("rd2", 0.2), ("mg2", 0.5), ("mg1", 0.82)]
        self._cycle(0, self.sun_frames(r, bands, n=8, cut_from=0.36, cut_gap=7),
                    cx - r - 1, cy - r - 1, 6)
        return Layer(s, 0, 0.03, opaque=True)

    def _mesa(self, s, x, base, wt, wb, h, body, strata, rim, lit=None):
        """Mesa a tronco: righe piene, strati a pattern, bordo del pianoro."""
        top = base - h

        def half_at(y):
            # parete quasi verticale, poi il ghiaione che si allarga alla base
            t = (y - top) / max(1, h)
            return (wt + (wb - wt) * t ** 2.2) / 2

        for y in range(top, base):
            half = half_at(y)
            self.fill(s, body, (int(x - half), y, int(2 * half), 1))
            if lit is not None:
                self.fill(s, lit, (int(x - half), y, max(1, int(half * 0.3)), 1))
        for y in range(top + 3, base - 2, 7):
            half = half_at(y)
            self.dither(s, (int(x - half) + 1, y, int(2 * half) - 2, 2), strata, 0.25)
        self.fill(s, rim, (int(x - wt / 2), top, int(wt), 1))

    def _far(self):
        rng = self.rng
        top = 176
        h = HZ - top + 1
        s = self.new_layer(h)
        x = rng.randint(0, 60)
        while x < W + 60:
            wt = rng.randint(40, 150)
            mh = rng.randint(16, 52)
            self._mesa(s, x, h, wt, wt + rng.randint(30, 70), mh, C["vi0"], C["mg0"], C["mg1"])
            x += wt // 2 + rng.randint(60, 200)
        s.fill(C["vi0"], (0, h - 3, W, 3))
        return Layer(s, top, 0.06)

    def _near(self):
        rng = self.rng
        top = 150
        h = HZ - top + 1
        s = self.new_layer(h)
        x = rng.randint(0, 80)
        while x < W + 80:
            if rng.random() < 0.3:
                # guglia (hoodoo): sottile, con il cappello
                sh = rng.randint(30, 70)
                sw = rng.randint(6, 12)
                self._mesa(s, x, h, sw, sw + 8, sh, C["n1"], C["rd0"], C["or1"], lit=C["or0"])
                self.fill(s, C["n1"], (x - sw // 2 - 3, h - sh - 3, sw + 6, 4))
                self.fill(s, C["or1"], (x - sw // 2 - 3, h - sh - 3, sw + 6, 1))
                x += rng.randint(40, 120)
            else:
                wt = rng.randint(70, 190)
                mh = rng.randint(34, 96)
                self._mesa(s, x, h, wt, wt + rng.randint(40, 90), mh, C["n1"], C["rd0"],
                           C["or1"], lit=C["or0"])
                x += wt // 2 + rng.randint(120, 300)
        s.fill(C["n1"], (0, h - 2, W, 2))
        return Layer(s, top, 0.13)

    def _floor(self):
        """Pavimento fisso sullo schermo: sfumatura, bagliore dell'orizzonte e
        linee orizzontali (statiche: lo scorrimento e' laterale)."""
        fh = H - HZ
        s = pygame.Surface((FLOOR_W, fh))
        self.gradient(s, [(0, "mg0"), (10, "vi0"), (40, "n1"), (fh, "n0")])
        s.fill(C["rd1"], (0, 0, FLOOR_W, 1))
        A, z0 = fh * 2.0, 2.0
        k = 0
        while True:
            y = int(A / (z0 + k))
            if y < 10:
                break
            if y < fh:
                s.fill(C["mg1"] if y > 22 else C["mg0"], (0, y, FLOOR_W, 1))
            k += 1
        self._floor_h = fh
        return Layer(s, HZ, 0.0, opaque=False)

    def _custom(self, i, target, xoff, y, tick, tw, scroll, ox):
        """Linee di fuga della griglia (circa 120 draw.line, ~0.15 ms)."""
        fh = self._floor_h
        vx = tw // 2 - ox
        phase = (scroll * GRID_SPEED) % GRID_STEP
        col0, col1 = C["mg0"], C["mg1"]
        y0 = y + int(fh * GRID_T0)
        y1 = y + fh
        reach = int((tw / 2 + 16) / GRID_T0 / GRID_STEP) + 1
        line = pygame.draw.line
        for k in range(-reach, reach + 1):
            xb = vx + k * GRID_STEP - phase
            xa = vx + (xb - vx) * GRID_T0
            if xa < -2 or xa > tw + 2:
                continue
            line(target, col1 if abs(xb - vx) < tw else col0, (int(xa), y0), (int(xb), y1))

    def _front(self):
        rng = self.rng
        top = 290
        h = H - top
        s = self.new_layer(h)
        x = rng.randint(0, 60)
        while x < W:
            if rng.random() < 0.55:
                # saguaro: fusto e due bracci, rim caldo a sinistra
                ch = rng.randint(28, 54)
                bx = x
                self.fill(s, C["n0"], (bx, h - ch, 5, ch))
                self.fill(s, C["or0"], (bx, h - ch + 1, 1, ch - 1))
                self.fill(s, C["n0"], (bx + 1, h - ch - 1, 3, 1))
                for side, ay in ((-1, rng.randint(10, 22)), (1, rng.randint(6, 18))):
                    al = rng.randint(6, 10)
                    ax = bx - al if side < 0 else bx + 5
                    arm_y = h - ch + ay
                    self.fill(s, C["n0"], (ax, arm_y, al, 4))
                    ux = ax if side < 0 else ax + al - 4
                    up = rng.randint(8, 14)
                    self.fill(s, C["n0"], (ux, arm_y - up, 4, up))
                    self.fill(s, C["or0"], (ux, arm_y - up + 1, 1, up))
            else:
                rw = rng.randint(14, 34)
                rh = rng.randint(6, 14)
                pts = [(x, h), (x + 3, h - rh), (x + rw // 2, h - rh - 2), (x + rw - 2, h - rh // 2),
                       (x + rw, h)]
                self.poly(s, C["n0"], pts)
                self.lines(s, C["rd0"], pts[1:4])
            x += rng.randint(70, 220)
        s.fill(C["n0"], (0, h - 4, W, 4))
        return Layer(s, top, 1.0)
