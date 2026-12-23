"""Testo col font bitmap: allineamento, ombra, a capo, troncamento, cifre.

Tutto il testo dell'interfaccia passa da `draw` (o da BitmapFont.render_to):
il test delle stringhe intercetta `BitmapFont.render_to` per controllare
che a schermo non arrivi italiano.
"""

import pygame

from src.ui import theme

ELLIPSIS = "..."


def draw(surface, pos, text, color=theme.TEXT, font="small", align="left",
         shadow=True, outline=False):
    """Disegna `text` (ombra n0 a +1,+1 se `shadow`, contorno n0 di 1 px se
    `outline`: HUD); ritorna il rect."""
    f = theme.font(font)
    return f.render_to(surface, pos, text, color, shadow=theme.SHADOW if shadow else None,
                       align=align, outline=theme.SHADOW if outline else None)


def width(text, font="small"):
    return theme.font(font).size(text)[0]


def height(font="small"):
    return theme.font(font).cell[1]


def line_height(font="small"):
    return theme.font(font).line


def fit(text, max_width, font="small"):
    """Tronca `text` con '...' finche' entra in `max_width` pixel."""
    f = theme.font(font)
    if f.size(text)[0] <= max_width:
        return text
    while text and f.size(text + ELLIPSIS)[0] > max_width:
        text = text[:-1]
    return text + ELLIPSIS


def wrap(text, max_width, font="small"):
    """Righe di `text` spezzate sugli spazi entro `max_width` pixel."""
    f = theme.font(font)
    lines = []
    for para in text.split("\n"):
        words = para.split(" ")
        line = ""
        for w in words:
            cand = w if not line else f"{line} {w}"
            if f.size(cand)[0] <= max_width or not line:
                line = cand
            else:
                lines.append(line)
                line = w
        lines.append(line)
    return lines


def draw_wrapped(surface, rect, text, color=theme.MUTED, font="small", align="left",
                 shadow=True):
    """Testo a capo dentro `rect` (x, y, larghezza); ritorna la y finale."""
    x, y, w = rect[0], rect[1], rect[2]
    lh = line_height(font)
    ax = x + w // 2 if align == "center" else (x + w if align == "right" else x)
    for line in wrap(text, w, font):
        draw(surface, (ax, y), line, color, font, align, shadow)
        y += lh
    return y


_scaled_cache = {}


def digits(surface, pos, value, count=7, color=theme.TEXT, dim=theme.FAINT,
           font="big", align="left", shadow=True, scale=1, outline=False):
    """Numero a `count` cifre con gli zeri iniziali attenuati (HUD, classifiche).

    `scale` > 1 ingrandisce a pixel interi (score dei risultati): l'immagine
    si prepara una volta per valore (cache).
    """
    if scale > 1:
        key = (int(value), count, tuple(color), tuple(dim), font, shadow, scale)
        img = _scaled_cache.get(key)
        if img is None:
            if len(_scaled_cache) > 32:
                _scaled_cache.clear()
            f = theme.font(font)
            w, h = f.size("0" * count)
            base = pygame.Surface((w + 1, h + 1), pygame.SRCALPHA)
            digits(base, (0, 0), value, count, color, dim, font, "left", shadow)
            img = pygame.transform.scale_by(base, scale)
            _scaled_cache[key] = img
        x, y = pos
        w = img.get_width()
        if align == "center":
            x -= w // 2
        elif align == "right":
            x -= w
        surface.blit(img, (x, y))
        return w
    f = theme.font(font)
    s = f"{max(0, int(value)):0{count}d}"
    lead = len(s) - len(s.lstrip("0"))
    if lead == len(s):
        lead -= 1  # lo zero finale e' una cifra vera
    w = f.size(s)[0]
    x, y = pos
    if align == "center":
        x -= w // 2
    elif align == "right":
        x -= w
    sh = theme.SHADOW if shadow else None
    ol = theme.SHADOW if outline else None
    if lead:
        f.render_to(surface, (x, y), s[:lead], dim, shadow=sh, outline=ol)
    f.render_to(surface, (x + lead * f.advance, y), s[lead:], color, shadow=sh, outline=ol)
    return w


def thousands(value):
    """Intero con separatore delle migliaia all'inglese ('12,345')."""
    try:
        return f"{int(round(value)):,}"
    except (TypeError, ValueError, OverflowError):
        return "-"
