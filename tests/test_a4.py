"""A4: font con discendenti, telegraph del view, kit grafico dei boss."""

import pygame
import pytest

from src import palette as pal
from src.gfx.atlas import Atlas
from src.gfx.bitmap_font import BitmapFont

C = pal.COLORS


@pytest.fixture(scope="module")
def atlas():
    return Atlas()


def _rows(glyph):
    """Righe con pixel opachi di un frame del font."""
    w, h = glyph.get_size()
    return {y for y in range(h) for x in range(w) if glyph.get_at((x, y))[3]}


def _glyph(font, ch):
    return font.sprite.frames[ord(ch) - font.first]


# ── font ──

def test_discendenti_sotto_la_linea_di_base(atlas):
    for name, base in (("small", 7), ("display", 8)):
        f = BitmapFont(atlas, name)
        assert f.descent == 2
        assert _glyph(f, "A").get_height() == f.cell[1] + f.descent
        for ch in "gjpqy,;":
            assert max(_rows(_glyph(f, ch))) >= 7, (name, ch)
        for ch in "abcdefhiklmnorstuvwxz.:0123456789ABCXYZ":
            assert max(_rows(_glyph(f, ch))) < 7, (name, ch)
        assert f.cell[1] == base


def test_g_non_e_un_9_e_la_virgola_non_e_un_punto(atlas):
    for name in ("small", "display"):
        f = BitmapFont(atlas, name)
        g, nine = _glyph(f, "g"), _glyph(f, "9")
        assert pygame.image.tobytes(g, "RGBA") != pygame.image.tobytes(nine, "RGBA")
        # la g parte dall'altezza delle minuscole, il 9 dall'altezza delle cifre
        assert min(_rows(g)) == 2 and min(_rows(nine)) == 0
        comma, dot = _glyph(f, ","), _glyph(f, ".")
        assert _rows(comma) - _rows(dot), name     # la coda scende sotto il punto


def test_render_lascia_spazio_al_discendente(atlas):
    f = BitmapFont(atlas, "small")
    s = f.render("gy", (255, 255, 255))
    assert s.get_height() == f.cell[1] + 1 + f.descent
    assert any(s.get_at((x, f.cell[1] + 1))[3] for x in range(s.get_width()))


# ── telegraph ──

def _telegraph_world():
    from src.sim.world import World
    world = World(n_ships=1, seed=1, listen=True)
    world.director.step = lambda frozen: None
    world.ships[0].player.reset_position((80, 280))
    world.spawn_enemy("gunner", 90)
    return world


def _red_pixels(surf, rect):
    hot = {C["rd3"], C["rd4"]}
    n = 0
    for y in range(rect.top, rect.bottom):
        for x in range(rect.left, rect.right):
            if tuple(surf.get_at((x, y)))[:3] in hot:
                n += 1
    return n


@pytest.mark.parametrize("particles", [True, False])
def test_telegraph_visibile_anche_senza_particelle(particles):
    from src.gfx.view import WorldView
    world = _telegraph_world()
    view = WorldView(particles=particles, bloom=False, shake=False, flash=False,
                     background=False, seed=1)
    surf = pygame.Surface((640, 360))
    seen = False
    for _ in range(600):
        world.step(({},))
        view.step(world)
        if view.telegraphs:
            g = view.telegraphs[0]
            view.draw(surf, world)
            # tratti rossi lungo il segmento tra il nemico e il bersaglio
            box = pygame.Rect(min(g.x, g.tx), min(g.y, g.ty), abs(g.tx - g.x) + 1,
                              abs(g.ty - g.y) + 1).inflate(4, 4).clip(surf.get_rect())
            assert _red_pixels(surf, box) > 10
            seen = True
            break
    assert seen
    # la linea dura il telegraph e poi sparisce (il Gunner spara e ne apre
    # eventualmente un altro, con un nuovo oggetto)
    for _ in range(g.ticks):
        world.step(({},))
        view.step(world)
    assert g not in view.telegraphs
    assert all(t is not g for _x, _y, t in view._live_telegraphs(world))


def test_telegraph_sparisce_se_il_nemico_muore():
    from src.gfx.view import WorldView
    world = _telegraph_world()
    view = WorldView(particles=False, bloom=False, background=False, seed=1)
    for _ in range(600):
        world.step(({},))
        view.step(world)
        if view.telegraphs:
            break
    assert view._live_telegraphs(world)
    for e in list(world.enemies):
        e.kill()
    assert view._live_telegraphs(world) == []


def test_telegraph_di_un_boss_resta_fino_alla_fine():
    """Emettitori diversi dagli archetipi (boss di M6): linea dal punto di
    emissione per la durata dichiarata."""
    from src.gfx.view import WorldView
    from src.sim.world import World
    world = World(n_ships=1, seed=1, listen=True)
    view = WorldView(particles=False, bloom=False, background=False, seed=1)
    view.on_events([('telegraph_start', 500, 100, None,
                     {'kind': 'boss_frigate', 'tx': 100, 'ty': 200, 'ticks': 30})], view.tick)
    surf = pygame.Surface((640, 360))
    view.draw(surf, world)
    assert len(view._live_telegraphs(world)) == 1
    assert _red_pixels(surf, pygame.Rect(100, 100, 400, 100)) > 10
    for _ in range(30):
        view.idle_step()
    assert view.telegraphs == []


