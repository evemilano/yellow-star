import argparse
import multiprocessing
import os
import sys


def main():
    from src import audio, display
    from src.paths import seed_user_data
    from src.scores import migrate as migrate_scores

    # Da eseguibile i dati scrivibili stanno in %LOCALAPPDATA%\YellowStar:
    # ci copia dashboard e genoma di partenza (da sorgente non fa niente)
    seed_user_data()
    # scores.json v1 (lista unica) -> schema v2 a tabelle, una volta
    migrate_scores()

    # Hint SDL (DPI per-monitor, scaling nearest) e mixer prima di pygame.init
    display.prepare()
    audio.pre_init()
    import pygame
    pygame.init()

    from src.app import App
    from src.user_settings import Settings
    settings = Settings.load()
    if settings.get("video", "vsync"):
        screen = display.set_mode()
    else:
        # Vsync spento nelle opzioni (vale dal riavvio): SCALED senza vsync
        screen = pygame.display.set_mode(display.LOGICAL_SIZE, pygame.SCALED)
        from settings import TITLE
        pygame.display.set_caption(TITLE)
    # Un'App sola: un ciclo, un pygame.event.get, un flip (src/app.py)
    App(screen=screen, settings=settings).run()
    pygame.quit()


# ── screenshot headless ────────────────────────────────────

_SAMPLE_SCORES = (("NOVA", 48210), ("RAZOR", 39950), ("ACE", 31400), ("VEGA", 22875),
                  ("ORBIT", 18020), ("PIXEL", 12500), ("ZED", 9960), ("LUMEN", 6040))


def _sample_genome(tmp):
    """Genoma nuovo (non allenato) compatibile e sidecar d'esempio, in `tmp`.

    Serve agli screenshot di coop e AI Lab: i PNG mostrano la disposizione,
    non un'AI allenata.
    """
    import json
    import pickle
    import neat
    from src import neat_trainer
    from src.sim.obs import OBS_VERSION
    config = neat.Config(neat.DefaultGenome, neat.DefaultReproduction,
                         neat.DefaultSpeciesSet, neat.DefaultStagnation,
                         neat_trainer.CONFIG_PATH)
    genome = next(iter(neat.Population(config).population.values()))
    genome.obs_version = OBS_VERSION
    with open(neat_trainer.BEST_GENOME_PATH, "wb") as f:
        pickle.dump(genome, f)
    meta = {"fitness_version": neat_trainer.FITNESS_VERSION, "validation_mean": 6234.5,
            "generation": 142, "saved_at": "2026-12-20T21:14:03", "genome_key": genome.key,
            "validation_stats": {"score": 7310, "frame_count": 60 * 171}}
    with open(neat_trainer.BEST_GENOME_META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f)


def _sample_training_vm():
    """View model d'esempio della schermata di TRAIN FAST (solo per il PNG)."""
    import math
    chart = []
    rec = None
    for g in range(60, 180):
        mean = 1500 + 2400 * (1 - math.exp(-(g - 60) / 45)) + 180 * math.sin(g / 3)
        val = mean * 1.6 + 120 * math.cos(g / 2)
        if rec is None or (g % 17 == 0):
            rec = max(rec or 0.0, val * 0.97)
        chart.append((g, mean, rec, val if g % 10 == 0 else None))
    return {"kind": "stats", "method": "ppo", "headless": True, "generation": 180, "session_seconds": 5025,
            "gens_per_min": 1.4, "phase": "partite", "done": 38, "total": 56,
            "record": 6234.5, "record_delta": ("improved", 412.0), "confirmation_seeds": 200,
            "record_stats": {"score": 7310, "surv": 171, "level": 9.4, "kills": 212.5,
                             "lives_lost": 2.1},
            "pop_mean": 3720.0, "trend": (3.1, 8.0), "trend_wait": 0,
            "games": 10080, "check": {"last": {"gain": 412.0, "estimate": 6234.5, "won": True},
                                      "next": 10},
            "chart": chart, "dashboard_path": "dashboard/index.html"}


