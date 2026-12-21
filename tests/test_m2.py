"""Rotture intenzionali di M2: risoluzione logica, hitbox, eventi, input,
classifiche v2, recorder v4, renderer senza immagini nel nucleo."""

import json
import pickle

import pygame
import pytest


# ── risoluzione e hitbox ──

def test_logical_resolution_and_halved_constants():
    import settings
    from src.sim import obs, world
    from src.sim.ship import SHIP_START_CENTERS
    assert (settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT) == (640, 360)
    assert obs.LANE_HEIGHT == 20 and obs.LANE_RANGE == 320
    assert world.NEAR_MISS_DIST == 30
    assert SHIP_START_CENTERS[0] == (50, 180)
    assert obs.OBS_VERSION == 3 and obs.OBS_SIZE == 28


def test_player_hitbox_fixed_across_weapon_levels():
    from src import dims
    from src.sim.world import World
    world = World(n_ships=1, seed=1)
    p = world.ships[0].player
    sizes = set()
    for _ in range(10):
        p.collect_powerup("weapon")
        sizes.add(p.rect.size)
    assert sizes == {dims.SHIP}
    # Lo sparo parte da rect.right + MUZZLE_DX
    bullets = pygame.sprite.Group()
    p.last_shot = -10 ** 6
    assert p.shoot(bullets, 0)
    assert all(b.rect.centerx == p.rect.right + dims.MUZZLE_DX for b in bullets)
    assert all(b.rect.size == dims.PLAYER_BULLET for b in bullets)


def test_entities_have_no_images_and_headless_loads_none(monkeypatch):
    """Il nucleo non carica PNG: entita' con rect, kind, variant e basta."""
    loads = []
    real_load = pygame.image.load
    monkeypatch.setattr(pygame.image, "load", lambda *a, **k: loads.append(a) or real_load(*a, **k))
    from src.game_env import GameEnv
    from src.ai.controller import threshold_policy
    env = GameEnv()
    obs = env.reset(seed=2)
    seen = set()
    for _ in range(3000):
        obs, _r, done = env.step(threshold_policy(obs))
        for group in (env.enemies, env.asteroids, env.powerups, env.enemy_bullets,
                      env.bullets, env.missiles):
            for s in group:
                assert getattr(s, "image", None) is None
                assert isinstance(s.kind, str)
                seen.add(s.kind)
        if done:
            break
    assert getattr(env.player, "image", None) is None
    assert loads == []
    assert {"drone", "bullet_player"} <= seen


def test_enemy_archetypes_and_asteroid_classes():
    from src import dims
    assert dims.enemy_archetype("none") == "drone"
    assert dims.enemy_archetype("burst") == "spreader"
    assert dims.asteroid_class(10)[0] == "asteroid_s"
    assert dims.asteroid_class(20)[0] == "asteroid_l"
    assert dims.asteroid_class(32) == ("asteroid_xl", (40, 40))


# ── eventi ──

