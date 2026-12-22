"""HUD della partita su `HudState`, uno stato in sola lettura.

`HudState` contiene tutto quello che l'HUD mostra; lo costruisce un
adattatore (`hud_state`) leggendo solo attributi pubblici del World e
delle entita', con valori di ripiego per i campi che arriveranno con il
director dell'endless e la campagna (rank = livello attuale, barra del boss
assente). L'HUD non scrive mai nel World.

Disposizione (640x360, griglia di 8 px):
- alto sinistra: vite e scudo a segmenti; in coop sotto il pannello AI;
- alto centro: livello (o rank, o STAGE n nella campagna) con barra di
  avanzamento; la stessa fascia ospita la barra del boss quando c'e' (nome,
  vita, tacche delle soglie di fase, ENRAGED lampeggiante);
- alto destra: score a 7 cifre con gli zeri attenuati e record;
- basso sinistra: missili e bombe con il glifo del tasto;
- basso destra: i 4 potenziamenti con un pip per livello (tetto della traccia);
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
from src.ui.widgets import draw_glyph

C = pal.COLORS

UPGRADE_KEYS = ("engine", "weapon", "shield", "bomb")
UPGRADE_COLORS = {"engine": C["gr3"], "weapon": C["or3"], "shield": C["bl3"], "bomb": C["vi3"]}
UPGRADE_MAX = 5         # pip di una traccia se lo stato non da' il tetto
PICKUP_RISE_PX = 18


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
              missile_glyph="M", bomb_glyph="B", flashes=True):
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
    )


class Hud:
    """Disegno dell'HUD (icone dell'atlas e vignetta pre-renderizzate)."""

    def __init__(self, atlas=None):
        if atlas is None:
            from src.gfx.atlas import default_atlas
            atlas = default_atlas()
        self.atlas = atlas
        self.life = atlas.get("hud_life").frames[0]
        self.life_ai = atlas.get("hud_life", "ai").frames[0]
        self.icons = {k: atlas.get(f"pickup_{k}").frames[0] for k in UPGRADE_KEYS}
        self.icon_missile = atlas.get("pickup_missile").frames[0]
        self.vignette = self._vignette()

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

    # ── pezzi ──

    def _segments(self, surface, x, y, value, total, color, w=6, h=3):
        for i in range(total):
            r = (x + i * (w + 1), y, w, h)
            surface.fill(theme.SHADOW, (r[0] + 1, r[1] + 1, w, h))
            surface.fill(color if i < value else C["n3"], r)

    def _lives(self, surface, x, y, lives, shield, shield_max, icon):
        for i in range(lives):
            surface.blit(icon, (x + i * 16, y))
        if shield_max > 0:
            self._segments(surface, x, y + 10, shield, shield_max, C["bl3"])

    def draw(self, surface, st: HudState):
        # Ultima vita: vignetta che pulsa (fissa con i flash ridotti)
        if st.last_life:
            if st.flashes:
                k = (st.tick % 90) / 90.0
                alpha = int(110 + 90 * (1 - abs(2 * k - 1)))
            else:
                alpha = 120
            self.vignette.set_alpha(alpha)
            surface.blit(self.vignette, (0, 0))

        x0, y0 = L.g(1), L.g(1) - 2
        # Alto sinistra: vite e scudo
        self._lives(surface, x0, y0, st.lives, st.shield, st.shield_max, self.life)
        if st.ally is not None:
            ay = y0 + L.g(2) + 4
            a = st.ally
            T.draw(surface, (x0, ay), S.HUD_AI, C["gr3"] if not a.eliminated else theme.FAINT)
            if a.eliminated:
                T.draw(surface, (x0 + L.g(2), ay), S.HUD_ALLY_DOWN, theme.FAINT)
            else:
                self._lives(surface, x0 + L.g(2), ay, a.lives, a.shield, a.shield_max,
                            self.life_ai)

        # Alto centro: livello o barra del boss
        cx = L.W // 2
        if st.boss is not None:
            bw = L.g(30)
            bar = pygame.Rect(cx - bw // 2, y0 + 10, bw, 4)
            T.draw(surface, (cx, y0), st.boss.name, C["mg3"], align="center")
            surface.fill(C["n2"], bar)
            surface.fill(C["mg3"], (bar.x, bar.y, int(bar.width * st.boss.fraction), bar.height))
            for t in st.boss.ticks:
                tx = bar.x + int(bar.width * t)
                surface.fill(theme.SHADOW, (tx, bar.y, 1, bar.height))
                surface.fill(C["n7"], (tx, bar.y - 2, 1, 2))
                surface.fill(C["n7"], (tx, bar.bottom, 1, 2))
            if st.boss.enraged and (st.tick // 8) % 2 == 0:
                T.draw(surface, (bar.right + 4, y0 + 7), S.HUD_ENRAGED, C["rd3"])
        else:
            if st.stage is not None:
                label = f"{S.HUD_STAGE} {st.stage}"
            elif st.rank == st.level:
                label = f"{S.HUD_LEVEL} {st.level}"
            else:
                label = f"{S.HUD_RANK} {st.rank}"
            T.draw(surface, (cx, y0), label, theme.ACCENT, "big", align="center")
            if st.progress is not None:
                bw = L.g(12)
                bar = pygame.Rect(cx - bw // 2, y0 + 11, bw, 2)
                surface.fill(C["n2"], bar)
                surface.fill(C["ye2"], (bar.x, bar.y, int(bar.width * st.progress), bar.height))
        if st.toast:
            T.draw(surface, (cx, y0 + L.g(2) + 4), st.toast, theme.BAD, align="center")
        if st.demo:
            T.draw(surface, (cx, y0 + L.g(2) + 4 if not st.toast else y0 + L.g(4)),
                   S.HUD_DEMO, C["gr3"], align="center")

        # Alto destra: score e record
        xr = L.W - L.g(1)
        T.digits(surface, (xr, y0), st.score, 7, align="right")
        T.draw(surface, (xr - T.width("0000000", "big") - 4, y0 + 1), S.HUD_SCORE, theme.DIM,
               align="right")
        hi = f"{S.HUD_HI} "
        hw = T.width("0000000")
        T.digits(surface, (xr, y0 + 11), st.hi_score, 7, color=theme.MUTED, dim=C["n3"],
                 font="small", align="right")
        T.draw(surface, (xr - hw - 2, y0 + 11), hi, theme.DIM, align="right")

        # Basso sinistra: missili e bombe con il tasto
        yb = L.H - L.g(2) - 2
        x = x0
        surface.blit(self.icon_missile, (x, yb - 3))
        x += 18
        T.draw(surface, (x, yb + 2), f"{st.missiles}", theme.TEXT if st.missiles else theme.FAINT)
        x += L.g(2)
        x += draw_glyph(surface, x, yb, st.missile_glyph, theme.MUTED) + L.g(2)
        surface.blit(self.icons["bomb"], (x, yb - 3))
        x += 18
        T.draw(surface, (x, yb + 2), f"{st.bombs}", theme.TEXT if st.bombs else theme.FAINT)
        x += L.g(2)
        x += draw_glyph(surface, x, yb, st.bomb_glyph, theme.MUTED)
        if st.recording:
            rx = x + L.g(2)
            pygame.draw.circle(surface, C["rd3"], (rx + 2, yb + 5), 2)
            T.draw(surface, (rx + 7, yb + 2), S.HUD_REC, theme.DIM)

        # Basso destra: potenziamenti, un pip per livello fino al tetto
        pips = {key: st.upgrade_caps.get(key, UPGRADE_MAX) for key, _lv in st.upgrades}
        x = L.W - sum(16 + 3 + n * 3 + L.g(1) for n in pips.values())
        for key, lv in st.upgrades:
            cap = pips[key]
            icon = self.icons[key]
            if lv == 0:
                icon.set_alpha(90)
            surface.blit(icon, (x, yb - 3))
            icon.set_alpha(None)
            px = x + 19
            col = UPGRADE_COLORS[key]
            for i in range(cap):
                r = (px + i * 3, yb + 1 + (0 if i % 2 else 2), 2, 6 if i % 2 else 4)
                surface.fill(col if i < lv else C["n3"], r)
            x += 16 + 3 + cap * 3 + L.g(1)

        # Testo del pickup vicino alla nave
        pk = st.pickup
        if pk is not None and pk.age < 1:
            y = pk.y - L.g(2) - int(PICKUP_RISE_PX * pk.age)
            x = max(L.g(1) + T.width(pk.text) // 2,
                    min(L.W - L.g(1) - T.width(pk.text) // 2, pk.x))
            if pk.age < 0.75 or (st.tick // 3) % 2 == 0:
                T.draw(surface, (x, max(L.g(4), y)), pk.text, pk.color, align="center")


_HUD = None


def default_hud():
    global _HUD
    if _HUD is None:
        _HUD = Hud()
    return _HUD


def draw_hud(surface, state: HudState):
    """Disegna l'HUD di `state` (Hud condiviso)."""
    default_hud().draw(surface, state)


def draw_world_hud(surface, world, hi_score=None):
    """HUD essenziale di un World senza partita (GameEnv con render)."""
    draw_hud(surface, hud_state(world, hi_score or 0))
