"""Percorso del grafo delle scene con azioni sintetiche (test e --shots).

`make_headless_app(tmp)` crea un'App con driver dummy, audio nullo,
impostazioni in memoria e tutti i dati scrivibili (classifiche, sessioni,
genoma) dirottati in `tmp`: il giro non tocca i file dell'utente.

`tour(app)` visita ogni scena raggiungibile dal Title e verifica che si
possa abbandonare (indietro o la voce di uscita), comprese pausa, dialoghi,
risultati, nome e classifica; ritorna le scene visitate. Solleva
AssertionError al primo passaggio sbagliato.
"""

import os

from src import input as inp

FRAME_MS = 1000 / 60


def redirect_user_data(tmp):
    """Classifiche, sessioni, genoma, salvataggio della campagna in `tmp`
    (niente file utente)."""
    from src import human_recorder, neat_trainer, save, scores
    os.makedirs(tmp, exist_ok=True)
    save.SAVE_FILE = os.path.join(tmp, "save.json")
    scores.SCORES_FILE = os.path.join(tmp, "scores.json")
    scores.SCORES_V1_BACKUP = os.path.join(tmp, "scores_v1.json")
    human_recorder.SESSIONS_DIR = os.path.join(tmp, "human_sessions")
    neat_trainer.BEST_GENOME_PATH = os.path.join(tmp, "best_genome.pkl")
    neat_trainer.BEST_GENOME_META_PATH = os.path.join(tmp, "best_genome_meta.json")


def make_headless_app(tmp, settings=None, redirect=True):
    """App per test e screenshot (vedi docstring del modulo)."""
    import pygame
    from src import audio, display
    from src.app import App
    from src.user_settings import Settings
    if redirect:
        redirect_user_data(tmp)
    screen = pygame.display.get_surface()
    if screen is None or screen.get_size() != display.LOGICAL_SIZE:
        screen = display.set_mode()
    st = settings or Settings(path=os.path.join(tmp, "settings.json"), persist=False)
    app = App(screen=screen, settings=st, audio=audio.AudioManager(enabled=False),
              input_manager=inp.InputManager(gamepad=False))
    app.allow_browser = False
    app.threaded_backdrop = False       # biomi dei menu senza thread: deterministico
    return app


def settle(app, frames=12):
    """Qualche frame senza eventi (dissolvenze, animazioni)."""
    for _ in range(frames):
        app.tick(FRAME_MS)


def press(app, *actions, frames=2):
    app.dispatch(actions)
    settle(app, frames)


def top(app):
    return type(app.scenes.top).__name__


def expect(app, name):
    assert top(app) == name, f"attesa {name}, in cima {top(app)} ({app.scenes.history[-6:]})"


def choose(app, key, frames=2):
    """Focus sulla voce `key` del form della scena in cima e conferma."""
    form = app.scenes.top.form
    assert form.focus_key(key), f"voce {key} assente in {top(app)}"
    press(app, inp.UI_CONFIRM, frames=frames)


def drive(game, policy):
    """La nave 0 della partita guidata da una politica (obs -> azioni)."""
    from src.scenes.common import PolicyInput
    pinput = PolicyInput(policy)
    pinput.game = game
    game.input = pinput
    return pinput


def _idle(obs):
    return {'vertical': 0, 'horizontal': 0, 'shoot': False, 'missile': False, 'bomb': False}


def play_until_game_over(app, max_steps=60 * 900):
    """Partita in cima: nave ferma all'ultima vita finche' arriva il game over."""
    scene = app.scenes.top
    game = scene.game
    drive(game, _idle)
    p = game.player
    p.lives = 1
    p.shield_hp = 0
    for _ in range(max_steps):
        if game.game_over:
            break
        game._advance()
    assert game.game_over, "nessun game over"
    for _ in range(200):
        if app.scenes.top is not scene:
            break
        app.tick(FRAME_MS)


def reach_boss(game, max_steps=60 * 30):
    """Salta al boss dello stage e avanza finche' combatte (ritorna il boss)."""
    world = game.world
    world.director.skip_to_boss()
    for _ in range(max_steps):
        boss = world.boss
        if boss is not None and boss.state == "fight":
            return boss
        game._advance()
    raise AssertionError("il boss non e' entrato")


def finish_stage(app, max_steps=60 * 30):
    """Partita della campagna in cima: boss distrutto, fino alla fine stage."""
    scene = app.scenes.top
    game = scene.game
    drive(game, _idle)
    if not game.stage_cleared and game.world.director.phase not in ("clear", "done"):
        boss = reach_boss(game)
        game.player.invincible = True
        boss.defeat(game.world.ships[0])
    for _ in range(max_steps):
        if game.stage_cleared:
            break
        game.player.invincible = True
        game.player.invincible_timer = game.world.now_ms()
        game._advance()
    assert game.stage_cleared, "lo stage non finisce dopo il boss"
    for _ in range(400):
        if app.scenes.top is not scene:
            break
        app.tick(FRAME_MS)


