"""HUD leggibile e opzione "High contrast" (src/ui/hud.py, src/gfx/contrast.py)."""

import json
from dataclasses import replace

import pygame
import pytest

from src import palette as pal

C = pal.COLORS


@pytest.fixture
def app(tmp_path, monkeypatch):
    """App headless con i dati dell'utente in tmp (percorsi ripristinati)."""
    from src import human_recorder, neat_trainer, save, scores
    monkeypatch.setattr(save, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(scores, "SCORES_FILE", str(tmp_path / "scores.json"))
    monkeypatch.setattr(scores, "SCORES_V1_BACKUP", str(tmp_path / "scores_v1.json"))
    monkeypatch.setattr(human_recorder, "SESSIONS_DIR", str(tmp_path / "sessions"))
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_PATH", str(tmp_path / "best.pkl"))
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_META_PATH", str(tmp_path / "meta.json"))
    from src.scenes import tour
    yield tour.make_headless_app(str(tmp_path), redirect=False)
    pygame.display.set_mode((1, 1))


def _set(app, on, **video):
    for key, value in dict(video, high_contrast=on).items():
        app.settings.set("video", key, value)
    app.apply_settings(audio=False, controls=False)


# ── impostazione ───────────────────────────────────────────

def test_setting_default_off_persists_and_tolerates_old_files(tmp_path):
    from src.user_settings import SETTINGS_VERSION, Settings
    path = str(tmp_path / "settings.json")
    assert Settings(path=path).get("video", "high_contrast") is False
    # file di prima dell'opzione: stessa versione, le altre voci restano
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "video": {"bloom": False, "reduced_flashes": True}}, f)
    s = Settings.load(path)
    assert SETTINGS_VERSION == 1
    assert s.get("video", "high_contrast") is False
    assert s.get("video", "bloom") is False and s.get("video", "reduced_flashes") is True
    assert s.set("video", "high_contrast", True) is True
    assert s.save()
    assert Settings.load(path).get("video", "high_contrast") is True
    # valore del tipo sbagliato: torna al default
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "video": {"high_contrast": "yes"}}, f)
    assert Settings.load(path).get("video", "high_contrast") is False


def test_option_row_visible_fits_and_toggles(app):
    from src import input as inp
    from src import strings as S
    from src.scenes.options import TABS, OptionsScene
    from src.ui import layout as L
    from src.ui import text as T
    scene = OptionsScene(app, tab=TABS.index("video"))
    app.scenes.reset(scene)
    keys = [i.key for i in scene.form.items]
    assert abs(keys.index("high_contrast") - keys.index("reduced_flashes")) == 1
    for item in scene.form.items:
        assert scene.form.rect.contains(item.rect), item.key
    row = scene.form.items[keys.index("high_contrast")]
    assert T.width(S.OPT_HIGH_CONTRAST) + L.g(1) < row.label_w
    assert T.width(S.OPT_HIGH_CONTRAST_DESC) <= L.W - L.g(4)
    scene.form.focus_key("high_contrast")
    app.dispatch(inp.UI_CONFIRM)
    assert app.settings.get("video", "high_contrast") is True


def test_applies_to_running_game_from_pause(app):
    """Pausa > Options > High contrast: la partita in corso cambia subito."""
    from src import input as inp
    from src.scenes import tour
    from src.scenes.gameplay import GameScene
    scene = GameScene(app, seed=4, record=False)
    app.scenes.reset(scene)
    tour.settle(app, 90)
    game = scene.game
    tick = game.world.tick
    assert game.view.high_contrast is False and game.hud_state().high_contrast is False
    normal = pygame.Surface((640, 360))
    game.draw(normal)
    app.dispatch(inp.PAUSE)
    tour.choose(app, "options")
    options = app.scenes.top
    options.tabs.index = 1
    options._build()
    tour.choose(app, "high_contrast")
    assert game.view.high_contrast is True and game.hud_state().high_contrast is True
    high = pygame.Surface((640, 360))
    game.draw(high)
    assert game.world.tick == tick
    assert (sum(pygame.transform.average_color(high)[:3])
            < sum(pygame.transform.average_color(normal)[:3]))
    # spenta di nuovo: lo stesso frame di prima
    app.dispatch(inp.UI_CONFIRM)
    again = pygame.Surface((640, 360))
    game.draw(again)
    assert game.view.high_contrast is False
    assert pygame.image.tobytes(again, "RGB") == pygame.image.tobytes(normal, "RGB")


