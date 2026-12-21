"""Biomi neon (src/gfx/biomes/) e gestore dello sfondo (src/parallax.py)."""

import random
import threading
import time

import pygame
import pytest

from src.gfx import biomes
from src.gfx.biomes.base import KEY, W
from src.parallax import BiomeBackground
from tools import lint_assets


def _layers_bytes(b):
    return [pygame.image.tobytes(s, "RGB") for _l, s, _k in b.layer_surfaces()]


def _anim_bytes(b):
    return [pygame.image.tobytes(s, "RGB") for s in b.anim_surfaces()]


@pytest.mark.parametrize("name", biomes.NAMES)
def test_bioma_deterministico_5_layer(name):
    a = biomes.make(name, 11).build()
    b = biomes.make(name, 11).build()
    c = biomes.make(name, 12).build()
    assert len(a.layers) == 5
    assert a.layers[0].opaque
    assert _layers_bytes(a) == _layers_bytes(b)
    assert _anim_bytes(a) == _anim_bytes(b)
    assert _layers_bytes(a) != _layers_bytes(c)
    for L in a.layers:
        # tile seamless: larga 1280 o un suo divisore (layer animati a 640);
        # i layer fissi sullo schermo (speed 0, la griglia del deserto) no
        if L.speed:
            assert W % L.surface.get_width() == 0
        else:
            assert L.surface.get_width() >= 640


@pytest.mark.parametrize("name", biomes.NAMES)
def test_bioma_non_usa_il_random_globale(name):
    random.seed(42)
    before = random.random()
    random.seed(42)
    biomes.make(name, 3).build()
    assert random.random() == before


def test_build_concorrenti_nei_thread():
    """Come il prebuild del gestore: build in parallelo, stesso esito."""
    ref = {n: _layers_bytes(biomes.make(n, 21).build()) for n in biomes.NAMES}
    out = {}

    def job(n):
        out[n] = _layers_bytes(biomes.make(n, 21).build())

    ts = [threading.Thread(target=job, args=(n,)) for n in biomes.NAMES]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert out == ref


@pytest.mark.parametrize("name", biomes.NAMES)
def test_animato_deterministico_e_copre_lo_schermo(name):
    a = biomes.make(name, 4).build().prepare()
    b = biomes.make(name, 4).build().prepare()
    ta, tb = pygame.Surface((640, 360)), pygame.Surface((640, 360))
    frames = set()
    # scroll a cavallo della giuntura del primo piano, con lo shake
    for tick in (0, 37, 211, 640):
        for s in (ta, tb):
            s.fill(KEY)
        a.draw(ta, W - 320, (3, -2), tick)
        b.draw(tb, W - 320, (3, -2), tick)
        ra = pygame.image.tobytes(ta, "RGB")
        assert ra == pygame.image.tobytes(tb, "RGB")
        assert bytes(KEY) not in [ra[i:i + 3] for i in range(0, 640 * 3, 3)]  # prima riga piena
        assert pygame.mask.from_threshold(ta, KEY, (1, 1, 1, 255)).count() == 0
        frames.add(ra)
    assert len(frames) > 1, "il bioma non ha animazioni"
    # senza tick il bioma conta da se' i frame
    a._tick = 0
    a.draw(ta, 0)
    a.draw(ta, 0)
    assert a._tick == 2


def _timings(name, n_build=5, n_draw=120):
    """(build ms, il migliore di n_build; draw ms medio) del bioma."""
    builds = []
    for k in range(n_build):
        t0 = time.perf_counter()
        b = biomes.make(name, k).build()
        builds.append((time.perf_counter() - t0) * 1000)
    b.prepare()
    target = pygame.Surface((640, 360)).convert()
    times = []
    for t in range(n_draw + 20):
        t0 = time.perf_counter()
        b.draw(target, t * 1.5, (0, 0), t)
        if t >= 20:
            times.append((time.perf_counter() - t0) * 1000)
    return min(builds), sum(times) / len(times)


@pytest.mark.parametrize("name", biomes.NAMES)
def test_budget_build_e_draw(name):
    """Build sotto 50 ms (il migliore di 5) e draw sotto 2 ms (media).

    Con la macchina carica (test in parallelo, altri processi) i tempi
    assoluti salgono per tutti: il budget si allarga in proporzione al
    bioma City misurato subito prima (la vertical slice, ~24 ms di build e
    ~0.5 ms di draw a macchina scarica), cosi' il test misura il bioma e
    non il carico. A macchina scarica i limiti restano 50 e 2 ms.
    """
    ref_build, ref_draw = _timings("city", n_draw=60)
    build, draw = _timings(name)
    build_budget = max(50.0, 2.1 * ref_build)
    draw_budget = max(2.0, 4.0 * ref_draw)
    print(f"{name}: build {build:.1f} ms (budget {build_budget:.0f}), "
          f"draw {draw:.2f} ms (budget {draw_budget:.2f})")
    assert build < build_budget, (build, ref_build)
    assert draw < draw_budget, (draw, ref_draw)


