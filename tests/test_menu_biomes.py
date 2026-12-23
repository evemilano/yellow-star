"""Sfondi dei menu coi biomi (Backdrop) e testi di How to Play."""

import re
import sys
import threading
import time

import pygame
import pytest

from src import input as inp
from src import strings as S
from src.gfx import biomes
from tests.test_ui import app, user_data  # noqa: F401  (fixture)

FRAME = 1000 / 60


@pytest.fixture
def slow_builds(monkeypatch):
    """Build dei biomi rallentate e contate: [nomi], massimo in contemporanea."""
    log = {"names": [], "running": 0, "max": 0}
    lock = threading.Lock()
    real = biomes.make

    def make(name, seed=0):
        b = real(name, seed)
        build = b.build

        def slow():
            with lock:
                log["names"].append(name)
                log["running"] += 1
                log["max"] = max(log["max"], log["running"])
            try:
                time.sleep(0.03)
                return build()
            finally:
                with lock:
                    log["running"] -= 1
        b.build = slow
        return b
    monkeypatch.setattr(biomes, "make", make)
    return log


def held(bg):
    return set(bg._cache) | set(bg._ready)


# ── rotazione e scelta ─────────────────────────────────────

def test_menus_rotate_through_every_biome(app, monkeypatch):
    from src.scenes import common
    from src.scenes.menu import MainMenuScene
    monkeypatch.setattr(common, "ROTATE_TICKS", 20)
    monkeypatch.setattr(common, "ROTATE_FADE", 6)
    app.scenes.reset(MainMenuScene(app))
    bg = app.backdrop.biomes
    seen = []
    for _ in range(30 * len(biomes.NAMES)):
        app.tick(FRAME)
        if not seen or seen[-1] != bg.name:
            seen.append(bg.name)
        assert len(held(bg)) <= 3
    assert tuple(seen[:len(biomes.NAMES)]) == biomes.NAMES


def test_campaign_select_shows_the_highlighted_stage(app):
    from src.content.stages import STAGES
    from src.scenes import tour
    from src.scenes.campaign import CampaignSelectScene
    from src.scenes.menu import MainMenuScene
    tour.unlock_all_stages()
    app.scenes.reset(MainMenuScene(app))
    scene = app.scenes.push(CampaignSelectScene(app))
    bg = app.backdrop.biomes
    for stage in STAGES:
        scene.form.focus_key(f"stage_{stage.number}")
        tour.settle(app, 50)
        assert bg.name == stage.biome and bg.next is None
    # sulla riga della difficolta' resta l'ultimo stage
    scene.form.focus_key("difficulty")
    tour.settle(app, 50)
    assert bg.name == STAGES[-1].biome
    # tornando al menu la rotazione riparte da dove si era, senza salti
    app.dispatch(inp.UI_BACK)
    tour.settle(app, 5)
    assert bg.rotate and bg.name == STAGES[-1].biome


@pytest.mark.parametrize("hold", [1, 12])
def test_fast_selection_ends_on_the_right_biome(slow_builds, hold):
    """Scorrendo gli stage (piu' veloci e piu' lenti dell'attesa) c'e' al
    massimo una build alla volta e alla fine resta il bioma scelto."""
    from src.content.stages import STAGES
    from src.scenes.common import Backdrop
    bd = Backdrop(threaded=True)
    bg = bd.biomes
    slow_builds["names"].clear()
    order = [s.biome for s in STAGES]
    for name in (order + order[::-1]) * 2 + ["arctic"]:
        for _ in range(hold):
            bd.update(FRAME, name)
            assert len(held(bg)) <= 4
            time.sleep(0.001)
    assert slow_builds["max"] <= 1
    if hold == 1:
        assert slow_builds["names"] == []     # nessuna scelta e' rimasta ferma
    for _ in range(400):
        bd.update(FRAME, "arctic")
        if bg.name == "arctic" and bg.next is None and not bg.building:
            break
        time.sleep(0.002)
    assert bg.name == bg.target == "arctic" and bg.next is None
    for _ in range(60):
        bd.update(FRAME, "arctic")
    assert bg.name == "arctic" and slow_builds["max"] == 1
    assert len(held(bg)) <= 2


