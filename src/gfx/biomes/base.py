"""Ossatura comune dei biomi neon: layer a tile, dithering, animazioni.

Un bioma e' una pila di 5 layer a scorrimento orizzontale (dal fondo: cielo
opaco, poi 4 layer con colorkey) larghi 1280 px (o un divisore di 1280, per
i layer animati a frame), alti quanto la fascia verticale che occupano.
Usa solo la meta' scura della palette (`palette.BACKGROUND`); i toni 2 piu'
chiari (`cy2`, `gr2`, `or2`, `ye2`, oltre il ~35% di luminanza) solo come
accenti piccoli: lo controlla tools/lint_assets.py (`lint_biomes`).

Regole di costruzione (il gestore src/parallax.py costruisce il bioma
successivo in un thread):
- solo il proprio `random.Random(seed)`, mai il `random` globale;
- nessuna `convert()` in `build()`: la fa `prepare()` nel thread principale;
- sfumature e aloni con dithering a pattern (matrice di Bayer 4x4 in strisce
  precalcolate e blit con clip), mai cicli per pixel sulla surface;
- ogni elemento che supera un bordo e' ridisegnato a x -+ W: la tile si
  ripete senza giunture.

Animazioni economiche e deterministiche (stato in funzione del tick, surface
preparate in `build()`, nessuna allocazione in `draw()`), per layer:
- `frames` del layer stesso (onde, aurora): un frame ogni `frame_ticks`;
- `cycles`: piccole surface a frame (sole a strisce, riflesso);
- `blinks`: surface accese a intermittenza (fari, luci, funghi);
- `lights`: rettangoli pieni a intermittenza (stelle che brillano);
- `drifts`: surface che derivano con un'oscillazione (spore, neve).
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

# seno a tabella per le derive (niente math.sin in draw)
_SIN_N = 256
_SIN = tuple(math.sin(2 * math.pi * k / _SIN_N) for k in range(_SIN_N))


class Patterns:
    """Strisce Wx4 col pattern di Bayer per (colore, livello 0-16).

    La striscia si costruisce raddoppiando la tessera 4x4 (log2(W/4) blit).
    """

    def __init__(self, width=W, key=KEY):
        self.width = width
        self.key = key
        self._strips = {}

    def strip(self, rgb, level):
        k = (rgb, level)
        s = self._strips.get(k)
        if s is None:
            s = pygame.Surface((self.width, 4))
            s.fill(self.key)
            for y in range(4):
                for x in range(4):
                    if _BAYER4[y][x] < level:
                        s.fill(rgb, (x, y, 1, 1))
            w = 4
            while w < self.width:
                s.blit(s, (w, 0), (0, 0, min(w, self.width - w), 4))
                w *= 2
            s.set_colorkey(self.key)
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
        x0 = rect.left - rect.left % 4
        sw = s.get_width()
        for y in range(y0, rect.bottom, 4):
            x = min(0, x0)
            while x < rect.right:
                surf.blit(s, (x, y))
                x += sw
        surf.set_clip(old)


def keyed(surf):
    """Copia convertita con colorkey (blit veloci) di una surface."""
    out = surf.convert()
    out.set_colorkey(KEY, pygame.RLEACCEL)
    return out


def wrapped(rect, width=W):
    """Il rect e, se sborda, la sua copia dall'altra parte della tile."""
    r = pygame.Rect(rect)
    out = [r]
    if r.right > width:
        out.append(r.move(-width, 0))
    if r.left < 0:
        out.append(r.move(width, 0))
    return out


def periodic_noise(rng, n, octaves):
    """Rumore 1D periodico su `n` campioni: somma di ottave (cicli, ampiezza)
    con valori casuali ai nodi e interpolazione smoothstep (seamless: il
    campione n coincide con lo 0)."""
    out = [0.0] * n
    for cycles, amp in octaves:
        vals = [rng.uniform(-1.0, 1.0) for _ in range(cycles)]
        step = n / cycles
        for x in range(n):
            f = x / step
            i = int(f)
            t = f - i
            t = t * t * (3 - 2 * t)
            a = vals[i % cycles]
            out[x] += (a + (vals[(i + 1) % cycles] - a) * t) * amp
    return out


