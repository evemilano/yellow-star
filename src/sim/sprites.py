"""Sprite e gruppi veloci della simulazione (stessa semantica di pygame).

Ottimizzazioni senza effetti sulla partita (golden identico bit per bit):

- `SimSprite`: `rect` e' un attributo d'istanza invece della property di
  `pygame.sprite.Sprite` (in un passo si leggono decine di migliaia di rect:
  la property costava quasi il 10% del tempo della simulazione). L'attributo
  di classe `rect = None` mette in ombra la property della base: non e' un
  descrittore, quindi `self.rect = ...` scrive nel dizionario dell'istanza.
- `SimGroup`: `bool()`, `len()`, iterazione e `update()` leggono
  direttamente `spritedict` (pygame costruisce una lista a ogni `bool` e
  `len`). Ordine e copie sono quelli di pygame: si itera su una copia,
  quindi un `kill()` durante il ciclo resta lecito.
- `first_collide(rect, group)`: come `pygame.sprite.spritecollideany`
  (il primo sprite del gruppo, in ordine, che tocca il rect) con un solo
  `Rect.collidelist` in C.
"""

import pygame


class SimSprite(pygame.sprite.Sprite):
    """Sprite della simulazione: `rect` come attributo semplice.

    `_near_mask` e `_hit_mask` (maschere di bit delle navi per near-miss e
    schivate, src/sim/world.py) valgono 0 finche' il World non le scrive.
    """

    rect = None
    _near_mask = 0
    _hit_mask = 0


class SimGroup(pygame.sprite.Group):
    """Group con bool/len/iterazione/update senza liste intermedie inutili."""

    def __bool__(self):
        return bool(self.spritedict)

    def __len__(self):
        return len(self.spritedict)

    def __iter__(self):
        return iter(list(self.spritedict))

    def update(self, *args, **kwargs):
        for sprite in list(self.spritedict):
            sprite.update(*args, **kwargs)


def first_collide(rect, group):
    """Primo sprite di `group` (in ordine) il cui rect tocca `rect`, o None."""
    sprites = group.spritedict
    if not sprites:
        return None
    items = list(sprites)
    i = rect.collidelist([s.rect for s in items])
    return items[i] if i >= 0 else None
