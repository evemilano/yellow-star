"""Renderer di uno stato del mondo descritto da liste.

Contratto (usato da src/gfx/view.py per Game e GameEnv):

    items = [(kind, rect, variant, frame), ...]

- `kind`: nome dello sprite nell'atlas (`'ship_t1'`, `'drone'`, ...);
- `rect`: rect logico dell'entita' (la hitbox di src/dims.py), qualsiasi
  oggetto con `centerx`/`centery` o una tupla (x, y, w, h);
- `variant`: None o il nome della variante (`'ai'`, `'flash'`, `'elite'`);
  se manca nell'atlas si usa lo sprite base; un `kind` assente dall'atlas
  e' disegnato con un segnaposto della palette (src/gfx/placeholder.py) e
  una variante intera ne sceglie la forma;
- `frame`: indice esplicito (banking della nave, frame dell'esplosione) o
  None per l'animazione a tempo con gli fps dello sprite.

Lo sprite e' centrato sul centro del rect: il canvas puo' essere piu'
grande della hitbox (ali, alone). Gli sprite agganciati (`attach`, es. la
fiamma del motore) sono disegnati alla loro ancora, dietro o davanti, e
animati a tempo. Ogni frame con pixel emissivi viene scritto anche nel
buffer emissivo, che il bloom trasforma in alone sommato alla scena.

Ordine di `draw()`: sfondo (o tinta unita), item nell'ordine dato,
particelle, item `top` (colpi nemici: mai coperti), bloom, flash. Lo shake di `fx` sposta tutto tranne il cielo.
"""

import pygame

from src import palette as pal
from src.gfx import LOGICAL_SIZE
from src.gfx.bloom import Bloom


def _center(rect):
    if hasattr(rect, "centerx"):
        return rect.centerx, rect.centery
    x, y, w, h = rect
    return x + w // 2, y + h // 2


