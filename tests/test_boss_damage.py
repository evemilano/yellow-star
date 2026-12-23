"""Danni visibili dei boss: stadi, sprite dell'atlas, fumo, World intatto."""

import pygame
import pytest

from src.content.bosses import BOSSES
from src.gfx.atlas import Atlas
from src.gfx.view import DAMAGE_STEPS, WorldView, boss_damage_stage, part_damage_stage
from src.sim.boss import Boss
from src.sim.world import World


@pytest.fixture(scope="module")
def atlas():
    return Atlas()


def _world(stage=1, seed=3):
    """Mondo della campagna col boss gia' in combattimento."""
    world = World(n_ships=1, seed=seed, listen=True, mode="campaign", stage=stage,
                  section="boss")
    world.director.skip_to_boss()
    for _ in range(1500):
        world.step(({},))
        if world.boss is not None and world.boss.state == "fight":
            return world
    raise AssertionError("boss mai arrivato")


def _boss(key):
    world = World(n_ships=1, seed=1, listen=True, mode="campaign", stage=1, section="boss")
    return Boss(world, BOSSES[key])


def _view(**kw):
    return WorldView(background=False, shake=False, **{"bloom": False, "flash": False, **kw})


def _phase_at(boss, left):
    return sum(left <= t for t in boss.phases)


def test_stadi_dalla_frazione_di_vita():
    boss = _boss("heron")
    for left, stage in ((1.0, 0), (0.67, 0), (0.66, 1), (0.34, 1), (0.33, 2), (0.0, 2)):
        boss.hp = left * boss.hp_max
        assert boss_damage_stage(boss) == stage, left
    # la vita si ferma sulla soglia di fase arrotondata in giu': li' lo stadio
    # deve essere gia' scattato
    boss = _boss("glacier")
    assert boss.phases == DAMAGE_STEPS
    assert [boss_damage_stage(boss) for boss.hp in boss._bounds] == [1, 2]


def test_eclipse_danni_a_meta_delle_fasi():
    boss = _boss("eclipse")
    looks = []
    for left in (1.0, 0.8, 0.6, 0.45, 0.2):
        boss.hp, boss.phase = left * boss.hp_max, _phase_at(boss, left)
        looks.append(_view()._boss_sprite(boss, boss.hull, False)[1])
    assert looks == [None, "d1", "phase2_d1", "phase2_d2", "phase3_d2"]


@pytest.mark.parametrize("key", sorted(BOSSES))
@pytest.mark.parametrize("enraged", [False, True])
def test_ogni_parte_ha_uno_sprite_vero(key, enraged, atlas):
    """Fase x stadio x tono: sempre una variante dell'atlas, con danno e tono
    giusti; nucleo e cannoni non cambiano mai coi danni."""
    boss = _boss(key)
    view = _view()
    boss.enraged = enraged
    for left in (1.0, 0.82, 0.66, 0.6, 0.5, 0.33, 0.25, 0.1, 0.0):
        boss.hp, boss.phase = int(left * boss.hp_max), _phase_at(boss, left)
        stage = boss_damage_stage(boss)
        for part in boss.parts:
            for flash in (False, True):
                kind, var = view._boss_sprite(boss, part, flash)
                assert kind in atlas
                assert var is None or f"{kind}:{var}" in atlas
                words = (var or "").split("_")
                tone = "flash" if flash else ("enrage" if enraged else part.variant)
                assert (tone or words[-1]) == words[-1], (kind, var)
                ring = f"{kind}_charge"
                if part.role == "core" or kind.endswith("_turret"):
                    assert not {"d1", "d2"} & set(words)
                    continue
                want = part_damage_stage(part, stage)
                assert ("d%d" % want in words) if want else not {"d1", "d2"} & set(words)
                look = view._boss_look(ring, boss.phase, want, ())
                assert ring in atlas and ("d%d" % want in (look or "")) == bool(want)


def test_stadi_diversi_a_colpo_d_occhio(atlas):
    """Ogni stadio cambia una parte visibile dello scafo e gli toglie pezzi."""
    def pixels(spr):
        return [tuple(spr.frames[0].get_at((x, y))) for y in range(spr.size[1])
                for x in range(spr.size[0])]

    for kind in ("boss_frigate", "boss_carrier", "boss_serpent", "boss_serpent_segment",
                 "boss_serpent_tail", "boss_fortress"):
        looks = [pixels(atlas.get(kind, v)) for v in (None, "d1", "d2")]
        solid = [sum(p[3] > 0 and p[:3] != (255, 0, 255) for p in im) for im in looks]
        assert solid[0] > solid[1] > solid[2], kind
        for a, b in zip(looks, looks[1:]):
            assert sum(p != q for p, q in zip(a, b)) > 0.05 * solid[0], kind
        assert atlas.get(kind, "d2").hitbox == atlas.get(kind).hitbox


