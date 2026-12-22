"""M6: campagna a 7 stage con boss (StageDirector, Boss, save.json, Game).

- ogni stage e' completabile da un bot invulnerabile in tempo limitato
  (nessun softlock: il boss muore, lo stage finisce) e ogni boss attraversa
  tutte le fasi;
- determinismo della campagna (stesso seed e stessi input, stessa partita;
  eventi accesi o spenti) e RNG globale intatto;
- regole dei boss: danno unico, bomba limitata, speronamento, soglie che non
  si saltano, telegraph >= 0.5 s, enrage a 120 s, fuga allo scadere;
- checkpoint e continue di Game; save.json tollerante; dati degli stage.

Il golden dell'Endless (tests/test_golden.py) resta invariato: la campagna
non tocca le regole con mode='endless'.
"""

import json
import random

import pygame
import pytest

from settings import FPS


# ---------------------------------------------------------------------------
# Utilita'
# ---------------------------------------------------------------------------

def campaign_world(stage=1, section="start", seed=1, difficulty="normal", listen=True,
                   loadout="stage"):
    from src.sim.stage_director import Loadout
    from src.sim.world import World
    if loadout == "stage":
        loadout = Loadout.for_stage(stage)
    return World(seed=seed, mode="campaign", stage=stage, section=section,
                 difficulty=difficulty, listen=listen, loadout=loadout)


def invulnerable(world):
    p = world.ships[0].player
    p.invincible = True
    p.invincible_timer = world.now_ms() + 10 ** 7


class Bot:
    """Bot che spara sempre, mira al punto debole del boss (con anticipo sul
    moto verticale) o al nemico piu' vicino, raccoglie i potenziamenti e
    lancia i missili sul boss."""

    def __init__(self):
        self.prev = None

    def __call__(self, world):
        p = world.ships[0].player
        py = p.rect.centery
        ty = None
        boss = world.boss
        if boss is not None and boss.alive:
            c = boss.core.rect
            prev = self.prev if self.prev is not None else c.centery
            self.prev = c.centery
            lead = max(0, (c.centerx - p.rect.centerx) / 6)
            ty = c.centery + (c.centery - prev) * lead
        elif world.powerups:
            pu = min(world.powerups, key=lambda u: abs(u.rect.centerx - p.rect.centerx))
            ty = pu.rect.centery
        else:
            ahead = [e for e in world.enemies if e.rect.centerx > p.rect.centerx]
            if ahead:
                ty = min(ahead, key=lambda e: e.rect.centerx).rect.centery
        v = 0
        if ty is not None:
            v = -1 if ty < py - 3 else (1 if ty > py + 3 else 0)
        h = 1 if p.rect.centerx < 90 else (-1 if p.rect.centerx > 110 else 0)
        return {"vertical": v, "horizontal": h, "shoot": True,
                "missile": p.missiles > 0 and boss is not None, "bomb": False}


def play_stage(world, limit_s=420, bot=None, collect=()):
    bot = bot or Bot()
    events = []
    for _ in range(limit_s * FPS):
        invulnerable(world)
        world.step([bot(world)])
        if collect:
            events.extend(e for e in world.events if e[0] in collect)
        if world.cleared:
            break
    return events


def world_hash(world):
    """Impronta dello stato (posizioni, HP, punteggio, boss)."""
    parts = [world.tick, world.score, world.rng.getstate()]
    for group in (world.enemies, world.asteroids, world.powerups, world.enemy_bullets,
                  world.boss_hazards):
        parts.append(tuple((type(s).__name__, tuple(s.rect)) for s in group))
    p = world.ships[0].player
    parts.append((tuple(p.rect), p.lives, p.shield_hp, p.missiles, p.bombs))
    b = world.boss
    if b is not None:
        parts.append((b.key, b.hp, b.phase, b.state, round(b.x, 6), round(b.y, 6)))
    return hash(repr(parts))


