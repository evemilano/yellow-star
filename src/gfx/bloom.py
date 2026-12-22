"""Bloom a 1/4 di risoluzione sulla pagina emissiva.

Pipeline:
1. `smoothscale` della surface emissiva a 1/4 per lato (160x90): fa la media;
2. guadagno: il buffer piccolo viene sommato a se stesso `gain` volte
   (BLEND_ADD satura per canale), perche' la media a 1/4 spegne gli sprite
   piccoli;
3. sfocatura a catena di mip: il buffer scende a 1/2 e 1/4 della propria
   dimensione; ogni livello risale con `smoothscale` (bilineare) a meta'
   della risoluzione piena: e' un filtro a tenda sempre piu' largo, e la
   somma da' un alone stretto e luminoso piu' una coda larga e tenue;
4. `scale` x2 (nearest) a piena risoluzione e somma sul target con
   BLEND_ADD. I blocchi 2x2 non si vedono e il passo costa meno di uno
   `smoothscale` a 640x360. Il bloom aggiunge solo l'alone: gli sprite sono
   gia' disegnati.

Allineamento: in ingrandimento `smoothscale` legge il pixel `x` da
`x * (sw - 1) / dw`, cioe' fa combaciare gli angoli e non i centri: usato
direttamente sposta l'alone fino a 10 px verso il bordo destro. `_Upscale`
chiede un rapporto esatto k (destinazione larga k * (sw - 1)) e corregge i
(k - 1) / 2 px restanti con la posizione del blit; il bordo del livello e'
replicato di un pixel, cosi' l'alone arriva fino ai margini dello schermo.
L'errore medio e' sotto il pixel; sul singolo sprite restano al massimo ~2 px
dovuti alla griglia dei livelli piccoli (tests/test_gfx_fx.py).

Lo spike display (docs/spikes/display_640x360.md) ha misurato ~1.1 ms per la
versione con box_blur; questa sta sotto gli 0.8 ms sulla stessa macchina.
"""

import math

import pygame


class _Upscale:
    """Ingrandimento bilineare centrato di un livello su una destinazione."""

    def __init__(self, src, dst, up):
        self.src = src
        w, h = src.get_size()
        kx, ky = dst.get_width() / w, dst.get_height() / h
        self.pad = pygame.Surface((w + 2, h + 2))
        self.tmp = pygame.Surface((round(kx * (w + 1)), round(ky * (h + 1))))
        # arrotondamento alternato (`up`): gli errori di mezzo pixel dei
        # livelli si compensano invece di sommarsi
        rnd = math.ceil if up else math.floor
        self.pos = (rnd((kx - 1) / 2 - kx), rnd((ky - 1) / 2 - ky))

    def add_to(self, dst):
        src, pad = self.src, self.pad
        w, h = src.get_size()
        pad.blit(src, (1, 1))
        pad.blit(src, (0, 1), (0, 0, 1, h))
        pad.blit(src, (w + 1, 1), (w - 1, 0, 1, h))
        pad.blit(pad, (0, 0), (0, 1, w + 2, 1))
        pad.blit(pad, (0, h + 1), (0, h, w + 2, 1))
        pygame.transform.smoothscale(pad, self.tmp.get_size(), self.tmp)
        dst.blit(self.tmp, self.pos, special_flags=pygame.BLEND_ADD)


class Bloom:
    def __init__(self, size, div=4, gain=1, levels=2, radius=None):
        self.size = tuple(size)
        self.div = div
        self.gain = gain
        self.small_size = (max(1, self.size[0] // div), max(1, self.size[1] // div))
        self.small = pygame.Surface(self.small_size)
        self.mips = []
        w, h = self.small_size
        for _ in range(levels):
            w, h = max(1, w // 2), max(1, h // 2)
            self.mips.append(pygame.Surface((w, h)))
        self.half = pygame.Surface((max(1, self.size[0] // 2), max(1, self.size[1] // 2)))
        self.ups = [_Upscale(m, self.half, i % 2 == 1) for i, m in enumerate(self.mips)]
        self.big = pygame.Surface(self.size)
        self.enabled = True

    def apply(self, emissive, target, dest=(0, 0)):
        if not self.enabled:
            return
        sm = pygame.transform.smoothscale
        sm(emissive, self.small_size, self.small)
        for _ in range(self.gain):
            self.small.blit(self.small, (0, 0), special_flags=pygame.BLEND_ADD)
        src = self.small
        self.half.fill((0, 0, 0))
        for mip, up in zip(self.mips, self.ups):
            sm(src, mip.get_size(), mip)
            up.add_to(self.half)
            src = mip
        pygame.transform.scale(self.half, self.size, self.big)
        target.blit(self.big, dest, special_flags=pygame.BLEND_ADD)