def test_events_only_when_listening_and_cleared_each_step():
    from src.sim.world import World, EVENT_TYPES
    quiet = World(n_ships=1, seed=4)
    loud = World(n_ships=1, seed=4, listen=True)
    seen = set()
    for _ in range(1200):
        act = ({'shoot': True, 'vertical': 1 if (loud.tick // 40) % 2 else -1},)
        quiet.step(act)
        loud.step(act)
        assert quiet.events == []
        for e in loud.events:
            assert len(e) == 5 and e[0] in EVENT_TYPES
            seen.add(e[0])
    assert {'shot_fired', 'enemy_killed'} <= seen
    assert quiet.score == loud.score
    loud.step(({},))
    # Svuotata a inizio passo: niente spari di passi precedenti
    assert not any(e[0] == 'shot_fired' for e in loud.events)


def test_kill_events_match_counters():
    from src.sim.world import World
    world = World(n_ships=1, seed=9, listen=True)
    kills = 0
    for _ in range(3000):
        world.step(({'shoot': True, 'vertical': 1 if (world.tick // 50) % 2 else -1},))
        kills += sum(1 for e in world.events if e[0] == 'enemy_killed' and e[4]['cause'] == 'bullet')
        if world.done:
            break
    assert kills == world.ships[0].enemies_killed > 0


# ── input ──

class _Keys:
    def __init__(self, held):
        self.held = set(held)

    def __call__(self):
        held = self.held

        class P:
            def __getitem__(self, k):
                return k in held
        return P()


def test_input_keyboard_defaults_and_pulses():
    from src import input as inp
    keys = _Keys({pygame.K_w, pygame.K_s, pygame.K_d, pygame.K_z})
    im = inp.InputManager(key_state=keys, gamepad=False)
    a = im.game_actions()
    # Direzioni opposte: vincono giu' e destra
    assert a == {'vertical': 1, 'horizontal': 1, 'shoot': True, 'missile': False, 'bomb': False}
    for key in (pygame.K_x, pygame.K_c):
        im.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=""))
    a = im.game_actions()
    assert a['missile'] and a['bomb']
    a = im.game_actions()  # impulsi consumati dal primo passo
    assert not a['missile'] and not a['bomb']
    im.begin_frame()
    acts = im.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode=""))
    assert inp.PAUSE in acts and inp.UI_BACK in acts
    acts = im.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p, unicode="p"))
    assert inp.PAUSE in acts and inp.UI_BACK not in acts
    assert im.text == "p"
    keys.held = {pygame.K_LEFT, pygame.K_UP, pygame.K_SPACE}
    assert im.game_actions()['horizontal'] == -1 and im.game_actions()['vertical'] == -1


def test_input_gamepad_buttons_map_to_actions():
    from src import input as inp
    im = inp.InputManager(key_state=_Keys(()), gamepad=False)
    btn = getattr(pygame, "CONTROLLERBUTTONDOWN", None)
    if btn is None:
        pytest.skip("pygame senza eventi controller")
    acts = im.handle_event(pygame.event.Event(btn, button=inp._CB["x"], instance_id=0))
    assert inp.MISSILE in acts
    acts = im.handle_event(pygame.event.Event(btn, button=inp._CB["start"], instance_id=0))
    assert inp.PAUSE in acts
    assert im.game_actions()['missile']


# ── classifiche v2 ──

@pytest.fixture
def scores_paths(monkeypatch, tmp_path):
    from src import scores
    monkeypatch.setattr(scores, "SCORES_FILE", str(tmp_path / "scores.json"))
    monkeypatch.setattr(scores, "SCORES_V1_BACKUP", str(tmp_path / "scores_v1.json"))
    return tmp_path


def test_scores_v1_migration(scores_paths):
    from src import scores
    v1 = [{"name": "A", "score": 300}, {"name": "B", "score": 900}, {"bad": 1}]
    (scores_paths / "scores.json").write_text(json.dumps(v1), encoding="utf-8")
    assert scores.load_scores() == [{"name": "B", "score": 900}, {"name": "A", "score": 300}]
    assert scores.migrate()
    data = json.loads((scores_paths / "scores.json").read_text(encoding="utf-8"))
    assert data["version"] == 2
    assert [e["name"] for e in data["tables"]["endless:normal:solo"]] == ["B", "A"]
    assert json.loads((scores_paths / "scores_v1.json").read_text(encoding="utf-8")) == v1
    assert not scores.migrate()  # gia' v2


def test_scores_tables_are_separate(scores_paths):
    from src import scores
    assert scores.save_score("SOLO", 100, scores.table_key("endless", "normal", "solo")) == 0
    assert scores.save_score("COOP", 50, scores.table_key("endless", "normal", "coop")) == 0
    assert [e["name"] for e in scores.load_scores("endless:normal:solo")] == ["SOLO"]
    assert [e["name"] for e in scores.load_scores("endless:normal:coop")] == ["COOP"]
    for i in range(12):
        scores.save_score(f"P{i}", 1000 + i)
    assert len(scores.load_scores()) == scores.MAX_SCORES
    assert scores.save_score("LOW", 1) == -1


def test_scores_corrupted_file_is_backed_up(scores_paths):
    from src import scores
    (scores_paths / "scores.json").write_text("<<<<<<< HEAD\n", encoding="utf-8")
    assert scores.load_scores() == []
    assert scores.save_score("X", 10) == 0
    assert (scores_paths / "scores.json.bak").exists()


# ── recorder v4 ──

def test_action_encoding_roundtrip():
    from src.human_recorder import encode_actions, decode_actions
    for v in (-1, 0, 1):
        for h in (-1, 0, 1):
            for bits in range(8):
                a = {'vertical': v, 'horizontal': h, 'shoot': bool(bits & 1),
                     'missile': bool(bits & 2), 'bomb': bool(bits & 4)}
                assert decode_actions(encode_actions(a)) == a


def test_session_v4_rejected_with_other_rules():
    from src.human_recorder import HumanRecorder, replay_session, session_is_replayable
    rec = HumanRecorder()
    rec.start(5)
    for _ in range(10):
        rec.record({'shoot': True})
    s = rec.session_data(0)
    assert session_is_replayable(s)
    assert len(list(replay_session(s))) == 10
    s['rules_version'] = 1
    assert not session_is_replayable(s)
    with pytest.raises(ValueError):
        list(replay_session(s))
    assert not session_is_replayable({'version': 3, 'frames': []})


def test_trainer_loads_v4_sessions_by_replay(monkeypatch, tmp_path):
    from src import neat_trainer
    from src.human_recorder import HumanRecorder
    from src.ai.controller import threshold_policy
    from src.sim.world import World
    world = World(n_ships=1, pulse_inputs=(True,), seed=12)
    rec = HumanRecorder()
    rec.start(12)
    for _ in range(900):
        a = threshold_policy(world.observation(0))
        rec.record(a)
        if world.step((a,)):
            break
    d = tmp_path / "human_sessions"
    d.mkdir()
    with open(d / "session_1.pkl", "wb") as f:
        pickle.dump(rec.session_data(world.score), f)
    with open(d / "session_old.pkl", "wb") as f:
        pickle.dump({'version': 3, 'obs_version': 2, 'score': 10, 'frames': []}, f)
    monkeypatch.setattr(neat_trainer, "SESSIONS_DIR", str(d))
    trainer = neat_trainer.NeatTrainer(screen=None)
    trainer._load_imitation_samples()
    assert trainer._human_sessions_count == 2
    samples = trainer._imitation_samples
    assert samples and len(samples) == neat_trainer.IMITATION_SAMPLES_PER_SESSION
    assert all(len(obs) == 28 for obs, _a, _w in samples)


# ── renderer ──

def test_view_draws_placeholders_for_missing_kinds():
    from src.gfx.view import WorldView
    from src.sim.world import World
    view = WorldView(background=False)
    world = World(n_ships=2, seed=3, listen=True)
    for _ in range(900):
        world.step(({'shoot': True}, {'shoot': True, 'vertical': 1}))
        view.step(world)
    target = pygame.Surface((640, 360))
    view.draw(target, world, overlay=lambda s: view.draw_hud(s, world, 1234))
    kinds = {k for k, _r, _v, _f in view.items(world)}
    assert any(k.startswith("ship_t") for k in kinds)
    # dopo A2 ogni kind disegnato dalla scena ha uno sprite nell'atlas
    atlas = view.renderer.atlas.sprites
    assert all(k in atlas for k in kinds), sorted(k for k in kinds if k not in atlas)
    # un kind senza sprite ripiega sul segnaposto dimensionato sulla hitbox
    spr = view.renderer.sprite("kind_inesistente", None, pygame.Rect(0, 0, 20, 16))
    assert spr.frames[0].get_size() == (24, 20)