# ---------------------------------------------------------------------------
# Completabilita' e fasi
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("stage", range(1, 8))
def test_stage_completable_by_invulnerable_bot(stage):
    from src.content.bosses import BOSSES
    from src.content.stages import get_stage
    world = campaign_world(stage)
    events = play_stage(world, collect=("boss_phase", "boss_death", "stage_clear",
                                        "campaign_victory", "boss_spawn"))
    kinds = [e[0] for e in events]
    assert world.cleared, f"stage {stage} non finito entro il limite"
    assert "stage_clear" in kinds
    assert ("campaign_victory" in kinds) == (stage == 7)
    # Il boss muore (non fugge allo scadere) e attraversa tutte le fasi
    st = get_stage(stage)
    assert all(result == "killed" for _key, result in world.director.bosses), \
        world.director.bosses
    keys = [k for k, _r in world.director.bosses]
    assert keys[-1] == st.boss
    for key in keys:
        phases = {e[4]["phase"] for e in events
                  if e[0] == "boss_phase" and e[4]["boss"] == key and not e[4].get("enrage")}
        assert phases == set(range(1, len(BOSSES[key].phases))), (key, phases)
    # Durata dello stage: circa 3:30 (lo stage 7 ha due boss)
    seconds = world.tick / FPS
    assert 150 < seconds < (360 if stage == 7 else 270), seconds


def test_every_boss_walks_through_all_phases_without_skipping():
    """Un colpo enorme non salta una fase: la vita si ferma sulla soglia."""
    from src.content.bosses import BOSSES
    from src.sim.boss import SHIFT_TICKS
    for key, bdef in BOSSES.items():
        world = campaign_world(1, section="boss")
        world.director.warn = (key, world.tick + 1, True)
        boss = None
        for _ in range(600):
            world.step([{}])
            boss = world.boss
            if boss is not None and boss.state == "fight":
                break
        assert boss is not None and boss.key == key and boss.state == "fight"
        seen = []
        for _ in range(len(bdef.phases) + 2):
            for _ in range(SHIFT_TICKS + 2):
                if boss.state == "fight" or not boss.alive:
                    break
                world.step([{}])
            if not boss.alive:
                break
            seen.append(boss.phase)
            part = max(boss.parts, key=lambda p: p.armor)
            assert part.armor > 0, (key, boss.phase)
            world.damage_enemy(part, 10 ** 6, "missile", world.ships[0])
        assert seen == list(range(len(bdef.phases))), (key, seen)
        assert boss.result == "killed" and boss.hp == 0


# ---------------------------------------------------------------------------
# Determinismo
# ---------------------------------------------------------------------------

def _run_hashes(seed, listen, ticks=2400, section="start", stage=1):
    world = campaign_world(stage, section=section, seed=seed, listen=listen)
    bot = Bot()
    out = []
    for t in range(ticks):
        invulnerable(world)
        world.step([bot(world)])
        if t % 300 == 0:
            st = random.Random(world_hash(world))
            out.append(st.random())
    return out, world.score


def test_campaign_is_deterministic_and_listeners_do_not_change_it():
    a = _run_hashes(7, listen=True)
    b = _run_hashes(7, listen=True)
    c = _run_hashes(7, listen=False)
    assert a == b == c
    # Anche la fase del boss
    a = _run_hashes(11, True, ticks=3000, section="boss", stage=4)
    b = _run_hashes(11, False, ticks=3000, section="boss", stage=4)
    assert a == b


def test_campaign_does_not_touch_global_random():
    random.seed(1234)
    state = random.getstate()
    world = campaign_world(7, section="boss")
    play_stage(world, limit_s=40)
    assert random.getstate() == state


def test_endless_world_unchanged_by_campaign_fields():
    from src.sim.director import EndlessDirector
    from src.sim.world import World
    world = World(seed=3)
    assert world.mode == "endless" and world.boss is None
    assert isinstance(world.director, EndlessDirector)
    assert len(world.boss_hazards) == 0
    for _ in range(600):
        world.step([{"shoot": True}])
    assert world.boss is None and not world.cleared


# ---------------------------------------------------------------------------
# Regole dei boss
# ---------------------------------------------------------------------------

def fighting_boss(stage=1, seed=1, difficulty="normal"):
    world = campaign_world(stage, section="boss", seed=seed, difficulty=difficulty)
    for _ in range(900):
        world.step([{}])
        if world.boss is not None and world.boss.state == "fight":
            return world, world.boss
    raise AssertionError("boss non in combattimento")


def test_boss_damage_goes_through_world_damage_enemy():
    world, boss = fighting_boss()
    ship = world.ships[0]
    hp = boss.hp
    score = world.score
    assert world.damage_enemy(boss.hull, 1, "bullet", ship) is False
    assert boss.hp == hp - 1                         # scafo: armatura 1
    world.damage_enemy(boss.core, 1, "bullet", ship)
    assert boss.hp == hp - 3                         # punto debole: x2
    assert world.score > score
    hits = [e for e in world.events if e[0] == "boss_hit"]
    assert hits and hits[-1][4]["hp"] == boss.hp and hits[-1][4]["hp_max"] == boss.hp_max


