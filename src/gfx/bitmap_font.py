"""Font bitmap dall'atlas: `small` (5x7) e `display` (8x8), ASCII 32-126.

I glifi nell'atlas sono bianchi; `BitmapFont` ne prepara copie tinte per
colore (cache per colore) moltiplicando l'RGB, cosi' il bianco diventa il
colore richiesto e il grigio delle ultime righe del display una sua ombra.
I caratteri fuori intervallo diventano `?`.

Metriche: `cell` e' la cella sopra la linea di base (5x7, 8x8) e `size()`
misura con quella, come prima dei discendenti; i glifi sono alti
`cell[1] + descent` e `g j p q y , ;` scendono nelle `descent` righe sotto,
dentro l'interlinea (`line`). `render()` lascia spazio al discendente.
"""

import pygame


class BitmapFont:
    def __init__(self, atlas, name="small"):
        info = atlas.fonts[name]
        self.name = name
        self.sprite = atlas.sprites[info["sprite"]]
        self.cell = tuple(info["cell"])
        self.advance = info["advance"]
        self.line = info["line"]
        self.descent = info.get("descent", 0)
        self.first = info["first"]
        self.last = info["last"]
        self._tinted = {}

    def _glyphs(self, color):
        color = tuple(color[:3])
        glyphs = self._tinted.get(color)
        if glyphs is None:
            glyphs = []
            for g in self.sprite.frames:
                s = g.copy()
                s.fill((*color, 255), special_flags=pygame.BLEND_RGBA_MULT)
                glyphs.append(s)
            self._tinted[color] = glyphs
        return glyphs

    def _index(self, ch):
        c = ord(ch)
        if c < self.first or c > self.last:
            c = ord("?")
        return c - self.first

    def size(self, text):
        lines = text.split("\n")
        w = max((len(s) for s in lines), default=0) * self.advance
        if w:
            w -= self.advance - self.cell[0]
        return w, self.line * (len(lines) - 1) + self.cell[1]

    def render_to(self, target, pos, text, color=(230, 236, 255), shadow=None,
                  align="left"):
        """Disegna `text` in `target`; `shadow` = colore dell'ombra a (+1, +1).

        `align` 'left', 'center' o 'right' rispetto a pos[0]. Ritorna il rect.
        """
        x0, y = pos
        w, h = self.size(text)
        if align == "center":
            x0 -= w // 2
        elif align == "right":
            x0 -= w
        passes = [((1, 1), shadow), ((0, 0), color)] if shadow else [((0, 0), color)]
        for (ox, oy), col in passes:
            glyphs = self._glyphs(col)
            yy = y + oy
            for line in text.split("\n"):
                xx = x0 + ox
                for ch in line:
                    if ch != " ":
                        target.blit(glyphs[self._index(ch)], (xx, yy))
                    xx += self.advance
                yy += self.line
        return pygame.Rect(x0, y, w, h)

    def render(self, text, color=(230, 236, 255), shadow=None):
        """Surface SRCALPHA con il testo."""
        w, h = self.size(text)
        surf = pygame.Surface((w + 1, h + 1 + self.descent), pygame.SRCALPHA)
        self.render_to(surf, (0, 0), text, color, shadow)
        return surf
