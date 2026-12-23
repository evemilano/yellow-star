"""HUD della partita su `HudState`, uno stato in sola lettura.

`HudState` contiene tutto quello che l'HUD mostra; lo costruisce un
adattatore (`hud_state`) leggendo solo attributi pubblici del World e
delle entita', con valori di ripiego per i campi che arriveranno con il
director dell'endless e la campagna (rank = livello attuale, barra del boss
assente). L'HUD non scrive mai nel World.

Due strati: `draw_hud_under` (vignetta e lastre scure) va disegnato tra lo
sfondo e gli sprite, cosi' le lastre staccano il testo dallo sfondo senza
coprire nemici e colpi; `draw_hud` (icone, testo, barre) sopra tutto. Il
testo ha un contorno scuro di 1 px: resta leggibile anche su uno sprite
chiaro che passa sotto.

Alto contrasto (`HudState.high_contrast`): lastre quasi opache con bordo,
testi e bordi piu' chiari (`Style`).

Disposizione (640x360, griglia di 8 px):
- alto sinistra: vite (LAST LIFE all'ultima) e scudo a segmenti, quelli
  persi vuoti; in coop sotto il pannello AI;
- alto centro: livello (o rank, o STAGE n nella campagna) con barra di
  avanzamento; la stessa fascia ospita la barra del boss quando c'e' (nome,
  vita, tacche delle soglie di fase, ENRAGED lampeggiante, fisso coi flash
  ridotti);
- alto destra: score a 7 cifre con gli zeri attenuati e record;
- basso sinistra: missili e bombe (cifra grande) con il glifo del tasto;
- basso destra: i 4 potenziamenti con un pip per livello fino al tetto della
  traccia, ridotto alla base se da conquistare; oltre 5 livelli i pip vanno su due righe
  da 5 (arma nella campagna);
- testo del pickup che sale vicino alla nave, vignetta rossa all'ultima
  vita, toast (ALLY DOWN), indicatore REC discreto.
"""

from dataclasses import dataclass, field

import pygame

from src import palette as pal
from src import strings as S
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import draw_glyph, glyph_width

C = pal.COLORS

UPGRADE_KEYS = ("engine", "weapon", "shield", "bomb")
UPGRADE_COLORS = {"engine": C["gr3"], "weapon": C["or3"], "shield": C["bl3"], "bomb": C["vi3"]}
UPGRADE_MAX = 5         # pip di una traccia se lo stato non da' il tetto
PICKUP_RISE_PX = 18

# Geometria (px logici)
LIFE_STEP = 14          # passo delle icone delle vite
SEG_W, SEG_H = 10, 4    # segmento di scudo
PIP_W, PIP_ROW = 4, 5   # pip di un potenziamento, pip per riga
TRACK_W = 16 + 3 + PIP_ROW * (PIP_W + 1) + 5
BOSS_W = L.g(30)
LEVEL_W = L.g(12)

# Icona di una vita: nave piena vista di lato (o ombra, # corpo, + luce)
_LIFE_ROWS = ("##..........",
              "o###........",
              ".o####......",
              "..#++####...",
              "..#+++++###.",
              "..#++####...",
              ".o####......",
              "o###........",
              "##..........")


@dataclass(frozen=True)
class Style:
    """Colori dell'HUD: normale o ad alto contrasto."""
    text: tuple = C["n7"]
    label: tuple = C["n6"]      # etichette, record, glifi, contatori a zero
    zeros: tuple = C["n4"]      # zeri iniziali del punteggio
    empty: tuple = C["n5"]      # bordo di pip e segmenti vuoti
    alert: tuple = C["rd3"]
    frame: tuple = C["n4"]      # bordo delle barre


STYLE = Style()
STYLE_HIGH = Style(label=C["n7"], zeros=C["n5"], empty=C["n6"],
                   alert=C["rd4"], frame=C["n7"])


@dataclass(frozen=True)
class AllyHud:
    lives: int
    shield: int
    shield_max: int
    eliminated: bool


@dataclass(frozen=True)
class PickupText:
    text: str
    color: tuple
    x: int
    y: int
    age: float          # 0 appena raccolto .. 1 sparito


@dataclass(frozen=True)
class BossHud:
    name: str
    fraction: float     # vita rimasta 0..1
    ticks: tuple = ()   # tacche delle fasi (frazioni)
    enraged: bool = False


