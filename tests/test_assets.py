"""Pipeline grafica (A1): lint, atlas headless, renderer, budget di draw."""

import pygame
import pytest

from src import palette as pal
from src.gfx.atlas import Atlas
from src.gfx.bitmap_font import BitmapFont
from src.gfx.city import CityBiome, W as CITY_W
from src.gfx.fx import Fx
from src.gfx.renderer import Renderer
from tools import lint_assets
from tools import pixelkit as pk


@pytest.fixture(scope="module")
def atlas():
    return Atlas()


def test_palette_48_colori_e_semantica():
    assert len(pal.COLORS) == 48
    assert len(pal.EMISSIVE) == 16
    assert not any(n.startswith("n") for n in pal.EMISSIVE)
    assert pal.BACKGROUND.isdisjoint(pal.EMISSIVE)
    assert pal.shift("cy4", 1) == "cy4" and pal.shift("n0", -1) == "n0"
    assert pal.swap("cy3", {"cy": "gr"}) == "gr3"


def test_lint_verde():
    errors = lint_assets.run_lint()
    assert errors == []


def test_lint_trova_orfani_e_hitbox_fuori():
    g = pk.new(10, 10)
    pk.rect(g, 2, 2, 3, 3, "n3")
    pk.put(g, 8, 8, "cy3")  # orfano
    bad = pk.SpriteDef(name="bad", frames=[g], hitbox=(8, 8), outline=False)
    errors = []
    lint_assets.lint_defs(errors, [bad])
    assert any("orfani" in e for e in errors)
    assert any("hitbox" in e for e in errors)


def test_atlas_headless(atlas):
    # conftest ha fatto set_mode((1, 1)) col driver dummy: convert_alpha riesce
    for key in ("ship_t1", "ship_t1:ai", "ship_t1:flash", "ship_flame", "drone",
                "drone:flash", "drone:elite", "bullet_player", "bullet_enemy",
                "explosion_m", "pickup_power", "pickup_power:missile", "logo", "hud_life"):
        assert key in atlas, key
    ship = atlas.get("ship_t1")
    assert ship.size == (48, 24) and ship.hitbox == (22, 10) and len(ship) == 3
    drone = atlas.get("drone")
    assert drone.size == (24, 20) and drone.hitbox == (18, 14) and len(drone) == 2
    exp = atlas.get("explosion_m")
    assert exp.size == (48, 48) and len(exp) == 10
    assert atlas.get("drone", "nonexistent") is drone
    # anche senza conversione (nessun display richiesto)
    raw = Atlas(convert=False)
    assert raw.get("ship_t1").frames[0].get_size() == (48, 24)


def test_font(atlas):
    small = BitmapFont(atlas, "small")
    big = BitmapFont(atlas, "display")
    assert small.size("ABC") == (17, 7)
    s = big.render("SCORE 0123", pal.COLORS["ye3"], shadow=pal.COLORS["n0"])
    assert s.get_width() > 60
    # carattere fuori intervallo -> '?', nessuna eccezione
    small.render("caffè")


