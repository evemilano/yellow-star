"""Segnaposto puliti per i kind che non hanno ancora uno sprite nell'atlas.

Archetipi nemici oltre al Drone, asteroidi, missile e pickup dei
potenziamenti arrivano con A2/M7: fino ad allora il renderer li disegna con
forme semplici nella palette (riempimento scuro e bordo emissivo, che prende
il bloom), centrate sulla hitbox come gli sprite veri. Ogni segnaposto si
costruisce una volta (cache per kind, variante di forma e dimensione) e ha
la stessa interfaccia minima di `atlas.Sprite` usata dal renderer.
"""

import math

import pygame

from src import palette as pal

C = pal.COLORS
MARGIN = 2  # bordo attorno alla hitbox (alone, spigoli)

# kind -> (forma, rampa, lettera)
STYLES = {
    "gunner": ("box", "rd", None),
    "striker": ("dart", "or", None),
    "sniper": ("diamond", "mg", None),
    "spreader": ("hex", "vi", None),
    "missile": ("missile", "or", None),
    "pickup_engine": ("pickup", "gr", "E"),
    "pickup_weapon": ("pickup", "or", "W"),
    "pickup_shield": ("pickup", "bl", "S"),
    "pickup_bomb": ("pickup", "vi", "B"),
    "asteroid_s": ("rock", "vi", None),
    "asteroid_m": ("rock", "vi", None),
    "asteroid_l": ("rock", "vi", None),
    "asteroid_xl": ("rock", "vi", None),
}
DEFAULT_STYLE = ("box", "cy", None)

# Glifi 3x5 per le lettere dei pickup (righe dall'alto, bit 2 = sinistra)
_GLYPHS = {
    "E": (0b111, 0b100, 0b110, 0b100, 0b111),
    "W": (0b101, 0b101, 0b101, 0b111, 0b101),
    "S": (0b111, 0b100, 0b111, 0b001, 0b111),
    "B": (0b110, 0b101, 0b110, 0b101, 0b110),
}