def test_boss_invulnerable_while_entering():
    world = campaign_world(1, section="boss")
    for _ in range(WARNING_STEPS + 5):
        world.step([{}])
    boss = world.boss
    assert boss is not None and boss.state == "enter"
    hp = boss.hp
    world.damage_enemy(boss.core, 50, "bullet", world.ships[0])
    assert boss.hp == hp


WARNING_STEPS = 3 * FPS


def test_bomb_damage_to_boss_is_limited_and_counted_once():
    from src.sim.boss import BOMB_FRACTION
    world, boss = fighting_boss()
    p = world.ships[0].player
    p.bombs = 1
    p.upgrades.levels["bomb"] = 1
    hp = boss.hp
    world.step([{"bomb": True}])
    assert hp - boss.hp == int(boss.hp_max * BOMB_FRACTION)
    assert boss.alive


def test_ramming_the_boss_hurts_the_ship_not_the_boss():
    world, boss = fighting_boss()
    p = world.ships[0].player
    lives = p.lives
    hp = boss.hp
    p.reset_position(boss.hull.rect.center)
    world.step([{}])
    assert p.lives == lives - 1
    assert boss.hp == hp


def test_every_attack_has_a_telegraph_of_at_least_half_a_second():
    from src.content.bosses import BOSSES
    from src.sim.enemies import MIN_TELEGRAPH_TICKS, telegraph_ticks
    for bdef in BOSSES.values():
        for phase in bdef.phases:
            assert phase.attacks, bdef.key
            for a in phase.attacks:
                assert a.telegraph_ms >= 500, (bdef.key, a)
                assert telegraph_ticks(a.telegraph_ms) >= MIN_TELEGRAPH_TICKS


def test_lasers_warn_before_they_hit():
    world = campaign_world(4, section="boss", seed=2)
    seen = {}
    for _ in range(80 * FPS):
        invulnerable(world)
        world.step([Bot()(world)])
        for laser in world.boss_hazards:
            seen.setdefault(id(laser), (world.tick, laser.on_tick, laser.active))
        if world.cleared:
            break
    assert seen, "nessun laser"
    for first_tick, on_tick, active in seen.values():
        assert not active
        assert on_tick - first_tick >= 29          # avviso >= 0.5 s


def test_enrage_after_120_seconds_and_escape_at_timeout():
    from src.sim.boss import ENRAGE_TICKS, TIMEOUT_TICKS
    world, boss = fighting_boss()
    boss.fight_age = ENRAGE_TICKS - 1
    world.step([{}])
    assert boss.enraged
    assert any(e[0] == "boss_phase" and e[4].get("enrage") for e in world.events)
    boss.fight_age = TIMEOUT_TICKS
    events = play_stage(world, limit_s=30, bot=lambda w: {}, collect=("boss_death",))
    assert boss.result == "escaped"
    assert events and events[0][4].get("escaped")
    assert world.cleared                            # niente softlock


def test_boss_contract_for_hud_and_view():
    from src.gfx.view import WorldView
    from src.ui.hud import hud_state
    world, boss = fighting_boss(stage=7)
    st = hud_state(world)
    assert st.stage == 7
    assert st.boss is not None and st.boss.ticks == boss.phases
    assert st.boss.name == boss.name
    view = WorldView(background=False)
    kinds = {k for k, _r, _v, _f in view.items(world)}
    assert {"boss_eclipse", "boss_eclipse_core", "boss_eclipse_turret"} <= kinds
    surf = pygame.Surface((640, 360))
    view.draw(surf, world)


# ---------------------------------------------------------------------------
# Game: checkpoint, continue, classifica
# ---------------------------------------------------------------------------

class _NullInput:
    def game_actions(self, consume=True):
        return {}

    def clear_pulses(self):
        pass

    def glyph(self, action):
        return "-"


def make_game(stage=1, **kw):
    from src.game import Game
    from src.gfx.view import WorldView
    return Game(input_manager=_NullInput(), view=WorldView(background=False), seed=5,
                mode="campaign", stage=stage, **kw)


