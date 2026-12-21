"""Bloom a 1/4 di risoluzione sulla pagina emissiva.

Pipeline:
1. `smoothscale` della surface emissiva a 1/4 per lato (160x90): fa la media;
2. guadagno: il buffer piccolo viene sommato a se stesso `gain` volte
   (BLEND_ADD satura per canale), perche' la media a 1/4 spegne gli sprite
   piccoli;
3. sfocatura a catena di mip: il buffer scende a 1/2 e 1/4 della propria
   dimensione e risale con `smoothscale` (bilineare): ogni livello e' un
   filtro a tenda sempre piu' largo, e la loro somma da' un alone stretto e
   luminoso piu' una coda larga e tenue. Costa ~0.15 ms contro ~0.5 ms di un
   solo `box_blur` a 160x90, e l'alone e' rotondo invece che quadrato;
4. risalita a piena risoluzione in due tempi: `smoothscale` a meta'
   risoluzione (bilineare) e poi `scale` x2 (nearest), somma sul target con
   BLEND_ADD. L'alone e' morbido, i blocchi 2x2 non si vedono e il passo
   costa meno della meta' di uno `smoothscale` a 640x360 (~0.1 ms contro
   ~0.23). Il bloom aggiunge solo l'alone: gli sprite sono gia' disegnati.

Lo spike display (docs/spikes/display_640x360.md) ha misurato ~1.1 ms per la
versione con box_blur; questa sta sotto gli 0.8 ms sulla stessa macchina.
"""

import pygame


class Bloom:
    def __init__(self, size, div=4, gain=1, levels=2, radius=None):
        self.size = tuple(size)
        self.div = div
        self.gain = gain
        self.small_size = (max(1, self.size[0] // div), max(1, self.size[1] // div))
        self.small = pygame.Surface(self.small_size)
        self.acc = pygame.Surface(self.small_size)
        self.up = pygame.Surface(self.small_size)
        self.mips = []
        w, h = self.small_size
        for _ in range(levels):
            w, h = max(1, w // 2), max(1, h // 2)
            self.mips.append(pygame.Surface((w, h)))
        self.half = pygame.Surface((max(1, self.size[0] // 2), max(1, self.size[1] // 2)))
        self.big = pygame.Surface(self.size)
        self.enabled = True

    def apply(self, emissive, target, dest=(0, 0)):
        if not self.enabled:
            return
        sm = pygame.transform.smoothscale
        sm(emissive, self.small_size, self.small)
        for _ in range(self.gain):
            self.small.blit(self.small, (0, 0), special_flags=pygame.BLEND_ADD)
        # livello 0: il buffer piccolo stesso, risalito da 1/2 per ammorbidirlo
        src = self.small
        self.acc.fill((0, 0, 0))
        for mip in self.mips:
            sm(src, mip.get_size(), mip)
            sm(mip, self.small_size, self.up)
            self.acc.blit(self.up, (0, 0), special_flags=pygame.BLEND_ADD)
            src = mip
        sm(self.acc, self.half.get_size(), self.half)
        pygame.transform.scale(self.half, self.size, self.big)
        target.blit(self.big, dest, special_flags=pygame.BLEND_ADD)
