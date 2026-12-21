"""Bioma Sea: oceano notturno sotto una luna magenta.

Layer (dal fondo): cielo e mare opachi con la luna e il suo riflesso
tremolante (animato a frame) e qualche scintilla sull'acqua, promontori
lontani con un faro e luci di navi, onde lontane (layer animato a frame,
tile 640), creste vicine con la spuma (animate), scogli e boe con la luce
rossa in primo piano.
"""

import math

from src.gfx.biomes.base import H, W, Biome, C, Layer, periodic_noise

HZ = 196          # orizzonte (y schermo)
MOON = (420, 108, 28)
WAVE_W = 640      # tile dei layer d'onda animati


class SeaBiome(Biome):
    name = "sea"
    title = "MAGENTA TIDE"

    def _layer_plan(self):
        self._widths = {2: WAVE_W, 3: WAVE_W}

    def _layers(self):
        return [self._sky(), self._headlands(), self._far_waves(), self._near_waves(),
                self._rocks()]

    def _sky(self):
        rng = self.rng
        s = self.new_layer(H)
        self.gradient(s, [(0, "n0"), (60, "n1"), (120, "bl0"), (168, "vi0"), (HZ, "mg0")])
        self.gradient(s, [(HZ, "vi0"), (212, "bl0"), (262, "n1"), (H, "n0")])
        s.fill(C["mg1"], (0, HZ, W, 1))
        self.stars(s, 150, 0, 160, ("n2", "n3", "n3", "bl1", "vi1", "mg1"), crosses=9)
        cx, cy, r = MOON
        self.halo(s, cx, cy, r, C["mg0"], rings=((34, 0.14), (20, 0.26), (9, 0.4)))
        self.circle(s, C["mg2"], (cx, cy), r)
        # ombra della fase e crateri
        self.disc_dither(s, cx + 9, cy + 5, r - 4, C["mg1"], 0.5)
        for _ in range(7):
            a = rng.uniform(0, 2 * math.pi)
            d = rng.uniform(0, r - 8)
            self.circle(s, C["mg1"], (int(cx + d * math.cos(a)), int(cy + d * math.sin(a))),
                        rng.randint(1, 3))
        # alone sull'acqua sotto la luna, largo e tenue
        for j, d in enumerate((0.38, 0.25, 0.12)):
            self.dither(s, (cx - 70 - 30 * j, HZ + 1 + 6 * j, 140 + 60 * j, 6), C["mg0"], d)
        self._cycle(0, self._reflection(), cx - 44, HZ + 2, 9)
        # scintille sparse sull'acqua
        for _ in range(40):
            x = rng.randrange(W)
            y = rng.randint(HZ + 6, H - 50)
            self._light(0, (x, y, rng.randint(2, 4), 1), C[rng.choice(("bl1", "cy0", "mg1"))],
                        rng.randint(40, 120), rng.randint(8, 20), rng.randrange(120))
        s.set_colorkey(None)
        return Layer(s, 0, 0.03, opaque=True)

    def _reflection(self, n=6):
        """Frame del riflesso: trattini orizzontali che si allargano verso
        chi guarda, magenta acceso al centro e scuro ai lati."""
        rng = self.rng
        w, h = 88, 128
        frames = []
        rows = []
        y = 0
        while y < h:
            rows.append(y)
            y += 2 + y // 26
        for k in range(n):
            f = self.patch(w, h)
            for y in rows:
                half = 6 + y * 0.28
                for _ in range(2 + y // 40):
                    off = rng.gauss(0, half * 0.5)
                    ln = rng.randint(3, 6 + y // 10)
                    x = int(w / 2 + off - ln / 2)
                    c = "mg2" if abs(off) < half * 0.3 and rng.random() < 0.45 else (
                        "mg1" if abs(off) < half * 0.8 else "mg0")
                    if y > h * 0.75 and c == "mg2":
                        c = "mg1"
                    f.fill(C[c], (max(0, x), y, ln, 1))
            frames.append(f)
        return frames

    def _headlands(self):
        rng = self.rng
        top = 150
        h = HZ - top + 1
        s = self.new_layer(h)
        x = rng.randint(0, 100)
        lighthouse = True
        while x < W + 100:
            iw = rng.randint(110, 260)
            ih = rng.randint(14, 40)
            noise = periodic_noise(rng, iw, [(5, 1.0), (13, 0.4)])
            pts = []
            for i in range(0, iw + 1, 2):
                t = i / iw
                bump = math.sin(math.pi * t) ** 0.6
                pts.append((x + i, int(h - 1 - ih * bump * (0.85 + 0.15 * noise[i % iw]))))
            self.poly(s, C["n1"], pts + [(x + iw, h), (x, h)])
            self.lines(s, C["bl0"], pts)
            if lighthouse:
                lx = x + iw // 3
                ly = min(p[1] for p in pts if abs(p[0] - lx) < 3)
                self.fill(s, C["n2"], (lx - 1, ly - 14, 3, 14))
                self.fill(s, C["n3"], (lx - 1, ly - 15, 3, 1))
                lamp = self.patch(5, 3)
                lamp.fill(C["ye1"], (0, 1, 5, 1))
                lamp.fill(C["ye2"], (1, 0, 3, 3))
                self._blink(1, lamp, lx - 2, ly - 18, 90, 34, 0)
                lighthouse = False
            x += iw + rng.randint(120, 320)
        # luci di navi sull'orizzonte
        for _ in range(5):
            sx = rng.randrange(W)
            self.fill(s, C["n2"], (sx - 3, h - 3, 7, 2))
            self._light(1, (sx, h - 4, 1, 1), C[rng.choice(("rd1", "ye1", "gr1"))],
                        rng.randint(60, 150), rng.randint(20, 60), rng.randrange(150))
        return Layer(s, top, 0.06)

    def _far_waves(self, n=6):
        rng = self.rng
        top = HZ + 3
        h = 96
        rows = []
        y = 2
        while y < h - 2:
            dashes = []
            gap = 10 + y // 3
            x = rng.randrange(gap)
            while x < WAVE_W:
                ln = rng.randint(3, 6 + y // 8)
                c = "bl1" if y < 30 else rng.choice(("bl1", "bl1", "cy0", "bl0"))
                if rng.random() < 0.05:
                    c = "vi1"
                dashes.append((x, ln, c, rng.uniform(0, 2 * math.pi)))
                x += ln + gap + rng.randrange(gap)
            rows.append((y, dashes))
            y += 3 + y // 14
        frames = []
        for k in range(n):
            f = self.new_layer(h, WAVE_W)
            a = 2 * math.pi * k / n
            for y, dashes in rows:
                amp = 1 + y // 30
                for x, ln, c, ph in dashes:
                    dx = int(round(amp * math.sin(a + ph)))
                    dl = int(round(math.cos(a + ph)))
                    self.fill(f, C[c], (x + dx, y, max(2, ln + dl), 1))
            frames.append(f)
        return Layer(None, top, 0.16, frames=frames, frame_ticks=10)

    def _near_waves(self, n=6):
        rng = self.rng
        top = 282
        h = H - top
        crests = []
        y = 4
        while y < h - 4:
            x = rng.randrange(30)
            while x < WAVE_W:
                ln = rng.randint(14, 30 + y // 2)
                crests.append((x, y, ln, rng.uniform(0, 2 * math.pi)))
                x += ln + rng.randint(12, 40)
            y += 8 + y // 6
        frames = []
        for k in range(n):
            f = self.new_layer(h, WAVE_W)
            a = 2 * math.pi * k / n
            for x, y, ln, ph in crests:
                lift = math.sin(a + ph)
                yy = y - int(round(lift))
                pts = [(x + i, yy - int(round(2.2 * math.sin(math.pi * i / ln)))) for i in range(0, ln + 1, 2)]
                self.lines(f, C["bl1"], pts)
                # cresta: spuma sulla parte alta quando l'onda sale
                mid = len(pts) // 2
                if lift > -0.2:
                    for px, py in pts[max(0, mid - 2):mid + 2]:
                        self.fill(f, C["cy1"], (px, py, 2, 1))
                self.fill(f, C["bl0"], (x + 2, yy + 1, max(2, ln - 4), 1))
            frames.append(f)
        return Layer(None, top, 0.42, frames=frames, frame_ticks=8)

    def _rocks(self):
        rng = self.rng
        top = 312
        h = H - top
        s = self.new_layer(h)
        x = rng.randint(0, 60)
        while x < W:
            rw = rng.randint(26, 70)
            rh = rng.randint(10, 32)
            pts = [(x, h), (x + 4, h - rh // 2), (x + rw // 3, h - rh), (x + rw // 2, h - rh + 4),
                   (x + 2 * rw // 3, h - rh + 1), (x + rw - 3, h - rh // 3), (x + rw, h)]
            self.poly(s, C["n0"], pts)
            self.lines(s, C["bl1"], pts[1:4])
            self.lines(s, C["bl0"], pts[3:6])
            # spuma alla base
            self.dither(s, (x - 6, h - 4, rw + 12, 4), C["cy0"], 0.38)
            self.fill(s, C["bl1"], (x - 2, h - 5, rw + 4, 1))
            x += rw + rng.randint(140, 360)
        # boe con la luce rossa
        for _ in range(3):
            bx = rng.randrange(W)
            self.fill(s, C["n2"], (bx - 2, h - 12, 5, 9))
            self.fill(s, C["n1"], (bx, h - 20, 1, 8))
            lamp = self.patch(3, 3)
            lamp.fill(C["rd1"], (0, 1, 3, 1))
            lamp.fill(C["rd2"], (1, 0, 1, 3))
            self._blink(4, lamp, bx - 1, h - 23, rng.randint(60, 100), 24, rng.randrange(100))
        return Layer(s, top, 1.0)