def test_selection_during_a_rotation_fade():
    """La dissolvenza lunga della rotazione si accorcia e non resta il suo bioma."""
    from src.scenes import common
    bd = common.Backdrop(threaded=False)
    bg = bd.biomes
    bg.set_biome("desert")
    bd.update(FRAME)
    bd.update(FRAME)
    assert bg.next is not None and bg.fade == common.ROTATE_FADE
    for _ in range(3 * common.PICK_FADE + 20):
        bd.update(FRAME, "space")
    assert bg.name == "space" and bg.next is None


def test_popups_keep_the_backdrop(app):
    from src.scenes import tour
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(MainMenuScene(app))
    app.backdrop.biomes.set_biome("sea", fade=False)
    tour.settle(app, 4)
    app.dispatch(inp.UI_BACK)
    assert type(app.scenes.top).__name__ == "ConfirmScene"
    before = app.backdrop
    tour.settle(app, 30)
    assert app.backdrop is before and before.biomes.name == before.biomes.target == "sea"


def test_stage_biomes_are_shared_with_the_game(app, monkeypatch):
    """Intro e fine stage usano lo stesso bioma gia' pronto, senza build."""
    from src.content.stages import STAGES
    from src.scenes import tour
    from src.scenes.campaign import CampaignRun, CampaignSelectScene, StageClearScene
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(MainMenuScene(app))
    scene = app.scenes.push(CampaignSelectScene(app))
    tour.settle(app, 50)
    view = app.world_view().background
    menu = app.backdrop.biomes
    assert menu.name == STAGES[0].biome
    built = []
    real = biomes.make
    monkeypatch.setattr(biomes, "make", lambda n, s=0: (built.append(n), real(n, s))[1])
    scene.start(1)
    assert view.current is menu.current and not view.rotate and built == []
    view.fixed("space", fade=False)
    built.clear()
    app.scenes.replace(StageClearScene(app, CampaignRun(), STAGES[2], 0, {}, 1, 0))
    assert menu.current is view.current and built == [STAGES[3].biome]   # solo il prossimo
    view.wait()


def test_same_seed_means_same_biome_in_menu_and_game(app):
    assert app.backdrop.biomes.seed == app.world_view().background.seed


def test_quit_waits_for_a_running_build(app, slow_builds):
    from src.scenes.menu import MainMenuScene
    app.threaded_backdrop = True
    bg = app.backdrop.biomes
    interval = sys.getswitchinterval()
    bg.prebuild("jungle")
    assert bg.building
    app.running = False
    app.run(first=MainMenuScene(app))
    assert not bg.building and not any(
        t.name.startswith("biome-") for t in threading.enumerate())
    assert sys.getswitchinterval() == interval


# ── How to Play: testi e codice ────────────────────────────

def _howto_strings():
    def walk(o):
        if isinstance(o, str):
            yield o
        elif isinstance(o, dict):
            for v in o.values():
                yield from walk(v)
        else:
            for v in o:
                yield from walk(v)
    return [t for n in dir(S) if n.startswith("HOWTO_") for t in walk(getattr(S, n))]


def test_howto_numbers_come_from_the_code():
    """Niente cifre scritte a mano (salvo '+1' dei pickup) e nessun segnaposto
    sconosciuto o inutilizzato."""
    from src.scenes.info import howto_facts
    facts = howto_facts()
    used = set()
    for text in _howto_strings():
        assert not re.search(r"\d", re.sub(r"\{\w+\}|\+1", "", text)), text
        used |= set(re.findall(r"\{(\w+)\}", text))
        text.format(**facts)
    assert used == set(facts)
    assert all(v is not None for v in facts.values())


def test_howto_rounded_numbers_are_exact():
    import settings as C
    from src.upgrades import MAX_UPGRADE_LEVEL, UpgradeManager
    assert C.PLAYER_INVINCIBLE_TIME % 1000 == 0
    assert C.BOMB_FIELD_DURATION % 1000 == 0
    assert C.MISSILE_POWERUP_INTERVAL % C.FPS == 0
    # "every {life_step}" vale anche dopo l'ultima soglia fissa
    assert C.EXTRA_LIFE_SCORES[2:] == (C.EXTRA_LIFE_STEP,)
    up = UpgradeManager()
    assert set(up.caps.values()) == {MAX_UPGRADE_LEVEL}