def take_shots(out_dir, seed=3):
    """Screenshot reali headless di ogni scena e giro del grafo delle scene.

    L'App gira con driver dummy, audio nullo, impostazioni in memoria e dati
    scrivibili in una cartella temporanea (classifica d'esempio, genoma non
    allenato per coop e AI Lab): non scrive niente nei file dell'utente.
    I PNG sono a 640x360 e x2.
    """
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    import tempfile
    from src import display
    display.prepare()
    import pygame
    pygame.init()
    display.set_mode()
    os.makedirs(out_dir, exist_ok=True)

    from src import input as inp
    from src import scores
    from src.ai.controller import threshold_policy
    from src.scenes import tour as tr
    from src.scenes.common import PolicyInput

    saved = []
    tmp = tempfile.mkdtemp(prefix="yellowstar_shots_")
    app = tr.make_headless_app(tmp)
    for name, value in _SAMPLE_SCORES:
        scores.save_score(name, value, "endless:normal:solo")

    def save(name):
        surf = app.logical
        path = os.path.join(out_dir, f"{name}.png")
        pygame.image.save(surf, path)
        pygame.image.save(pygame.transform.scale_by(surf, 2),
                          os.path.join(out_dir, f"{name}_x2.png"))
        saved.append(path)

    def shot(name, frames=14):
        tr.settle(app, frames)
        save(name)

    from src.scenes.title import TitleScene
    # Attract mode del Title (politica a soglie: ancora nessun genoma)
    app.scenes.reset(TitleScene(app))
    for _ in range(int(20500 / tr.FRAME_MS) + 600):
        app.tick(tr.FRAME_MS)
    save("25_attract")
    app.scenes.reset(TitleScene(app))
    shot("01_title", 20)
    tr.press(app, inp.UI_CONFIRM)
    shot("02_menu")
    tr.press(app, inp.UI_BACK)
    shot("03_confirm_quit")
    tr.press(app, inp.UI_BACK)
    tr.choose(app, "endless")
    shot("04_endless_setup")

    # Partita vera guidata dalla politica a soglie (registrazione attiva: REC)
    tr.choose(app, "start")
    scene = app.scenes.top
    game = scene.game
    pinput = PolicyInput(threshold_policy, glyph_source=app.input)
    pinput.game = game
    game.input = pinput
    while game.world.tick < 20 * 60 and not game.game_over:
        game._advance()
    shot("05_gameplay")
    end = game.world.tick + 900
    while game.world.tick < end and not game.game_over:
        game._advance()
        if game.powerup_msg_timer > 1.0 and game.view.explosions:
            break
    shot("06_gameplay_action", 4)
    tr.press(app, inp.PAUSE)
    shot("07_pause")
    tr.choose(app, "options")
    shot("08_pause_options")
    tr.press(app, inp.UI_BACK)
    tr.press(app, inp.UI_BACK)

    # Ultima vita (vignetta), poi game over -> risultati -> nome -> classifica
    game.player.lives = 1
    for _ in range(30):
        game._advance()
    shot("09_last_life")
    tr.play_until_game_over(app)
    shot("10_results", 70)      # a conteggio del punteggio finito
    tr.press(app, inp.UI_CONFIRM)
    if tr.top(app) == "NameEntryScene":
        for ch in "ACE":
            tr.press(app, inp.UIEvent(inp.TEXT, ch))
        shot("11_name_entry")
        tr.press(app, inp.PAUSE)
    shot("12_leaderboard")
    tr.choose(app, "menu")

    tr.choose(app, "leaderboards")
    shot("13_leaderboards")
    tr.press(app, inp.UI_BACK)
    from src.scenes.options import OptionsScene, TABS
    for i, tab in enumerate(TABS):
        app.scenes.push(OptionsScene(app, tab=i))
        app.scenes.top.form.move(1)
        shot(f"14_options_{i + 1}_{tab}")
        tr.press(app, inp.UI_BACK)
    tr.choose(app, "how_to_play")
    shot("15_how_to_play")
    for i in range(2, len(app.scenes.top.tabs.labels) + 1):
        tr.press(app, inp.UI_RIGHT)
        shot(f"15_how_to_play_{i}")
    tr.press(app, inp.UI_BACK)
    tr.choose(app, "credits")
    shot("16_credits")
    tr.press(app, inp.UI_BACK)

    # Campagna: selezione, intro, stage, avviso e boss con la barra, fine
    # stage, continue, risultati e vittoria (politica a soglie, vite ricaricate)
    def drive_policy(game):
        pin = PolicyInput(threshold_policy, glyph_source=app.input)
        pin.game = game
        game.input = pin

    def advance(game, ticks):
        for _ in range(ticks):
            if game.game_over or game.stage_cleared:
                break
            game.player.lives = max(game.player.lives, 2)
            game._advance()

    tr.choose(app, "campaign")
    shot("26_campaign_select")
    tr.choose(app, "stage_1")
    shot("27_stage_intro", 70)
    tr.press(app, inp.UI_CONFIRM)
    game = app.scenes.top.game
    drive_policy(game)
    advance(game, 40 * 60)
    shot("28_campaign_stage", 12)
    game.world.director.skip_to_boss()
    advance(game, 70)
    shot("29_boss_warning", 12)
    advance(game, 25 * 60)
    shot("30_boss_fight", 12)
    tr.finish_stage(app)
    shot("31_stage_clear")
    tr.choose(app, "next")
    tr.press(app, inp.UI_CONFIRM)
    tr.play_until_game_over(app)
    shot("32_continue", 30)
    tr.choose(app, "no")
    shot("33_campaign_results", 70)
    tr.press(app, inp.UI_CONFIRM)
    if tr.top(app) == "NameEntryScene":
        tr.name_entry(app)
    tr.choose(app, "menu")
    tr.unlock_all_stages()
    tr.choose(app, "campaign")
    tr.choose(app, "stage_7")
    tr.press(app, inp.UI_CONFIRM)
    game = app.scenes.top.game
    drive_policy(game)
    game.world.director.skip_to_boss()
    advance(game, 30 * 60)
    shot("34_final_boss", 12)
    tr.finish_stage(app)
    tr.choose(app, "next")
    shot("35_victory", 240)
    tr.choose(app, "continue")
    tr.press(app, inp.UI_CONFIRM)
    if tr.top(app) == "NameEntryScene":
        tr.name_entry(app)
    tr.choose(app, "menu")
    tr.choose(app, "ai_lab")
    shot("17_ai_lab_no_genome")
    tr.press(app, inp.UI_BACK)
    _sample_genome(tmp)
    tr.choose(app, "ai_lab")
    shot("17_ai_lab")
    tr.choose(app, "how")
    shot("18_how_it_works")
    tr.press(app, inp.UI_BACK)
    tr.choose(app, "train_fast")
    shot("19_train_confirm")
    tr.press(app, inp.UI_BACK)

    # Coop con il genoma d'esempio (pannello AI dell'HUD)
    tr.choose(app, "coop")
    game = app.scenes.top.game
    pinput = PolicyInput(threshold_policy, glyph_source=app.input)
    pinput.game = game
    game.input = pinput
    while game.world.tick < 12 * 60 and not game.game_over:
        game._advance()
    shot("20_gameplay_coop")
    game.ai_dead_msg_timer = 2.0
    game.ai_ship.eliminated = True
    shot("21_gameplay_ally_down", 4)
    tr.press(app, inp.PAUSE)
    tr.choose(app, "quit")
    tr.press(app, inp.UI_LEFT)
    tr.press(app, inp.UI_CONFIRM)

    # Schermate del training (view model d'esempio, senza training)
    from src.game_env import GameEnv
    from src.scenes import training
    training.draw_stats(app.logical, _sample_training_vm(), app)
    save("22_training_stats")
    env = GameEnv(render=True, screen=None)
    env.reset(seed=seed)
    for _ in range(900):
        env.step(threshold_policy(env.get_observation()), draw=False)
    training.draw_game(app.logical, {"env": env, "generation": 181, "genome": 37, "total": 200,
                                     "episode": 2, "episodes": 4, "frame": 900,
                                     "record": 6234.5, "sessions": 3}, app)
    save("23_training_watch")
    training.draw_validation(app.logical, {"generation": 181, "phase": "conferma", "done": 17,
                                           "total": 200, "record": 6234.5}, app)
    save("24_training_validation")
    env.close()

    # Giro del grafo delle scene (stesso del test)
    visited = tr.tour(tr.make_headless_app(os.path.join(tmp, "tour")))
    for path in saved:
        print(path)
    print(f"tour ok: {len(set(visited))} scene visitate")
    pygame.quit()
    return 0


