"""S4: colonna sonora ed effetti collegati al gioco (GameAudio, pausa, UI).

La tabella evento -> suono e' in src/sounds.py e in tools/audio/README.md:
un caso per riga, con un AudioManager finto che registra cosa suona.
"""

import random

import pygame
import pytest

from src import audio
from src import input as inp
from src.sounds import GameAudio

HUMAN, ALLY = 0, 1


class FakeAM:
    """AudioManager finto: tutti gli eventi e i brani del manifest reale."""

    _manifest = None

    def __init__(self):
        if FakeAM._manifest is None:
            am = audio.AudioManager(enabled=False)
            FakeAM._manifest = (am.events(), am.tracks())
        self._events, self._tracks = FakeAM._manifest
        self.played = []
        self.stopped = []
        self.music = []
        self.pause_args = []
        self.resumed = 0

    def events(self):
        return list(self._events)

    def tracks(self):
        return list(self._tracks)

    def play(self, name, x=None, volume=1.0):
        self.played.append(name)

    def stop(self, name):
        self.stopped.append(name)
        return 0

    def play_music(self, track, fade_ms=1200):
        self.music.append(track)
        return True

    def stop_music(self, fade_ms=800):
        self.music.append(None)

    def pause(self, music_db=None):
        self.pause_args.append(music_db)

    def resume(self):
        self.resumed += 1

    def update(self, now=None):
        pass


def ga(music="biome", hi_score=0):
    am = FakeAM()
    g = GameAudio(am, human=HUMAN, music=music)
    g.hi_score = hi_score
    return g, am


def ev(etype, ship=HUMAN, data=None, x=320, y=180):
    return (etype, x, y, ship, data)


# ── tabella evento -> suono (nave del giocatore e mondo) ───

TABLE = [
    (ev('shot_fired', data={'tier': 1, 'bullets': 1}), ["shoot_t1"]),
    (ev('shot_fired', data={'tier': 6, 'bullets': 4}), ["shoot_t6"]),
    (ev('shot_fired', ALLY, {'tier': 3, 'bullets': 2}), ["ally_shoot"]),
    (ev('missile_fired'), ["missile"]),
    (ev('missile_fired', ALLY), ["ally_missile"]),
    (ev('enemy_shot', None), ["enemy_shoot"]),
    (ev('enemy_hit', data={'kind': 'bulwark', 'hp': 3, 'cause': 'bullet'}), ["enemy_hit"]),
    (ev('enemy_hit', data={'kind': 'bulwark', 'hp': 3, 'cause': 'missile'}), ["missile_hit"]),
    (ev('enemy_killed', data={'cause': 'bullet', 'kind': 'drone', 'elite': False,
                              'points': 100}), ["explosion_s"]),
    (ev('enemy_killed', data={'cause': 'bullet', 'kind': 'gunner', 'elite': True,
                              'points': 100}), ["explosion_m"]),
    (ev('enemy_killed', data={'cause': 'bullet', 'kind': 'bulwark', 'elite': False,
                              'points': 100}), ["explosion_l"]),
    (ev('enemy_killed', data={'cause': 'missile', 'kind': 'weaver', 'elite': False,
                              'points': 100}), ["missile_hit", "explosion_s"]),
    (ev('enemy_killed', ALLY, {'cause': 'bullet', 'kind': 'diver', 'elite': False,
                               'points': 100}), ["explosion_s"]),
    (ev('enemy_killed', data={'cause': 'bomb', 'kind': 'drone', 'elite': False,
                              'points': 100}), []),
    (ev('enemy_killed', data={'cause': 'ram', 'kind': 'drone', 'elite': False,
                              'points': 50}), []),
    (ev('telegraph_start', None, {'kind': 'charger', 'tx': 0, 'ty': 0, 'ticks': 40}),
     ["telegraph"]),
    (ev('asteroid_hit', data={'kind': 'asteroid_l'}), ["enemy_hit"]),
    (ev('asteroid_destroyed', data={'kind': 'asteroid_s', 'cause': 'bullet'}),
     ["asteroid_break"]),
    (ev('bomb_used', data={'kills': 3, 'auto': False}), ["bomb"]),
    (ev('level_up', None, {'level': 2, 'rank': 2}), ["level_up"]),
    (ev('shield_hit', data={'hp': 1}), ["shield_hit"]),
    (ev('shield_break'), ["shield_break"]),
    (ev('ship_hit', data={'lives': 2, 'source': 'bullet'}), ["player_hit"]),
    (ev('extra_life', data={'lives': 4}), ["extra_life"]),
    (ev('ship_eliminated', ALLY), ["ally_down"]),
    (ev('game_over', data={'score': 10}), ["player_death", "game_over"]),
    # campagna (contratto di M6, eventi sintetici)
    (ev('boss_warning', None, {'boss': 'frigate'}), ["boss_warning"]),
    (ev('boss_hit', None, {'boss': 'frigate', 'hp': 50, 'hp_max': 100}), ["boss_hit"]),
    (ev('boss_phase', None, {'boss': 'frigate', 'phase': 1}), ["boss_phase"]),
    (ev('boss_death', None, {'boss': 'frigate'}), ["boss_death"]),
    (ev('stage_clear', None, {'stage': 1}), ["stage_clear"]),
    (ev('campaign_victory', None, {}), ["victory"]),
]
for _p in ("engine", "weapon", "shield", "bomb", "missile"):
    TABLE.append((ev('pickup_collected', data={'ptype': _p, 'level': 1, 'maxed': False}),
                  [f"pickup_{_p}"]))