def test_renderer_scena_di_prova(atlas):
    target = pygame.Surface((640, 360))
    r = Renderer(atlas)
    r.debug_hitboxes = True
    fx = Fx(seed=1)
    fx.burst(300, 180, 30)
    fx.shake(0.5)
    fx.flash("n7", 4)
    fx.update()
    city = CityBiome(5).build().prepare()
    items = [
        ("ship_t1", pygame.Rect(100, 175, 22, 10), None, 1),
        ("ship_t1", (60, 220, 22, 10), "ai", None),
        ("drone", pygame.Rect(400, 170, 18, 14), "flash", None),
        ("drone", pygame.Rect(450, 120, 18, 14), "elite", 7),
        ("bullet_player", pygame.Rect(200, 180, 8, 2), None, None),
        ("bullet_enemy", pygame.Rect(380, 180, 4, 4), None, None),
        ("explosion_m", pygame.Rect(300, 180, 0, 0), None, 3),
        ("pickup_power", pygame.Rect(500, 250, 12, 12), "missile", None),
    ]
    r.draw(target, items, background=city, scroll=1234.5, fx=fx, tick=77,
           overlay=lambda s: BitmapFont(atlas).render_to(s, (4, 4), "HUD", (255, 255, 255)))
    # nave + fiamma agganciata (2 ciascuna) + 6 altri sprite
    assert r.stats["sprites"] == 10
    # il centro dello sprite cade sul centro del rect
    probe = pygame.Surface((640, 360))
    probe.fill((0, 0, 0))
    r2 = Renderer(atlas, bloom=False)
    r2.draw(probe, [("bullet_enemy", pygame.Rect(318, 178, 4, 4), None, 0)])
    assert probe.get_at((320, 180))[:3] == pal.COLORS["n7"]
    # il canvas 8x8 (outline compreso) occupa esattamente 316..323
    # (draw_item: draw() riempirebbe lo sfondo con n0, il colore dell'outline)
    probe.fill((0, 0, 0))
    r2.draw_item(probe, "bullet_enemy", pygame.Rect(318, 178, 4, 4), frame=0)
    probe.set_colorkey((0, 0, 0))
    assert pygame.mask.from_surface(probe).get_bounding_rects() == [pygame.Rect(316, 176, 8, 8)]
    # rect di dimensioni dispari: la hitbox resta dove la mette il lint
    # (w//2 - hw//2 dal bordo del canvas)
    probe.fill((0, 0, 0))
    spr = atlas.get("drone")
    hit = pygame.Rect(101, 57, 18, 14)
    r2.draw_item(probe, "drone", hit, frame=0)
    w, h = spr.size
    canvas = pygame.Rect(hit.x - (w // 2 - hit.w // 2), hit.y - (h // 2 - hit.h // 2), w, h)
    for rr in pygame.mask.from_surface(probe).get_bounding_rects():
        assert canvas.contains(rr), (rr, canvas)
    # senza bloom e senza sfondo funziona lo stesso
    r2.draw(target, items, tick=3)


def test_city_deterministica_e_a_tile():
    a = CityBiome(11).build()
    b = CityBiome(11).build()
    assert len(a.layers) == 5
    for la, lb in zip(a.layers, b.layers):
        assert pygame.image.tobytes(la.surface, "RGB") == pygame.image.tobytes(lb.surface, "RGB")
        assert la.surface.get_width() == CITY_W
    # il disegno copre tutto lo schermo anche a cavallo della giuntura
    t = pygame.Surface((640, 360))
    t.fill((255, 0, 255))
    a.prepare().draw(t, scroll=(CITY_W - 100) / 0.04, offset=(3, -2))
    raw = pygame.image.tobytes(t, "RGB")
    assert bytes((255, 0, 255)) * 1 not in raw[:3 * 640]  # prima riga senza buchi


def test_city_build_in_un_thread():
    """Come il prebuild di src/parallax.py: due build concorrenti, stesso esito."""
    import threading

    ref = [pygame.image.tobytes(L.surface, "RGB") for L in CityBiome(21).build().layers]
    out = {}

    def job(k):
        out[k] = [pygame.image.tobytes(L.surface, "RGB") for L in CityBiome(21).build().layers]

    ts = [threading.Thread(target=job, args=(k,)) for k in range(3)]
    for t in ts:
        t.start()
    job("main")
    for t in ts:
        t.join()
    assert all(v == ref for v in out.values())


def test_city_non_usa_il_random_globale():
    import random

    random.seed(42)
    before = random.random()
    random.seed(42)
    CityBiome(3).build()
    assert random.random() == before


def test_fx_rng_separato():
    import random

    random.seed(1)
    expect = random.random()
    random.seed(1)
    fx = Fx(seed=9)
    fx.burst(10, 10, 50)
    fx.shake(1.0)
    for _ in range(20):
        fx.update()
    assert random.random() == expect


def test_mock_scene_draw_sotto_4ms():
    from tools.mock_scene import measure_draw

    mean, p95 = measure_draw(n=180, warmup=30)
    print(f"mock scene draw: media {mean:.2f} ms, p95 {p95:.2f} ms")
    assert mean < 4.0, (mean, p95)
