"""Bioma Arctic: notte polare con l'aurora.

Layer (dal fondo): cielo e mare gelato opachi con le stelle, aurora a
tende (layer animato a frame, tile 640: le tende ondeggiano e cambiano
luce), banchisa lontana a falesie, iceberg sfaccettati col riflesso
nell'acqua scura, lastre di ghiaccio in primo piano con la neve che cade
(animata).
"""

import math

import pygame

from src.gfx.biomes.base import _BAYER4, H, W, Biome, C, Layer, periodic_noise

HZ = 250           # orizzonte (y schermo)
AURORA_W = 640


class ArcticBiome(Biome):
    name = "arctic"
    title = "AURORA ICE"

    def _layer_plan(self):
        self._widths = {1: AURORA_W}

    def _layers(self):
        return [self._sky(), self._aurora(), self._shelf(), self._bergs(), self._floes()]

    def _sky(self):
        s = pygame.Surface((W, H))
        self.gradient(s, [(0, "n0"), (90, "n1"), (170, "bl0"), (226, "cy0"), (HZ, "bl0")])
        self.gradient(s, [(HZ, "n1"), (300, "n0"), (H, "n0")])
        s.fill(C["cy1"], (0, HZ, W, 1))
        # riflesso dell'aurora e increspature nell'acqua
        rng = self.rng
        for j, d in enumerate((0.3, 0.2, 0.12, 0.06)):
            self.dither(s, (0, HZ + 2 + 6 * j, W, 4), C["gr0"], d)
        for _ in range(140):
            y = rng.randint(HZ + 3, H - 30)
            self.fill(s, C[rng.choice(("bl0", "cy0", "bl0"))], (rng.randrange(W), y,
                                                              rng.randint(3, 10 + (y - HZ) // 6), 1))
        self.stars(s, 210, 0, 200, ("n2", "n3", "n3", "bl1", "cy1"), crosses=14,
                   cross_colors=("n3", "cy1"))
        # stelle che brillano
        for _ in range(26):
            self._light(0, (rng.randrange(W), rng.randint(0, 200), 1, 1),
                        C[rng.choice(("cy1", "n3", "bl2"))], rng.randint(30, 90),
                        rng.randint(6, 20), rng.randrange(90))
        return Layer(s, 0, 0.03, opaque=True)

    def _aurora(self, n=8):
        """Tende verticali a raggi: per colonna una striscia a gradiente
        (base verde accesa, poi ciano e viola che sfumano nel cielo, a
        pattern di Bayer), con tre intensita' scelte da un rumore fitto (i
        raggi) e la base che ondeggia. Le strisce si blittano per colonna:
        ~500 blit per frame."""
        rng = self.rng
        h = 150
        top = 30
        sh = 120  # altezza delle strisce
        tones = (None, "vi0", "cy0", "gr0", "gr1", "gr2")
        # strisce[livello][x % 4]: 1 x sh con colorkey
        strips = []
        for level, gain in enumerate((0.55, 0.78, 1.0)):
            row = []
            for k in range(4):
                col = pygame.Surface((1, sh))
                col.fill((0, 0, 1))
                col.set_colorkey((0, 0, 1))
                for y in range(sh):
                    v = (y / (sh - 1)) ** 2.4 * gain
                    f = v * (len(tones) - 1) + (_BAYER4[y & 3][k] + 0.5) / 16 - 0.5
                    c = tones[max(0, min(len(tones) - 1, int(round(f))))]
                    if c is not None:
                        col.fill(C[c], (0, y, 1, 1))
                row.append(col)
            strips.append(row)
        base = periodic_noise(rng, AURORA_W, [(3, 1.0), (7, 0.5), (16, 0.2)])
        env = periodic_noise(rng, AURORA_W, [(4, 1.0), (9, 0.5)])
        rays = periodic_noise(rng, AURORA_W, [(40, 1.0), (91, 0.7), (160, 0.4)])
        frames = []
        for k in range(n):
            f = self.new_layer(h, AURORA_W)
            a = 2 * math.pi * k / n
            for x in range(AURORA_W):
                # i raggi scorrono lungo la tenda e la tenda respira
                r = rays[(x + k * 3) % AURORA_W] / 2.1 + env[x] * 0.45 + 0.1 * math.sin(a + x / 23)
                if r < -0.25:
                    continue
                level = 2 if r > 0.35 else (1 if r > 0.05 else 0)
                sway = math.sin(a + x * 2 * math.pi / 160) * 5 + math.sin(-2 * a + x * 2 * math.pi / 64) * 2
                bottom = int(h - 16 + base[x] * 12 + sway)
                tall = int(min(sh, 50 + (r + 0.25) * 70))
                f.blit(strips[level][x % 4], (x, bottom - tall), (0, sh - tall, 1, tall))
            frames.append(f)
        return Layer(None, top, 0.05, frames=frames, frame_ticks=9)

    def _shelf(self):
        rng = self.rng
        top = 206
        h = HZ - top + 1
        s = self.new_layer(h)
        hts = self.ridge([(6, 1.0), (17, 0.4), (43, 0.15)], base=26, amp=18, sharp=False)
        # falesie a gradini: quote arrotondate a 3 px
        hts = [max(4, (v // 3) * 3) for v in hts]
        pts = self.fill_profile(s, hts, C["bl0"], step=4)
        self.lines(s, C["cy1"], [(x, y) for x, y in pts])
        # crepacci verticali
        for x in range(0, W, 7):
            if rng.random() < 0.35:
                self.fill(s, C["n1"], (x, hts[x] + 3, 1, h - hts[x] - 5))
        s.fill(C["cy0"], (0, h - 2, W, 2))
        return Layer(s, top, 0.1)

    def _berg(self, s, x, base, w, hgt, rng):
        """Iceberg sfaccettato: sagoma a punte, faccia in luce a sinistra,
        riflesso a pattern sotto la linea d'acqua."""
        # profilo: fianco ripido, pianoro frastagliato, fianco ripido
        n = rng.randint(3, 6)
        pts = [(x, base), (x + rng.randint(2, 6), base - int(hgt * 0.55))]
        for i in range(n):
            px = x + int(w * (0.12 + 0.76 * (i + 0.5) / n)) + rng.randint(-3, 3)
            pts.append((px, base - int(hgt * rng.uniform(0.72, 1.0))))
        pts.append((x + w - rng.randint(2, 6), base - int(hgt * 0.45)))
        pts.append((x + w, base))
        self.poly(s, C["bl0"], pts)
        # facce: in luce la meta' sinistra (fino a un colmo), in ombra l'ultima
        k = max(2, len(pts) // 2)
        kx = pts[k][0]
        # faccia in luce: ghiaccio grigio-azzurro (non un blocco blu saturo),
        # con la luce dell'aurora che la sfiora in alto
        lit = pts[1:k + 1] + [(kx - rng.randint(4, 10), base), (pts[0][0] + 1, base)]
        # (prima tutta cy0, poi n3 abbassata di 3 px: resta un filo sui colmi)
        self.poly(s, C["cy0"], lit)
        self.poly(s, C["n3"], [(px, py + 3) for px, py in lit[:-2]] + lit[-2:])
        j = len(pts) - 2
        self.poly(s, C["n1"], [pts[j - 1], pts[j], pts[j + 1], (pts[j - 1][0] + 4, base)])
        # crepe
        for _ in range(rng.randint(1, 3)):
            cx = rng.randint(x + 6, x + w - 6)
            cy = base - rng.randint(4, max(5, hgt // 2))
            self.lines(s, C["cy0"], [(cx, cy), (cx + rng.randint(-4, 4), cy + 5),
                                     (cx + rng.randint(-3, 3), min(base - 1, cy + 11))])
        self.lines(s, C["cy1"], pts[1:-1])
        # riflesso
        for j, d in enumerate((0.38, 0.25, 0.12)):
            self.dither(s, (x + 2, base + 1 + 3 * j, w - 4, 3), C["bl0"], d)
        self.fill(s, C["cy0"], (x - 3, base, w + 6, 1))

    def _bergs(self):
        rng = self.rng
        top = 170
        h = 140
        s = self.new_layer(h)
        x = rng.randint(0, 100)
        while x < W:
            w = rng.randint(40, 120)
            base = rng.randint(h - 70, h - 14)
            self._berg(s, x, base, w, rng.randint(26, 70), rng)
            x += w + rng.randint(80, 260)
        return Layer(s, top, 0.26)

    def _floes(self):
        rng = self.rng
        top = 314
        h = H - top
        s = self.new_layer(h)
        x = rng.randint(0, 40)
        while x < W:
            fw = rng.randint(50, 160)
            fh = rng.randint(6, 16)
            y = h - fh
            pts = [(x, h), (x + 4, y + 2), (x + fw // 3, y), (x + fw - 6, y + 1), (x + fw, h)]
            self.poly(s, C["n2"], pts)
            self.fill(s, C["bl0"], (x + 3, y + 4, fw - 6, fh - 4))
            self.lines(s, C["cy1"], pts[1:4])
            # cumuli di neve
            for _ in range(rng.randint(1, 3)):
                sx = x + rng.randint(6, max(7, fw - 12))
                self.fill(s, C["n3"], (sx, y - 1, rng.randint(4, 9), 1))
            x += fw + rng.randint(60, 200)
        # neve che cade: fiocchi da 1 px, lenti, su tutta l'altezza dello schermo
        for _ in range(46):
            p = self.patch(1, 1) if rng.random() < 0.7 else self.patch(2, 1)
            p.fill(C[rng.choice(("n3", "n3", "bl1", "cy1"))])
            self._drift(4, p, rng.randrange(W), rng.randrange(H), -rng.uniform(0.1, 0.4),
                        rng.uniform(0.15, 0.45), rng.uniform(2, 5), rng.randint(80, 200),
                        rng.randrange(200), H)
        return Layer(s, top, 0.85)

    def _draw_anim(self, target, i, xoff, y, tick, tw, lw):
        # la neve del layer 4 occupa tutto lo schermo: si disegna da y = 0
        super()._draw_anim(target, i, xoff, 0 if i == 4 else y, tick, tw, lw)