@pytest.mark.parametrize("event,expected", TABLE,
                         ids=[f"{e[0]}-{i}" for i, (e, _x) in enumerate(TABLE)])
def test_event_to_sound_table(event, expected):
    g, am = ga()
    g.on_events([event])
    assert am.played == expected
    # ogni suono della tabella esiste davvero nel manifest
    assert set(expected) <= set(am.events())


ALLY_MUTED = [
    ev('shield_hit', ALLY, {'hp': 0}),
    ev('shield_break', ALLY),
    ev('ship_hit', ALLY, {'lives': 2, 'source': 'bullet'}),
    ev('ship_hit', ALLY, {'lives': 1, 'source': 'bullet'}),
    ev('extra_life', ALLY, {'lives': 3}),
    ev('pickup_collected', ALLY, {'ptype': 'weapon', 'level': 2, 'maxed': False}),
    ev('enemy_hit', ALLY, {'kind': 'drone', 'hp': 1, 'cause': 'bullet'}),
    ev('asteroid_hit', ALLY, {'kind': 'asteroid_l'}),
    ev('ship_eliminated', HUMAN),
    ev('hazard_start', None, {'ticks': 600}),
    ev('weapon_down', HUMAN, {'level': 1}),
]


@pytest.mark.parametrize("event", ALLY_MUTED, ids=[e[0] for e in ALLY_MUTED])
def test_ally_and_silent_events_play_nothing(event):
    g, am = ga()
    g.on_events([event])
    assert am.played == []


def test_fallbacks_without_new_sounds():
    """Manager con i soli suoni generici (asset vecchi, finti): ripieghi."""
    class Old(FakeAM):
        def events(self):
            return ["shoot", "explosion", "powerup", "game_over"]
    am = Old()
    g = GameAudio(am)
    g.on_events([ev('shot_fired', data={'tier': 4, 'bullets': 3}),
                 ev('enemy_killed', data={'cause': 'bullet', 'kind': 'bulwark',
                                          'elite': False, 'points': 1}),
                 ev('pickup_collected', data={'ptype': 'shield', 'level': 1, 'maxed': False})])
    assert am.played == ["shoot", "explosion", "powerup"]


# ── ultima vita e record ───────────────────────────────────