class Renderer:
    def __init__(self, atlas, size=LOGICAL_SIZE, bloom=True, fps_tick=60):
        self.atlas = atlas
        self.size = tuple(size)
        self.fps_tick = fps_tick
        self.emissive = pygame.Surface(self.size)
        self.bloom = Bloom(self.size)
        self.bloom.enabled = bloom
        self.clear_color = pal.COLORS["n0"]
        self.debug_hitboxes = False
        # Alto contrasto: contorni pronti per chiave dello sprite (contrast.py)
        self.outlines = None
        self.stats = {"sprites": 0}
        # (kind, variant) -> (sprite, agganci risolti): niente lookup, f-string
        # o liste create a ogni item
        self._resolved = {}
        self._count = 0
        # Segnaposto per i kind senza sprite nell'atlas (src/gfx/placeholder.py)
        self._placeholders = {}

    def _resolve(self, kind, variant, rect=None):
        if kind not in self.atlas.sprites:
            # kind senza sprite nell'atlas: segnaposto (gia' in cache), senza agganci
            return self.sprite(kind, variant, rect), (), ()
        key = (kind, variant)
        r = self._resolved.get(key)
        if r is None:
            spr = self.atlas.get(kind, variant)
            behind, front = [], []
            for att in spr.attach:
                sub = self.atlas.get(att["sprite"], variant)
                ax, ay = spr.anchors.get(att["anchor"], (0, 0))
                ox, oy = sub.anchors.get("origin", sub.half)
                (behind if att.get("behind", True) else front).append((sub, ax - ox, ay - oy))
            r = (spr, tuple(behind), tuple(front))
            self._resolved[key] = r
        return r

    def sprite(self, kind, variant=None, rect=None):
        """Sprite dell'atlas, o il segnaposto del kind se l'atlas non lo ha.

        Il segnaposto e' dimensionato sulla hitbox (`rect`) e costruito una
        volta per (kind, variante di forma, dimensione).
        """
        sprites = self.atlas.sprites
        if kind in sprites:
            if variant:
                spr = sprites.get(f"{kind}:{variant}")
                if spr is not None:
                    return spr
            return sprites[kind]
        if rect is None:
            size = (8, 8)
        elif hasattr(rect, "size"):
            size = tuple(rect.size)
        else:
            size = (rect[2], rect[3])
        shape_variant = variant if isinstance(variant, int) else None
        key = (kind, shape_variant, size)
        spr = self._placeholders.get(key)
        if spr is None:
            from src.gfx import placeholder
            spr = placeholder.build(kind, shape_variant, size)
            if pygame.display.get_init() and pygame.display.get_surface() is not None:
                spr.frames = [f.convert_alpha() for f in spr.frames]
                spr.emissive = [e.convert_alpha() for e in spr.emissive]
            self._placeholders[key] = spr
        return spr

    def _blit_sprite(self, target, spr, idx, x, y, emit):
        target.blit(spr.frames[idx], (x, y))
        e = spr.emissive[idx]
        if emit and e is not None:
            self.emissive.blit(e, (x, y))
        self._count += 1

    def draw_item(self, target, kind, rect, variant=None, frame=None, tick=0,
                  offset=(0, 0), emit=True):
        spr, behind, front = self._resolve(kind, variant, rect)
        if hasattr(rect, "centerx"):
            cx, cy = rect.centerx, rect.centery
        else:
            cx, cy = _center(rect)
        hw, hh = spr.half
        x = cx - hw + offset[0]
        y = cy - hh + offset[1]
        fps_tick = self.fps_tick
        for sub, dx, dy in behind:
            self._blit_sprite(target, sub, sub.frame_at(None, tick, fps_tick), x + dx, y + dy, emit)
        idx = spr.frame_at(frame, tick, fps_tick)
        if self.outlines is not None:
            ring = self.outlines.get(spr.key)
            if ring is not None:
                target.blit(ring[1][idx], (x - ring[0], y - ring[0]))
        self._blit_sprite(target, spr, idx, x, y, emit)
        for sub, dx, dy in front:
            self._blit_sprite(target, sub, sub.frame_at(None, tick, fps_tick), x + dx, y + dy, emit)
        self.stats["sprites"] = self._count
        if self.debug_hitboxes and spr.hitbox[0]:
            bw, bh = spr.hitbox
            pygame.draw.rect(target, pal.COLORS["gr3"],
                             (cx - bw // 2 + offset[0], cy - bh // 2 + offset[1], bw, bh), 1)

    def draw(self, target, items, background=None, scroll=0, fx=None, tick=0,
             overlay=None, extra=None, top=()):
        """Disegna una scena completa su `target` (surface logica 640x360).

        `extra(target, emissive, offset)`, se dato, e' chiamato dopo gli item
        e prima delle particelle (scudi, campi: `emissive` e' None col bloom
        spento). `top`: item disegnati sopra le particelle (i colpi nemici).
        `overlay(target)`, se dato, e' chiamato dopo il bloom e
        prima del flash (HUD: testo nitido, senza alone).
        """
        self._count = 0
        self.stats["sprites"] = 0
        offset = fx.offset() if fx is not None else (0, 0)
        if background is not None:
            background.draw(target, scroll, offset)
        else:
            target.fill(self.clear_color)
        bloom_on = self.bloom.enabled
        if bloom_on:
            self.emissive.fill((0, 0, 0))
        for kind, rect, variant, frame in items:
            self.draw_item(target, kind, rect, variant, frame, tick, offset, bloom_on)
        if extra is not None:
            extra(target, self.emissive if bloom_on else None, offset)
        if fx is not None:
            fx.draw(target, self.emissive if bloom_on else None, offset)
        for kind, rect, variant, frame in top:
            self.draw_item(target, kind, rect, variant, frame, tick, offset, bloom_on)
        if bloom_on:
            self.bloom.apply(self.emissive, target)
        if overlay is not None:
            overlay(target)
        if fx is not None:
            fx.draw_flash(target)
