"""M5: App a scene, kit UI, impostazioni, input rimappabile, HUD e TrainerUI."""

import json
import re

import pygame
import pytest

# ── italiano a schermo ─────────────────────────────────────

_ACCENTS = re.compile(r"[àèéìíòóùúÀÈÉÌÍÒÓÙÚ]")
_ITALIAN_WORDS = re.compile(
    r"\b(il|lo|gli|della|delle|degli|dello|nella|nelle|alla|alle|dalla|dalle|che|con|non|"
    r"sono|questa|questo|anche|quando|una|uno|partita|partite|giocatore|nemici|nemico|vite|"
    r"punteggio|classifica|impostazioni|esci|avvia|allena|generazione|generazioni|genoma|"
    r"genomi|specie|soglia|nessun|nessuna|sopravvivenza|uccisioni|livello|salva|indietro|"
    r"pausa|riprendi|opzioni|comandi|fermo|migliori|media|tempo|giocare|premi)\b",
    re.IGNORECASE)


def italian_in(text):
    """Primo indizio di italiano in `text` (None se non ce n'e')."""
    m = _ACCENTS.search(text) or _ITALIAN_WORDS.search(text)
    return m.group(0) if m else None


def _all_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _all_strings(v)
    elif isinstance(obj, (tuple, list)):
        for v in obj:
            yield from _all_strings(v)


def test_strings_module_is_english_ascii():
    from src import strings as S
    found = []
    for name in dir(S):
        if name.startswith("_"):
            continue
        for text in _all_strings(getattr(S, name)):
            hit = italian_in(text)
            if hit:
                found.append((name, hit, text))
            # Il font bitmap ha solo ASCII 32-126
            assert all(32 <= ord(c) <= 126 for c in text), (name, text)
    assert not found, found


def test_italian_detector_catches_italian():
    assert italian_in("Nessuna partita salvata")
    assert italian_in("Velocità")
    assert italian_in("PRESS START") is None
    assert italian_in("Swapped with FIRE") is None


# ── App e giro del grafo delle scene ───────────────────────

@pytest.fixture
def user_data(monkeypatch, tmp_path):
    """Classifiche, sessioni e genoma in tmp (nessun file dell'utente)."""
    from src import human_recorder, neat_trainer, save, scores
    monkeypatch.setattr(save, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(scores, "SCORES_FILE", str(tmp_path / "scores.json"))
    monkeypatch.setattr(scores, "SCORES_V1_BACKUP", str(tmp_path / "scores_v1.json"))
    monkeypatch.setattr(human_recorder, "SESSIONS_DIR", str(tmp_path / "human_sessions"))
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_PATH", str(tmp_path / "best_genome.pkl"))
    monkeypatch.setattr(neat_trainer, "BEST_GENOME_META_PATH", str(tmp_path / "meta.json"))
    return tmp_path


@pytest.fixture
def app(user_data):
    from src.scenes import tour
    a = tour.make_headless_app(str(user_data), redirect=False)
    yield a
    pygame.display.set_mode((1, 1))


@pytest.fixture
def drawn_text(monkeypatch):
    """Tutti i testi disegnati col font bitmap durante il test."""
    from src.gfx.bitmap_font import BitmapFont
    texts = []
    real = BitmapFont.render_to

    def spy(self, target, pos, text, *a, **k):
        texts.append(text)
        return real(self, target, pos, text, *a, **k)
    monkeypatch.setattr(BitmapFont, "render_to", spy)
    return texts


EXPECTED_SCENES = {
    "TitleScene", "AttractScene", "ConfirmScene", "MainMenuScene", "LeaderboardsScene",
    "HowToPlayScene", "CreditsScene", "OptionsScene", "AiLabScene", "HowItWorksScene",
    "WatchScene", "PauseScene", "EndlessSetupScene", "GameScene", "ResultsScene",
    "NameEntryScene", "LeaderboardScene",
    # campagna (M6)
    "CampaignSelectScene", "StageIntroScene", "CampaignGameScene", "StageClearScene",
    "ContinueScene", "VictoryScene",
}


def test_scene_graph_tour_and_no_italian_on_screen(app, drawn_text):
    from src.scenes import tour
    visited = set(tour.tour(app))
    assert EXPECTED_SCENES <= visited, sorted(EXPECTED_SCENES - visited)
    assert drawn_text
    bad = sorted({t for t in drawn_text if italian_in(t)})
    assert not bad, bad


def test_app_frame_uses_real_events(app):
    """Un frame dell'App legge la coda di pygame (unico event.get) e fa il flip."""
    from src.scenes.title import TitleScene
    app.scenes.reset(TitleScene(app))
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, unicode="\r"))
    app.frame(16)
    assert type(app.scenes.top).__name__ == "MainMenuScene"
    pygame.event.post(pygame.event.Event(pygame.QUIT))
    app.frame(16)
    assert not app.running