@dataclass(frozen=True)
class HudState:
    score: int
    hi_score: int
    lives: int
    shield: int
    shield_max: int
    level: int
    rank: int
    progress: float | None          # avanzamento verso il livello dopo, 0..1
    missiles: int
    bombs: int
    upgrades: tuple                 # ((chiave, livello), ...) in UPGRADE_KEYS
    missile_glyph: str = "M"
    bomb_glyph: str = "B"
    boss: BossHud | None = None
    ally: AllyHud | None = None
    pickup: PickupText | None = None
    last_life: bool = False
    toast: str | None = None
    recording: bool = False
    demo: bool = False
    tick: int = 0
    flashes: bool = True            # False con i flash ridotti (vignetta fissa)
    stage: int | None = None        # numero dello stage (campagna)
    upgrade_caps: dict = field(default_factory=dict)    # traccia -> livello massimo
    extra: dict = field(default_factory=dict)
    high_contrast: bool = False


def _level_progress(level_manager, score):
    """Frazione del livello attuale gia' fatta (None se non calcolabile)."""
    nxt = getattr(level_manager, "next_level_score", None)
    level = getattr(level_manager, "level", 1)
    base_fn = getattr(level_manager, "_score_for_level", None)
    if nxt is None or base_fn is None or nxt == float("inf"):
        return None
    try:
        base = base_fn(level)
        span = nxt - base
    except (TypeError, ValueError):
        return None
    if span <= 0:
        return None
    return max(0.0, min(1.0, (score - base) / span))


def _boss_state(world):
    """Barra del boss se il World ne espone uno (campagna, M6), altrimenti None."""
    boss = getattr(world, "boss", None)
    if boss is None:
        return None
    hp = getattr(boss, "hp", None)
    hp_max = getattr(boss, "hp_max", None) or getattr(boss, "max_hp", None)
    if not hp_max:
        return None
    marks = getattr(boss, "phases", None) or getattr(boss, "phase_marks", ()) or ()
    return BossHud(str(getattr(boss, "name", "BOSS")).upper(),
                   max(0.0, min(1.0, hp / hp_max)),
                   tuple(m for m in marks if isinstance(m, (int, float))),
                   bool(getattr(boss, "enraged", False)))


def hud_state(world, hi_score=0, pickup=None, toast=None, recording=False, demo=False,
              missile_glyph="M", bomb_glyph="B", flashes=True, high_contrast=False):
    """Adattatore World -> HudState (solo letture di attributi pubblici)."""
    ship = world.ships[0]
    p = ship.player
    up = p.upgrades
    lm = world.level_manager
    level = getattr(lm, "level", 1)
    rank = getattr(world, "rank", None)
    stage = None
    progress = _level_progress(lm, world.score)
    if getattr(world, "mode", "endless") == "campaign":
        stage = getattr(lm, "number", level)
        progress = getattr(lm, "progress", None)
    ally = None
    if len(world.ships) > 1:
        a = world.ships[1]
        ally = AllyHud(max(0, a.player.lives), a.player.shield_hp,
                       a.player.upgrades.shield_max, bool(a.eliminated))
    return HudState(
        score=world.score,
        hi_score=max(hi_score or 0, world.score),
        lives=max(0, p.lives),
        shield=p.shield_hp,
        shield_max=up.shield_max,
        level=level,
        rank=int(rank) if isinstance(rank, (int, float)) else level,
        progress=progress,
        missiles=p.missiles,
        bombs=p.bombs,
        upgrades=tuple((k, up.levels.get(k, 0)) for k in UPGRADE_KEYS),
        upgrade_caps=dict(up.caps),
        missile_glyph=missile_glyph,
        bomb_glyph=bomb_glyph,
        boss=_boss_state(world),
        ally=ally,
        pickup=pickup,
        last_life=p.lives == 1 and not world.done,
        toast=toast,
        recording=recording,
        demo=demo,
        tick=world.tick,
        flashes=flashes,
        stage=stage,
        high_contrast=bool(high_contrast),
    )