def test_game_campaign_checkpoint_and_continue():
    from src.sim.difficulty import get_difficulty
    game = make_game(2)
    assert game.table == "campaign:normal:solo"
    assert game.world.director.number == 2
    game.world.director.skip_to_boss()
    game.player.upgrades.levels["weapon"] = 3
    for _ in range(10):
        game._advance()
    assert game.checkpoint_loadout is not None
    assert game.checkpoint_loadout.levels["weapon"] == 3
    game.world.score = 12345
    game.player.lives = 1
    game.player.shield_hp = 0
    while not game.game_over:
        game.player.reset_position(game.world.boss.hull.rect.center if game.world.boss
                                   else (300, 180))
        game._advance()
    game.continue_run()
    w = game.world
    assert not game.game_over and w.score == 0
    assert w.director.section == "boss" and w.director.phase == "warning"
    assert game.player.lives == get_difficulty("normal").lives
    assert game.player.upgrades.levels["weapon"] == 3


def test_pause_restart_goes_back_to_the_last_checkpoint():
    """Restart della pausa: prima dell'avviso l'inizio dello stage, dopo
    l'avviso il checkpoint del boss con la nave e il punteggio di allora."""
    game = make_game(2)
    for _ in range(30):
        game._advance()
    game.restart_stage()
    assert game.world.director.section == "start" and game.world.tick == 0
    game.world.director.skip_to_boss()
    game.player.upgrades.levels["weapon"] = 3
    game.world.score = 777
    for _ in range(10):
        game._advance()
    assert game.checkpoint_loadout is not None
    game.world.score = 99999
    game.player.upgrades.levels["weapon"] = 0
    game.restart_stage()
    w = game.world
    assert w.director.section == "boss" and w.director.phase == "warning"
    assert w.score == 777 and game.player.upgrades.levels["weapon"] == 3
    # Un secondo restart resta al checkpoint del boss
    game.restart_stage()
    assert game.world.director.section == "boss" and game.world.score == 777


def test_game_stage_clear_stops_the_world():
    game = make_game(1)
    game.world.director.skip_to_boss()
    for _ in range(400):
        game._advance()
        if game.world.boss is not None and game.world.boss.state == "fight":
            break
    game.world.boss.defeat()
    for _ in range(600):
        game._advance()
        if game.stage_cleared:
            break
    assert game.stage_cleared and game.clear_info["stage"] == 1
    tick = game.world.tick
    game.update(200)
    assert game.world.tick == tick and game.clear_steps > 0
    assert game.summary()["mode"] == "campaign"


def test_loadout_carries_over_between_stages():
    from src.sim.stage_director import Loadout
    world = campaign_world(1)
    p = world.ships[0].player
    p.upgrades.levels.update(weapon=4, engine=2, shield=1, bomb=2)
    p.missiles, p.bombs, p.lives = 3, 1, 4
    world.score = 4200
    lo = Loadout.from_world(world).copy(missed=False)
    nxt = campaign_world(2, loadout=lo)
    q = nxt.ships[0].player
    assert q.upgrades.levels == p.upgrades.levels
    assert (q.missiles, q.bombs, q.lives, nxt.score) == (3, 1, 4, 4200)


