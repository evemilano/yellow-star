"""Bioma City neon: 5 layer a scorrimento, tile seamless larga 1280.

Layer (dal fondo): cielo con sole synthwave e stelle (opaco), skyline
lontano, skyline medio con finestre e cartelloni, palazzi vicini con insegne
verticali, sopraelevata in primo piano con lampioni. Usa solo la meta' scura
della palette (`palette.BACKGROUND`): i toni emissivi restano al primo piano.

Regole di costruzione (come i biomi di src/parallax.py, che puo' costruirlo
in un thread):
- solo il proprio `random.Random(seed)`, mai il `random` globale;
- nessuna `convert()` in `build()`: la fa `prepare()` nel thread principale;
- sfumature e aloni con dithering a pattern (matrice di Bayer 4x4 in strisce
  precalcolate e blit con clip), mai cicli per pixel sulla surface;
- ogni elemento che supera il bordo destro e' ridisegnato a x - 1280, cosi'
  la tile si ripete senza giunture.

I layer oltre il cielo sono ritagliati alla fascia verticale che occupano e
usano il colorkey (blit veloci, niente alpha per pixel: lo spike display ha
misurato ~2.2 ms per 10 layer alpha a tutto schermo).

Elementi animati, economici e deterministici (stato in funzione del tick,
surface preparate in `build()`, nessuna allocazione in `draw()`):
- insegne: cotte spente nel layer; la versione accesa con l'alone e' una
  piccola surface a parte disegnata sopra quando e' accesa (fisse, a
  intermittenza o che sfarfallano);
- finestre che si accendono e si spengono con periodi lunghi (strato medio
  e vicino);
- auto volanti sullo strato medio, davanti allo skyline e dietro i palazzi
  vicini, con fari, fanali e una scia corta.
"""

import math
import random

import pygame

from src import palette as pal

W = 1280
H = 360
KEY = (255, 0, 255)  # colorkey: fuori palette per costruzione

C = pal.COLORS

_BAYER4 = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


class _Patterns:
    """Strisce 1280x4 col pattern di Bayer per (colore, livello 0-16)."""

    def __init__(self):
        self._tiles = {}
        self._strips = {}

    def strip(self, rgb, level):
        k = (rgb, level)
        s = self._strips.get(k)
        if s is None:
            tile = pygame.Surface((4, 4))
            tile.fill(KEY)
            for y in range(4):
                for x in range(4):
                    if _BAYER4[y][x] < level:
                        tile.set_at((x, y), rgb)
            s = pygame.Surface((W, 4))
            for x in range(0, W, 4):
                s.blit(tile, (x, 0))
            s.set_colorkey(KEY)
            self._strips[k] = s
        return s

    def fill(self, surf, rect, rgb, density):
        """Riempie `rect` di `rgb` con densita' 0..1 (pattern allineato a 4 px)."""
        level = max(0, min(16, int(round(density * 16))))
        if level == 0:
            return
        rect = pygame.Rect(rect)
        if level == 16:
            surf.fill(rgb, rect)
            return
        s = self.strip(rgb, level)
        old = surf.get_clip()
        surf.set_clip(rect.clip(old))
        y0 = rect.top - rect.top % 4
        for y in range(y0, rect.bottom, 4):
            surf.blit(s, (0, y))
        surf.set_clip(old)


def _keyed(surf):
    """Copia convertita con colorkey (blit veloci) di una surface animata."""
    out = surf.convert()
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def _wrapped(rect):
    """Il rect e, se sborda a destra, la sua copia a x - W."""
    r = pygame.Rect(rect)
    out = [r]
    if r.right > W:
        out.append(r.move(-W, 0))
    if r.left < 0:
        out.append(r.move(W, 0))
    return out


class Layer:
    __slots__ = ("surface", "y", "speed", "opaque")

    def __init__(self, surface, y, speed, opaque=False):
        self.surface = surface
        self.y = y
        self.speed = speed
        self.opaque = opaque


