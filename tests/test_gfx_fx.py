"""Effetti grafici: bloom allineato, laser e contorni dei boss, bomba, ordine
dei colpi nemici, flash ridotti e rallentatore alla morte del boss."""

import pygame
import pytest

from src import palette as pal
from src.gfx.view import (BOMB_DELAY_MAX, CHARGE_BLINK_TICKS, LASER_TILE, WorldView)
from src.sim.world import World

C = pal.COLORS
IDLE = {'vertical': 0, 'horizontal': 0, 'shoot': False, 'missile': False, 'bomb': False}


def _view(**kw):
    opts = dict(bloom=False, background=False, seed=1)
    opts.update(kw)
    return WorldView(**opts)


def _centroid(surf):
    tot = sx = sy = 0
    w, h = surf.get_size()
    raw = pygame.image.tobytes(surf, "RGB")
    for i in range(0, len(raw), 3):
        v = raw[i] + raw[i + 1] + raw[i + 2]
        if v:
            p = i // 3
            tot += v
            sx += v * (p % w)
            sy += v * (p // w)
    return sx / tot + 0.5, sy / tot + 0.5


def test_bloom_centrato_sugli_sprite():
    from src.gfx.bloom import Bloom

    errors = []
    for x, y in ((60, 50), (200, 100), (320, 180), (440, 260), (580, 310)):
        em = pygame.Surface((640, 360))
        em.fill(C["mg3"], (x - 4, y - 4, 8, 8))
        out = pygame.Surface((640, 360))
        Bloom((640, 360)).apply(em, out)
        cx, cy = _centroid(out)
        assert abs(cx - x) < 2.5 and abs(cy - y) < 2.5, (x, y, cx, cy)
        errors.append((cx - x, cy - y))
    # nessuna deriva verso un bordo: la media e' sotto il pixel
    assert abs(sum(e[0] for e in errors)) / 5 < 1
    assert abs(sum(e[1] for e in errors)) / 5 < 1


def test_bloom_arriva_ai_bordi():
    """Una sorgente uniforme da' un alone uniforme, senza cornice scura."""
    from src.gfx.bloom import Bloom

    em = pygame.Surface((640, 360))
    em.fill((40, 40, 40))
    out = pygame.Surface((640, 360))
    Bloom((640, 360)).apply(em, out)
    mid = out.get_at((320, 180))[0]
    assert mid > 0
    for p in ((0, 0), (639, 0), (0, 359), (639, 359), (320, 0), (639, 180)):
        assert abs(out.get_at(p)[0] - mid) <= 4, p


# ── boss ──

def _boss_world(stage=1):
    world = World(1, (True,), 1, True, mode='campaign', stage=stage)
    view = _view()
    world.director.skip_to_boss()
    for _ in range(2000):
        _step(world, view)
        if world.boss is not None and world.boss.state == "fight":
            return world, view
    raise AssertionError("boss mai arrivato")


def _step(world, view):
    p = world.ships[0].player
    p.invincible = True
    p.invincible_timer = world.now_ms()
    world.step((dict(IDLE),))
    view.step(world)


def test_laser_del_boss_ha_uno_sprite_e_copre_la_hitbox():
    from src.dims import BOSS_LASER_H
    from src.sim.boss import BossLaser

    world = World(1, (True,), 1, True)
    view = _view(particles=False)
    laser = BossLaser(500, 100, 0, 100)
    world.boss_hazards.add(laser)
    surf = pygame.Surface((640, 360))
    assert "boss_laser" in view.atlas and "boss_laser:warn" in view.atlas
    view.draw(surf, world)      # avviso: solo i bordi della corsia
    assert tuple(surf.get_at((250, laser.rect.top)))[:3] in (C["rd1"], C["rd2"])
    assert tuple(surf.get_at((250, laser.rect.centery)))[:3] == C["n0"]
    laser.tick(0)
    assert laser.active
    view.draw(surf, world)
    lit = [y for y in range(80, 121) if tuple(surf.get_at((250, y)))[:3] != C["n0"]]
    assert lit == list(range(laser.rect.top, laser.rect.bottom)) and len(lit) == BOSS_LASER_H
    assert tuple(surf.get_at((250, 100)))[:3] == C["n7"]
    # fino al bordo sinistro anche con lo shake
    xs = [r[0] for k, r, _v, _f in view.items(world) if k == "boss_laser"]
    assert min(xs) - LASER_TILE // 2 <= -8


def test_colpo_assorbito_non_lampeggia():
    world, view = _boss_world()
    boss = world.boss
    core = boss.core
    kinds = lambda: [(k, v) for k, r, v, _f in view.items(world) if r is core.rect]
    x, y = core.rect.center
    data = {'boss': boss.key, 'hp': boss.hp, 'hp_max': boss.hp_max}
    view.on_events([('boss_hit', x, y, 0, dict(data, blocked=True))], view.tick)
    assert all(v != "flash" for _k, v in kinds())
    view.on_events([('boss_hit', x, y, 0, data)], view.tick)
    assert any(v == "flash" for _k, v in kinds())
    view.reduced_flashes = True
    assert all(v != "flash" for _k, v in kinds())


def test_telegraph_accende_il_contorno_non_la_sagoma():
    world, view = _boss_world()
    for _ in range(600):
        if world.boss.telegraphing:
            break
        _step(world, view)
    assert world.boss.telegraphing
    seen = set()
    for _ in range(CHARGE_BLINK_TICKS * 2):
        items = view.items(world)
        assert not any(v and v.endswith("flash") for _k, _r, v, _f in items if v)
        seen.add(any(k.endswith("_charge") for k, _r, _v, _f in items))
        view.tick += 1
    assert seen == {True, False}
    # flash ridotti: contorno fisso
    view.reduced_flashes = True
    for _ in range(CHARGE_BLINK_TICKS * 2):
        assert any(k.endswith("_charge") for k, _r, _v, _f in view.items(world))
        view.tick += 1


def test_contorni_di_carica_nell_atlas():
    atlas = _view().atlas
    for key, spr in list(atlas.sprites.items()):
        if (spr.group in ("enemy", "boss") and ":" not in key and f"{key}:flash" in atlas
                and not key.endswith("_core")):     # i nuclei restano sempre leggibili
            ring = atlas.sprites[f"{key}_charge"]
            assert ring.size == spr.size and len(ring) == len(spr) and ring.fps == spr.fps
            assert not ring.attach
    for phase in ("phase2", "phase3"):
        assert f"boss_eclipse_charge:{phase}" in atlas


def test_morte_del_boss_in_tre_tempi():
    world, view = _boss_world()
    world.events.clear()
    world.boss.defeat(world.ships[0])
    view.step(world)        # l'evento e' emesso fuori dal passo
    assert view.fx.rings
    for _ in range(200):
        _step(world, view)
        if world.boss is None:
            break
    assert world.boss is None and view.dying is None
    big = [e for e in view.explosions if e[3] == "explosion_l"]
    assert len(big) == 3
    # una volta sola
    _step(world, view)
    assert len([e for e in view.explosions if e[3] == "explosion_l"]) == 3


def test_boss_in_fuga_senza_finale():
    world, view = _boss_world()
    world.boss._escape()
    for _ in range(400):
        _step(world, view)
        if world.boss is None:
            break
    assert world.boss is None
    assert not view.explosions and not view.fx.rings


def test_rallentatore_alla_morte_del_boss(monkeypatch):
    from src.game import BOSS_HITSTOP_STEPS, BOSS_SLOWMO_STEPS, Game

    game = Game.__new__(Game)
    game.hitstop, game.slowmo = BOSS_HITSTOP_STEPS, BOSS_SLOWMO_STEPS
    done = []
    monkeypatch.setattr(game, "_update", lambda dt: done.append(dt), raising=False)
    for _ in range(BOSS_HITSTOP_STEPS):
        game._advance()
    assert not done
    for _ in range(BOSS_SLOWMO_STEPS):
        game._advance()
    assert len(done) == BOSS_SLOWMO_STEPS // 2
    game._advance()
    assert len(done) == BOSS_SLOWMO_STEPS // 2 + 1


# ── bomba e colpi nemici ──

@pytest.mark.parametrize("particles", [True, False])
def test_onda_della_bomba_sfalsa_le_esplosioni(particles):
    view = _view(particles=particles)
    kill = lambda x: ('enemy_killed', x, 180, 0,
                      {'cause': 'bomb', 'kind': 'drone', 'elite': False, 'points': 100})
    view.on_events([kill(110), kill(300), kill(630),
                    ('bomb_used', 100, 180, 0, {'kills': 3, 'auto': False})], 0)
    starts = [e[2] for e in view.explosions]
    assert starts == sorted(starts) and starts[0] == 0 < starts[1] < starts[2] <= BOMB_DELAY_MAX
    assert len(view.ghosts) == 2
    world = World(1, (True,), 1, True)
    assert sum(k == "drone" for k, *_ in view.items(world)) == 2
    for _ in range(BOMB_DELAY_MAX):
        view.idle_step()
    assert not view.ghosts and not view.blasts
    view.reset()
    assert not view.explosions and not view.fx.rings


def test_colpi_nemici_sopra_le_particelle():
    from src.enemy_bullet import EnemyBullet

    world = World(1, (True,), 1, True)
    world.enemy_bullets.add(EnemyBullet(300, 100))
    b = next(iter(world.enemy_bullets))
    view = _view(shake=False)
    view.explosions.append([300, 100, 0, "explosion_l"])
    for _ in range(30):
        view.fx.burst(b.rect.centerx, b.rect.centery, 10, speed=(0, 0.1), size=3)
    surf = pygame.Surface((640, 360))
    view.draw(surf, world)
    assert tuple(surf.get_at(b.rect.center))[:3] == C["n7"]
    assert all(k != "bullet_enemy" for k, *_ in view.items(world))
    assert "bullet_enemy:boss" in view.atlas


def test_app_passa_i_flash_ridotti_al_view(tmp_path):
    from src.scenes import tour

    app = tour.make_headless_app(str(tmp_path))
    app.settings.set("video", "reduced_flashes", True)
    assert app.world_view().reduced_flashes is True
    app.settings.set("video", "reduced_flashes", False)
    assert app.world_view().reduced_flashes is False