# ── boss ──

def test_kit_dei_boss(atlas):
    from assets_src import archetypes as A

    assert set(A.BOSSES) == {"frigate", "carrier", "serpent", "fortress", "eclipse"}
    for kind in A.BOSS_KINDS:
        for var in (None, "flash", "enrage"):
            key = kind if var is None else f"{kind}:{var}"
            assert key in atlas, key
    for name, spec in A.BOSSES.items():
        kind = f"boss_{name}"
        spr = atlas.get(kind)
        assert spr.size == spec["canvas"] and spr.hitbox == spec["hitbox"], kind
        assert spr.group == "boss"
        w, h = spr.size
        # punto debole e bocche: ancore dello sprite, dentro il canvas
        dx, dy, cw, ch = spec["core"]
        assert spr.anchors["core"] == (w // 2 + dx, h // 2 + dy)
        for i, (mx, my) in enumerate(spec["muzzles"]):
            ax, ay = spr.anchors[f"muzzle{i}"]
            assert (ax, ay) == (w // 2 + mx, h // 2 + my)
            assert 0 <= ax < w and 0 <= ay < h
        # nucleo animato: sprite proprio (lo disegna il renderer sulla parte
        # della simulazione), non agganciato allo scafo
        assert not [a for a in spr.attach if a["anchor"] == "core"]
        core = atlas.get(f"{kind}_core")
        assert core.size == (cw, ch) or name == "eclipse"
        assert len(core) == 4 and core.fps > 0
        for att in spr.attach:
            assert att["sprite"] in atlas and att["anchor"] in spr.anchors
        # il flash e' una sagoma chiara, l'enrage tinge di rosso
        assert spr.emissive[0] is not None
        # cannoni: sprite propri con la hitbox della simulazione
        if "turret" in spec:
            from src.dims import BOSS
            tur = atlas.get(f"{kind}_turret")
            assert tur.size == spec["turret"]["canvas"]
            assert tur.hitbox == spec["turret"]["hitbox"] == BOSS[f"{kind}_turret"]
            assert f"{kind}_turret:flash" in atlas and f"{kind}_turret:enrage" in atlas
        # palette degli incontri ripetuti
        if "mk2" in spec:
            for k in (kind, f"{kind}_core") + ((f"{kind}_turret",) if "turret" in spec else ()):
                assert f"{k}:mk2" in atlas, k
    seg = A.BOSSES["serpent"]
    assert atlas.get("boss_serpent_segment").size == seg["segment"]["canvas"]
    assert atlas.get("boss_serpent_segment").hitbox == seg["segment"]["hitbox"]
    assert atlas.get("boss_serpent_tail").hitbox == seg["tail"]["hitbox"]


def test_fasi_dell_eclipse(atlas):
    from assets_src import archetypes as A

    base = atlas.get("boss_eclipse")
    for phase in ("phase2", "phase3"):
        for suffix in ("", "_flash", "_enrage"):
            key = f"boss_eclipse:{phase}{suffix}"
            assert key in atlas, key
            spr = atlas.get("boss_eclipse", f"{phase}{suffix}")
            assert spr.size == base.size and spr.attach == base.attach
        assert f"boss_eclipse_core:{phase}" in atlas
    # le tre fasi sono immagini diverse
    imgs = {pygame.image.tobytes(atlas.get("boss_eclipse", v).frames[0], "RGBA")
            for v in (None, "phase2", "phase3")}
    assert len(imgs) == 3
    assert set(A.BOSSES["eclipse"]["phases"]) == {"phase1", "phase2", "phase3"}


def test_enrage_rosso(atlas):
    """L'enrage sposta gli accenti verso il rosso: nessun pixel magenta/viola
    emissivo resta nella variante dei telai a accento mg/vi."""
    def colors(spr):
        out = set()
        f = spr.frames[0]
        w, h = f.get_size()
        for y in range(h):
            for x in range(w):
                c = f.get_at((x, y))
                if c[3] and tuple(c[:3]) != (255, 0, 255):
                    out.add(pal.RGB_TO_NAME.get(tuple(c[:3])))
        return out

    for kind in ("boss_frigate", "boss_fortress", "boss_eclipse"):
        base = colors(atlas.get(kind))
        rage = colors(atlas.get(kind, "enrage"))
        assert {"mg3"} & base and not {"mg3", "mg4"} & rage, kind
        assert {"rd3", "rd4"} & rage, kind


def test_boss_disegnati_dal_renderer(atlas):
    """I kind dei boss passano dal Renderer come gli altri (fiamme
    agganciate), anche nelle varianti di fase."""
    from src.gfx.renderer import Renderer

    r = Renderer(atlas, bloom=True)
    target = pygame.Surface((640, 360))
    items = [("boss_eclipse", pygame.Rect(400, 120, 108, 92), "phase3_enrage", None),
             ("boss_frigate", pygame.Rect(100, 50, 72, 28), "flash", None),
             ("boss_carrier", pygame.Rect(100, 200, 108, 52), None, None)]
    r.draw(target, items, tick=5)
    # eclipse, frigate + 3 fiamme, carrier + 4 fiamme (i nuclei sono parti)
    assert r.stats["sprites"] == 1 + 4 + 5