def test_lint_biomi_trova_colori_e_luminanza():
    from src import palette as pal

    b = biomes.make("space", 1).build()
    errors = []
    lint_assets.lint_biome(errors, b)
    assert errors == []
    # un tono emissivo in un layer: fuori dalla meta' scura
    b.layers[2].surface.fill(pal.COLORS["ye3"], (10, 10, 4, 4))
    # un cielo chiaro: troppi pixel oltre il 35% di luma
    b.layers[0].surface.fill(pal.COLORS["ye2"], (0, 0, W, 60))
    lint_assets.lint_biome(errors, b)
    assert any("ye3" in e for e in errors)
    assert any("luma" in e for e in errors)


# ── gestore ──

def test_rotazione_con_dissolvenza():
    bg = BiomeBackground(seed=2, duration=30, fade=10, lead=8, threaded=False)
    assert bg.name == biomes.NAMES[0] and bg.rotate
    target = pygame.Surface((640, 360))
    seen = []
    alphas = []
    for t in range(45):
        bg.update()
        bg.draw(target, t * 1.5)
        seen.append(bg.name)
        alphas.append(bg.fade_alpha)
    assert seen[0] == biomes.NAMES[0] and seen[-1] == biomes.NAMES[1]
    assert max(alphas) > 0 and alphas[-1] == 0
    # la cache tiene solo il corrente (e il successivo in dissolvenza)
    assert set(bg._cache) == {biomes.NAMES[1]}


def test_fisso_set_biome_e_prebuild_nel_thread():
    bg = BiomeBackground(seed=1, biome="arctic", duration=5, fade=4, lead=2)
    assert not bg.rotate
    for _ in range(20):
        bg.update()
    assert bg.name == "arctic"
    bg.set_biome("space")
    assert bg.target == "space"
    bg.wait()
    for _ in range(6):
        bg.update()
    assert bg.name == "space"
    bg.set_biome("sea", fade=False)
    assert bg.name == "sea" and bg.next is None
    with pytest.raises(ValueError):
        bg.set_biome("volcano")


def test_build_superate_non_restano_in_memoria():
    """Il prebuild del successivo superato da un set_biome non resta in
    `_ready`; set_biome(fade=False) su una build in corso la aspetta."""
    bg = BiomeBackground(seed=1, duration=10, fade=2, lead=6)
    for _ in range(5):
        bg.update()                      # parte il prebuild di NAMES[1]
    assert biomes.NAMES[1] in bg._threads
    bg.set_biome(biomes.NAMES[1], fade=False)   # aspetta il thread, non ricostruisce
    assert bg.name == biomes.NAMES[1] and not bg._threads
    bg.prebuild("space")
    bg.wait()
    bg.fixed("arctic", fade=False)
    assert set(bg._cache) == {"arctic"}
    assert set(bg._ready) == set() and not bg._threads


def test_scroll_scale_morbido():
    bg = BiomeBackground(seed=1, biome="desert", threaded=False)
    target = pygame.Surface((640, 360))
    scroll = 0.0
    bg.draw(target, scroll)
    bg.set_scroll_scale(0.0)
    steps = []
    for _ in range(80):
        bg.update()
        before = bg._scroll
        scroll += 1.5
        bg.draw(target, scroll)
        steps.append(bg._scroll - before)
    assert steps[0] > 0 and steps[-1] == 0          # rallenta fino a fermarsi
    assert all(a >= b for a, b in zip(steps, steps[1:]))
    # un reset dello scroll della vista non fa saltare lo sfondo
    pos = bg._scroll
    bg.set_scroll_scale(1.0)
    bg.draw(target, 0.0)
    assert bg._scroll == pos


def test_worldview_segue_biome_change():
    from src.gfx.view import WorldView

    view = WorldView(seed=3)
    assert view.background.rotate
    view.on_biome_change([("enemy_killed", 0, 0, None, {"cause": "bullet"}),
                          ("biome_change", 0, 0, None, {"biome": "jungle"})])
    assert not view.background.rotate and view.background.target == "jungle"
    fixed = WorldView(seed=3, biome="sea")
    assert fixed.background.name == "sea" and not fixed.background.rotate
    assert WorldView(background=False).background is None
