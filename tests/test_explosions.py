"""Esplosioni e frammenti: pezzi diversi per tipo di nemico, tetto, nessun
lampeggio, ordine di disegno e simulazione intatta."""

import pygame
import pytest

from src import palette as pal
from src.gfx import shards
from src.gfx.fx import MAX_SHARDS, Fx
from src.gfx.view import BOMB_DELAY_MAX, EXPLOSION_ANIM, EXPLOSION_FOR, WorldView
from src.sim.enemies import ARCHETYPES
from src.sim.world import World
from tools import record_golden

KINDS = tuple(shards.PIECES)
C = pal.COLORS


def _view(**kw):
    opts = dict(bloom=False, background=False, shake=False, seed=1)
    opts.update(kw)
    return WorldView(**opts)


def _kill(kind, x=320, y=180, cause='bullet', elite=False):
    if kind.startswith("asteroid"):
        return ('asteroid_destroyed', x, y, 0, {'kind': kind, 'cause': cause})
    return ('enemy_killed', x, y, 0,
            {'cause': cause, 'kind': kind, 'elite': elite, 'points': 100})


def _shards(view, world):
    return [i for i in view.items(world) if i[0].startswith("shard_")]


def _shapes(view, kind, variant=None):
    """Sagome dei pezzi di un tipo (stadio freddo, non ruotati)."""
    out = set()
    for name, _v, _dx, _dy in view.fx.debris[(kind, variant is not None)]:
        spr = view.atlas.get(name, variant)
        m = pygame.mask.from_surface(spr.frames[shards.COLD * shards.STEPS])
        out.add((spr.size, m.count(), m.centroid()))
    return out


def _colors(spr, emissive=False):
    out = set()
    for f in (spr.emissive if emissive else spr.frames):
        if f is None:
            continue
        w, h = f.get_size()
        out |= {tuple(f.get_at((x, y)))[:3] for y in range(h) for x in range(w)}
    return out - {shards.KEY, (0, 0, 0)}


# ── pezzi ──

def test_ogni_archetipo_ha_i_suoi_frammenti():
    view = _view()
    assert set(KINDS) == set(ARCHETYPES)
    shapes = {k: _shapes(view, k) for k in (*KINDS, *shards.ROCKS)}
    for k, s in shapes.items():
        assert len(s) >= 3, k
        for other, o in shapes.items():
            assert k == other or not s & o, (k, other)
    # e un carattere di volo proprio
    flights = {(d.speed, d.push, d.life, d.gravity) for d in shards.DEBRIS.values()}
    assert len(flights) == len(shards.DEBRIS)
    # massa: il Drone schizza via, il Bulwark e' lento e dura di piu'
    drone, bulwark = shards.DEBRIS["drone"], shards.DEBRIS["bulwark"]
    assert drone.speed > bulwark.speed and drone.life[1] < bulwark.life[0]


@pytest.mark.parametrize("kind", (*KINDS, *shards.ROCKS))
def test_l_evento_lancia_solo_i_pezzi_del_suo_tipo(kind):
    view, world = _view(), World(1, (True,), 1, True)
    view.on_events([_kill(kind)], 0)
    got = {i[0].rsplit("_", 1)[0] for i in _shards(view, world)}
    assert got == {f"shard_{kind}"}
    # all'inizio ogni pezzo sta dov'era nello sprite: si spacca, non compare
    assert len(view.fx.shards) == len(view.fx.debris[(kind, False)])
    for p in view.fx.shards:
        assert abs(p[0] - 320) <= 24 and abs(p[1] - 180) <= 20


def test_elite_distinguibili_e_roccia_senza_metallo():
    view = _view()
    fire = {C[n] for n in ("or3", "or4")}
    for kind in KINDS:
        for name, _v, _dx, _dy in view.fx.debris[(kind, True)]:
            base, elite = view.atlas.get(name), view.atlas.get(name, "elite")
            assert elite is not base
            # normali mai emissivi, elite accesi in arancio e mai in magenta
            assert not any(base.emissive)
            assert _colors(elite, emissive=True) <= fire
    rock = {C[n] for n in (*pal.ramp("n"), "vi0", "vi1", "vi2")}
    for kind in shards.ROCKS:
        for name, *_ in view.fx.debris[(kind, False)]:
            assert _colors(view.atlas.get(name)) <= rock
        dust = view.atlas.get(EXPLOSION_FOR[kind])
        assert _colors(dust) <= rock and not any(dust.emissive)