def name_entry(app, name="ACE"):
    expect(app, "NameEntryScene")
    for ch in name:
        press(app, inp.UIEvent(inp.TEXT, ch))
    press(app, inp.PAUSE)


def unlock_all_stages():
    from src.save import CampaignSave, STAGE_COUNT
    sv = CampaignSave.load()
    sv.data["unlocked"] = STAGE_COUNT
    sv.save()


def campaign_tour(app):
    """Campagna: selezione, intro, pausa, boss, fine stage, continue (si' e
    no), risultati, classifica e, con tutti gli stage sbloccati, la vittoria."""
    choose(app, "campaign")
    expect(app, "CampaignSelectScene")
    press(app, inp.UI_UP)
    press(app, inp.UI_UP)               # difficolta'
    press(app, inp.UI_RIGHT)
    press(app, inp.UI_LEFT)
    choose(app, "stage_2")              # bloccato: resta la selezione con un toast
    expect(app, "CampaignSelectScene")
    choose(app, "stage_1")
    expect(app, "StageIntroScene")
    settle(app, 20)
    press(app, inp.UI_CONFIRM)
    expect(app, "CampaignGameScene")
    settle(app, 30)
    assert app.scenes.top.game.world.mode == "campaign"
    press(app, inp.PAUSE)
    expect(app, "PauseScene")
    press(app, inp.PAUSE)
    expect(app, "CampaignGameScene")
    finish_stage(app)
    expect(app, "StageClearScene")
    choose(app, "next")
    expect(app, "StageIntroScene")
    for _ in range(int(3000 / FRAME_MS)):   # l'intro parte da sola
        app.tick(FRAME_MS)
        if top(app) != "StageIntroScene":
            break
    expect(app, "CampaignGameScene")
    assert app.scenes.top.game.stage.number == 2
    play_until_game_over(app)
    expect(app, "ContinueScene")
    choose(app, "yes")
    expect(app, "CampaignGameScene")
    game = app.scenes.top.game
    assert not game.game_over and game.score == 0
    play_until_game_over(app)
    expect(app, "ContinueScene")
    choose(app, "no")
    expect(app, "ResultsScene")
    qualifies = app.scenes.top.qualifies
    press(app, inp.UI_CONFIRM)
    if qualifies:
        name_entry(app)
    expect(app, "LeaderboardScene")
    choose(app, "again")
    expect(app, "CampaignSelectScene")

    # Ultimo stage: boss finale, vittoria, risultati
    unlock_all_stages()
    press(app, inp.UI_BACK)
    expect(app, "MainMenuScene")
    choose(app, "campaign")
    choose(app, "stage_7")
    press(app, inp.UI_CONFIRM)
    expect(app, "CampaignGameScene")
    finish_stage(app)
    expect(app, "StageClearScene")
    choose(app, "next")
    expect(app, "VictoryScene")
    settle(app, 30)
    choose(app, "continue")
    expect(app, "ResultsScene")
    qualifies = app.scenes.top.qualifies
    press(app, inp.UI_CONFIRM)
    if qualifies:
        name_entry(app)
    expect(app, "LeaderboardScene")
    choose(app, "menu")
    expect(app, "MainMenuScene")

    # Pausa nella campagna: restart dall'ultimo checkpoint e uscita al menu
    choose(app, "campaign")
    expect(app, "CampaignSelectScene")
    choose(app, "stage_1")
    press(app, inp.UI_CONFIRM)
    expect(app, "CampaignGameScene")
    settle(app, 30)
    press(app, inp.PAUSE)
    expect(app, "PauseScene")
    choose(app, "restart")
    expect(app, "ConfirmScene")
    press(app, inp.UI_LEFT)
    press(app, inp.UI_CONFIRM)
    expect(app, "CampaignGameScene")
    assert app.scenes.top.game.world.tick < 30
    press(app, inp.PAUSE)
    choose(app, "quit")
    expect(app, "ConfirmScene")
    press(app, inp.UI_LEFT)
    press(app, inp.UI_CONFIRM)
    expect(app, "MainMenuScene")