def _life_icon(ramp):
    """Icona di una vita nei toni di una rampa della palette."""
    icon = pygame.Surface((len(_LIFE_ROWS[0]), len(_LIFE_ROWS)), pygame.SRCALPHA)
    tones = {"o": C[f"{ramp}2"], "#": C[f"{ramp}3"], "+": C[f"{ramp}4"]}
    for y, row in enumerate(_LIFE_ROWS):
        for x, ch in enumerate(row):
            if ch in tones:
                icon.set_at((x, y), tones[ch])
    # contorno scuro: leggibile anche sopra uno sprite
    w, h = icon.get_size()
    dark = pygame.mask.from_surface(icon).to_surface(setcolor=(*theme.SHADOW, 255),
                                                     unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((w + 2, h + 2), pygame.SRCALPHA)
    for dx in range(3):
        for dy in range(3):
            out.blit(dark, (dx, dy))
    out.blit(icon, (1, 1))
    return out


def _text(surface, pos, text, color, font="small", align="left"):
    return T.draw(surface, pos, text, color, font, align, outline=True)


class Hud:
    """Disegno dell'HUD (icone e vignetta pre-renderizzate)."""

    def __init__(self, atlas=None):
        if atlas is None:
            from src.gfx.atlas import default_atlas
            atlas = default_atlas()
        self.atlas = atlas
        self.life = _life_icon("cy")
        self.life_ai = _life_icon("gr")
        self.life_last = _life_icon("rd")
        self.icons = {k: atlas.get(f"pickup_{k}").frames[0] for k in UPGRADE_KEYS}
        self.icon_missile = atlas.get("pickup_missile").frames[0]
        # copie spente (traccia a zero, munizioni finite)
        self.icons_off = {k: self._faded(i) for k, i in self.icons.items()}
        self.icon_missile_off = self._faded(self.icon_missile)
        self.vignette = self._vignette()

    @staticmethod
    def _faded(icon):
        out = icon.copy()
        out.set_alpha(110)
        return out

    @staticmethod
    def _vignette():
        """Bordi rossi sfumati (ultima vita): una surface, alpha a frame."""
        w, h = L.W, L.H
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        rgb = C["rd2"]
        depth = 28
        for i in range(depth):
            a = int(150 * (1 - i / depth) ** 2)
            col = (*rgb, a)
            pygame.draw.rect(s, col, (i, i, w - 2 * i, h - 2 * i), 1)
        return s

    # ── geometria ──

    @staticmethod
    def _life_width(lives, shield_max, last):
        w = max(lives * LIFE_STEP, shield_max * (SEG_W + 1))
        if last:
            w = max(w, LIFE_STEP + 4 + T.width(S.HUD_LAST_LIFE))
        return max(w, LIFE_STEP)

    @staticmethod
    def _ammo_xs(st):
        """x di icona, cifra e glifo di missili e bombe, e fine del gruppo."""
        x = L.g(1)
        out = []
        for digits, glyph in ((2, st.missile_glyph), (1, st.bomb_glyph)):
            num = x + 19
            key = num + digits * 9 + 2
            out.append((x, num, key))
            x = key + glyph_width(glyph) + 10
        return out, x - 10

    @staticmethod
    def _level_label(st):
        if st.stage is not None:
            return f"{S.HUD_STAGE} {st.stage}"
        if st.rank == st.level:
            return f"{S.HUD_LEVEL} {st.level}"
        return f"{S.HUD_RANK} {st.rank}"

    @staticmethod
    def _notes(st):
        """Righe sotto la barra in alto: [(testo, colore, y)]."""
        y = 32
        out = []
        for text, color in ((st.toast, C["rd4"]), (S.HUD_DEMO if st.demo else None, C["gr3"])):
            if text:
                out.append((text, color, y))
                y += L.g(2)
        return out

    # ── strato sotto gli sprite ──

    def draw_under(self, surface, st: HudState):
        """Vignetta dell'ultima vita e lastre (sotto nemici e colpi)."""
        if st.last_life:
            if st.flashes:
                k = (st.tick % 90) / 90.0
                alpha = int(110 + 90 * (1 - abs(2 * k - 1)))
            else:
                alpha = 120
            self.vignette.set_alpha(alpha)
            surface.blit(self.vignette, (0, 0))
        hc = st.high_contrast
        plate = theme.plate
        cx = L.W // 2
        # vite e scudo, nave AI
        w = self._life_width(st.lives, st.shield_max, st.last_life)
        plate(surface, (4, 3, w + 8, 22 if st.shield_max > 0 else 16), hc)
        if st.ally is not None:
            a = st.ally
            if a.eliminated:
                w, h = T.width(S.HUD_ALLY_DOWN), 14
            else:
                w = self._life_width(a.lives, a.shield_max, False)
                h = 22 if a.shield_max > 0 else 16
            plate(surface, (4, 28, w + L.g(2) + 8, h), hc)
        # livello o boss
        if st.boss is not None:
            plate(surface, (cx - BOSS_W // 2 - 5, 3, BOSS_W + 10, 24), hc)
        else:
            w, h = T.width(self._level_label(st), "big") + 1, 14
            if st.progress is not None:
                w, h = max(w, LEVEL_W), 20
            plate(surface, (cx - w // 2 - 5, 3, w + 10, h), hc)
        for text, _color, y in self._notes(st):
            w = T.width(text) + 10
            plate(surface, (cx - w // 2, y - 4, w, 15), hc)
        # punteggio, munizioni, potenziamenti
        w = T.width("0000000", "big") + 6 + T.width(S.HUD_SCORE)
        plate(surface, (L.W - 4 - w - 8, 3, w + 8, 25), hc)
        _xs, end = self._ammo_xs(st)
        plate(surface, (4, L.H - 23, end, 20), hc)
        w = TRACK_W * len(st.upgrades)
        plate(surface, (L.W - 4 - w - 2, L.H - 23, w + 2, 20), hc)

    # ── pezzi ──

    @staticmethod
    def _pip(surface, x, y, w, h, on, color, empty):
        """Pip di un livello: barretta piena, o solo la sua base se manca."""
        surface.fill(theme.SHADOW, (x - 1, y - 1, w + 2, h + 2))
        if on:
            surface.fill(color, (x, y, w, h))
        else:
            surface.fill(empty, (x, y + h - 2, w, 2))

    @staticmethod
    def _cell(surface, x, y, w, h, on, color, empty):
        """Segmento di scudo: pieno, o solo il bordo se perso."""
        surface.fill(theme.SHADOW, (x - 1, y - 1, w + 2, h + 2))
        if on:
            surface.fill(color, (x, y, w, h))
        else:
            surface.fill(empty, (x, y, w, h))
            surface.fill(theme.SHADOW, (x + 1, y + 1, w - 2, h - 2))

    def _lives(self, surface, x, y, lives, shield, shield_max, icon, style):
        for i in range(lives):
            surface.blit(icon, (x + i * LIFE_STEP - 1, y - 1))
        for i in range(shield_max):
            self._cell(surface, x + i * (SEG_W + 1), y + 12, SEG_W, SEG_H, i < shield,
                       C["bl3"], style.empty)

    def _boss(self, surface, st, style):
        boss = st.boss
        bar = pygame.Rect(L.W // 2 - BOSS_W // 2, 17, BOSS_W, 6)
        _text(surface, (bar.x, 6), T.fit(boss.name, BOSS_W - L.g(8)), style.text)
        if boss.enraged and (not st.flashes or (st.tick // 8) % 2 == 0):
            _text(surface, (bar.right, 6), S.HUD_ENRAGED, style.alert, align="right")
        surface.fill(style.frame, bar.inflate(2, 2))
        surface.fill(theme.SHADOW, bar)
        fill = int(bar.width * boss.fraction)
        if boss.fraction > 0:
            fill = max(1, fill)
        surface.fill(C["mg3"], (bar.x, bar.y, fill, bar.height))
        surface.fill(C["mg4"], (bar.x, bar.y, fill, 1))
        for t in boss.ticks:
            # soglia di fase: taglio scuro e due denti, spenti se gia' superata
            tx = bar.x + int(bar.width * t)
            surface.fill(theme.SHADOW, (tx - 1, bar.y, 3, bar.height))
            col = style.text if t < boss.fraction else style.empty
            surface.fill(col, (tx, bar.y, 1, bar.height))
            surface.fill(col, (tx - 1, bar.y - 2, 3, 2))

    def _level(self, surface, st, style):
        cx = L.W // 2
        _text(surface, (cx, 6), self._level_label(st), theme.ACCENT, "big", "center")
        if st.progress is not None:
            bar = pygame.Rect(cx - LEVEL_W // 2, 17, LEVEL_W, 3)
            surface.fill(style.frame, bar.inflate(2, 2))
            surface.fill(theme.SHADOW, bar)
            surface.fill(theme.ACCENT, (bar.x, bar.y, int(bar.width * st.progress), bar.height))

    def _tracks(self, surface, st, style):
        """Potenziamenti: icona e pip, su due righe da PIP_ROW oltre i 5."""
        x = L.W - 4 - TRACK_W * len(st.upgrades) + 1
        y = L.H - 21
        for key, lv in st.upgrades:
            cap = st.upgrade_caps.get(key, UPGRADE_MAX)
            surface.blit(self.icons[key] if lv else self.icons_off[key], (x, y))
            px = x + 19
            two = cap > PIP_ROW
            h = 5 if two else 8
            for i in range(cap):
                row, col = divmod(i, PIP_ROW)
                self._pip(surface, px + col * (PIP_W + 1),
                          y + (2 + row * (h + 1) if two else 4), PIP_W, h, i < lv,
                          UPGRADE_COLORS[key], style.empty)
            x += TRACK_W

    def _ammo(self, surface, st, style):
        y = L.H - 21
        xs, end = self._ammo_xs(st)
        for (x, num, key), icon, off, count, glyph in (
                (xs[0], self.icon_missile, self.icon_missile_off, st.missiles, st.missile_glyph),
                (xs[1], self.icons["bomb"], self.icons_off["bomb"], st.bombs, st.bomb_glyph)):
            surface.blit(icon if count else off, (x, y))
            _text(surface, (num, y + 4), f"{count}", style.text if count else style.label, "big")
            draw_glyph(surface, key, y + 3, glyph, style.label)
        if st.recording:
            pygame.draw.circle(surface, C["rd3"], (end + 14, y + 8), 2)
            _text(surface, (end + 19, y + 5), S.HUD_REC, style.label)

    # ── strato sopra la scena ──

    def draw(self, surface, st: HudState, under=True):
        """HUD completo; con `under=False` le lastre sono gia' state disegnate
        sotto gli sprite (`draw_under`)."""
        if under:
            self.draw_under(surface, st)
        style = STYLE_HIGH if st.high_contrast else STYLE
        x0 = L.g(1)
        # Alto sinistra: vite e scudo, nave AI
        self._lives(surface, x0, 6, st.lives, st.shield, st.shield_max,
                    self.life_last if st.last_life else self.life, style)
        if st.last_life:
            _text(surface, (x0 + LIFE_STEP + 4, 7), S.HUD_LAST_LIFE, C["rd4"])
        if st.ally is not None:
            a = st.ally
            _text(surface, (x0, 32), S.HUD_AI, C["gr3"] if not a.eliminated else style.label)
            if a.eliminated:
                _text(surface, (x0 + L.g(2), 32), S.HUD_ALLY_DOWN, C["rd4"])
            else:
                self._lives(surface, x0 + L.g(2), 31, a.lives, a.shield, a.shield_max,
                            self.life_ai, style)
        # Alto centro: livello o barra del boss
        if st.boss is not None:
            self._boss(surface, st, style)
        else:
            self._level(surface, st, style)
        for text, color, y in self._notes(st):
            _text(surface, (L.W // 2, y), text, color, align="center")
        # Alto destra: score e record
        xr = L.W - L.g(1)
        T.digits(surface, (xr, 6), st.score, 7, color=style.text, dim=style.zeros,
                 align="right", outline=True)
        xl = xr - T.width("0000000", "big") - 6
        _text(surface, (xl, 7), S.HUD_SCORE, style.label, align="right")
        T.digits(surface, (xr, 18), st.hi_score, 7, color=style.label, dim=style.zeros,
                 font="small", align="right", outline=True)
        _text(surface, (xl, 18), S.HUD_HI, style.label, align="right")
        # Basso: munizioni e potenziamenti
        self._ammo(surface, st, style)
        self._tracks(surface, st, style)
        # Testo del pickup vicino alla nave
        pk = st.pickup
        if pk is not None and pk.age < 1:
            y = pk.y - L.g(2) - int(PICKUP_RISE_PX * pk.age)
            x = max(L.g(1) + T.width(pk.text) // 2,
                    min(L.W - L.g(1) - T.width(pk.text) // 2, pk.x))
            if pk.age < 0.75 or not st.flashes or (st.tick // 3) % 2 == 0:
                # mai sopra le fasce dell'HUD
                y = max(L.g(4), min(L.H - 36, y))
                _text(surface, (x, y), pk.text,
                      style.text if st.high_contrast else pk.color, align="center")


_HUD = None


def default_hud():
    global _HUD
    if _HUD is None:
        _HUD = Hud()
    return _HUD


def draw_hud(surface, state: HudState, under=True):
    """Disegna l'HUD di `state` (Hud condiviso)."""
    default_hud().draw(surface, state, under)


def draw_hud_under(surface, state: HudState):
    """Lastre e vignetta dell'HUD, da disegnare tra lo sfondo e gli sprite."""
    default_hud().draw_under(surface, state)


def draw_world_hud(surface, world, hi_score=None):
    """HUD essenziale di un World senza partita (GameEnv con render)."""
    draw_hud(surface, hud_state(world, hi_score or 0))