def test_frammenti_mai_del_colore_dei_colpi_o_dei_pickup():
    """Niente magenta acceso (colpi nemici), ciano, verde o bianco (pickup)."""
    view = _view()
    banned = {C[n] for n in ("mg3", "mg4", "rd3", "rd4", "n7", "vi3", "vi4",
                             *pal.ramp("cy"), *pal.ramp("gr"))}
    for key, spr in view.atlas.sprites.items():
        if spr.group == "debris":
            colors = _colors(spr)
            assert not colors & banned, key
            assert colors <= set(pal.RGB_TO_NAME), key


def test_volo_segue_tipo_e_causa():
    def mean_dx(kind, cause='bullet'):
        view = _view()
        view.on_events([_kill(kind, cause=cause)], 0)
        start = [p[0] for p in view.fx.shards]
        ps = list(view.fx.shards)
        for _ in range(12):
            view.idle_step()
        return sum(p[0] - s for p, s in zip(ps, start)) / len(ps)

    assert mean_dx("charger") < -12          # lo slancio della carica
    assert abs(mean_dx("gunner")) < 10       # il disco si apre in tondo
    assert mean_dx("drone", 'missile') > mean_dx("drone", 'bullet')


def test_uccisioni_uguali_esplodono_in_modo_diverso():
    view, world = _view(), World(1, (True,), 1, True)
    seen, flips = set(), set()
    for i in range(12):
        view.fx.clear()
        view.explosions.clear()
        view.on_events([_kill("gunner", x=300 + i)], view.tick)
        flips |= {v for k, _r, v, _f in view.items(world) if k == "explosion_m"}
        for _ in range(8):
            view.idle_step()
        seen.add(tuple(r[:2] for _k, r, _v, _f in _shards(view, world)))
    assert len(seen) == 12 and len(flips) >= 3
    assert flips <= set(shards.FLIPS)
    for kind in EXPLOSION_ANIM:
        for f in shards.FLIPS:
            assert len(view.atlas.sprites[f"{kind}:{f}"]) == EXPLOSION_ANIM[kind][1]


# ── tetto, lampeggi, opzioni ──

def test_tetto_dei_frammenti():
    view, world = _view(), World(1, (True,), 1, True)
    view.on_events([_kill("bulwark", x=200 + i * 5) for i in range(60)], 0)
    assert len(view.fx.shards) == MAX_SHARDS
    # restano i piu' recenti
    assert max(p[0] for p in view.fx.shards) > 480
    for _ in range(120):
        assert len(_shards(view, world)) <= MAX_SHARDS
        view.idle_step()
    assert not view.fx.shards


@pytest.mark.parametrize("reduced", [True, False])
def test_i_frammenti_non_lampeggiano(reduced):
    """Ogni pezzo e' disegnato a ogni passo della sua vita e puo' solo
    raffreddarsi: nessun ritorno a uno stadio piu' chiaro."""
    view, world = _view(), World(1, (True,), 1, True)
    view.reduced_flashes = reduced
    view.on_events([_kill(k, x=150 + 40 * i, elite=i % 2 == 0)
                    for i, k in enumerate(KINDS)], 0)
    stage = {}
    while view.fx.shards:
        items = _shards(view, world)
        assert len(items) == len(view.fx.shards)
        for p, (_k, rect, _v, frame) in zip(view.fx.shards, items):
            assert all(isinstance(c, int) for c in rect)
            s = frame // shards.STEPS
            assert stage.get(id(p), (0, p))[0] <= s < shards.STAGES
            stage[id(p)] = (s, p)
        view.idle_step()
    assert {s for s, _p in stage.values()} == {shards.DYING}