def tour(app):
    """Giro completo del grafo delle scene (vedi docstring del modulo)."""
    from src.scenes.title import TitleScene
    app.scenes.reset(TitleScene(app))
    settle(app)
    expect(app, "TitleScene")
    # Attract mode dopo 20 s senza input; un tasto torna al Title
    for _ in range(int(20500 / FRAME_MS) + 1):
        app.tick(FRAME_MS)
        if top(app) == "AttractScene":
            break
    expect(app, "AttractScene")
    settle(app, 30)
    press(app, inp.UI_CONFIRM)
    expect(app, "TitleScene")
    press(app, inp.UI_BACK)
    expect(app, "ConfirmScene")
    press(app, inp.UI_BACK)
    expect(app, "TitleScene")
    press(app, inp.UI_CONFIRM)
    expect(app, "MainMenuScene")

    # Campagna (M6)
    campaign_tour(app)

    # Pagine semplici: entrano e tornano indietro
    for key, name in (("leaderboards", "LeaderboardsScene"), ("how_to_play", "HowToPlayScene"),
                      ("credits", "CreditsScene")):
        choose(app, key)
        expect(app, name)
        if key == "leaderboards":
            for a in (inp.UI_RIGHT, inp.UI_RIGHT, inp.UI_DOWN, inp.UI_LEFT, inp.UI_UP):
                press(app, a)
        if key == "how_to_play":
            for _ in range(len(app.scenes.top.tabs.labels)):    # tutte le pagine
                press(app, inp.UI_RIGHT)
        press(app, inp.UI_BACK)
        expect(app, "MainMenuScene")

    # Options: tutte le schede, una cattura annullata, indietro
    choose(app, "options")
    expect(app, "OptionsScene")
    opts = app.scenes.top
    for _ in range(5):
        press(app, inp.UI_DOWN)
        press(app, inp.UI_RIGHT)
        press(app, inp.UI_UP)
        press(app, inp.UI_RIGHT)
    opts.tabs.index = 2
    opts._build()
    opts.form.focus = 2
    press(app, inp.UI_CONFIRM)
    assert app.input.capture == "key", "cattura del tasto non avviata"
    press(app, inp.UIEvent(inp.CAPTURE_CANCEL, None))
    assert app.input.capture is None
    press(app, inp.UI_BACK)
    expect(app, "MainMenuScene")

    # AI Lab
    choose(app, "ai_lab")
    expect(app, "AiLabScene")
    lab = app.scenes.top
    if not lab.ok:
        choose(app, "coop")
        expect(app, "AiLabScene")
    choose(app, "train_fast")
    expect(app, "ConfirmScene")
    press(app, inp.UI_CONFIRM)          # focus di default: NO
    expect(app, "AiLabScene")
    choose(app, "train_watch")
    expect(app, "ConfirmScene")
    press(app, inp.UI_BACK)
    expect(app, "AiLabScene")
    choose(app, "dashboard")
    expect(app, "AiLabScene")
    choose(app, "how")
    expect(app, "HowItWorksScene")
    press(app, inp.UI_BACK)
    choose(app, "watch")
    expect(app, "WatchScene")
    settle(app, 30)
    press(app, inp.PAUSE)
    expect(app, "PauseScene")
    choose(app, "quit")
    expect(app, "AiLabScene")           # la demo torna a chi l'ha aperta
    press(app, inp.UI_BACK)
    expect(app, "MainMenuScene")

    # Endless: setup, partita, pausa con opzioni e regole, restart, uscita
    choose(app, "endless")
    expect(app, "EndlessSetupScene")
    press(app, inp.UI_UP)
    press(app, inp.UI_UP)
    press(app, inp.UI_RIGHT)            # difficolta'
    choose(app, "start")
    expect(app, "GameScene")
    settle(app, 60)
    assert app.scenes.top.game.world.tick > 0
    press(app, inp.PAUSE, inp.UI_BACK)  # Esc: la pausa non si richiude da sola
    expect(app, "PauseScene")
    choose(app, "options")
    expect(app, "OptionsScene")
    press(app, inp.UI_BACK)
    expect(app, "PauseScene")
    choose(app, "how_to_play")
    expect(app, "HowToPlayScene")
    press(app, inp.UI_BACK)
    choose(app, "restart")
    expect(app, "ConfirmScene")
    press(app, inp.UI_LEFT)
    press(app, inp.UI_CONFIRM)
    expect(app, "GameScene")
    assert not app.scenes.top.game.paused
    press(app, inp.PAUSE)
    press(app, inp.PAUSE)               # riprende
    expect(app, "GameScene")
    press(app, inp.PAUSE)
    choose(app, "quit")
    expect(app, "ConfirmScene")
    press(app, inp.UI_LEFT)
    press(app, inp.UI_CONFIRM)
    expect(app, "MainMenuScene")

    # Partita fino al game over: risultati, nome, classifica, di nuovo, menu
    choose(app, "endless")
    choose(app, "start")
    expect(app, "GameScene")
    game = app.scenes.top.game
    from src.ai.controller import threshold_policy
    drive(game, threshold_policy)
    for _ in range(900):
        game._advance()
    assert game.score > 0
    play_until_game_over(app)
    expect(app, "ResultsScene")
    qualifies = app.scenes.top.qualifies
    press(app, inp.UI_CONFIRM)
    if qualifies:
        expect(app, "NameEntryScene")
        for ch in "ACE":
            press(app, inp.UIEvent(inp.TEXT, ch))
        press(app, inp.PAUSE)
    expect(app, "LeaderboardScene")
    choose(app, "again")
    expect(app, "GameScene")
    press(app, inp.PAUSE)
    choose(app, "quit")
    press(app, inp.UI_LEFT)
    press(app, inp.UI_CONFIRM)
    expect(app, "MainMenuScene")

    # Quit con conferma
    choose(app, "quit")
    expect(app, "ConfirmScene")
    press(app, inp.UI_LEFT)
    press(app, inp.UI_CONFIRM)
    assert not app.running, "Quit confermato ma l'App non si ferma"
    return list(app.scenes.history)