class Placeholder:
    """Sprite segnaposto: un frame, il suo emissivo, nessun attacco."""

    __slots__ = ("key", "size", "hitbox", "fps", "anchors", "attach", "group",
                 "frames", "emissive", "half")

    def __init__(self, key, surface, emissive, hitbox):
        self.key = key
        self.size = surface.get_size()
        self.hitbox = hitbox
        self.fps = 0.0
        self.anchors = {}
        self.attach = []
        self.group = "placeholder"
        self.frames = [surface]
        self.emissive = [emissive]
        self.half = (self.size[0] // 2, self.size[1] // 2)

    def __len__(self):
        return 1

    def frame_at(self, frame, tick, fps_tick=60):
        return 0


def _rock_points(w, h, variant):
    """Ottagono irregolare deterministico (variante -> sfasamento dei raggi)."""
    cx, cy = w / 2, h / 2
    pts = []
    n = 9
    for i in range(n):
        a = 2 * math.pi * i / n + variant * 0.35
        # raggio tra 0.78 e 1.0, schema fisso per variante (niente RNG)
        k = 0.78 + 0.22 * ((i * 7 + variant * 3) % 5) / 4
        pts.append((cx + math.cos(a) * (w / 2 - 0.5) * k, cy + math.sin(a) * (h / 2 - 0.5) * k))
    return pts


def _shape_points(shape, x, y, w, h):
    if shape == "dart":      # punta a sinistra (direzione di volo)
        return [(x, y + h / 2), (x + w - 1, y), (x + w * 0.7, y + h / 2), (x + w - 1, y + h - 1)]
    if shape == "diamond":
        return [(x, y + h / 2), (x + w / 2, y), (x + w - 1, y + h / 2), (x + w / 2, y + h - 1)]
    if shape == "hex":
        q = w * 0.25
        return [(x, y + h / 2), (x + q, y), (x + w - 1 - q, y), (x + w - 1, y + h / 2),
                (x + w - 1 - q, y + h - 1), (x + q, y + h - 1)]
    return None


def build(kind, variant, hitbox):
    """Costruisce il segnaposto di `kind` per una hitbox (w, h)."""
    shape, ramp, letter = STYLES.get(kind, DEFAULT_STYLE)
    hw, hh = max(2, int(hitbox[0])), max(2, int(hitbox[1]))
    w, h = hw + 2 * MARGIN, hh + 2 * MARGIN
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    emi = pygame.Surface((w, h), pygame.SRCALPHA)
    dark, mid, glow, hot = C[f"{ramp}1"], C[f"{ramp}2"], C[f"{ramp}3"], C[f"{ramp}4"]
    body = pygame.Rect(MARGIN, MARGIN, hw, hh)

    if shape == "rock":
        v = int(variant or 0) % 4
        pts = [(px + MARGIN, py + MARGIN) for px, py in _rock_points(hw, hh, v)]
        pygame.draw.polygon(surf, C["n3"], pts)
        pygame.draw.polygon(surf, C["n4"], [(px - 1, py - 1) for px, py in pts[: len(pts) // 2 + 1]] +
                            [(w / 2, h / 2)])
        pygame.draw.polygon(surf, C["n5"], pts, 1)
        # rim viola emissivo sul lato in basso a destra (luce del neon)
        rim = pts[1:4]
        pygame.draw.lines(surf, glow, False, rim, 1)
        pygame.draw.lines(emi, glow, False, rim, 1)
        # crateri fissi
        for fx, fy, r in ((0.35, 0.4, 0.12), (0.62, 0.6, 0.09)):
            pygame.draw.circle(surf, C["n2"], (MARGIN + hw * fx, MARGIN + hh * fy), max(1, hw * r))
        return Placeholder(kind, surf, emi, (hw, hh))

    if shape == "pickup":
        pygame.draw.rect(surf, dark, body, border_radius=4)
        pygame.draw.rect(surf, glow, body, 1, border_radius=4)
        pygame.draw.rect(emi, glow, body, 1, border_radius=4)
        glyph = _GLYPHS.get(letter)
        if glyph:
            s = 2 if hw >= 14 else 1
            gx = MARGIN + (hw - 3 * s) // 2
            gy = MARGIN + (hh - 5 * s) // 2
            for row, bits in enumerate(glyph):
                for col in range(3):
                    if bits & (4 >> col):
                        r = (gx + col * s, gy + row * s, s, s)
                        surf.fill(hot, r)
                        emi.fill(hot, r)
        return Placeholder(kind, surf, emi, (hw, hh))

    if shape == "missile":
        pygame.draw.rect(surf, C["n4"], body, border_radius=2)
        nose = pygame.Rect(body.right - 4, body.y, 4, hh)
        pygame.draw.rect(surf, C["n6"], nose, border_radius=2)
        pygame.draw.line(surf, glow, (body.x, body.centery), (body.right - 5, body.centery))
        pygame.draw.line(emi, glow, (body.x, body.centery), (body.right - 5, body.centery))
        flame = pygame.Rect(0, body.centery - 1, MARGIN + 1, 2)
        surf.fill(hot, flame)
        emi.fill(hot, flame)
        return Placeholder(kind, surf, emi, (hw, hh))

    pts = _shape_points(shape, MARGIN, MARGIN, hw, hh)
    if pts is None:
        pygame.draw.rect(surf, dark, body, border_radius=3)
        pygame.draw.rect(surf, glow, body, 1, border_radius=3)
        pygame.draw.rect(emi, glow, body, 1, border_radius=3)
        core = body.inflate(-hw // 2, -hh // 2)
    else:
        pygame.draw.polygon(surf, dark, pts)
        pygame.draw.polygon(surf, glow, pts, 1)
        pygame.draw.polygon(emi, glow, pts, 1)
        core = pygame.Rect(0, 0, max(2, hw // 4), max(2, hh // 4))
        core.center = (body.centerx + hw // 8, body.centery)
    # "occhio" caldo verso sinistra, il lato da cui i nemici guardano la nave
    eye = pygame.Rect(0, 0, max(2, hw // 5), 2)
    eye.midleft = (body.x + max(2, hw // 5), body.centery)
    surf.fill(mid, core)
    surf.fill(hot, eye)
    emi.fill(hot, eye)
    return Placeholder(kind, surf, emi, (hw, hh))