def test_escape_in_game_opens_pause_without_closing_it(app):
    from src import input as inp
    from src.scenes.gameplay import GameScene
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(MainMenuScene(app))
    app.scenes.push(GameScene(app, seed=4, record=False))
    for _ in range(10):
        app.tick(16.7)
    game = app.scenes.top.game
    tick = game.world.tick
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="\x1b"))
    app.frame(16)
    assert type(app.scenes.top).__name__ == "PauseScene"
    assert game.paused
    for _ in range(20):
        app.tick(16.7)
    assert game.world.tick == tick, "il mondo avanza in pausa"
    # Esc dalla pausa riprende (PAUSE + UI_BACK: un solo pop)
    app.dispatch((inp.PAUSE, inp.UI_BACK))
    assert type(app.scenes.top).__name__ == "GameScene" and not game.paused


def test_pad_bomb_does_not_pause_and_pause_drops_pulses(app):
    """B del gamepad (BOMB + UI_BACK) in partita lancia la bomba senza aprire
    la pausa; missile e bomba premuti in pausa non scattano alla ripresa."""
    from src import input as inp
    from src.scenes.gameplay import GameScene
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(MainMenuScene(app))
    scene = app.scenes.push(GameScene(app, seed=4, record=False))
    for _ in range(5):
        app.tick(16.7)
    b = pygame.event.Event(pygame.CONTROLLERBUTTONDOWN,
                           button=getattr(pygame, "CONTROLLER_BUTTON_B", 1), instance_id=0)
    acts = app.input.translate(b)
    assert inp.BOMB in acts and inp.UI_BACK in acts
    app.dispatch(acts)
    assert app.scenes.top is scene and not scene.game.paused
    scene.open_pause()
    app.dispatch(app.input.translate(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m, unicode="m")))
    app.dispatch(app.input.translate(b))          # B chiude la pausa
    assert app.scenes.top is scene and not scene.game.paused
    acts = app.input.game_actions(consume=False)
    assert not acts["missile"] and not acts["bomb"]


def test_coop_option_disabled_without_genome(app):
    from src.scenes.endless import EndlessSetupScene
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(MainMenuScene(app))
    scene = app.scenes.push(EndlessSetupScene(app))
    assert not scene.coop_ok
    players = scene.form.items[0]
    assert players.options[1][2] is False and players.options[1][3]
    from src import input as inp
    scene.form.focus = 0
    app.dispatch(inp.UI_RIGHT)
    assert app.settings.get("endless", "players") == "solo"
    assert app.toasts.items


def test_name_entry_arcade_selector_and_highlight(app):
    from src import input as inp
    from src import scores
    from src.scenes.menu import MainMenuScene
    from src.scenes.results import NameEntryScene, NAME_SLOTS
    app.scenes.reset(MainMenuScene(app))
    summary = {"score": 1234, "table": "endless:normal:solo", "level": 3, "seconds": 61,
               "kills": 10, "accuracy": 0.5, "lives_lost": 3, "hi_score": 0}
    scene = app.scenes.push(NameEntryScene(app, summary))
    assert scene.cursor == 0 and app.input.text_mode
    # Gamepad: su/giu' cambiano la lettera, conferma avanza
    app.dispatch(inp.UI_UP)          # ' ' -> 'A'
    app.dispatch(inp.UI_UP)          # 'B'
    app.dispatch(inp.UI_CONFIRM)
    app.dispatch(inp.UI_DOWN)        # ' ' -> '.'
    app.dispatch(inp.UI_BACK)        # cancella
    assert scene.name == "B"
    # Tastiera: si scrive
    for ch in "ob":
        app.dispatch(inp.UIEvent(inp.TEXT, ch))
    assert scene.name == "BOB"
    for _ in range(NAME_SLOTS):
        app.dispatch(inp.UI_RIGHT)
    app.dispatch(inp.UI_CONFIRM)     # OK
    top = app.scenes.top
    assert type(top).__name__ == "LeaderboardScene" and top.highlight == 0
    assert scores.load_scores("endless:normal:solo")[0] == {"name": "BOB", "score": 1234}
    assert app.settings.get("profile", "last_name") == "BOB"
    assert not app.input.text_mode
    # Il nome successivo e' proposto
    scene2 = app.scenes.push(NameEntryScene(app, summary))
    assert scene2.name == "BOB" and scene2.cursor == NAME_SLOTS


