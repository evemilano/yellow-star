"""Bioma Space: spazio profondo con nebulosa e pianeti.

Layer (dal fondo): nebulosa opaca a banchi di pattern (viola, magenta, blu)
con stelle minute, campo di stelle lontane (alcune brillano), pianeti
(gigante ad anelli con le bande e il terminatore a pattern, luna, pianeta
ciano lontano), stelle medie piu' luminose con croci, polvere in primo
piano a strisce veloci.
"""

import math

import pygame

from src.gfx.biomes.base import H, W, Biome, C, Layer


class SpaceBiome(Biome):
    name = "space"
    title = "DEEP SPACE"

    def _layers(self):
        return [self._nebula(), self._far_stars(), self._planets(), self._mid_stars(),
                self._dust()]

    def _cloud(self, s, cx, cy, w, h, rgb, dens=(0.1, 0.19, 0.3)):
        rng = self.rng
        for frac, d in zip((1.0, 0.7, 0.42), dens):
            self.ellipse_dither(s, cx + rng.randint(-12, 12), cy + rng.randint(-4, 4),
                                w * frac / 2, h * frac / 2, rgb, d)

    def _nebula(self):
        rng = self.rng
        s = pygame.Surface((W, H))
        self.gradient(s, [(0, "n0"), (120, "n1"), (240, "n0"), (H, "n0")])
        # nebulosa: due correnti diagonali di nubi, colori sfalsati
        for band, (y0, slope, cols) in enumerate(((90, 0.08, ("vi0", "mg0", "vi1")),
                                                  (250, -0.06, ("bl0", "vi0", "cy0")))):
            for _ in range(18):
                x = rng.randrange(W)
                y = int(y0 + (x - 640) * slope) + rng.randint(-40, 40)
                c = rng.choice(cols[:2])
                self._cloud(s, x, y, rng.randint(120, 300), rng.randint(30, 70), C[c])
            for _ in range(6):
                x = rng.randrange(W)
                y = int(y0 + (x - 640) * slope) + rng.randint(-20, 20)
                self._cloud(s, x, y, rng.randint(60, 140), rng.randint(16, 30), C[cols[2]],
                            dens=(0.12, 0.2, 0.3))
        self.stars(s, 260, 0, H - 1, ("n1", "n2", "n2", "n3", "vi1", "bl1"))
        return Layer(s, 0, 0.02, opaque=True)

    def _far_stars(self):
        rng = self.rng
        s = self.new_layer(H)
        self.stars(s, 220, 0, H - 1, ("n2", "n3", "n3", "bl1", "cy1", "vi1"))
        for _ in range(40):
            self._light(1, (rng.randrange(W), rng.randrange(H), 1, 1),
                        C[rng.choice(("n3", "cy1", "bl2"))], rng.randint(30, 100),
                        rng.randint(8, 30), rng.randrange(100))
        return Layer(s, 0, 0.06)

    def _planet(self, s, cx, cy, r, bands, rim):
        """Pianeta a bande (transizioni a pattern) con il terminatore curvo:
        l'ombra e' la parte fuori da dischi spostati a sinistra, a densita'
        crescente; bordo illuminato a sinistra."""
        n = len(bands)
        for y in range(-r, r + 1):
            half = int(math.sqrt(max(0, r * r - y * y)))
            if half <= 0:
                continue
            t = (y + r) / (2 * r + 1) * n
            i = int(t)
            self.fill(s, C[bands[i]], (cx - half, cy + y, 2 * half, 1))
            frac = t - i
            if frac > 0.6 and i + 1 < n:
                self.dither(s, (cx - half, cy + y, 2 * half, 1), C[bands[i + 1]],
                            (frac - 0.6) / 0.4 * 0.75)
        for shift, d in ((0.18, 0.25), (0.34, 0.5), (0.5, 0.75), (0.68, 1.0)):
            dx = int(r * shift)
            for y in range(-r, r + 1):
                half = int(math.sqrt(max(0, r * r - y * y)))
                if half <= 0:
                    continue
                x0 = cx - dx + half
                if x0 < cx + half:
                    self.dither(s, (x0, cy + y, cx + half - x0, 1), C["n0"], d)
        for y in range(-r + 2, r - 1):
            half = int(math.sqrt(max(0, r * r - y * y)))
            self.fill(s, C[rim], (cx - half, cy + y, 1, 1))
            if abs(y) < r * 0.6:
                self.fill(s, C[rim], (cx - half + 1, cy + y, 1, 1))

    def _planets(self):
        rng = self.rng
        s = self.new_layer(H)
        # gigante ad anelli: anello dietro, pianeta, anello davanti
        cx, cy, r = 360, 150, 58
        ring = pygame.Rect(0, 0, int(r * 3.6), int(r * 0.9))
        ring.center = (cx, cy + 4)
        pygame.draw.ellipse(s, C["vi1"], ring, 3)
        pygame.draw.ellipse(s, C["n3"], ring.inflate(-10, -4), 1)
        self._planet(s, cx, cy, r, ("or0", "or1", "rd1", "or1", "rd0", "or1", "rd1", "rd0",
                                    "vi0", "rd0"), "or2")
        # meta' davanti dell'anello: sotto il centro
        clip = s.get_clip()
        s.set_clip(pygame.Rect(ring.x, cy + 4, ring.w, ring.h))
        pygame.draw.ellipse(s, C["vi1"], ring, 3)
        pygame.draw.ellipse(s, C["n3"], ring.inflate(-10, -4), 1)
        s.set_clip(clip)
        # luna del gigante
        self._planet(s, cx + 120, cy - 70, 11, ("n3", "n2", "n3", "n2"), "n3")
        # pianeta ciano lontano
        self._planet(s, 980, 250, 26, ("cy1", "cy0", "bl1", "cy0", "cy1", "bl0"), "cy2")
        # piccolo pianeta magenta
        self._planet(s, 1160, 70, 8, ("mg1", "mg0", "mg1"), "mg2")
        # cometa lontana
        hx, hy = rng.randint(700, 860), rng.randint(40, 90)
        for k in range(26):
            self.fill(s, C["bl1" if k < 8 else "bl0"], (hx + k, hy - k // 4, 1, 1))
        self.fill(s, C["cy1"], (hx - 1, hy, 2, 2))
        return Layer(s, 0, 0.12)

    def _mid_stars(self):
        rng = self.rng
        s = self.new_layer(H)
        self.stars(s, 110, 0, H - 1, ("n3", "bl1", "cy1", "vi1"), crosses=18,
                   cross_colors=("bl1", "cy2"))
        return Layer(s, 0, 0.3)

    def _dust(self):
        rng = self.rng
        s = self.new_layer(H)
        for _ in range(60):
            x, y = rng.randrange(W), rng.randrange(H)
            ln = rng.randint(3, 9)
            self.fill(s, C[rng.choice(("n2", "bl0", "n2", "vi0"))], (x, y, ln, 1))
            self.fill(s, C["n3"], (x + ln - 1, y, 1, 1))
        # detriti scuri
        for _ in range(7):
            x, y = rng.randrange(W), rng.randint(20, H - 20)
            r = rng.randint(3, 6)
            pts = [(x + int(r * math.cos(a) * rng.uniform(0.7, 1.1)),
                    y + int(r * math.sin(a) * rng.uniform(0.7, 1.1)))
                   for a in [k * math.pi / 3 for k in range(6)]]
            self.poly(s, C["n1"], pts)
            self.lines(s, C["n3"], pts[3:6])
        return Layer(s, 0, 1.3)