@pytest.fixture
def app(monkeypatch, tmp_path):
    from src import human_recorder, neat_trainer, save, scores
    from src.scenes import tour
    monkeypatch.setattr(save, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(scores, "SCORES_FILE", str(tmp_path / "scores.json"))
    monkeypatch.setattr(scores, "SCORES_V1_BACKUP", str(tmp_path / "scores_v1.json"))
    monkeypatch.setattr(human_recorder, "SESSIONS_DIR", str(tmp_path / "sessions"))
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_PATH", str(tmp_path / "best_genome.pkl"))
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_META_PATH", str(tmp_path / "meta.json"))
    a = tour.make_headless_app(str(tmp_path), redirect=False)
    yield a
    pygame.display.set_mode((1, 1))


def test_campaign_scene_music_follows_the_boss_and_saves_progress(app):
    from src.save import CampaignSave
    from src.scenes import tour
    from src.scenes.campaign import CampaignGameScene, CampaignRun
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(MainMenuScene(app))
    scene = app.scenes.push(CampaignGameScene(app, CampaignRun("hard", 1)))
    assert scene.music == "stage_a" and scene.game.world.difficulty.name == "hard"
    boss = tour.reach_boss(scene.game)
    app.tick(16.7)
    assert boss.key == "heron" and scene.music == "boss"
    bg = scene.game.view.background
    assert bg is None or bg._target_scale == pytest.approx(0.3)
    tour.finish_stage(app)
    assert tour.top(app) == "StageClearScene"
    sv = CampaignSave.load()
    assert sv.unlocked == 2 and sv.best("hard", 1) > 0


# ---------------------------------------------------------------------------
# save.json
# ---------------------------------------------------------------------------

def test_save_roundtrip_unlock_and_best(tmp_path):
    from src.save import CampaignSave
    path = str(tmp_path / "save.json")
    sv = CampaignSave.load(path)
    assert sv.unlocked == 1 and sv.difficulty == "normal"
    assert sv.record_stage("hard", 1, 5000) is True
    assert sv.record_stage("hard", 1, 4000) is False
    sv.set_difficulty("hard")
    sv.mark_cleared("easy")
    assert sv.save()
    again = CampaignSave.load(path)
    assert again.unlocked == 2 and again.best("hard", 1) == 5000
    assert again.difficulty == "hard" and again.cleared("easy")


@pytest.mark.parametrize("content", [
    "{not json", "[1, 2, 3]", "\xff\xfe", "",
    json.dumps({"version": 1, "unlocked": "seven", "best": {"normal": {"1": -5, "x": 3,
                                                                       "9": 10}},
                "cleared": {"normal": "yes"}, "settings": {"difficulty": "insane"}}),
    json.dumps({"version": 99, "unlocked": 7}),
])
def test_save_tolerates_corrupted_files(tmp_path, content):
    from src.save import CampaignSave
    path = tmp_path / "save.json"
    path.write_bytes(content.encode("latin-1") if content == "\xff\xfe" else content.encode())
    sv = CampaignSave.load(str(path))
    assert sv.unlocked == 1 and sv.difficulty == "normal"
    assert sv.best("normal", 1) == 0 and not sv.cleared("normal")
    sv.record_stage("normal", 1, 100)
    assert sv.save()
    assert CampaignSave.load(str(path)).unlocked == 2
    if content.startswith("{not") or content == "[1, 2, 3]" or content == "\xff\xfe":
        assert (tmp_path / "save.json.bak").exists()


# ---------------------------------------------------------------------------
# Dati degli stage
# ---------------------------------------------------------------------------

def test_stage_data_is_valid():
    from src import audio
    from src.content.bosses import BOSSES
    from src.content.stages import STAGES, Field, MidBoss, Wave
    from src.gfx import biomes
    from src.sim.enemies import ARCHETYPES
    from src.sim.patterns import FORMATIONS
    from src.dims import BOSS
    assert [s.number for s in STAGES] == list(range(1, 8))
    assert [s.biome for s in STAGES] == ["mountain", "sea", "jungle", "desert", "arctic",
                                         "city", "space"]
    music = {"mountain": "stage_a", "jungle": "stage_a", "sea": "stage_b", "arctic": "stage_b",
             "city": "stage_c", "desert": "stage_c", "space": "stage_d"}
    frames = [BOSSES[s.boss].frame for s in STAGES]
    assert frames[:6] == ["frigate", "carrier", "serpent", "fortress", "frigate", "carrier"]
    assert BOSSES[STAGES[-1].boss].final and STAGES[-1].boss_music == "boss_final"
    for st in STAGES:
        assert st.biome in biomes.NAMES
        assert st.music == music[st.biome] == audio.MUSIC_BY_BIOME[st.biome]
        assert st.boss in BOSSES
        for ev in st.events:
            if isinstance(ev, Wave):
                assert ev.kind in ARCHETYPES and ev.formation in FORMATIONS
                assert ev.t < st.length
            elif isinstance(ev, MidBoss):
                assert ev.boss in BOSSES
            elif isinstance(ev, Field):
                assert ev.seconds > 0
    # 7 incontri su 4 telai piu' il finale
    encounters = [b for b in BOSSES.values() if not b.final]
    assert len(encounters) == 7
    assert {b.frame for b in encounters} == {"frigate", "carrier", "serpent", "fortress"}
    assert len(BOSSES["eclipse"].phases) == 3
    # Ogni kind dei boss ha la sua hitbox in src/dims.py
    for b in BOSSES.values():
        for part in b.parts:
            kind = f"boss_{b.frame}" if part.role == "hull" else f"boss_{b.frame}_{part.role}"
            assert kind in BOSS, kind


def test_difficulty_scales_boss_hp():
    from src.content.bosses import BOSSES
    _w, easy = fighting_boss(difficulty="easy")
    _w, hard = fighting_boss(difficulty="hard")
    base = BOSSES["heron"].hp
    assert easy.hp_max < base < hard.hp_max


def test_parti_dei_boss_allineate_agli_sprite():
    """Nucleo e cannoni della simulazione stanno sugli alloggiamenti disegnati
    negli sprite (assets_src/archetypes.py BOSSES) e i kind hanno uno sprite
    nell'atlas: niente segnaposto ne' nuclei doppi."""
    import json
    from assets_src import archetypes as A
    from src import dims
    from src.content.bosses import BOSSES
    from src.paths import resource_path

    with open(resource_path("assets/gfx/sprites.json"), encoding="utf-8") as f:
        atlas = json.load(f)
    names = set(atlas["sprites"]) if isinstance(atlas, dict) and "sprites" in atlas else set(atlas)
    for bdef in BOSSES.values():
        spec = A.BOSSES[bdef.frame]
        core = next(p for p in bdef.parts if p.role == "core")
        assert (core.dx, core.dy) == tuple(spec["core"][:2]), bdef.key
        turrets = [p for p in bdef.parts if p.role == "turret" and not p.segment and not p.orbit_r]
        if turrets:
            assert {(p.dx, p.dy) for p in turrets} == set(spec["turret"]["pos"]), bdef.key
        for p in bdef.parts:
            kind = f"boss_{bdef.frame}" if p.role == "hull" else f"boss_{bdef.frame}_{p.role}"
            if p.segment:
                continue                   # disegnati come boss_serpent_segment/_tail
            assert any(n.split(":")[0] == kind for n in names), kind
    # lo scafo della fortezza coincide con la sagoma (era 88x168)
    assert dims.BOSS["boss_fortress"] == A.BOSSES["fortress"]["hitbox"]


def test_difficulty_grows_stage_after_stage():
    """Dallo stage 2 in su ogni stage e' piu' duro del precedente, in dati e
    in quantita' di nemici; lo stage 1 resta il riferimento."""
    from src.content.stages import STAGES, Wave
    s1 = STAGES[0]
    assert (s1.speed, s1.fire, s1.bullet, s1.elite, s1.hp, s1.boss_rate, s1.weapon_cap) == \
        (1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 5)
    for a, b in zip(STAGES, STAGES[1:]):
        for key in ("speed", "fire", "bullet", "elite", "hp", "boss_rate"):
            assert getattr(b, key) > getattr(a, key), (b.number, key)
        assert b.weapon_cap >= a.weapon_cap
        if b.number < 7:                    # il 7 ha un boss al posto di tre ondate
            na, nb = (sum(e.count for e in s.events if isinstance(e, Wave)) for s in (a, b))
            assert nb > na, b.number


def test_weapon_grows_beyond_level_5_only_in_the_campaign():
    from src.sim.world import World
    from src.upgrades import WEAPON_SHOTS, WEAPON_DELAY
    dps = [sum(d for _y, _vy, d in shots) / delay
           for shots, delay in zip(WEAPON_SHOTS, WEAPON_DELAY)]
    assert all(b > a for a, b in zip(dps, dps[1:]))
    for world, cap in ((World(seed=1), 5), (campaign_world(1), 5), (campaign_world(2), 6),
                       (campaign_world(6), 10)):
        up = world.ships[0].player.upgrades
        while up.upgrade("weapon"):
            pass
        assert up.levels["weapon"] == cap and up.is_maxed("weapon")
        assert world._pick_ptype(world.ships[0]) in up.levels


def test_plasma_and_wing_shots():
    world = campaign_world(6)
    p = world.ships[0].player
    p.upgrades.levels["weapon"] = 10
    world.step([{"shoot": True}])
    bullets = list(world.ships[0].bullets)
    assert sum(b.kind == "bullet_plasma" and b.damage == 2 for b in bullets) == 3
    wings = [b for b in bullets if b.vy]
    assert len(wings) == 4 and sum(b.vy for b in wings) == 0
    y0 = {b: b.rect.y for b in wings}
    for _ in range(20):
        world.step([{}])
    assert all((b.rect.y - y0[b]) * b.vy > 0 for b in wings if b.alive())
    # il plasma toglie 2 punti
    world.spawn_enemy("bulwark", 180)
    e = [e for e in world.enemies][-1]
    hp = e.hp
    world.damage_enemy(e, 2, "bullet", world.ships[0])
    assert e.hp == hp - 2
