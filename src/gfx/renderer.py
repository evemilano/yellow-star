"""Renderer di uno stato del mondo descritto da liste.

Contratto (lo usera' M2):

    items = [(kind, rect, variant, frame), ...]

- `kind`: nome dello sprite nell'atlas (`'ship_t1'`, `'drone'`, ...);
- `rect`: rect logico dell'entita' (la hitbox di src/dims.py), qualsiasi
  oggetto con `centerx`/`centery` o una tupla (x, y, w, h);
- `variant`: None o il nome della variante (`'ai'`, `'flash'`, `'elite'`);
  se manca nell'atlas si usa lo sprite base;
- `frame`: indice esplicito (banking della nave, frame dell'esplosione) o
  None per l'animazione a tempo con gli fps dello sprite.

Lo sprite e' centrato sul centro del rect: il canvas puo' essere piu'
grande della hitbox (ali, alone). Gli sprite agganciati (`attach`, es. la
fiamma del motore) sono disegnati alla loro ancora, dietro o davanti, e
animati a tempo. Ogni frame con pixel emissivi viene scritto anche nel
buffer emissivo, che il bloom trasforma in alone sommato alla scena.

Ordine di `draw()`: sfondo (o tinta unita), item nell'ordine dato,
particelle, bloom, flash. Lo shake di `fx` sposta tutto tranne il cielo.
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
        self.stats = {"sprites": 0}
        # (kind, variant) -> (sprite, agganci risolti): niente lookup, f-string
        # o liste create a ogni item
        self._resolved = {}
        self._count = 0

    def _resolve(self, kind, variant):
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

    def _blit_sprite(self, target, spr, idx, x, y, emit):
        target.blit(spr.frames[idx], (x, y))
        e = spr.emissive[idx]
        if emit and e is not None:
            self.emissive.blit(e, (x, y))
        self._count += 1

    def draw_item(self, target, kind, rect, variant=None, frame=None, tick=0,
                  offset=(0, 0), emit=True):
        spr, behind, front = self._resolve(kind, variant)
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
        self._blit_sprite(target, spr, spr.frame_at(frame, tick, fps_tick), x, y, emit)
        for sub, dx, dy in front:
            self._blit_sprite(target, sub, sub.frame_at(None, tick, fps_tick), x + dx, y + dy, emit)
        self.stats["sprites"] = self._count
        if self.debug_hitboxes and spr.hitbox[0]:
            bw, bh = spr.hitbox
            pygame.draw.rect(target, pal.COLORS["gr3"],
                             (cx - bw // 2 + offset[0], cy - bh // 2 + offset[1], bw, bh), 1)

    def draw(self, target, items, background=None, scroll=0, fx=None, tick=0,
             overlay=None):
        """Disegna una scena completa su `target` (surface logica 640x360).

        `overlay(target)`, se dato, e' chiamato dopo il bloom e prima del
        flash (HUD: testo nitido, senza alone).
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
        if fx is not None:
            fx.draw(target, self.emissive if bloom_on else None, offset)
        if bloom_on:
            self.bloom.apply(self.emissive, target)
        if overlay is not None:
            overlay(target)
        if fx is not None:
            fx.draw_flash(target)