def test_scores_qualify_and_clear(user_data):
    from src import scores
    table = "endless:hard:coop"
    assert not scores.qualifies(0, table)
    assert scores.qualifies(5, table)
    for i in range(scores.MAX_SCORES):
        scores.save_score(f"P{i}", 100 + i, table)
    assert not scores.qualifies(100, table) and scores.qualifies(101, table)
    assert scores.count_scores() == scores.MAX_SCORES
    assert scores.clear_scores()
    assert scores.count_scores() == 0 and scores.load_scores(table) == []


# ── impostazioni ───────────────────────────────────────────

def test_settings_defaults_validation_and_atomic_save(tmp_path):
    from src.user_settings import Settings, DEFAULTS, SETTINGS_VERSION
    path = tmp_path / "settings.json"
    s = Settings.load(str(path))
    assert s.data["audio"] == DEFAULTS["audio"]
    raw = {"version": SETTINGS_VERSION,
           "audio": {"master": 3, "music": "loud", "sfx": 0.25},
           "video": {"scale": 9, "bloom": 0, "vsync": False},
           "endless": {"difficulty": "nightmare", "players": "coop"},
           "profile": {"last_name": "ABCDEFGHIJKLMNOP"},
           "unknown": {"x": 1}}
    path.write_text(json.dumps(raw), encoding="utf-8")
    s = Settings.load(str(path))
    assert s.get("audio", "master") == 1.0          # limitato a 0..1
    assert s.get("audio", "music") == DEFAULTS["audio"]["music"]
    assert s.get("audio", "sfx") == 0.25
    assert s.get("video", "scale") == 0 and s.get("video", "bloom") is True
    assert s.get("video", "vsync") is False
    assert s.get("endless", "difficulty") == "normal"
    assert s.get("endless", "players") == "coop"
    assert len(s.get("profile", "last_name")) == 10
    assert "unknown" not in s.data
    s.set("audio", "master", 0.5)
    assert s.save()
    assert not (tmp_path / "settings.json.tmp").exists()
    again = Settings.load(str(path))
    assert again.get("audio", "master") == 0.5
    # Un'altra versione dello schema: default
    path.write_text(json.dumps(dict(raw, version=99)), encoding="utf-8")
    assert Settings.load(str(path)).data == DEFAULTS


def test_settings_corrupted_file_backed_up(tmp_path):
    from src.user_settings import Settings
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    s = Settings.load(str(path))
    assert s.get("video", "bloom") is True
    assert s.save()
    assert (tmp_path / "settings.json.bak").read_text(encoding="utf-8") == "{not json"
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 1


def test_settings_applied_to_audio_and_input(app):
    from src import input as inp
    app.settings.set("audio", "music", 0.3)
    app.settings.data["controls"] = {"keys": {inp.FIRE: [pygame.K_j]}, "pad": {inp.BOMB: ["y"]}}
    app.apply_settings()
    assert app.audio.bus["music"] == pytest.approx(0.3)
    assert app.input.keys[inp.FIRE] == (pygame.K_j,)
    assert app.input.pad[inp.BOMB] == ("y",)
    view = app.world_view()
    app.settings.set("video", "screen_shake", False)
    app.settings.set("video", "bloom", False)
    app.world_view()
    assert view.fx.shake_enabled is False and view.bloom is False


# ── input rimappabile ──────────────────────────────────────

def test_rebind_swaps_conflicts_and_refuses_reserved():
    from src import input as inp
    im = inp.InputManager(key_state=lambda: {}, gamepad=False)
    # Assegnare a FIRE il tasto primario del missile scambia i due tasti
    result, other = im.rebind_key(inp.FIRE, pygame.K_m)
    assert (result, other) == ("swapped", inp.MISSILE)
    assert im.keys[inp.FIRE][0] == pygame.K_m
    assert im.keys[inp.MISSILE][0] == pygame.K_SPACE
    acts = im.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m, unicode="m"))
    assert inp.FIRE in acts and inp.MISSILE not in acts
    # Tasti dei menu riservati
    assert im.rebind_key(inp.BOMB, pygame.K_RETURN)[0] == "reserved"
    assert im.rebind_key(inp.PAUSE, pygame.K_ESCAPE)[0] == "reserved"
    # Anti-lockout: Esc mette sempre in pausa anche con PAUSE rimappata
    im.rebind_key(inp.PAUSE, pygame.K_q)
    acts = im.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode=""))
    assert inp.PAUSE in acts and inp.UI_BACK in acts
    # Un tasto alternativo preso da un'altra azione lascia quella col primario
    im.rebind_key(inp.BOMB, pygame.K_w)
    assert pygame.K_w not in im.keys[inp.MOVE_UP] and im.keys[inp.MOVE_UP] == (pygame.K_UP,)
    # Serializzazione e ripristino tollerante
    data = im.bindings()
    im2 = inp.InputManager(key_state=lambda: {}, gamepad=False)
    data["keys"][inp.MOVE_LEFT] = ["x", None, pygame.K_RETURN]   # tutto invalido
    im2.load_bindings(data)
    assert im2.keys[inp.BOMB][0] == pygame.K_w
    assert im2.keys[inp.MOVE_LEFT] == inp.DEFAULT_KEYS[inp.MOVE_LEFT]
    im2.reset_bindings()
    assert im2.keys == {a: tuple(k) for a, k in inp.DEFAULT_KEYS.items()}