def test_low_life_alarm_once_on_entering_last_life():
    g, am = ga()
    g.on_events([], lives=3)
    g.on_events([ev('ship_hit', data={'lives': 2, 'source': 'enemy'})], lives=2)
    assert am.played.count("low_life_alarm") == 0
    g.on_events([ev('ship_hit', data={'lives': 1, 'source': 'enemy'})], lives=1)
    assert am.played.count("low_life_alarm") == 1
    # restare all'ultima vita non lo riarma (tace da solo dopo 8 s)
    for _ in range(600):
        g.on_events([], lives=1)
    assert am.played.count("low_life_alarm") == 1
    # vita extra: si ferma; di nuovo all'ultima vita: suona di nuovo
    g.on_events([ev('extra_life', data={'lives': 2})], lives=2)
    assert "low_life_alarm" in am.stopped
    g.on_events([ev('ship_hit', data={'lives': 1, 'source': 'bullet'})], lives=1)
    assert am.played.count("low_life_alarm") == 2
    # game over: fermo
    am.stopped.clear()
    g.on_events([ev('ship_hit', data={'lives': 0, 'source': 'bullet'}),
                 ev('game_over', data={'score': 1})], lives=0)
    assert "low_life_alarm" in am.stopped
    assert "player_hit" not in am.played[-3:]


def test_low_life_alarm_from_state_only():
    """Con il solo stato (vite di fine passo) l'allarme arriva lo stesso."""
    g, am = ga()
    for lives in (3, 3, 2, 1, 1):
        g.on_events([], lives=lives)
    assert am.played == ["low_life_alarm"]


def test_no_alarm_when_starting_with_one_life():
    g, am = ga()
    g.on_events([], lives=1)
    assert am.played == []


def test_new_record_once_per_game():
    g, am = ga(hi_score=1000)
    g.on_events([], score=900)
    assert "new_record" not in am.played
    g.on_events([], score=1001)
    g.on_events([], score=5000)
    assert am.played.count("new_record") == 1
    g.start_music()                      # nuova partita: di nuovo da battere
    g.on_events([], score=1200)
    assert am.played.count("new_record") == 2


def test_no_new_record_without_a_record():
    g, am = ga(hi_score=0)
    g.on_events([], score=10 ** 6)
    assert "new_record" not in am.played


# ── musica ─────────────────────────────────────────────────

def test_endless_music_follows_biome():
    from src.gfx import biomes
    g, am = ga()
    g.start_music()
    assert am.music == ["stage_c"]              # si parte dalla City
    expected = {"city": "stage_c", "desert": "stage_c", "sea": "stage_b",
                "arctic": "stage_b", "jungle": "stage_a", "mountain": "stage_a",
                "space": "stage_d"}
    for i, name in enumerate(biomes.NAMES):
        g.on_events([ev('biome_change', None, {'biome': i, 'rank': 2 * i + 1})])
        assert g.track == expected[name]
    # un crossfade per cambio effettivo di brano: city e desert, jungle e
    # mountain sono nello stesso gruppo e non lo riavviano
    tracks = [expected[n] for n in biomes.NAMES]
    changes = [t for i, t in enumerate(tracks) if i == 0 or t != tracks[i - 1]]
    assert am.music == changes


def test_fixed_music_ignores_biome_but_follows_boss():
    g, am = ga(music=None)
    g.start_music()
    assert am.music == []                       # la sceglie la scena
    g.on_events([ev('biome_change', None, {'biome': 2, 'rank': 5})])
    assert am.music == []
    g.on_events([ev('boss_spawn', None, {'boss': 'carrier', 'hp_max': 300})])
    assert am.music == ["boss"] and g.track == "boss"
    g.on_events([ev('stage_clear', None, {'stage': 2})])
    assert am.music[-1] is None and g.stopped and g.track is None
    g.on_events([ev('boss_spawn', None, {'boss': 'eclipse', 'hp_max': 900})])
    assert am.music[-1] == "boss_final"