def test_howto_claims_on_enemies_and_difficulty():
    from src.scenes.info import ENEMIES
    from src.sim import world
    from src.sim.difficulty import EASY, HARD, NORMAL
    from src.sim.enemies import ARCHETYPES, ELITE_HP_MULT
    a = ARCHETYPES
    assert set(ENEMIES) == set(S.HOWTO_ENEMY_TEXT) == set(a)
    assert {k for k in a if a[k].telegraph_ms} == {"charger", "gunner"}
    assert {k for k in a if a[k].fire_ms and not a[k].telegraph_ms} == {"weaver", "bulwark"}
    assert a["drone"].fire_ms == 0 and a["diver"].fire_ms == 0
    assert {k for k in a if a[k].guaranteed_drop} == {"bulwark"}
    assert a["bulwark"].hp == max(x.hp for x in a.values())
    assert ELITE_HP_MULT == 2 and world.ELITE_POINTS_MULT == 2
    assert world.SPLIT_INTO == {"l": "s"}
    assert EASY.auto_bomb and not NORMAL.auto_bomb and not HARD.auto_bomb
    assert not EASY.weapon_loss and NORMAL.weapon_loss and HARD.weapon_loss


def test_howto_claims_on_weapons():
    from src import upgrades as U
    from src.scenes.info import howto_facts
    from src.sim.world import World
    f = howto_facts()
    plasma = [d for _y, _v, d in U.WEAPON_SHOTS[f["plasma_level"]]]
    assert max(d for r in U.WEAPON_SHOTS for _y, _v, d in r) == max(plasma) == 2
    # il missile attraversa gli asteroidi senza danno
    w = World(seed=1, listen=False)
    w.spawn_asteroid("l", 200, 180, 0.0)
    ast = w.asteroids.sprites()[0]
    p = w.ships[0].player
    p.rect.center = (100, 180)
    p.missiles = 1
    hp = ast.hp
    fire = {"vertical": 0, "horizontal": 0, "shoot": False, "missile": True, "bomb": False}
    w.step([fire])
    m = w.ships[0].missiles.sprites()[0]
    for _ in range(60):
        w.step([None])
    assert m.rect.x > ast.rect.right and ast.hp == hp


def test_howto_claims_on_bosses():
    """Il nucleo e' sempre il punto (alla pari o da solo) che soffre di piu'."""
    from src.content.bosses import BOSSES
    from src.sim import boss as B
    from src.sim.world import World
    cycles = 0
    for d in BOSSES.values():
        for ph in range(len(d.phases)):
            armor = {}
            for p in d.parts:
                armor.setdefault(p.role, []).append(B._armor(p.armor, ph))
            assert min(armor["core"]) >= max(max(v) for v in armor.values()), (d.key, ph)
            cycles += bool(d.phases[ph].core_cycle)
    assert cycles and any(0 in p.armor for d in BOSSES.values() for p in d.parts)
    assert B.BOMB_FRACTION <= 0.05 and B.SHIFT_TICKS > 0
    assert B.ENRAGE_TICKS < B.TIMEOUT_TICKS
    w = World(seed=1, mode="campaign", stage=1, section="boss")
    for _ in range(60 * 20):
        w.ships[0].player.invincible = True
        w.ships[0].player.invincible_timer = w.now_ms()
        w.step([None])
        if w.boss is not None and w.boss.state == "fight":
            break
    b = w.boss
    hp = b.hp
    w.damage_enemy(b.hull, 99, "ram", w.ships[0])
    assert b.hp == hp
    b.lasers.append(B.BossLaser(300, 100, 0, 10 ** 6))
    w.boss_hazards.add(b.lasers[-1])
    b.on_bomb()
    assert not w.boss_hazards


# ── How to Play: pagine ────────────────────────────────────