def test_pad_rebind_and_capture_events():
    from src import input as inp
    im = inp.InputManager(key_state=lambda: {}, gamepad=False)
    result, other = im.rebind_pad(inp.FIRE, "x")
    assert (result, other) == ("swapped", inp.MISSILE)
    assert im.pad[inp.FIRE][0] == "x" and "a" in im.pad[inp.MISSILE]
    assert im.rebind_pad(inp.FIRE, "start")[0] == "reserved"
    btn = getattr(pygame, "CONTROLLERBUTTONDOWN", None)
    if btn is not None:
        acts = im.handle_event(pygame.event.Event(btn, button=inp._CB["x"], instance_id=0))
        assert im.last_device == "pad" and im.glyph(inp.FIRE) == "X"
        im.capture = "pad"
        out = im.translate(pygame.event.Event(btn, button=inp._CB["y"], instance_id=0))
        assert out == (inp.UIEvent(inp.CAPTURED, ("pad", "y")),)
    im.capture = "key"
    out = im.translate(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k, unicode="k"))
    assert out == (inp.UIEvent(inp.CAPTURED, ("key", pygame.K_k)),)
    out = im.translate(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode=""))
    assert out == (inp.UIEvent(inp.CAPTURE_CANCEL, None),)
    im.capture = None
    # Modalita' testo: le lettere non navigano, le frecce si'
    im.text_mode = True
    out = im.translate(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_w, unicode="w"))
    assert out == (inp.UIEvent(inp.TEXT, "w"),)
    assert inp.UI_UP in im.translate(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode=""))
    # Mouse
    out = im.translate(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(10, 20), button=1))
    assert out == (inp.UIEvent(inp.CLICK, (10, 20)),)


# ── widget ─────────────────────────────────────────────────

def test_form_focus_skips_labels_and_mouse_hover_click():
    from src import input as inp
    from src.ui.widgets import Button, Form, Label
    hits = []
    form = Form([Label("x"), Button("A", "a"), Button("B", "b", enabled=False, reason="why"),
                 Button("C", "c")], pygame.Rect(0, 0, 200, 64))
    assert form.focused.key == "a"
    form.handle(inp.UI_UP)
    assert form.focused.key == "c"                    # il Label si salta
    assert form.handle(inp.UI_DOWN) and form.focused.key == "a"
    form.handle(inp.UI_DOWN)
    assert form.handle(inp.UI_CONFIRM) == ("blocked", "why")
    r = form.items[3].rect
    form.handle(inp.UIEvent(inp.POINT, r.center))
    assert form.focused.key == "c"
    hits.append(form.handle(inp.UIEvent(inp.CLICK, r.center)))
    assert hits == [("activate", "c")]


def test_slider_toggle_choice_values():
    from src import input as inp
    from src.ui.widgets import Choice, Slider, Toggle
    box = {"v": 0.5, "t": False, "c": "a"}
    sl = Slider("S", "s", lambda: box["v"], lambda v: box.__setitem__("v", v))
    sl.handle(inp.UI_RIGHT)
    assert box["v"] == pytest.approx(0.6)
    for _ in range(10):
        sl.handle(inp.UI_RIGHT)
    assert box["v"] == 1.0
    tg = Toggle("T", "t", lambda: box["t"], lambda v: box.__setitem__("t", v))
    tg.handle(inp.UI_CONFIRM)
    assert box["t"] is True
    ch = Choice("C", "c", [("a", "A"), ("b", "B", False, "nope"), ("c", "C")],
                lambda: box["c"], lambda v: box.__setitem__("c", v))
    assert ch.handle(inp.UI_RIGHT) == ("blocked", "nope")
    assert box["c"] == "a"
    ch.handle(inp.UI_LEFT)
    assert box["c"] == "c"


# ── HUD ────────────────────────────────────────────────────