def test_game_over_stops_music_through_game():
    from src.game import Game
    am = FakeAM()
    game = Game(sound=am, input_manager=inp.InputManager(gamepad=False), seed=5)
    game.audio.start_music()
    assert am.music == ["stage_c"]
    game.player.lives = 1
    game.player.shield_hp = 0
    for _ in range(60 * 600):
        if game.game_over:
            break
        game._advance()
    assert game.game_over
    assert am.played.count("game_over") == 1 and am.played.count("player_death") == 1
    assert am.music[-1] is None and game.audio.stopped


# ── pausa: musica attenuata, effetti sospesi ───────────────

class Clock:
    def __init__(self):
        self.t = 1000

    def __call__(self):
        return self.t


def test_pause_dims_music_instead_of_stopping():
    clock = Clock()
    am = audio.AudioManager(clock=clock, seed=1)
    am.play_music("stage_a", fade_ms=0)
    am.update()
    full = am._music_gain()
    g = GameAudio(am)
    g.pause()
    assert am.paused and am.music_track == "stage_a"
    assert am.playing("pause_in")
    assert am.play("explosion_s") is None       # effetti muti in pausa
    for _ in range(30):
        clock.t += 16
        am.update()
    assert am.music_dim_db == pytest.approx(audio.PAUSE_MUSIC_DB)
    assert am._music_gain() == pytest.approx(full * 10 ** (audio.PAUSE_MUSIC_DB / 20))
    assert am.deck_gains()["stage_a"] == pytest.approx(1.0)   # il deck non si ferma
    g.resume()
    assert not am.paused
    for _ in range(30):
        clock.t += 16
        am.update()
    assert am.music_dim_db == 0.0
    assert am._music_gain() == pytest.approx(full)


def test_biome_crossfade_completes_during_pause():
    """Un crossfade di bioma in corso all'apertura della pausa finisce
    (niente due brani sovrapposti per tutta la pausa); il ducking resta fermo."""
    clock = Clock()
    am = audio.AudioManager(clock=clock, seed=1)
    am.play_music("stage_c", fade_ms=0)
    am.update()
    am.play_music("stage_b", fade_ms=1200)
    clock.t += 300
    am.update()
    am.duck(-10.0, 100)
    am.play_music("stage_b")                       # stesso brano: nessun effetto
    g = GameAudio(am)
    g.pause()
    duck = am.duck_db
    for _ in range(100):
        clock.t += 16
        am.update()
    assert am.deck_gains() == {"stage_b": pytest.approx(1.0)}
    assert am.duck_db == duck
    g.resume()


def test_full_pause_still_available():
    clock = Clock()
    am = audio.AudioManager(clock=clock, seed=1)
    am.play_music("menu", fade_ms=0)
    am.pause()
    clock.t += 1000
    am.update()
    assert am.music_dim_db == 0.0
    am.resume()


def test_game_pause_plays_pause_in_and_out():
    from src.game import Game
    am = FakeAM()
    game = Game(sound=am, input_manager=inp.InputManager(gamepad=False), seed=5)
    game.set_paused(True)
    assert am.pause_args == [audio.PAUSE_MUSIC_DB] and am.played[-1] == "pause_in"
    game.set_paused(False)
    assert am.played[-1] == "pause_out" and am.resumed == 1
    game.set_paused(True)
    n = len(am.played)
    game.quit()                                  # uscita dalla pausa: niente pause_out
    assert am.played[n:] == [] and am.resumed == 2


# ── raffica di 200 eventi sul manager vero ─────────────────

@pytest.mark.parametrize("enabled", [True, False])
def test_burst_of_200_game_events_respects_voice_limits(enabled):
    clock = Clock()
    am = audio.AudioManager(clock=clock, seed=3, enabled=enabled)
    g = GameAudio(am)
    g.start_music()
    rnd = random.Random(11)
    pool = [e for e, _s in TABLE
            if e[0] not in ('game_over', 'stage_clear', 'campaign_victory', 'boss_warning')]
    for _ in range(200):
        g.on_events([rnd.choice(pool)], lives=3, score=0)
        chans = [v.channel for v in am._voices]
        assert len(chans) == len(set(chans))
        assert not set(chans) & set(audio.MUSIC_DECKS)
        for e in {v.event for v in am._voices}:
            assert am.active(e) <= audio.SOUND_DEFS[e].max_instances, e
        assert am.active("enemy_shoot") <= 4
        clock.t += rnd.choice((0, 0, 5, 16))
        am.update()
    assert am.stats["played"] > 50
    assert am.music_track == "stage_c"