def test_alloggiamento_del_nucleo_intatto(atlas):
    from assets_src import archetypes as A
    for name, spec in A.BOSSES.items():
        base = atlas.get(f"boss_{name}")
        dx, dy, w, h = spec["core"]
        r = pygame.Rect(0, 0, w, h)
        r.center = (base.half[0] + dx, base.half[1] + dy)
        for a, b in (((None, "d1"), ("phase2", "phase2_d2"), ("phase3", "phase3_d2"))
                     if name == "eclipse" else ((None, "d1"), (None, "d2"))):
            fa, fb = atlas.get(f"boss_{name}", a).frames[0], atlas.get(f"boss_{name}", b).frames[0]
            assert (pygame.image.tobytes(fa.subsurface(r), "RGBA")
                    == pygame.image.tobytes(fb.subsurface(r), "RGBA")), (name, b)


def test_fiamme_con_la_palette_dello_scafo(atlas):
    for size in ("m", "l"):
        for tone in ("mk2", "enrage"):
            for d in ("d1", "d2"):
                a, b = atlas.get(f"boss_flame_{size}", tone), atlas.get(f"boss_flame_{size}", f"{d}_{tone}")
                assert b.key.endswith(f"{d}_{tone}")
                assert (pygame.image.tobytes(a.frames[0], "RGBA")
                        == pygame.image.tobytes(b.frames[0], "RGBA"))


def _wear(left, steps=240, **kw):
    """Fumo di un boss fermo a `left` di vita: massimo di particelle e rampe."""
    world = _world()
    world.boss.hp = max(1, int(left * world.boss.hp_max))
    view = _view(**{k: v for k, v in kw.items() if k != "reduced"})
    view.reduced_flashes = kw.get("reduced", False)
    most, emissive = 0, False
    for _ in range(steps):
        view.tick += 1
        view._boss_wear(world)
        view.fx.update()
        most = max(most, len(view.fx.particles))
        emissive |= any(t[1] for p in view.fx.particles for t in p[9])
    return most, emissive


def test_fumo_cresce_e_rispetta_le_opzioni():
    assert _wear(1.0) == (0, False)
    one, two = _wear(0.6), _wear(0.2)
    assert 0 < one[0] < two[0] < 60          # leggero anche al massimo
    assert one[1] and two[1]                 # scintille
    calm = _wear(0.2, reduced=True)
    assert calm[0] > 0 and not calm[1]       # solo fumo: niente che lampeggia
    assert _wear(0.2, particles=False) == (0, False)


def test_schegge_solo_quando_si_apre_una_ferita():
    world = _world()
    view = _view()
    boss = world.boss
    boss.hp = int(0.5 * boss.hp_max)
    view._boss_wear(world)                   # view nato a meta' scontro: niente botto
    assert len(view.fx.particles) <= 5
    boss.hp = int(0.3 * boss.hp_max)
    view.fx.clear()
    view._boss_wear(world)
    assert len(view.fx.particles) > 20
    view.reset()
    assert view._damage == (None, 0)


@pytest.mark.parametrize("stage", [1, 3])
def test_il_world_non_cambia(stage):
    """Stesso scontro con e senza view: stati e RNG identici, anche con lo
    scafo gia' rovinato."""
    def run(draw):
        world = _world(stage)
        view = _view(bloom=True) if draw else None
        target = pygame.Surface((640, 360))
        world.boss.hp = int(0.7 * world.boss.hp_max)
        out = []
        p = world.ships[0].player
        for i in range(500):
            p.invincible, p.invincible_timer = True, world.now_ms() + 10 ** 7
            if i % 10 == 0 and world.boss is not None:
                world.damage_enemy(world.boss.core, 5, "bullet", world.ships[0])
            world.step(({"shoot": True},))
            if draw:
                view.step(world)
                if i % 20 == 0:
                    view.draw(target, world)
            boss = world.boss
            out.append((world.score, boss and (boss.hp, boss.x, boss.y, boss.phase),
                        [tuple(b.rect) for b in world.enemy_bullets]))
        assert not world.done
        return out, world.rng.getstate()

    assert run(False) == run(True)