@pytest.mark.parametrize("overlay", [False, True])
def test_howto_pages_fit_without_overlaps(app, monkeypatch, overlay):
    from src.gfx.bitmap_font import BitmapFont
    from src.scenes import info
    from src.ui import theme
    # i tasti con l'etichetta piu' lunga
    for a, k in ((inp.MOVE_UP, pygame.K_LSHIFT), (inp.MOVE_DOWN, pygame.K_RSHIFT),
                 (inp.MOVE_LEFT, pygame.K_LCTRL), (inp.MOVE_RIGHT, pygame.K_RCTRL),
                 (inp.FIRE, pygame.K_PAGEDOWN)):
        assert app.input.rebind_key(a, k)[0] != "reserved"
    texts, panels = [], []
    real_text, real_panel = BitmapFont.render_to, theme.panel

    def text(self, target, pos, t, *a, **k):
        r = real_text(self, target, pos, t, *a, **k)
        if t.strip():
            texts.append((t, pygame.Rect(r)))
        return r

    def panel(surface, rect, *a, **k):
        panels.append(pygame.Rect(rect))
        return real_panel(surface, rect, *a, **k)
    monkeypatch.setattr(BitmapFont, "render_to", text)
    monkeypatch.setattr(theme, "panel", panel)
    scene = info.HowToPlayScene(app, overlay=overlay)
    screen = app.logical.get_rect()
    for page in range(len(S.HOWTO_TABS)):
        scene.tabs.index = page
        texts.clear()
        panels.clear()
        scene.draw(app.logical)
        assert len(texts) > 12 and panels
        for i, (t, r) in enumerate(texts):
            assert screen.contains(r), (page, t, r)
            touching = [p for p in panels if p.colliderect(r)]
            assert all(p.inflate(-4, -4).contains(r) for p in touching), (page, t, r)
            for t2, r2 in texts[i + 1:]:
                assert not r.colliderect(r2), (page, t, t2)


def test_howto_navigation_and_rebound_glyphs(app, monkeypatch):
    from src.scenes import info
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(MainMenuScene(app))
    scene = app.scenes.push(info.HowToPlayScene(app))
    app.input.rebind_key(inp.FIRE, pygame.K_j)
    app.input.rebind_pad(inp.BOMB, "y")
    glyphs = []
    real = info.draw_glyph
    monkeypatch.setattr(info, "draw_glyph",
                        lambda s, x, y, g, *a, **k: (glyphs.append(g), real(s, x, y, g, *a, **k))[1])
    app.tick(FRAME)
    assert app.input.key_glyph(inp.FIRE) in glyphs and "J" in glyphs and "Y" in glyphs
    app.dispatch(inp.UI_RIGHT)
    assert scene.tabs.index == 1
    app.tick(FRAME)
    app.dispatch(inp.UIEvent(inp.CLICK, scene.tabs._hit[2].center))
    app.dispatch(inp.UIEvent(inp.CLICK, scene.tabs._hit[2].center))   # gia' aperta
    assert scene.tabs.index == 2
    app.dispatch(inp.UI_CONFIRM)
    assert scene.last_page and app.scenes.top is scene
    app.dispatch(inp.UI_CONFIRM)
    assert type(app.scenes.top).__name__ == "MainMenuScene"
    app.scenes.push(info.HowToPlayScene(app))
    app.dispatch(inp.UI_BACK)
    assert type(app.scenes.top).__name__ == "MainMenuScene"


def test_rank_label_in_endless_and_stage_in_campaign(app, monkeypatch):
    from src.gfx.bitmap_font import BitmapFont
    from src.scenes.results import ResultsScene
    texts = []
    real = BitmapFont.render_to
    monkeypatch.setattr(BitmapFont, "render_to",
                        lambda self, t, pos, text, *a, **k:
                        (texts.append(text), real(self, t, pos, text, *a, **k))[1])
    base = {"score": 10, "table": "endless:normal:solo", "level": 6, "seconds": 61, "kills": 1,
            "accuracy": 0.5, "lives_lost": 3, "hi_score": 0, "difficulty": "normal"}
    ResultsScene(app, base).draw(app.logical)
    assert "RANK" in texts and "LEVEL" not in texts
    texts.clear()
    ResultsScene(app, dict(base, mode="campaign", table="campaign:normal:solo", stage=6,
                           stage_name="NEON CITY")).draw(app.logical)
    assert "STAGE" in texts and "RANK" not in texts and "6 NEON CITY" in texts
    assert "{level}" in S.TRAINING_GAME_BOTTOM and "RANK" in S.TRAINING_GAME_BOTTOM