# ── il golden non cambia: gli eventi nuovi sono solo per i listener ──

def test_enemy_shot_events_do_not_change_world():
    from src.ai.controller import threshold_policy
    from src.sim.world import World
    a = World(n_ships=1, seed=42, listen=False)
    b = World(n_ships=1, seed=42, listen=True)
    shots = 0
    for _ in range(3000):
        a.step((threshold_policy(a.observation(0)),))
        b.step((threshold_policy(b.observation(0)),))
        shots += sum(1 for e in b.events if e[0] == 'enemy_shot')
        if a.done:
            break
    assert shots > 0
    assert a.events == []
    assert (a.tick, a.score) == (b.tick, b.score)
    for name in ("enemies", "enemy_bullets", "asteroids", "powerups"):
        assert sorted(tuple(s.rect) for s in getattr(a, name)) == \
            sorted(tuple(s.rect) for s in getattr(b, name))


def test_enemy_hit_carries_cause():
    from src.sim.world import World
    from src.ai.controller import threshold_policy
    w = World(n_ships=1, seed=42, listen=True)
    causes = set()
    for _ in range(4000):
        w.step((threshold_policy(w.observation(0)),))
        causes |= {e[4]['cause'] for e in w.events if e[0] == 'enemy_hit'}
        if w.done:
            break
    assert 'bullet' in causes and causes <= {'bullet', 'missile'}


# ── interfaccia ────────────────────────────────────────────

class RecordingAudio:
    """AudioManager nullo che registra effetti e musica (per l'App)."""

    def __init__(self):
        self.am = audio.AudioManager(enabled=False)
        self.played = []
        self.music = []

    def play(self, name, x=None, volume=1.0):
        self.played.append(name)
        return self.am.play(name, x=x, volume=volume)

    def play_music(self, track, fade_ms=1200):
        self.music.append(track)
        return self.am.play_music(track, fade_ms)

    def __getattr__(self, name):
        return getattr(self.am, name)


@pytest.fixture
def ui_app(tmp_path):
    from src.scenes import tour
    app = tour.make_headless_app(str(tmp_path))
    app.audio = RecordingAudio()
    yield app
    pygame.display.set_mode((1, 1))


def test_menu_ui_sounds(ui_app):
    from src.scenes import tour
    from src.scenes.title import TitleScene
    app = ui_app
    rec = app.audio
    app.scenes.reset(TitleScene(app))
    assert rec.music[-1] == "title"
    tour.press(app, inp.UI_CONFIRM)
    tour.expect(app, "MainMenuScene")
    assert rec.music[-1] == "menu"
    rec.played.clear()
    tour.press(app, inp.UI_DOWN)
    assert rec.played == ["ui_move"]
    # la campagna (M6) e' attiva: conferma e indietro
    app.scenes.top.form.focus_key("campaign")
    rec.played.clear()
    tour.press(app, inp.UI_CONFIRM)
    assert rec.played == ["ui_accept"]
    tour.expect(app, "CampaignSelectScene")
    rec.played.clear()
    tour.press(app, inp.UI_BACK)
    assert rec.played == ["ui_back"]
    tour.expect(app, "MainMenuScene")
    rec.played.clear()
    tour.choose(app, "options")
    assert rec.played == ["ui_accept"]
    rec.played.clear()
    tour.press(app, inp.UI_RIGHT)                   # scheda successiva
    assert rec.played == ["ui_move"]
    opts = app.scenes.top
    opts.tabs.index = 0
    opts._build()
    opts.form.focus = 1                             # slider del master
    rec.played.clear()
    tour.press(app, inp.UI_LEFT)
    assert rec.played == ["ui_move"]
    rec.played.clear()
    tour.press(app, inp.UI_BACK)
    tour.expect(app, "MainMenuScene")
    assert rec.played == ["ui_back"]
    rec.played.clear()
    tour.choose(app, "how_to_play")
    rec.played.clear()
    pages = len(app.scenes.top.tabs.labels)
    for _ in range(pages - 1):                      # conferma: pagina dopo
        tour.press(app, inp.UI_CONFIRM)
    assert rec.played == ["ui_move"] * (pages - 1)
    rec.played.clear()
    tour.press(app, inp.UI_CONFIRM)                 # sull'ultima chiude
    assert rec.played == ["ui_back"]
    rec.played.clear()
    tour.press(app, inp.UI_BACK)                    # dialogo di uscita
    tour.expect(app, "ConfirmScene")
    tour.press(app, inp.UI_LEFT)
    tour.press(app, inp.UI_BACK)
    assert rec.played == ["ui_back", "ui_move", "ui_back"]


