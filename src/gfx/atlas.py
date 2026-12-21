"""Caricamento dell'atlas degli sprite (assets/gfx/sprites.png + sprites.json).

`Atlas()` legge l'immagine principale e la pagina emissiva e ritaglia ogni
frame come subsurface. Se esiste una superficie di display (anche col driver
dummy dopo `set_mode`) le immagini vengono convertite con `convert_alpha`,
altrimenti restano come caricate: l'atlas e' usabile anche senza finestra.

Chiavi: `nome` oppure `nome:variante` (`ship_t1:ai`, `drone:flash`).
`get(kind, variant)` ricade sullo sprite base se la variante non esiste.

Blit veloci: gli sprite hanno solo pixel opachi o trasparenti (lo garantisce
tools/lint_assets.py), quindi con il display attivo ogni frame diventa una
surface opaca con colorkey RLE (magenta, fuori palette) invece che alpha
per pixel, e ogni frame emissivo una surface con colorkey nero (la pagina
emissiva e' sommata su nero). Il risultato a schermo e' identico, il blit
costa circa la meta'. Il font resta in alpha: `BitmapFont` tinge i glifi
moltiplicando l'RGB, che sporcherebbe il colorkey.
"""

import json
import os

import pygame

from src.paths import resource_path

KEY = (255, 0, 255)  # colorkey dei frame convertiti: fuori palette


def _keyed(sub, key):
    """Copia opaca con colorkey RLE di un frame dell'atlas (solo alpha 0/255)."""
    w, h = sub.get_size()
    out = pygame.Surface((w, h)).convert()
    out.fill(key)
    out.blit(sub, (0, 0))
    out.set_colorkey(key, pygame.RLEACCEL)
    return out


class Sprite:
    """Un'entita' dell'atlas: frame, frame emissivi e metadati."""

    __slots__ = ("key", "size", "hitbox", "fps", "anchors", "attach", "group",
                 "frames", "emissive", "half")

    def __init__(self, key, meta, image, emissive_image, keyed=False):
        self.key = key
        self.size = tuple(meta["size"])
        self.hitbox = tuple(meta["hitbox"])
        self.fps = float(meta.get("fps", 0))
        self.anchors = {k: tuple(v) for k, v in meta.get("anchors", {}).items()}
        self.attach = meta.get("attach", [])
        self.group = meta.get("group", "sprite")
        w, h = self.size
        self.half = (w // 2, h // 2)
        self.frames = []
        self.emissive = []
        keyed = keyed and self.group != "font"
        for (x, y), has_e in zip(meta["frames"], meta["emissive"]):
            r = pygame.Rect(x, y, w, h)
            f = image.subsurface(r)
            e = emissive_image.subsurface(r) if has_e else None
            if keyed:
                f = _keyed(f, KEY)
                e = _keyed(e, (0, 0, 0)) if e is not None else None
            self.frames.append(f)
            self.emissive.append(e)

    def __len__(self):
        return len(self.frames)

    def frame_at(self, frame, tick, fps_tick=60):
        """Indice del frame: esplicito se `frame` non e' None, altrimenti a tempo."""
        n = len(self.frames)
        if frame is not None:
            return frame % n
        if self.fps <= 0 or n == 1:
            return 0
        return int(tick * self.fps / fps_tick) % n


class Atlas:
    def __init__(self, directory=None, convert=None):
        directory = directory or resource_path("assets", "gfx")
        with open(os.path.join(directory, "sprites.json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        image = pygame.image.load(os.path.join(directory, self.meta["image"]))
        emissive = pygame.image.load(os.path.join(directory, self.meta["emissive"]))
        if convert is None:
            convert = pygame.display.get_init() and pygame.display.get_surface() is not None
        if convert:
            image = image.convert_alpha()
            emissive = emissive.convert_alpha()
        self.image = image
        self.emissive_image = emissive
        self.sprites = {k: Sprite(k, m, image, emissive, keyed=convert)
                        for k, m in self.meta["sprites"].items()}
        self.fonts = self.meta.get("fonts", {})

    def __contains__(self, key):
        return key in self.sprites

    def get(self, kind, variant=None):
        if variant:
            spr = self.sprites.get(f"{kind}:{variant}")
            if spr is not None:
                return spr
        return self.sprites[kind]


_DEFAULT = None


def default_atlas():
    """Atlas condiviso del gioco, caricato alla prima richiesta."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = Atlas()
    return _DEFAULT
