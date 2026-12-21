"""Bioma Jungle: foresta notturna bioluminescente.

Layer (dal fondo): cielo verde-teal con luna pallida e nebbia, chiome
lontane a grappoli con banchi di nebbia, alberi medi (chiome a grappoli
col bordo in luce) con liane, funghi luminosi sui tronchi (alcuni pulsano),
lucciole e spore che salgono fluttuando (animate), felci e foglie giganti
con le venature accese e funghi sul terreno, liane e radici in primo piano.
"""

import math

import pygame

from src.gfx.biomes.base import H, W, Biome, C, Layer


class JungleBiome(Biome):
    name = "jungle"
    title = "GLOWING JUNGLE"

    def _layers(self):
        return [self._sky(), self._far(), self._mid(), self._near(), self._front()]

    def _sky(self):
        s = pygame.Surface((W, H))
        self.gradient(s, [(0, "n0"), (80, "n1"), (170, "cy0"), (250, "n1"), (H, "n0")])
        self.stars(s, 70, 0, 130, ("n2", "n3", "cy1", "gr1"))
        cx, cy, r = 300, 62, 13
        self.halo(s, cx, cy, r, C["cy0"], rings=((30, 0.15), (18, 0.28), (8, 0.42)))
        self.circle(s, C["n3"], (cx, cy), r)
        self.disc_dither(s, cx - 4, cy - 3, r - 4, C["cy1"], 0.5)
        # banchi di nebbia
        rng = self.rng
        for _ in range(9):
            w = rng.randint(140, 280)
            self.ellipse_dither(s, rng.randrange(W), rng.randint(150, 230), w / 2,
                                rng.randint(8, 14), C["cy0"], 0.3)
        return Layer(s, 0, 0.03, opaque=True)

    def _canopy(self, s, blobs, body, rim, leaf=None, dots=None, light=(1, 2)):
        """Chioma a grappoli di cerchi: prima tutti i cerchi nel colore del
        bordo, poi i corpi spostati di `light` (luce dall'alto a sinistra),
        cosi' resta acceso solo un filo a mezzaluna sul contorno esterno del
        grappolo; poi ciuffi di foglie a pattern e puntini bioluminescenti."""
        rng = self.rng
        lx, ly = light
        for x, y, r in blobs:
            self.circle(s, rim, (x, y), r)
        for x, y, r in blobs:
            self.circle(s, body, (x + lx, y + ly), r)
        if leaf is not None:
            for x, y, r in blobs:
                if r >= 13:
                    self.disc_dither(s, x - r // 4, y - r // 3, r * 0.5, leaf, 0.25)
        if dots:
            for x, y, r in blobs:
                for _ in range(rng.randint(0, 2)):
                    a = rng.uniform(0, 6.28)
                    d = rng.uniform(0, r - 2)
                    self.fill(s, C[rng.choice(dots)],
                              (int(x + d * math.cos(a)), int(y + d * math.sin(a)), 1, 1))

    def _cluster(self, cx, cy, spread, n, rmin, rmax):
        """Cerchi di un grappolo attorno a (cx, cy): i piu' grandi al centro."""
        rng = self.rng
        out = []
        for k in range(n):
            f = 1.0 - k / max(1, n)
            out.append((cx + int(rng.uniform(-spread, spread) * (1.1 - f)),
                        cy + int(rng.uniform(-spread * 0.35, spread * 0.3)),
                        int(rmin + (rmax - rmin) * f * rng.uniform(0.75, 1.0))))
        # nessun cerchio oltre il bordo alto del layer (sagoma tagliata piatta)
        return [(x, max(y, r + 1), r) for x, y, r in out]

    def _far(self):
        rng = self.rng
        top = 150
        s = self.new_layer(H - top)
        hts = self.ridge([(6, 1.0), (15, 0.5), (33, 0.25)], base=60, amp=26, sharp=False)
        blobs = []
        x = rng.randrange(30)
        while x < W:
            blobs += self._cluster(x, hts[x % W] + 4, rng.randint(10, 22), rng.randint(3, 5), 6, 15)
            x += rng.randint(18, 40)
        self._canopy(s, blobs, C["n1"], C["cy0"], leaf=C["gr0"], dots=("cy1", "gr1"))
        self.fill_profile(s, [h + 10 for h in hts], C["n1"])
        # banchi di nebbia teal tra i tronchi lontani (macchie, non una fascia)
        for _ in range(12):
            self.ellipse_dither(s, rng.randrange(W), rng.randint(78, 120),
                                rng.randint(40, 100), rng.randint(6, 12), C["cy0"],
                                rng.choice((0.12, 0.19, 0.25)))
        return Layer(s, top, 0.08)

    def _glow(self, core, ring):
        """Patch 7x7 di una luce bioluminescente (alone a croce)."""
        p = self.patch(7, 7)
        p.fill(C[ring], (2, 1, 3, 5))
        p.fill(C[ring], (1, 2, 5, 3))
        p.fill(C[core], (3, 2, 1, 3))
        p.fill(C[core], (2, 3, 3, 1))
        return p

    def _mid(self):
        rng = self.rng
        top = 72      # le chiome piu' alte non vanno tagliate dal bordo del layer
        h = H - top
        s = self.new_layer(h)
        # sottobosco
        under = self.ridge([(9, 1.0), (23, 0.4)], base=242, amp=14, sharp=False)
        x = rng.randint(0, 40)
        trunks = []
        while x < W:
            tw = rng.randint(6, 13)
            trunks.append((x, tw))
            x += rng.randint(50, 120)
        for x, tw in trunks:
            self.fill(s, C["n1"], (x, 40, tw, h - 40))
            self.fill(s, C["gr0"], (x, 50, 1, h - 50))
            # radici a contrafforte
            self.poly(s, C["n1"], [(x - 8, h), (x, h - 30), (x + tw, h - 30), (x + tw + 8, h)])
        # chiome: un grappolo grande su ogni tronco e grappoli piccoli tra i
        # tronchi, a quote diverse (non una fila di ombrelli)
        blobs = []
        for i, (x, tw) in enumerate(trunks):
            blobs += self._cluster(x + tw // 2, rng.randint(36, 54), rng.randint(26, 40),
                                   rng.randint(6, 9), 8, 22)
            nx = trunks[(i + 1) % len(trunks)][0] + (W if i + 1 == len(trunks) else 0)
            if nx - x > 80:
                blobs += self._cluster((x + nx) // 2, rng.randint(22, 34), rng.randint(14, 22),
                                       rng.randint(3, 5), 6, 13)
        self._canopy(s, blobs, C["n1"], C["gr1"], leaf=C["gr0"],
                     dots=("cy1", "gr1", "cy2", "mg1"))
        self.fill_profile(s, under, C["n1"])
        self.lines(s, C["gr0"], [(x, under[x]) for x in range(0, W + 1, 4) if x < W] + [(W, under[0])])
        # liane
        for _ in range(26):
            vx = rng.randrange(W)
            ln = rng.randint(30, 110)
            ph = rng.uniform(0, 6.28)
            pts = [(vx + int(3 * math.sin(ph + yy / 11)), 44 + yy) for yy in range(0, ln, 3)]
            self.lines(s, C["gr0"], pts)
            self.fill(s, C["gr1"], (pts[-1][0], pts[-1][1], 1, 2))
        # funghi a mensola sui tronchi: alcuni pulsano
        for x, tw in trunks:
            for _ in range(rng.randint(0, 3)):
                fy = rng.randint(80, h - 50)
                side = rng.choice((-1, 1))
                fx = x - 3 if side < 0 else x + tw
                col = rng.choice(("cy", "cy", "gr", "mg"))
                self.fill(s, C[f"{col}1"], (fx, fy, 3, 1))
                self.fill(s, C[f"{col}0"], (fx, fy + 1, 3, 1))
                if rng.random() < 0.5:
                    self._blink(2, self._glow(f"{col}2", f"{col}0"), fx - 2, fy - 3,
                                rng.randint(90, 200), rng.randint(40, 90), rng.randrange(200))
        # spore che salgono
        for _ in range(48):
            p = self.patch(2, 2)
            c = rng.choice(("gr1", "cy1", "gr1", "cy2"))
            p.fill(C[c], (0, 0, 1, 1)) if rng.random() < 0.5 else p.fill(C[c], (0, 0, 2, 1))
            self._drift(2, p, rng.randrange(W), rng.randrange(h), rng.uniform(-0.15, 0.15),
                        -rng.uniform(0.08, 0.3), rng.uniform(2, 6), rng.randint(90, 240),
                        rng.randrange(240), h)
        # lucciole: punti che si accendono a intermittenza sotto le chiome
        for _ in range(34):
            self._light(2, (rng.randrange(W), rng.randint(70, h - 40), 1, 1),
                        C[rng.choice(("gr2", "ye2", "gr2", "cy2"))], rng.randint(70, 180),
                        rng.randint(14, 40), rng.randrange(180))
        return Layer(s, top, 0.2)

    def _leaf(self, s, x, y, length, angle, width, body, vein):
        """Foglia lanceolata: poligono lungo una direzione, nervatura accesa."""
        ca, sa = math.cos(angle), math.sin(angle)
        left, right, mid = [], [], []
        steps = 8
        for i in range(steps + 1):
            t = i / steps
            px, py = x + ca * length * t, y + sa * length * t
            wdt = width * math.sin(math.pi * t) ** 0.8
            left.append((px - sa * wdt, py + ca * wdt))
            right.append((px + sa * wdt, py - ca * wdt))
            mid.append((int(px), int(py)))
        self.poly(s, body, [(int(a), int(b)) for a, b in left + right[::-1]])
        if vein:
            self.lines(s, vein, mid[:-1])

    def _near(self):
        rng = self.rng
        top = 236
        h = H - top
        s = self.new_layer(h)
        ground = self.ridge([(7, 1.0), (19, 0.5)], base=104, amp=10, sharp=False)
        x = rng.randint(0, 30)
        while x < W:
            # cespo di felci: foglie a ventaglio da un punto alla base
            bx, by = x, ground[x % W] + 2
            for _ in range(rng.randint(4, 7)):
                ang = -math.pi / 2 + rng.uniform(-1.2, 1.2)
                vein = C["gr1"] if rng.random() < 0.6 else (C["cy1"] if rng.random() < 0.5 else None)
                self._leaf(s, bx, by, rng.randint(24, 62), ang, rng.uniform(4, 8), C["n0"], vein)
            x += rng.randint(50, 130)
        self.fill_profile(s, ground, C["n0"])
        # funghi luminosi sul terreno, a gruppi
        for _ in range(14):
            gx = rng.randrange(W)
            col = rng.choice(("cy", "mg", "gr", "cy"))
            for k in range(rng.randint(1, 3)):
                mx = gx + k * rng.randint(5, 8)
                my = ground[mx % W] - 1
                sh = rng.randint(3, 7)
                cw = rng.choice((5, 7))
                self.fill(s, C["n2"], (mx, my - sh, 1, sh + 1))
                self.fill(s, C[f"{col}1"], (mx - cw // 2, my - sh - 2, cw, 2))
                self.fill(s, C[f"{col}2"], (mx - cw // 2 + 1, my - sh - 3, cw - 2, 1))
                self.fill(s, C[f"{col}0"], (mx - cw // 2, my - sh, cw, 1))
                if k == 0:
                    self._blink(3, self._glow(f"{col}2", f"{col}0"), mx - 3, my - sh - 6,
                                rng.randint(120, 260), rng.randint(60, 120), rng.randrange(260))
        return Layer(s, top, 0.42)

    def _front(self):
        rng = self.rng
        s = self.new_layer(H)
        # liane che pendono dall'alto (corte: non coprono il campo di gioco)
        x = rng.randint(0, 40)
        while x < W:
            ln = rng.randint(10, 36)
            ph = rng.uniform(0, 6.28)
            pts = [(x + int(2 * math.sin(ph + yy / 7)), yy) for yy in range(0, ln, 2)]
            self.lines(s, C["n0"], pts)
            for k in range(2, len(pts), 3):
                px, py = pts[k]
                self.fill(s, C["n0"], (px - 2, py, 2, 2) if k % 2 else (px + 1, py, 2, 2))
                self.fill(s, C["gr0"], (px - 2, py, 1, 1) if k % 2 else (px + 2, py, 1, 1))
            x += rng.choice((6, 9, 14, 60, 120, 180))
        # radici e felci basse sul fondo
        ground = self.ridge([(13, 1.0), (31, 0.5)], base=H - 6, amp=6, sharp=False)
        x = rng.randint(0, 50)
        while x < W:
            for _ in range(rng.randint(3, 5)):
                ang = -math.pi / 2 + rng.uniform(-1.3, 1.3)
                self._leaf(s, x, H + 2, rng.randint(16, 34), ang, rng.uniform(3, 6), C["n0"],
                           C["gr0"] if rng.random() < 0.5 else None)
            x += rng.randint(90, 220)
        self.fill_profile(s, ground, C["n0"])
        return Layer(s, 0, 1.0)