def test_game_scene_music_pause_and_results(ui_app):
    from src.scenes import tour
    from src.scenes.gameplay import GameScene
    from src.scenes.menu import MainMenuScene
    app = ui_app
    rec = app.audio
    app.scenes.reset(MainMenuScene(app))
    app.scenes.push(GameScene(app, record=False))
    scene = app.scenes.top
    assert rec.music[-1] == "stage_c"
    tour.settle(app, 10)
    # cambio di bioma: la musica segue, e la pausa non la riporta indietro
    scene.game.audio.on_events([('biome_change', None, None, None, {'biome': 2, 'rank': 5})])
    assert rec.music[-1] == "stage_b"
    rec.played.clear()
    tour.press(app, inp.PAUSE, inp.UI_BACK)
    tour.expect(app, "PauseScene")
    assert rec.played == ["pause_in"]
    assert rec.music[-1] == "stage_b" and rec.am.paused
    tour.choose(app, "options")
    tour.press(app, inp.UI_BACK)
    tour.expect(app, "PauseScene")
    assert rec.music[-1] == "stage_b"
    rec.played.clear()
    tour.press(app, inp.UI_BACK)                    # riprende: pause_out, non ui_back
    tour.expect(app, "GameScene")
    assert rec.played == ["pause_out"] and not rec.am.paused
    # game over -> risultati: conteggio del punteggio con score_tick
    scene.game.world.score = 12345
    tour.play_until_game_over(app)
    tour.expect(app, "ResultsScene")
    assert rec.music[-1] == "menu"
    rec.played.clear()
    results = app.scenes.top
    shown = []
    for _ in range(60):
        app.tick(tour.FRAME_MS)
        shown.append(results.shown_score)
    assert shown == sorted(shown) and shown[-1] == results.summary["score"]
    assert rec.played.count("score_tick") >= 5


def test_name_entry_sounds(ui_app):
    from src.scenes import tour
    from src.scenes.results import NameEntryScene
    app = ui_app
    rec = app.audio
    summary = {"score": 5000, "table": "endless:normal:solo", "level": 3, "seconds": 60,
               "kills": 10, "accuracy": 0.5, "lives_lost": 3, "hi_score": 0}
    app.scenes.reset(NameEntryScene(app, summary))
    scene = app.scenes.top
    scene.cursor = 0
    rec.played.clear()
    tour.press(app, inp.UIEvent(inp.TEXT, "A"))
    tour.press(app, inp.UI_UP)
    tour.press(app, inp.UI_RIGHT)
    assert rec.played == ["name_key", "name_key", "ui_move"]


def test_attract_mode_is_silent(ui_app):
    from src.scenes.gameplay import AttractScene
    from src.scenes.title import TitleScene
    app = ui_app
    rec = app.audio
    app.scenes.reset(TitleScene(app))
    app.scenes.push(AttractScene(app))
    rec.played.clear()
    game = app.scenes.top.game
    for _ in range(1200):
        game._advance()
        if game.game_over:
            break
    assert game.world.tick > 300
    assert rec.played == []
    assert rec.music[-1] == "title"
