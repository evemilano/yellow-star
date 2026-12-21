"""Integrazione M3 + M5 + A3: sfondo a biomi nelle partite dell'App e
cambio di bioma guidato dal director."""

import pygame


def test_biome_change_index_moves_background():
    from src.gfx import biomes
    from src.gfx.view import WorldView
    view = WorldView(seed=1)
    bg = view.background
    view.on_biome_change([('biome_change', None, None, None, {'biome': 2, 'rank': 5})])
    assert bg.target == biomes.NAMES[2]
    assert not bg.rotate
    # nuova partita: di nuovo City, in rotazione, senza dissolvenza
    view.reset()
    assert bg.name == biomes.NAMES[0] and bg.next is None and bg.rotate


def test_app_world_view_has_background(tmp_path):
    from src.scenes import tour
    app = tour.make_headless_app(tmp_path)
    view = app.world_view()
    assert view.background is not None
    target = pygame.Surface((640, 360))
    from src.sim.world import World
    world = World(n_ships=1, seed=3, listen=True)
    world.step(({},))
    view.step(world)
    view.draw(target, world)
    # cielo del bioma, non il nero della tinta unita
    assert target.get_at((320, 20))[:3] != (0, 0, 0)