# ── contrasto misurato ─────────────────────────────────────

def _lum(rgb):
    out = 0.0
    for c, k in zip(rgb, (0.2126, 0.7152, 0.0722)):
        c /= 255
        out += k * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out


def _ratio(a, b):
    a, b = _lum(a), _lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def _text_contrast(surface, rect, text, color, font):
    """Contrasto peggiore tra il testo e i pixel che lo toccano.

    I colori propri del testo (la tinta e l'ombreggiatura del font grande)
    si leggono da una copia disegnata da sola.
    """
    from src.ui import text as T
    alone = pygame.Surface((T.width(text, font), 10))
    alone.fill((1, 2, 3))
    T.draw(alone, (0, 0), text, color, font, shadow=False)
    own = {alone.get_at((x, y))[:3] for x in range(alone.get_width()) for y in range(10)}
    own.discard((1, 2, 3))
    main = max(own, key=_lum)
    pixels = [(x, y) for x in range(rect.left, rect.right) for y in range(rect.top, rect.bottom)
              if surface.get_at((x, y))[:3] == main]
    assert len(pixels) > 10, "testo non trovato"
    near = {surface.get_at((x + dx, y + dy))[:3] for x, y in pixels
            for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    return min(_ratio(main, c) for c in near - own)


def _state(**kw):
    from src.sim.world import World
    from src.ui.hud import hud_state
    st = hud_state(World(n_ships=1, seed=1), hi_score=7654321, recording=True)
    return replace(st, **{"score": 1234567, "missiles": 0, "bombs": 0, **kw})


def _bright_frame():
    """Il fotogramma piu' luminoso tra i 7 biomi, sulle fasce dell'HUD."""
    from src.gfx import biomes
    best, frame = -1.0, None
    for name in biomes.NAMES:
        biome = biomes.make(name, 5).build()
        biome.prepare()
        for scroll in range(0, 1300, 260):
            s = pygame.Surface((640, 360))
            biome.draw(s, scroll, (0, 0), scroll)
            avg = pygame.transform.average_color(s, (0, 330, 640, 30))[:3]
            if _lum(avg) > best:
                best, frame = _lum(avg), s
    return frame


@pytest.mark.parametrize("high", [False, True])
def test_hud_text_contrast(app, high):
    """Etichette e cifre >= 4.5:1 (7:1 ad alto contrasto) sul bioma piu'
    luminoso e perfino su uno sprite bianco passato sotto."""
    from src.ui.hud import STYLE, STYLE_HIGH, draw_hud, draw_hud_under
    style = STYLE_HIGH if high else STYLE
    want = 7.0 if high else 4.5
    areas = {"score": (pygame.Rect(545, 4, 28, 12), "SCORE", style.label, "small"),
             "hi": (pygame.Rect(580, 17, 54, 10), "7654321", style.label, "small"),
             "rank": (pygame.Rect(280, 4, 80, 10), "RANK 1", C["ye3"], "big"),
             "bombs": (pygame.Rect(88, 341, 10, 11), "0", style.label, "big"),
             "rec": (pygame.Rect(120, 340, 30, 12), "REC", style.label, "small")}
    white = pygame.Surface((640, 360))
    white.fill((255, 255, 255))
    for name, scene in (("bioma", _bright_frame()), ("bianco", white)):
        st = _state(high_contrast=high)
        if name == "bioma":
            draw_hud_under(scene, st)
        draw_hud(scene, st, under=False)
        for key, (rect, text, color, font) in areas.items():
            got = _text_contrast(scene, rect, text, color, font)
            print(f"{name:7s} {key:9s} {'alto' if high else 'normale'}: {got:.1f}:1")
            assert got >= want, (name, key, got)


# ── disposizione ───────────────────────────────────────────

def _variants():
    from src.ui.hud import AllyHud, BossHud
    boss = BossHud("LEVIATHAN MK2", 0.5, (0.66, 0.33), True)
    caps = {"weapon": 10, "engine": 5, "shield": 5, "bomb": 5}
    full = (("engine", 5), ("weapon", 10), ("shield", 5), ("bomb", 5))
    return {
        "solo": {},
        "ultima vita": {"lives": 1, "last_life": True, "shield": 1, "shield_max": 3},
        "coop": {"lives": 5, "shield": 3, "shield_max": 3, "ally": AllyHud(5, 3, 3, False)},
        "ally down": {"ally": AllyHud(0, 0, 3, True), "toast": "ALLY DOWN"},
        "campagna": {"stage": 7, "progress": 0.4, "upgrade_caps": caps, "upgrades": full},
        "boss": {"lives": 5, "shield": 3, "shield_max": 3, "boss": boss, "upgrade_caps": caps,
                 "upgrades": full, "missiles": 12, "bombs": 2, "missile_glyph": "SPACE",
                 "bomb_glyph": "SPACE", "demo": True},
    }


@pytest.mark.parametrize("high", [False, True])
def test_plates_do_not_overlap_and_contain_the_hud(app, monkeypatch, high):
    """Le lastre stanno nello schermo, non si toccano e contengono il disegno."""
    from src.ui import hud, theme
    real = theme.plate
    for name, kw in _variants().items():
        plates = []
        monkeypatch.setattr(theme, "plate", lambda s, r, hc=False: plates.append(pygame.Rect(r)))
        st = _state(**{"recording": False, "high_contrast": high, "tick": 0, **kw})
        surf = pygame.Surface((640, 360))
        surf.fill((1, 2, 3))
        hud.draw_hud_under(pygame.Surface((640, 360)), st)     # vignetta altrove
        for i, r in enumerate(plates):
            assert surf.get_rect().contains(r), (name, r)
            assert r.collidelist(plates[i + 1:]) == -1, (name, r)
        # fuori dalle lastre non si disegna niente
        hud.draw_hud(surf, st, under=False)
        for r in plates:
            surf.fill((1, 2, 3), r)
        changed = pygame.mask.from_threshold(surf, (1, 2, 3), (1, 1, 1, 255))
        changed.invert()
        assert changed.count() == 0, (name, changed.get_bounding_rects())
    monkeypatch.setattr(theme, "plate", real)


def test_weapon_track_shows_ten_distinct_pips(app):
    """Ogni livello dell'arma fino al 10 cambia l'HUD (pip contabili)."""
    from src.ui.hud import draw_hud
    seen = set()
    for level in range(11):
        surf = pygame.Surface((640, 360))
        draw_hud(surf, _state(upgrades=(("weapon", level),), upgrade_caps={"weapon": 10}))
        mask = pygame.mask.from_threshold(surf.subsurface((604, 338, 36, 20)), C["or3"],
                                          (1, 1, 1, 255))
        seen.add(mask.count())
    assert len(seen) == 11, seen


def test_enraged_is_steady_with_reduced_flashes(app):
    from src.ui.hud import BossHud, draw_hud
    boss = BossHud("ECLIPSE", 0.5, (0.66, 0.33), True)

    def frames(flashes):
        out = set()
        for tick in range(0, 32, 4):
            surf = pygame.Surface((640, 360))
            draw_hud(surf, _state(boss=boss, tick=tick, flashes=flashes))
            out.add(pygame.image.tobytes(surf, "RGB"))
        return len(out)
    assert frames(True) == 2 and frames(False) == 1


# ── campo di gioco ─────────────────────────────────────────

@pytest.mark.parametrize("bloom", [False, True])
@pytest.mark.parametrize("reduced", [False, True])
def test_outlines_and_dimmed_background(app, bloom, reduced):
    """Proiettile, nemico, nave e pickup hanno il loro contorno; sfondo piu'
    scuro; vale con ogni combinazione di bloom e flash ridotti."""
    _set(app, True, bloom=bloom, reduced_flashes=reduced)
    view = app.world_view()
    assert view.high_contrast and view.bloom is bloom and view.reduced_flashes is reduced
    view.background.set_biome("desert", fade=False)
    view.scroll = 0.0
    shown = {"bullet_enemy": "n7", "gunner": "or3", "ship_t1": "cy4", "pickup_weapon": "gr4",
             "asteroid_l0": "n6", "boss_frigate_core": "ye3"}
    r = view.renderer
    for i, (kind, tone) in enumerate(shown.items()):
        rects = []
        for outlines in (None, r.outlines):
            surf = pygame.Surface((640, 360)).convert()
            surf.fill(C["n0"])
            keep, r.outlines = r.outlines, outlines
            r.draw_item(surf, kind, pygame.Rect(60, 60, 10, 10), emit=False)
            r.outlines = keep
            rects.append(pygame.mask.from_threshold(surf, C[tone], (1, 1, 1, 255)).count())
        assert rects[1] > rects[0] + 8, (kind, rects)
    # contorni delle varianti (flash, enrage, fasi) e nessuno per i colpi amici
    keys = view.renderer.outlines
    assert "drone:flash" in keys and "boss_eclipse:phase2" in keys and "ship_t3:ai" in keys
    assert not any(k.startswith(("bullet_player", "bullet_plasma", "missile", "explosion"))
                   or "_charge" in k or "flame" in k for k in keys)
    lums = []
    for on in (False, True):
        view.high_contrast = on
        surf = pygame.Surface((640, 360)).convert()
        view._underlay.setup(view.background, None, view._contrast if on else None).draw(surf, 0)
        lums.append(_lum(pygame.transform.average_color(surf)[:3]))
    assert lums[1] < 0.5 * lums[0], lums


def test_hud_plates_never_cover_bullets(app):
    """Un colpo nemico sotto le lastre resta visibile (sono sotto gli sprite)."""
    from src.game import Game
    for on in (False, True):
        _set(app, on, bloom=False)
        game = Game(sound=app.audio, input_manager=app.input, view=app.world_view(), seed=2)
        for _ in range(5):
            game._advance()
        game.world.enemy_fire(500, 348, 0.0)
        bullet = next(iter(game.world.enemy_bullets))
        bullet.rect.center = (590, 31)          # bordo basso della lastra dello score
        surf = pygame.Surface((640, 360)).convert()
        game.draw(surf)
        assert max(_lum(surf.get_at((590 + d, 31))[:3]) for d in range(-2, 3)) > 0.8


def test_no_surface_allocated_per_frame(app, monkeypatch):
    """A opzione accesa, dopo il primo frame disegnare non crea surface."""
    from src.game import Game
    _set(app, True)
    game = Game(sound=app.audio, input_manager=app.input, view=app.world_view(), seed=6,
                mode="campaign", stage=1, section="boss")
    for _ in range(420):
        game._advance()
    target = pygame.Surface((640, 360)).convert()
    game.draw(target)
    made = []
    real = pygame.Surface

    class Spy(real):
        def __init__(self, *a, **k):
            made.append(a)
            super().__init__(*a, **k)
    monkeypatch.setattr(pygame, "Surface", Spy)
    for _ in range(30):
        game.draw(target)
    assert not made, made[:5]


def test_world_hash_unaffected(app, monkeypatch):
    """Stesso episodio (hash del golden) headless e disegnato ad alto contrasto."""
    from src.gfx.view import WorldView
    from tools import record_golden
    headless = record_golden.run_episode("threshold", 3, 1200)
    views = []
    real = WorldView.__init__

    def init(self, *a, **k):
        real(self, *a, **k)
        self.high_contrast = True
        views.append(self)
    monkeypatch.setattr(WorldView, "__init__", init)
    screen = pygame.Surface((640, 360))
    drawn = record_golden.run_episode("threshold", 3, 1200, render=True, screen=screen)
    assert views and views[0].high_contrast
    assert drawn == headless