def test_ogni_stadio_e_piu_scuro_del_precedente():
    view = _view()
    for key, spr in view.atlas.sprites.items():
        if spr.group != "debris":
            continue
        assert len(spr) == shards.STAGES * shards.STEPS
        luma = []
        for s in range(shards.STAGES):
            f = spr.frames[s * shards.STEPS]
            w, h = f.get_size()
            luma.append(sum(sum(c[:3]) for y in range(h) for x in range(w)
                            if tuple((c := f.get_at((x, y)))[:3]) != shards.KEY))
        assert luma == sorted(luma, reverse=True) and luma[-1] < luma[0], (key, luma)


def test_particelle_spente_niente_frammenti():
    view, world = _view(particles=False), World(1, (True,), 1, True)
    view.on_events([_kill(k, elite=True) for k in KINDS] + [_kill("asteroid_l")], 0)
    view.on_events([_kill("drone", x=600, cause='bomb'),
                    ('bomb_used', 100, 180, 0, {'kills': 1, 'auto': False})], 0)
    for _ in range(BOMB_DELAY_MAX + 1):
        view.idle_step()
        assert not view.fx.shards and not view.fx.particles and not view.fx.rings
    assert view.explosions          # lo scoppio in sprite resta
    assert not _shards(view, world)


# ── bomba, ordine, memoria ──

def test_la_bomba_sfalsa_anche_i_frammenti_e_li_spinge_in_fuori():
    view, world = _view(), World(1, (True,), 1, True)
    view.on_events([_kill("gunner", x=540, cause='bomb'),
                    ('bomb_used', 100, 180, 0, {'kills': 1, 'auto': False})], 0)
    assert not view.fx.shards and len(view.ghosts) == 1
    for _ in range(BOMB_DELAY_MAX):
        view.idle_step()
        assert bool(view.fx.shards) != bool(view.ghosts)    # fantasma, poi pezzi
    full = len(view.fx.debris[("gunner", False)])
    assert 0 < len(view.fx.shards) < full
    xs = [p[0] for p in view.fx.shards]
    for _ in range(12):
        view.idle_step()
    assert sum(p[0] for p in view.fx.shards) > sum(xs)


def test_nave_e_colpi_sopra_i_frammenti():
    from src.enemy_bullet import EnemyBullet

    view, world = _view(), World(1, (True,), 1, True)
    world.enemy_bullets.add(EnemyBullet(320, 180))
    b = next(iter(world.enemy_bullets))
    view.on_events([_kill("bulwark", *b.rect.center) for _ in range(5)], 0)
    kinds = [i[0] for i in view.items(world)]
    last = max(i for i, k in enumerate(kinds) if k.startswith(("shard_", "explosion_")))
    assert last < min(i for i, k in enumerate(kinds) if k.startswith("ship_t"))
    surf = pygame.Surface((640, 360))
    view.draw(surf, world)
    assert tuple(surf.get_at(b.rect.center))[:3] == C["n7"]


def test_nessuna_surface_creata_durante_il_volo(monkeypatch):
    view, world = _view(), World(1, (True,), 1, True)
    target = pygame.Surface((640, 360))
    view.draw(target, world)
    view.on_events([_kill(k, elite=True) for k in KINDS] + [_kill("asteroid_l")], 0)

    def boom(*_a, **_k):
        raise AssertionError("surface creata in un frame")

    for name in ("rotate", "flip", "scale", "scale2x"):
        monkeypatch.setattr(pygame.transform, name, boom)
    monkeypatch.setattr(shards, "_keyed", boom)
    monkeypatch.setattr(view.renderer, "sprite", boom)      # niente segnaposto
    for _ in range(40):
        view.idle_step()
        view.draw(target, world)
    # i pezzi si preparano una volta per atlas
    assert shards.install(view.atlas) is _view().fx.debris


def test_reset_toglie_i_frammenti_e_senza_view_fx_non_rompe():
    view = _view()
    view.on_events([_kill("bulwark")], 0)
    view.reset()
    assert not view.fx.shards
    fx = Fx(3)
    fx.shatter(10, 10, "drone")     # nessun atlas: niente frammenti
    assert not fx.shards


def test_hash_del_world_invariato():
    """Stessa partita con e senza vista: i frammenti non toccano il World."""
    screen = pygame.Surface((640, 360))
    args = ("shoot", 5, 1500)
    plain = record_golden.run_episode(*args)
    assert plain == record_golden.run_episode(*args, render=True, screen=screen)
