"""Bioma Mountain: notte viola, creste a filo neon, sole a strisce synthwave.

Layer (dal fondo): cielo con stelle e sole magenta-viola a tagli che
scendono (animato), picchi lontani con le facce in luce, catena media a
reticolo synthwave (filo magenta sulla cresta, curve di livello e
meridiani), cresta vicina con abeti e tralicci dalle luci rosse
intermittenti, rocce in primo piano.
"""

import pygame

from src.gfx.biomes.base import H, W, Biome, C, Layer, periodic_noise


class MountainBiome(Biome):
    name = "mountain"
    title = "VIOLET PEAKS"

    def _layers(self):
        return [self._sky(), self._far(), self._mid(), self._near(), self._ground()]

    def _sky(self):
        s = pygame.Surface((W, H))
        self.gradient(s, [(0, "n0"), (70, "n1"), (140, "bl0"), (200, "vi0"), (244, "mg0"),
                          (300, "vi0"), (H, "n1")])
        self.stars(s, 190, 0, 190, ("n2", "n3", "n3", "vi1", "bl1", "cy1"), crosses=12)
        # sole a strisce dietro i picchi, con alone; i tagli scendono (cycle)
        cx, cy, r = 620, 214, 70
        self.halo(s, cx, cy, r, C["mg0"], rings=((40, 0.18), (24, 0.3)))
        self.halo(s, cx, cy, r, C["mg1"], rings=((12, 0.25), (5, 0.45)))
        bands = [("mg2", 0.0), ("rd2", 0.34), ("mg1", 0.62), ("vi1", 0.86)]
        self._cycle(0, self.sun_frames(r, bands, n=8, cut_from=0.42, cut_gap=6),
                    cx - r - 1, cy - r - 1, 7)
        return Layer(s, 0, 0.03, opaque=True)

    def _far(self):
        top = 120
        s = self.new_layer(H - top)
        hts = self.ridge([(4, 1.0), (9, 0.6), (21, 0.3), (47, 0.14), (101, 0.06)],
                         base=150, amp=105)
        pts = self.fill_profile(s, hts, C["vi0"])
        depth = [int(22 + 14 * v) for v in periodic_noise(self.rng, W, [(13, 0.7), (37, 0.3)])]
        self.lit_faces(s, hts, C["vi1"], depth, 60, 128, slope=3)
        self.lines(s, C["vi1"], pts)
        # foschia magenta alla base
        for j, d in enumerate((0.12, 0.25, 0.38, 0.5)):
            self.dither(s, (0, 168 + j * 12, W, 12), C["mg0"], d)
        s.fill(C["mg0"], (0, 216, W, H - top - 216))
        return Layer(s, top, 0.08)

    def _mid(self):
        top = 178
        s = self.new_layer(H - top)
        hts = self.ridge([(3, 1.0), (7, 0.5), (16, 0.28), (37, 0.12)], base=110, amp=82)
        pts = self.fill_profile(s, hts, C["n1"])
        # reticolo: curve di livello parallele alla cresta e meridiani
        for off, col in ((9, "vi0"), (21, "vi0"), (37, "bl0"), (57, "bl0")):
            self.lines(s, C[col], [(x, y + off) for x, y in pts])
        for x in range(0, W, 24):
            s.fill(C["vi0"], (x, hts[x] + 2, 1, H - top))
        self.lines(s, C["mg1"], pts)
        # punte della cresta piu' accese
        for x in range(2, W - 2):
            if hts[x] < hts[x - 2] and hts[x] <= hts[x + 2] and hts[x] < 70:
                s.fill(C["mg2"], (x - 1, hts[x], 3, 1))
        # base nella nebbia
        for j, d in enumerate((0.2, 0.4)):
            self.dither(s, (0, 140 + j * 12, W, 12), C["n0"], d)
        return Layer(s, top, 0.2)

    def _near(self):
        rng = self.rng
        top = 228
        s = self.new_layer(H - top)
        hts = self.ridge([(5, 1.0), (13, 0.4), (29, 0.2)], base=80, amp=44, sharp=False)
        pts = self.fill_profile(s, hts, C["n0"])
        self.lines(s, C["vi1"], pts)
        # abeti sulla cresta: sagome a palchi
        x = rng.randint(0, 20)
        while x < W:
            th = rng.randint(12, 30)
            bw = rng.randint(7, 12)
            base = hts[x % W] + 3
            for k in range(4):
                y0 = base - th + k * th // 4
                hw = bw * (k + 2) // 10 + 1
                tri = [(x, y0 - 2), (x - hw - 1, y0 + th // 3), (x + hw + 1, y0 + th // 3)]
                self.poly(s, C["n0"], tri)
                self.fill(s, C["vi0"], (x - hw - 1, y0 + th // 3 - 1, hw + 1, 1))
            self.fill(s, C["vi1"], (x, base - th - 2, 1, 2))
            x += rng.choice((3, 5, 7, 9, 30, 50, 80))
        # tralicci con luce rossa in cima
        for _ in range(3):
            tx = rng.randrange(W)
            th = rng.randint(34, 50)
            base = hts[tx] + 4
            for yy in range(base - th, base, 2):
                half = (yy - (base - th)) // 8 + 1
                self.fill(s, C["n2"], (tx - half, yy, 2 * half + 1, 1))
            self.fill(s, C["n2"], (tx, base - th - 4, 1, 4))
            lamp = self.patch(3, 3)
            lamp.fill(C["rd1"], (0, 1, 3, 1))
            lamp.fill(C["rd1"], (1, 0, 1, 3))
            lamp.fill(C["rd2"], (1, 1, 1, 1))
            self._blink(3, lamp, tx - 1, base - th - 6, rng.randint(70, 110), 30,
                        rng.randrange(100))
        return Layer(s, top, 0.42)

    def _ground(self):
        rng = self.rng
        top = 318
        s = self.new_layer(H - top)
        hts = self.ridge([(11, 1.0), (31, 0.5), (73, 0.25)], base=28, amp=12, sharp=False)
        # massi isolati su un fondo basso
        for _ in range(16):
            cx = rng.randrange(W)
            w = rng.randint(16, 46)
            h = rng.randint(8, 22)
            rock = [(cx - w // 2, 42), (cx - w // 2 + 3, 42 - h + 4), (cx - 2, 42 - h),
                    (cx + w // 3, 42 - h + 3), (cx + w // 2, 42)]
            self.poly(s, C["n0"], rock)
            self.lines(s, C["vi0"], rock[1:4])
        pts = self.fill_profile(s, hts, C["n0"])
        self.lines(s, C["mg0"], pts)
        return Layer(s, top, 1.0)