class CityBiome:
    name = "city"

    def __init__(self, seed=0):
        self.seed = seed
        self.rng = random.Random(seed)
        self.pat = _Patterns()
        self.layers = []
        # elementi animati per layer (indice del layer -> lista)
        self.signs = {2: [], 3: []}
        self.windows = {2: [], 3: []}
        self.cars = []
        self._tick = 0

    # ------------------------------------------------------------------
    # Primitive con wrap
    # ------------------------------------------------------------------
    def _fill(self, surf, rgb, rect):
        for r in _wrapped(rect):
            surf.fill(rgb, r)

    def _dither(self, surf, rect, rgb, density):
        for r in _wrapped(rect):
            self.pat.fill(surf, r, rgb, density)

    def _halo(self, surf, rect, rgb_far, rgb_near, steps=3, spread=2):
        """Alone rettangolare a dithering: densita' crescente verso il centro."""
        r = pygame.Rect(rect)
        for i in range(steps, 0, -1):
            d = 0.12 + 0.5 * (steps - i) / steps
            self._dither(surf, r.inflate(i * spread * 2, i * spread * 2),
                         rgb_far if i > 1 else rgb_near, d)

    def _new_layer(self, height):
        s = pygame.Surface((W, height))
        s.fill(KEY)
        s.set_colorkey(KEY)
        return s

    # ------------------------------------------------------------------
    # Layer
    # ------------------------------------------------------------------
    def _sky(self):
        rng = self.rng
        s = pygame.Surface((W, H))
        # gradiente verticale a bande con transizioni a pattern
        stops = [(0, "n0"), (70, "n1"), (140, "bl0"), (200, "vi0"), (250, "mg0"), (292, "mg1"),
                 (330, "vi0"), (H, "n1")]
        for (y0, c0), (y1, c1) in zip(stops, stops[1:]):
            s.fill(C[c0], (0, y0, W, y1 - y0))
            # 4 righe per livello: densita' che sale da c0 a c1 (l'ultimo
            # gruppo puo' essere piu' corto: nessuna riga resta senza pattern)
            n = max(1, -(-(y1 - y0) // 4))
            for k in range(n):
                y = y0 + k * 4
                self.pat.fill(s, (0, y, W, min(4, y1 - y)), C[c1], (k + 0.5) / n)
        # nuvole lontane: banchi a lente fatti di ellissi annidate (piu' dense
        # al centro), righe da 4 px allineate al pattern: niente linee dritte
        # isolate (il banding a righe singole del vertical slice A1)
        for _ in range(7):
            w = rng.randint(110, 230)
            x = rng.randrange(W)
            y = rng.randint(70, 190)
            hh = rng.randint(18, 32)
            for frac, dens in ((1.0, 0.1), (0.7, 0.19), (0.42, 0.3)):
                ry = hh * frac / 2
                rx = w * frac / 2
                cx = x + w / 2 + rng.randint(-10, 10)
                cy = y + hh / 2
                yy = int(cy - ry) - int(cy - ry) % 4
                while yy < cy + ry:
                    k = (yy + 2 - cy) / max(1.0, ry)
                    half = rx * math.sqrt(max(0.0, 1 - k * k))
                    if half > 3:
                        self._dither(s, (int(cx - half), yy, int(2 * half), 4), C["vi1"], dens)
                    yy += 4
        # stelle
        for _ in range(170):
            x, y = rng.randrange(W), rng.randint(0, 210)
            c = rng.choice(("n2", "n3", "n3", "bl1", "vi1", "cy1"))
            s.fill(C[c], (x, y, 1, 1))
        for _ in range(14):
            x, y = rng.randrange(4, W - 4), rng.randint(6, 170)
            s.fill(C["n3"], (x - 1, y, 3, 1))
            s.fill(C["n3"], (x, y - 1, 1, 3))
            s.fill(C["bl2"], (x, y, 1, 1))
        # sole synthwave: disco a fasce calde con tagli orizzontali in basso
        cx, cy, r = 880, 236, 74
        sun = pygame.Surface((2 * r + 2, 2 * r + 2))
        sun.fill(KEY)
        sun.set_colorkey(KEY)
        bands = [("or2", 0.0), ("rd2", 0.32), ("mg2", 0.62), ("mg1", 0.86)]
        for yy in range(2 * r + 2):
            t = yy / (2 * r)
            idx = max(i for i, (_, t0) in enumerate(bands) if t >= t0 or i == 0)
            half = math.sqrt(max(0.0, r * r - (yy - r) ** 2))
            row = pygame.Rect(int(r + 1 - half), yy, int(2 * half), 1)
            sun.fill(C[bands[idx][0]], row)
            # transizione a pattern verso la fascia successiva
            if idx + 1 < len(bands):
                t1 = bands[idx + 1][1]
                if t1 - t < 0.08:
                    self.pat.fill(sun, row, C[bands[idx + 1][0]], 1 - (t1 - t) / 0.08)
        # tagli orizzontali nella meta' bassa, sempre piu' spessi: trasparenti,
        # lasciano vedere il cielo dietro il disco
        y, th = r + 4, 1
        while y < 2 * r:
            sun.fill(KEY, (0, y, 2 * r + 2, th))
            y += 7 + th
            th += 1
        # alone del sole nel cielo (dietro), poi il disco
        for i, dens in ((26, 0.12), (16, 0.25), (8, 0.38)):
            for yy in range(-r - i, r + i, 4):
                half = math.sqrt(max(0.0, (r + i) ** 2 - yy * yy))
                self.pat.fill(s, (int(cx - half), cy + yy, int(2 * half), 4), C["mg1"], dens)
        s.blit(sun, (cx - r - 1, cy - r - 1))
        return Layer(s, 0, 0.04, opaque=True)

    def _far_skyline(self):
        rng = self.rng
        top, h = 150, 190
        s = self._new_layer(h)
        x = 0
        while x < W:
            bw = rng.randint(18, 54)
            bh = rng.randint(40, 150)
            r = pygame.Rect(x, h - bh, bw, bh)
            self._fill(s, C["vi0"], r)
            self._fill(s, C["vi1"], (r.x, r.y, bw, 1))
            # punta o antenna
            k = rng.random()
            if k < 0.25:
                pts = [(r.x + 3, r.y), (r.centerx, r.y - rng.randint(10, 26)), (r.right - 3, r.y)]
                for dx in (0, -W):
                    pygame.draw.polygon(s, C["vi0"], [(px + dx, py) for px, py in pts])
            elif k < 0.55:
                ax = r.x + rng.randint(3, bw - 3)
                ah = rng.randint(8, 22)
                self._fill(s, C["vi1"], (ax, r.y - ah, 1, ah))
                self._fill(s, C["rd2"], (ax, r.y - ah - 1, 1, 1))
            # finestre rade
            for wy in range(r.y + 4, h - 4, 5):
                for wx in range(r.x + 2, r.right - 2, 4):
                    if rng.random() < 0.10:
                        self._fill(s, C[rng.choice(("vi1", "bl1", "mg1"))], (wx, wy, 1, 2))
            x += bw + rng.randint(-6, 4)
        # foschia alla base
        for j, dens in enumerate((0.12, 0.25, 0.38)):
            self._dither(s, (0, h - 40 + j * 12, W, 12), C["mg0"], dens)
        return Layer(s, top, 0.12)

    def _mid_skyline(self):
        rng = self.rng
        top, h = 120, 220
        s = self._new_layer(h)
        x = rng.randint(0, 30)
        signs = []
        while x < W:
            bw = rng.randint(26, 70)
            bh = rng.randint(70, 175)
            r = pygame.Rect(x, h - bh, bw, bh)
            body = rng.choice(("n1", "bl0", "n1"))
            self._fill(s, C[body], r)
            self._fill(s, C["n2"], (r.x, r.y, 1, bh))       # bordo illuminato
            self._fill(s, C["n2"], (r.x, r.y, bw, 1))
            # coronamento
            if rng.random() < 0.5:
                cw = bw - rng.randint(6, 14)
                self._fill(s, C[body], (r.x + (bw - cw) // 2, r.y - 4, cw, 4))
                self._fill(s, C["n2"], (r.x + (bw - cw) // 2, r.y - 4, cw, 1))
            # griglia di finestre: a colonne accese/spente per piano
            lit = rng.choice(("cy1", "mg1", "ye1", "bl1"))
            for wy in range(r.y + 5, h - 6, 6):
                floor_on = rng.random() < 0.6
                for wx in range(r.x + 3, r.right - 3, 5):
                    p = 0.55 if floor_on else 0.08
                    if rng.random() < p:
                        c = lit if rng.random() < 0.85 else rng.choice(("cy2", "ye2", "n3"))
                        self._fill(s, C[c], (wx, wy, 2, 3))
                    elif rng.random() < 0.05:
                        # finestra che si accende e si spegne
                        self.windows[2].append(self._window((wx, wy, 2, 3), lit))
            # cartellone sul tetto
            if bw > 40 and rng.random() < 0.45:
                sw, sh = rng.randint(22, bw - 8), rng.randint(8, 12)
                sr = pygame.Rect(r.x + (bw - sw) // 2, r.y - sh - 8, sw, sh)
                signs.append((sr, rng.choice(("mg", "cy", "or", "vi"))))
                self._fill(s, C["n1"], (sr.x + 3, sr.bottom, 1, 8))
                self._fill(s, C["n1"], (sr.right - 4, sr.bottom, 1, 8))
            x += bw + rng.randint(2, 14)
        for sr, ramp in signs:
            self._sign_off(s, sr, ramp)
            patch, pos = self._sign_patch(sr, ramp, vertical=False)
            self.signs[2].append(self._anim_sign(patch, pos))
        return Layer(s, top, 0.25)

    def _near(self):
        rng = self.rng
        top, h = 196, 150
        s = self._new_layer(h)
        x = rng.randint(0, 40)
        while x < W:
            bw = rng.randint(48, 96)
            bh = rng.randint(50, 128)
            r = pygame.Rect(x, h - bh, bw, bh)
            self._fill(s, C["n1"], r)
            self._fill(s, C["n2"], (r.x + 1, r.y + 1, bw - 2, bh - 1))
            self._fill(s, C["n3"], (r.x, r.y, bw, 1))
            self._fill(s, C["n3"], (r.x, r.y, 1, bh))
            # ombra a pattern sul lato destro
            self._dither(s, (r.right - 10, r.y + 1, 10, bh), C["n1"], 0.5)
            # fasce di finestre continue
            band = rng.choice(("cy", "mg", "ye", "bl"))
            for wy in range(r.y + 6, h - 8, 9):
                if rng.random() < 0.65:
                    self._fill(s, C[f"{band}1"], (r.x + 4, wy, bw - 12, 3))
                    # finestre piu' accese dentro la fascia
                    for wx in range(r.x + 5, r.right - 9, 6):
                        if rng.random() < 0.3:
                            self._fill(s, C[f"{band}2"], (wx, wy + 1, 3, 1))
                else:
                    self._fill(s, C["n1"], (r.x + 4, wy, bw - 12, 3))
                    # in un piano spento qualcuno accende la luce ogni tanto
                    for wx in range(r.x + 5, r.right - 12, 8):
                        if rng.random() < 0.12:
                            self.windows[3].append(self._window((wx, wy, 5, 3), f"{band}1"))
            # dettagli sul tetto: condizionatori e antenne
            for _ in range(rng.randint(1, 3)):
                ux = r.x + rng.randint(4, bw - 12)
                self._fill(s, C["n2"], (ux, r.y - 4, 8, 4))
                self._fill(s, C["n3"], (ux, r.y - 4, 8, 1))
            if rng.random() < 0.5:
                ax = r.x + rng.randint(6, bw - 6)
                self._fill(s, C["n2"], (ax, r.y - 18, 1, 18))
                self._fill(s, C["rd2"], (ax - 1, r.y - 19, 3, 1))
            # insegna verticale sul fianco
            if rng.random() < 0.7:
                ramp = rng.choice(("mg", "cy", "or", "rd"))
                sh = rng.randint(28, min(56, bh - 10))
                sr = pygame.Rect(r.x + rng.choice((2, bw - 12)), r.y + rng.randint(6, 14), 9, sh)
                self._sign_off(s, sr, ramp)
                patch, pos = self._sign_patch(sr, ramp, vertical=True)
                self.signs[3].append(self._anim_sign(patch, pos))
            x += bw + rng.randint(30, 90)
        return Layer(s, top, 0.5)

    def _highway(self):
        rng = self.rng
        top, h = 300, 60
        s = self._new_layer(h)
        deck = 22  # quota del piano stradale nel layer
        # piloni ogni 160 px
        for px in range(40, W, 160):
            self._fill(s, C["n1"], (px, deck + 8, 14, h - deck - 8))
            self._fill(s, C["n2"], (px, deck + 8, 2, h - deck - 8))
            self._dither(s, (px + 9, deck + 8, 5, h - deck - 8), C["n0"], 0.5)
        # impalcato
        self._fill(s, C["n2"], (0, deck, W, 8))
        self._fill(s, C["n3"], (0, deck, W, 1))
        self._fill(s, C["n1"], (0, deck + 6, W, 2))
        self._dither(s, (0, deck + 8, W, 4), C["n1"], 0.5)
        # guardrail
        self._fill(s, C["n3"], (0, deck - 4, W, 1))
        for gx in range(0, W, 8):
            self._fill(s, C["n2"], (gx, deck - 3, 1, 3))
        # segnaletica a terra
        for gx in range(0, W, 32):
            self._fill(s, C["ye1"], (gx, deck + 3, 12, 1))
        # lampioni ogni 80 px: alone a pattern attorno alla testa e pozza di
        # luce sul guardrail
        for lx in range(20, W, 80):
            self._halo(s, pygame.Rect(lx + 3, 1, 5, 2), C["cy0"], C["cy1"], steps=2, spread=2)
            self._fill(s, C["n3"], (lx, 1, 1, deck - 5))
            self._fill(s, C["n1"], (lx + 1, 2, 1, deck - 6))
            self._fill(s, C["n3"], (lx, 1, 7, 1))
            self._fill(s, C["cy2"], (lx + 4, 2, 4, 1))
            self._dither(s, (lx - 6, deck - 5, 22, 2), C["cy1"], 0.5)
        # luci delle auto (scie corte)
        for _ in range(26):
            cx = rng.randrange(W)
            col = rng.choice(("rd2", "or2", "ye2", "n3"))
            self._fill(s, C[col], (cx, deck + 1, rng.randint(3, 7), 1))
        return Layer(s, top, 1.0)

    # ------------------------------------------------------------------
    # Elementi animati (frame precalcolati, stato in funzione del tick)
    # ------------------------------------------------------------------
    def _window(self, rect, color):
        """Finestra che si accende e si spegne: (x, y, w, h, rgb, periodo, fase)."""
        rng = self.rng
        x, y, w, h = rect
        return (x % W, y, w, h, C[color], rng.randint(180, 720), rng.randrange(720))

    def _sign_off(self, surf, sr, ramp):
        """Insegna spenta, cotta nel layer: cassonetto scuro e tubi spenti
        (tono 1 sul bordo, tono 0 dentro)."""
        self._fill(surf, C["n0"], sr)
        self._dither(surf, sr.inflate(-4, -4), C[f"{ramp}0"], 0.5)
        for r in ((sr.x, sr.y, sr.w, 1), (sr.x, sr.bottom - 1, sr.w, 1),
                  (sr.x, sr.y, 1, sr.h), (sr.right - 1, sr.y, 1, sr.h)):
            self._fill(surf, C[f"{ramp}1"], r)

    def _sign_patch(self, sr, ramp, vertical):
        """Insegna accesa con l'alone, in una surface a parte (colorkey).

        Ritorna (surface, posizione nel layer). Disegnata sopra l'insegna
        spenta quando e' accesa: alone, cornice tono 2, scritta.
        """
        rng = self.rng
        pad = 6
        patch = pygame.Surface((sr.w + 2 * pad, sr.h + 2 * pad))
        patch.fill(KEY)
        patch.set_colorkey(KEY)
        loc = pygame.Rect(pad, pad, sr.w, sr.h)
        for i in range(3, 0, -1):
            d = 0.12 + 0.5 * (3 - i) / 3
            self.pat.fill(patch, loc.inflate(i * 4, i * 4), C[f"{ramp}0" if i > 1 else f"{ramp}1"], d)
        patch.fill(C["n0"], loc)
        edge = C[f"{ramp}2"]
        for r in ((loc.x, loc.y, loc.w, 1), (loc.x, loc.bottom - 1, loc.w, 1),
                  (loc.x, loc.y, 1, loc.h), (loc.right - 1, loc.y, 1, loc.h)):
            patch.fill(edge, r)
        if vertical:
            # glifi 5x5 impilati
            for gy in range(loc.y + 3, loc.bottom - 6, 7):
                for px in range(5):
                    for py in range(5):
                        if rng.random() < 0.45:
                            patch.fill(edge, (loc.x + 2 + px, gy + py, 1, 1))
        else:
            # "scritta": blocchetti di 2-4 px
            gx = loc.x + 3
            while gx < loc.right - 4:
                gw = rng.randint(2, 4)
                for gy in range(loc.y + 3, loc.bottom - 3):
                    if rng.random() < 0.7:
                        patch.fill(C[f"{ramp}1"], (gx, gy, gw, 1))
                gx += gw + 2
        return patch, ((sr.x - pad) % W, sr.y - pad)

    def _anim_sign(self, patch, pos):
        """Comportamento dell'insegna: fissa, a intermittenza o che sfarfalla."""
        rng = self.rng
        k = rng.random()
        if k < 0.4:
            mode, period, duty = 0, 1, 1
        elif k < 0.75:
            mode, period = 1, rng.randint(50, 140)
            duty = int(period * rng.uniform(0.55, 0.8))
        else:
            mode, period, duty = 2, rng.randint(150, 400), 0
        return (patch, pos[0], pos[1], patch.get_width(), mode, period, duty,
                rng.randrange(400))

    def _build_cars(self):
        """Auto volanti sullo strato medio: 3 sagome per verso, 10 auto."""
        rng = self.rng
        shapes = []
        for body, light in (("n2", "ye2"), ("bl0", "cy2"), ("n1", "ye2")):
            s = pygame.Surface((11, 3))
            s.fill(KEY)
            s.set_colorkey(KEY)
            s.fill(C["n3"], (6, 0, 3, 1))           # tettuccio
            s.fill(C[body], (5, 1, 5, 1))
            s.fill(C["n1"], (6, 2, 3, 1))
            s.fill(C["rd2"], (4, 1, 1, 1))          # fanale posteriore
            s.fill(C[light], (10, 1, 1, 1))         # faro
            for x, c in ((0, "rd0"), (2, "rd0"), (3, "rd1")):
                s.fill(C[c], (x, 1, 1, 1))          # scia
            shapes.append((s, pygame.transform.flip(s, True, False)))
        self.cars = []
        for _ in range(10):
            right, left = shapes[rng.randrange(len(shapes))]
            v = rng.uniform(0.35, 1.1) * rng.choice((-1, 1))
            y = rng.randint(28, 112)               # nel layer medio (top 120)
            self.cars.append((right if v > 0 else left, rng.randrange(W), y, v))

    def anim_surfaces(self):
        """Surface degli elementi animati (per il lint dei colori)."""
        out = [c[0] for c in self.cars]
        for lst in self.signs.values():
            out.extend(sg[0] for sg in lst)
        return out

    @staticmethod
    def _screen_x(lx, xoff, w, tw):
        sx = (lx - xoff) % W
        if sx >= tw:
            sx -= W
        if sx + w <= 0 or sx >= tw:
            return None
        return sx

    def _draw_anim(self, target, i, xoff, y, tick, tw):
        sx_of = self._screen_x
        for (lx, ly, w, h, rgb, period, phase) in self.windows.get(i, ()):
            if ((tick + phase) // period) % 2 == 0:
                sx = sx_of(lx, xoff, w, tw)
                if sx is not None:
                    target.fill(rgb, (sx, y + ly, w, h))
        for (patch, lx, ly, w, mode, period, duty, phase) in self.signs.get(i, ()):
            if mode == 1 and (tick + phase) % period >= duty:
                continue
            if mode == 2:
                g = (tick + phase) % period
                if g < 9 and g % 3 != 2:
                    continue
            sx = sx_of(lx, xoff, w, tw)
            if sx is not None:
                target.blit(patch, (sx, y + ly))
        if i == 2:
            for (surf, x0, ly, v) in self.cars:
                sx = sx_of(int(x0 + v * tick) % W, xoff, 11, tw)
                if sx is not None:
                    target.blit(surf, (sx, y + ly))

    # ------------------------------------------------------------------
    def build(self):
        """Costruisce i 5 layer (sicuro in un thread: niente convert)."""
        self.signs = {2: [], 3: []}
        self.windows = {2: [], 3: []}
        self.layers = [self._sky(), self._far_skyline(), self._mid_skyline(),
                       self._near(), self._highway()]
        self._build_cars()
        return self

    def prepare(self):
        """Converte le surface per blit veloci (thread principale, display attivo)."""
        if pygame.display.get_surface() is None:
            return self
        for L in self.layers:
            L.surface = L.surface.convert()
            if not L.opaque:
                L.surface.set_colorkey(KEY, pygame.RLEACCEL)
        for i, lst in self.signs.items():
            self.signs[i] = [(_keyed(sg[0]),) + sg[1:] for sg in lst]
        self.cars = [(_keyed(c[0]),) + c[1:] for c in self.cars]
        return self

    def draw(self, target, scroll, offset=(0, 0), tick=None):
        """Disegna i layer; `scroll` in pixel percorsi dal primo piano.

        Lo shake (`offset`) sposta i layer in orizzontale con il wrap della
        tile, in verticale tutti tranne il cielo (nessun bordo scoperto).
        `tick` anima insegne, finestre e auto; senza, il bioma conta da se'
        le chiamate (una per frame disegnato). Nessuna surface creata qui.
        """
        if tick is None:
            tick = self._tick
            self._tick += 1
        ox, oy = offset
        tw = target.get_width()
        for i, L in enumerate(self.layers):
            x = (int(scroll * L.speed) - (ox if i else 0)) % W
            y = L.y + (oy if i else 0)
            target.blit(L.surface, (-x, y))
            if W - x < tw:
                target.blit(L.surface, (W - x, y))
            if i == 2 or i == 3:
                self._draw_anim(target, i, x, y, tick, tw)

    def render_full(self):
        """Tutta la tile 1280x360 composta (anteprima e lint)."""
        out = pygame.Surface((W, H))
        for i, L in enumerate(self.layers):
            out.blit(L.surface, (0, L.y))
            if i == 2 or i == 3:
                self._draw_anim(out, i, 0, L.y, 0, W)
        return out