def test_hud_state_adapter_reads_world_with_fallbacks():
    from src.sim.world import World
    from src.ui.hud import hud_state, draw_hud, UPGRADE_KEYS
    world = World(n_ships=2, seed=5, listen=True)
    for _ in range(300):
        world.step(({'shoot': True}, {'shoot': True}))
    st = hud_state(world, hi_score=99999, recording=True, missile_glyph="X")
    assert st.score == world.score and st.hi_score == 99999
    assert st.lives == world.ships[0].player.lives
    assert st.rank == st.level == world.level_manager.level   # ripiego: rank = livello
    assert st.boss is None                                     # nessun boss fino a M6
    assert st.ally is not None and st.ally.lives == world.ships[1].player.lives
    assert [k for k, _ in st.upgrades] == list(UPGRADE_KEYS)
    assert st.progress is None or 0.0 <= st.progress <= 1.0
    surf = pygame.Surface((640, 360))
    draw_hud(surf, st)
    # l'HUD non scrive nel World
    before = (world.tick, world.score)
    draw_hud(surf, hud_state(world))
    assert (world.tick, world.score) == before


def test_view_draw_hud_delegates_to_ui_hud():
    from src.gfx.view import WorldView
    from src.sim.world import World
    view = WorldView(background=False)
    world = World(n_ships=1, seed=1, listen=True)
    surf = pygame.Surface((640, 360))
    surf.fill((0, 0, 0))
    view.draw_hud(surf, world, 500)
    black = pygame.mask.from_threshold(surf, (0, 0, 0), (1, 1, 1, 255)).count()
    assert black < 640 * 360


# ── training: I/O iniettato ────────────────────────────────

class _FakeUI:
    def __init__(self, commands=()):
        self.commands = set(commands)
        self.presented = []

    def poll(self):
        return self.commands

    def present(self, vm):
        self.presented.append(vm)


def test_trainer_ui_poll_and_view_models(app):
    from src import neat_trainer
    from src.scenes import training
    trainer = neat_trainer.NeatTrainer(ui=_FakeUI({"stop"}))
    with pytest.raises(neat_trainer._TrainingInterrupted):
        trainer._poll_interrupt()
    vm = trainer._stats_view_model()
    assert vm["kind"] == "stats" and vm["record"] is None and vm["chart"] == []
    training.draw_stats(app.logical, vm, app)
    trainer.ui = _FakeUI()
    trainer._present_stats()
    assert trainer.ui.presented[0]["kind"] == "stats"
    # Senza ui il trainer non disegna e non legge eventi
    assert neat_trainer.NeatTrainer()._poll_interrupt() is None


def test_trainer_visual_eval_presents_game_frames(app):
    """Training visuale: _eval_single gioca con la ui (frame 'game') e la
    fitness e' la stessa del worker headless."""
    import neat
    from src import neat_trainer
    from src.scenes import training
    config = neat.Config(neat.DefaultGenome, neat.DefaultReproduction,
                         neat.DefaultSpeciesSet, neat.DefaultStagnation,
                         neat_trainer.CONFIG_PATH)
    genome = next(iter(neat.Population(config).population.values()))
    ui = _FakeUI()
    trainer = neat_trainer.NeatTrainer(ui=ui)
    fit_ui, _ = trainer._eval_single(genome, config, 1, 1, render=True, seeds=[7],
                                     max_frames=240)
    trainer.ui = None
    fit_plain, _ = trainer._eval_single(genome, config, 1, 1, render=False, seeds=[7],
                                        max_frames=240)
    assert fit_ui == fit_plain
    games = [vm for vm in ui.presented if vm["kind"] == "game"]
    assert games and games[0]["episodes"] == 1
    training.draw_game(app.logical, games[-1], app)
    training.draw_validation(app.logical, {"generation": 1, "phase": "conferma", "done": 3,
                                           "total": 40, "record": None}, app)


def test_training_scene_runs_trainer_and_returns(app):
    from src.scenes.ai_lab import AiLabScene
    from src.scenes.menu import MainMenuScene
    from src.scenes.training import TrainingScene
    calls = []

    class FakeTrainer:
        def __init__(self, ui):
            self.ui = ui

        def train(self, headless):
            calls.append(headless)
            self.ui.present({"kind": "validation", "generation": 1, "phase": "validazione",
                             "done": 1, "total": 10, "record": None})
            assert "stop" not in self.ui.poll()

    app.scenes.reset(MainMenuScene(app))
    app.scenes.push(AiLabScene(app))
    app.scenes.push(TrainingScene(app, headless=True, trainer_factory=FakeTrainer))
    app.tick(16)
    assert calls == [True]
    assert type(app.scenes.top).__name__ == "AiLabScene"