class Layer:
    """Layer a tile (o a schermo, `screen=True`) con frame opzionali."""

    __slots__ = ("surface", "y", "speed", "opaque", "frames", "frame_ticks", "width")

    def __init__(self, surface, y, speed, opaque=False, frames=None, frame_ticks=8):
        self.surface = surface if surface is not None else frames[0]
        self.y = y
        self.speed = speed
        self.opaque = opaque
        self.frames = frames
        self.frame_ticks = frame_ticks
        self.width = self.surface.get_width()

    def all_surfaces(self):
        return list(self.frames) if self.frames else [self.surface]


class Biome:
    """Base dei biomi: vedi la docstring del modulo.

    Le sottoclassi implementano `_layers()` (lista dei 5 Layer, dal fondo) e
    registrano le animazioni con `_blink`, `_cycle`, `_light`, `_drift`.
    `_custom(i, target, xoff, y, tick, tw, scroll, ox)` (opzionale) disegna
    sopra il layer i elementi calcolati al volo (la griglia del deserto).
    """

    name = "biome"
    title = "BIOME"

    def __init__(self, seed=0):
        self.seed = seed
        self.rng = random.Random(seed)
        self.pat = Patterns()
        # pattern che "buca" (scrive KEY): sfumature delle maschere
        self.erase = Patterns(key=(0, 0, 1))
        self.layers = []
        self._widths = {}
        self._tick = 0
        self._reset_anims()

    def _reset_anims(self):
        self.blinks = {}
        self.cycles = {}
        self.lights = {}
        self.drifts = {}
        self.custom_layers = frozenset()

    # ------------------------------------------------------------------
    # Primitive con wrap
    # ------------------------------------------------------------------
    @staticmethod
    def patch(w, h):
        """Surface vuota con colorkey (elementi animati)."""
        s = pygame.Surface((w, h))
        s.fill(KEY)
        s.set_colorkey(KEY)
        return s

    def new_layer(self, height, width=W):
        s = pygame.Surface((width, height))
        s.fill(KEY)
        s.set_colorkey(KEY)
        return s

    def fill(self, surf, rgb, rect):
        for r in wrapped(rect, surf.get_width()):
            surf.fill(rgb, r)

    def dither(self, surf, rect, rgb, density):
        for r in wrapped(rect, surf.get_width()):
            self.pat.fill(surf, r, rgb, density)

    def poly(self, surf, rgb, pts):
        """Poligono pieno, ripetuto dall'altra parte se sborda."""
        w = surf.get_width()
        xs = [p[0] for p in pts]
        pygame.draw.polygon(surf, rgb, pts)
        if max(xs) >= w:
            pygame.draw.polygon(surf, rgb, [(x - w, y) for x, y in pts])
        if min(xs) < 0:
            pygame.draw.polygon(surf, rgb, [(x + w, y) for x, y in pts])

    def lines(self, surf, rgb, pts):
        w = surf.get_width()
        xs = [p[0] for p in pts]
        pygame.draw.lines(surf, rgb, False, pts)
        if max(xs) >= w:
            pygame.draw.lines(surf, rgb, False, [(x - w, y) for x, y in pts])
        if min(xs) < 0:
            pygame.draw.lines(surf, rgb, False, [(x + w, y) for x, y in pts])

    def circle(self, surf, rgb, center, radius, width=0):
        w = surf.get_width()
        cx, cy = center
        for dx in (0, -w, w):
            if cx + dx + radius >= 0 and cx + dx - radius < w:
                pygame.draw.circle(surf, rgb, (cx + dx, cy), radius, width)

    def disc_dither(self, surf, cx, cy, r, rgb, density, rows=4):
        """Disco a pattern (righe da `rows` px allineate al pattern)."""
        y = int(cy - r) - int(cy - r) % 4
        while y < cy + r:
            k = (y + rows / 2 - cy) / max(1.0, r)
            half = r * math.sqrt(max(0.0, 1 - k * k))
            if half >= 1:
                self.dither(surf, (int(cx - half), y, int(2 * half), rows), rgb, density)
            y += rows

    def ellipse_dither(self, surf, cx, cy, rx, ry, rgb, density):
        y = int(cy - ry) - int(cy - ry) % 4
        while y < cy + ry:
            k = (y + 2 - cy) / max(1.0, ry)
            half = rx * math.sqrt(max(0.0, 1 - k * k))
            if half > 2:
                self.dither(surf, (int(cx - half), y, int(2 * half), 4), rgb, density)
            y += 4

    def gradient(self, surf, stops, x=0, width=None):
        """Gradiente verticale a bande con transizioni a pattern di 4 righe:
        `stops` = [(y, colore), ...] in ordine crescente."""
        width = surf.get_width() if width is None else width
        for (y0, c0), (y1, c1) in zip(stops, stops[1:]):
            if y1 <= y0:
                continue
            surf.fill(C[c0], (x, y0, width, y1 - y0))
            n = max(1, -(-(y1 - y0) // 4))
            for k in range(n):
                y = y0 + k * 4
                self.pat.fill(surf, (x, y, width, min(4, y1 - y)), C[c1], (k + 0.5) / n)

    def stars(self, surf, n, y0, y1, colors, crosses=0, cross_colors=("n3", "bl2")):
        rng = self.rng
        w = surf.get_width()
        for _ in range(n):
            surf.fill(C[rng.choice(colors)], (rng.randrange(w), rng.randint(y0, y1), 1, 1))
        for _ in range(crosses):
            x, y = rng.randrange(4, w - 4), rng.randint(y0 + 2, y1 - 2)
            surf.fill(C[cross_colors[0]], (x - 1, y, 3, 1))
            surf.fill(C[cross_colors[0]], (x, y - 1, 1, 3))
            surf.fill(C[cross_colors[1]], (x, y, 1, 1))

    def ridge(self, octaves, base, amp, sharp=True, n=W):
        """Profilo di una cresta: n quote (y) periodiche; `sharp` usa il rumore
        a creste (1 - |r|) per picchi aguzzi."""
        raw = periodic_noise(self.rng, n, octaves)
        tot = sum(a for _c, a in octaves) or 1.0
        out = []
        for v in raw:
            v /= tot
            if sharp:
                v = 1.0 - 2.0 * abs(v)
            out.append(int(base - v * amp))
        return out

    def fill_profile(self, surf, heights, rgb, bottom=None, step=2):
        """Riempie sotto il profilo `heights` (una quota per colonna)."""
        n = len(heights)
        bottom = surf.get_height() if bottom is None else bottom
        pts = [(x, heights[x % n]) for x in range(0, n + 1, step)]
        pygame.draw.polygon(surf, rgb, pts + [(n, bottom), (0, bottom)])
        return pts

    def lit_faces(self, surf, heights, rgb, depths, fade_top, fade_bottom, side=1, slope=2,
                  min_drop=3):
        """Facce in luce sotto una cresta: colonne lunghe `depths[x]` dove il
        profilo scende verso destra (`side=1`) o sinistra (`side=-1`),
        sfumate a pattern con la quota tra `fade_top` e `fade_bottom` (sopra
        piene, sotto sparite: la linea della neve)."""
        w, h = surf.get_size()
        tmp = pygame.Surface((w, h))
        tmp.fill(KEY)
        n = len(heights)
        for x in range(n):
            d = heights[(x + slope) % n] - heights[x - slope]
            if d * side >= min_drop:
                tmp.fill(rgb, (x, heights[x] + 1, 1, depths[x]))
        steps = max(1, (fade_bottom - fade_top) // 4)
        for k in range(steps):
            self.erase.fill(tmp, (0, fade_top + 4 * k, w, 4), KEY, (k + 0.5) / steps)
        tmp.fill(KEY, (0, fade_top + 4 * steps, w, h))
        tmp.set_colorkey(KEY)
        surf.blit(tmp, (0, 0))

    def sun(self, r, bands, cut_from=0.5, cut_gap=7):
        """Disco a fasce synthwave (surface 2r+2 con colorkey) e, a parte, i
        tagli orizzontali: ritorna (disco pieno, lista dei tagli (y, h))."""
        sun = pygame.Surface((2 * r + 2, 2 * r + 2))
        sun.fill(KEY)
        sun.set_colorkey(KEY)
        for yy in range(2 * r + 2):
            t = yy / (2 * r)
            idx = max(i for i, (_, t0) in enumerate(bands) if t >= t0 or i == 0)
            half = math.sqrt(max(0.0, r * r - (yy - r) ** 2))
            row = pygame.Rect(int(r + 1 - half), yy, int(2 * half), 1)
            sun.fill(C[bands[idx][0]], row)
            if idx + 1 < len(bands):
                t1 = bands[idx + 1][1]
                if t1 - t < 0.08:
                    self.pat.fill(sun, row, C[bands[idx + 1][0]], 1 - (t1 - t) / 0.08)
        cuts = []
        y, th = int(r * 2 * cut_from) + 2, 1
        while y < 2 * r:
            cuts.append((y, th))
            y += cut_gap + th
            th += 1
        return sun, cuts

    def sun_frames(self, r, bands, n=8, cut_from=0.5, cut_gap=7):
        """Frame del sole con i tagli che scendono (ciclo di `n` frame)."""
        disc, _ = self.sun(r, bands, cut_from, cut_gap)
        frames = []
        top = int(r * 2 * cut_from)
        for k in range(n):
            f = disc.copy()
            # tagli con spessore crescente verso il basso, che scorrono giu'
            y = top + (k * (cut_gap + 2)) / n
            th = 1.0
            while y < 2 * r:
                h = max(1, int(th))
                f.fill(KEY, (0, int(y), 2 * r + 2, h))
                y += cut_gap + th
                th += 0.6
            f.set_colorkey(KEY)
            frames.append(f)
        return frames

    def halo(self, surf, cx, cy, r, rgb, rings=((26, 0.12), (16, 0.25), (8, 0.38))):
        for extra, dens in rings:
            self.disc_dither(surf, cx, cy, r + extra, rgb, dens)

    # ------------------------------------------------------------------
    # Registrazione delle animazioni
    # ------------------------------------------------------------------
    def _blink(self, i, surf, x, y, period, duty, phase):
        w = self.layers_width(i)
        self.blinks.setdefault(i, []).append((surf, x % w, y, surf.get_width(), period, duty, phase))

    def _cycle(self, i, frames, x, y, frame_ticks, phase=0):
        w = self.layers_width(i)
        self.cycles.setdefault(i, []).append((frames, x % w, y, frames[0].get_width(),
                                              frame_ticks, phase))

    def _light(self, i, rect, rgb, period, duty, phase):
        w = self.layers_width(i)
        x, y, rw, rh = rect
        self.lights.setdefault(i, []).append((x % w, y, rw, rh, rgb, period, duty, phase))

    def _drift(self, i, surf, x0, y0, vx, vy, amp, wave_ticks, phase, hwrap):
        """Deriva: x = x0 + vx*t, y = y0 + vy*t (mod hwrap) + amp*sin."""
        self.drifts.setdefault(i, []).append(
            (surf, x0, y0, surf.get_width(), vx, vy, amp, _SIN_N / wave_ticks, phase, hwrap))

    def layers_width(self, i):
        return self._widths.get(i, W)

    # ------------------------------------------------------------------
    def _layers(self):
        raise NotImplementedError

    def build(self):
        """Costruisce i 5 layer e le animazioni (sicuro in un thread)."""
        self._reset_anims()
        self._widths = {}
        self.layers = []
        self._layer_plan()
        self.layers = self._layers()
        return self

    def _layer_plan(self):
        """Larghezze dei layer note prima della costruzione (default W)."""

    def anim_surfaces(self):
        """Surface degli elementi animati (per il lint dei colori)."""
        out = []
        for lst in self.blinks.values():
            out.extend(b[0] for b in lst)
        for lst in self.cycles.values():
            for c in lst:
                out.extend(c[0])
        for lst in self.drifts.values():
            out.extend(d[0] for d in lst)
        return out

    def layer_surfaces(self):
        """(etichetta, surface, ha colorkey) di tutti i layer e frame."""
        out = []
        for i, L in enumerate(self.layers):
            for k, s in enumerate(L.all_surfaces()):
                out.append((f"layer {i}.{k}", s, not L.opaque))
        return out

    def prepare(self):
        """Converte le surface per blit veloci (thread principale, display attivo)."""
        if pygame.display.get_surface() is None:
            return self
        for L in self.layers:
            if L.frames:
                L.frames = [keyed(f) if not L.opaque else f.convert() for f in L.frames]
                L.surface = L.frames[0]
            else:
                L.surface = L.surface.convert() if L.opaque else keyed(L.surface)
        for i, lst in self.blinks.items():
            self.blinks[i] = [(keyed(b[0]),) + b[1:] for b in lst]
        for i, lst in self.cycles.items():
            self.cycles[i] = [([keyed(f) for f in c[0]],) + c[1:] for c in lst]
        for i, lst in self.drifts.items():
            self.drifts[i] = [(keyed(d[0]),) + d[1:] for d in lst]
        return self

    # ------------------------------------------------------------------
    # Disegno
    # ------------------------------------------------------------------
    @staticmethod
    def _screen_x(lx, xoff, w, tw, lw):
        sx = (lx - xoff) % lw
        if sx >= tw:
            sx -= lw
        if sx + w <= 0 or sx >= tw:
            return None
        return sx

    def _draw_anim(self, target, i, xoff, y, tick, tw, lw):
        sx_of = self._screen_x
        for (lx, ly, w, h, rgb, period, duty, phase) in self.lights.get(i, ()):
            if (tick + phase) % period < duty:
                sx = sx_of(lx, xoff, w, tw, lw)
                if sx is not None:
                    target.fill(rgb, (sx, y + ly, w, h))
        for (frames, lx, ly, w, ft, phase) in self.cycles.get(i, ()):
            sx = sx_of(lx, xoff, w, tw, lw)
            if sx is not None:
                target.blit(frames[((tick + phase) // ft) % len(frames)], (sx, y + ly))
        for (surf, lx, ly, w, period, duty, phase) in self.blinks.get(i, ()):
            if (tick + phase) % period < duty:
                sx = sx_of(lx, xoff, w, tw, lw)
                if sx is not None:
                    target.blit(surf, (sx, y + ly))
        for (surf, x0, y0, w, vx, vy, amp, kw, phase, hwrap) in self.drifts.get(i, ()):
            lx = int(x0 + vx * tick) % lw
            sx = sx_of(lx, xoff, w, tw, lw)
            if sx is None:
                continue
            yy = y0 + vy * tick
            if hwrap:
                yy %= hwrap
            yy += amp * _SIN[int((tick + phase) * kw) % _SIN_N]
            target.blit(surf, (sx, y + int(yy)))

    def _custom(self, i, target, xoff, y, tick, tw, scroll, ox):
        """Disegno al volo sopra il layer i (vedi `custom_layers`)."""

    def draw(self, target, scroll, offset=(0, 0), tick=None):
        """Disegna i layer; `scroll` in pixel percorsi dal primo piano.

        Lo shake (`offset`) sposta i layer in orizzontale con il wrap della
        tile, in verticale tutti tranne il cielo. Senza `tick` il bioma conta
        da se' le chiamate. Nessuna surface creata qui.
        """
        if tick is None:
            tick = self._tick
            self._tick += 1
        ox, oy = offset
        tw = target.get_width()
        custom = self.custom_layers
        for i, L in enumerate(self.layers):
            lw = L.width
            x = (int(scroll * L.speed) - (ox if i else 0)) % lw
            y = L.y + (oy if i else 0)
            surf = L.frames[(tick // L.frame_ticks) % len(L.frames)] if L.frames else L.surface
            bx = -x
            while bx < tw:
                target.blit(surf, (bx, y))
                bx += lw
            if i in self.blinks or i in self.cycles or i in self.lights or i in self.drifts:
                self._draw_anim(target, i, x, y, tick, tw, lw)
            if i in custom:
                self._custom(i, target, x, y, tick, tw, scroll, ox if i else 0)

    def render_full(self, tick=0):
        """Tutta la tile 1280x360 composta (anteprima e lint)."""
        out = pygame.Surface((W, H))
        for i, L in enumerate(self.layers):
            surf = L.frames[(tick // L.frame_ticks) % len(L.frames)] if L.frames else L.surface
            for bx in range(0, W, L.width):
                out.blit(surf, (bx, L.y))
            self._draw_anim(out, i, 0, L.y, tick, W, L.width)
            if i in self.custom_layers:
                self._custom(i, out, 0, L.y, tick, W, 0, 0)
        return out
