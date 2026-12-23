"""Incroci tra danni dei boss, frammenti, alto contrasto e sfondi condivisi."""

import pygame
import pytest

from src.gfx import biomes, shards
from src.gfx.view import WorldView
from src.sim.world import World


@pytest.fixture(autouse=True)
def _display():
    pygame.init()
    pygame.display.set_mode((640, 360))


def _shard_frames(view, world):
    return [i[3] for i in view.items(world) if i[0].startswith("shard_")]


def test_high_contrast_shards_have_no_hot_edge():
    """Il bordo arancio dei pezzi freschi sembrerebbe il contorno di un nemico."""
    world = World(1, seed=1, listen=True)
    view = WorldView(biome="city")
    view.on_events([("enemy_killed", 300, 150, 0,
                     {"kind": "bulwark", "cause": "bullet", "elite": False})], view.tick)
    hot = _shard_frames(view, world)
    assert hot and all(f < shards.STEPS for f in hot)
    view.high_contrast = True
    cold = _shard_frames(view, world)
    assert len(cold) == len(hot) and all(f >= shards.STEPS for f in cold)


def test_bomb_removes_the_aim_line_of_a_cancelled_boss_attack():
    world = World(1, seed=3, listen=True, mode="campaign", stage=1, section="boss")
    view = WorldView(biome="city")
    idle = {"vertical": 0, "horizontal": 0, "shoot": False, "missile": False, "bomb": False}
    for _ in range(3000):
        world.ships[0].player.lives = 5
        world.step([idle])
        view.step(world)
        if any((g.kind or "").startswith("boss_") for g in view.telegraphs):
            break
    else:
        pytest.fail("nessun attacco del boss telegrafato")
    assert world.boss.telegraphing
    world.boss.on_bomb()
    world.step([idle])
    view.step(world)
    assert not [g for g in view.telegraphs if (g.kind or "").startswith("boss_")]


def test_campaign_reset_goes_straight_to_the_stage_biome(monkeypatch):
    """Il bioma gia' pronto non viene scartato e la City non si costruisce."""
    view = WorldView(biome=None)
    view.reset(biome="desert")
    ready, built = view.background.current, []
    make = biomes.make
    monkeypatch.setattr(biomes, "make", lambda n, *a, **k: built.append(n) or make(n, *a, **k))
    view.reset(biome="desert")
    assert view.background.current is ready and built == []
    assert view.background.rotate is False
    view.reset()                                  # Endless: di nuovo la rotazione
    assert view.background.rotate is True
    assert view.background.current.name == view.background.order[0]