def _parse_args(argv=None):
    from src.version import __version__
    parser = argparse.ArgumentParser(prog="YellowStar", description="Yellow Star")
    parser.add_argument("--version", action="version", version=f"Yellow Star {__version__}")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--selftest", action="store_true",
                       help="autodiagnosi headless (risorse, GameEnv, genoma), esito JSON")
    group.add_argument("--selftest-pool", action="store_true",
                       help="verifica che multiprocessing.Pool funzioni (anche da eseguibile)")
    group.add_argument("--selftest-train", action="store_true",
                       help="un'iterazione minima di TRAIN FAST in una cartella temporanea")
    group.add_argument("--shots", metavar="DIR",
                       help="screenshot headless di ogni scena in DIR e giro del grafo delle scene")
    return parser.parse_args(argv)


if __name__ == "__main__":
    # Prima istruzione: nei processi figli del Pool di un eseguibile
    # PyInstaller esegue il task ed esce qui
    multiprocessing.freeze_support()
    args = _parse_args()
    if args.selftest:
        from src.selftest import run_selftest
        sys.exit(run_selftest())
    elif args.selftest_pool:
        from src.selftest import run_selftest_pool
        sys.exit(run_selftest_pool())
    elif args.selftest_train:
        from src.selftest import run_selftest_train
        sys.exit(run_selftest_train())
    elif args.shots:
        sys.exit(take_shots(args.shots))
    main()
