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
    screen = display.set_mode()

    from src.input import InputManager
    from src.menu import MainMenu
    from src.sounds import get_audio

    am = get_audio()
    input_manager = InputManager()
    city = None

    while True:
        menu = MainMenu(screen, audio=am, input_manager=input_manager, city=city)
        city = menu.city  # lo sfondo del menu si costruisce una volta sola
        choice = menu.run()

        if choice == 'quit':
            break
        elif choice == 'play':
            from src.game import Game
            Game(screen=screen, record_for_ai=True, sound=am,
                 input_manager=input_manager).run()
        elif choice in ('train_headless', 'train_visual'):
            from src.neat_trainer import NeatTrainer
            am.stop_music()
            try:
                NeatTrainer(screen=screen).train(headless=(choice == 'train_headless'))
            finally:
                # Il trainer usa una finestra non scalata: si torna a 640x360
                screen = display.set_mode()
        elif choice == 'coop':
            from src.game import Game
            # Coop non registrata per l'imitation: lo score include le kill
            # dell'AI e l'alleato non esiste in GameEnv
            Game(screen=screen, coop_ai=True, sound=am,
                 input_manager=input_manager).run()

    pygame.quit()


class _PolicyInput:
    """InputManager finto per --shots: azioni dalla politica a soglie."""

    def __init__(self, game_ref, policy):
        self.game_ref = game_ref
        self.policy = policy

    def game_actions(self, consume=True):
        game = self.game_ref[0]
        return self.policy(game.world.observation(0))

    def begin_frame(self):
        pass

    def handle_event(self, event):
        return ()

    def poll_stick_navigation(self):
        return ()

    def clear_pulses(self):
        pass


def take_shots(out_dir, seed=3):
    """Screenshot reali headless: menu, gioco a 5 s e 20 s, pausa, game over.

    Il gioco e' una partita vera (Game, World, renderer, HUD) guidata dalla
    politica a soglie di src/ai/controller.py; i PNG sono a 640x360 e x2.
    Non scrive classifica ne' sessioni.
    """
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    from src import audio, display
    display.prepare()
    import pygame
    pygame.init()
    screen = display.set_mode()
    os.makedirs(out_dir, exist_ok=True)

    from src.ai.controller import threshold_policy
    from src.game import Game
    from src.menu import MainMenu

    am = audio.AudioManager(enabled=False)
    saved = []

    def save(name, surf):
        path = os.path.join(out_dir, f"{name}.png")
        pygame.image.save(surf, path)
        pygame.image.save(pygame.transform.scale_by(surf, 2), os.path.join(out_dir, f"{name}_x2.png"))
        saved.append(path)

    menu = MainMenu(screen, audio=am)
    for _ in range(90):
        menu.scroll += 0.75
    menu.draw()
    save("01_menu", menu.logical)

    ref = [None]
    game = Game(screen=screen, sound=am, input_manager=_PolicyInput(ref, threshold_policy),
                seed=seed)
    ref[0] = game

    def play_until(tick):
        while game.world.tick < tick and not game.game_over:
            game._advance()

    play_until(5 * 60)
    game._draw()
    save("02_game_5s", game.logical)
    play_until(20 * 60)
    game._draw()
    save("03_game_20s", game.logical)
    # Un'esplosione in corso, se capita entro 10 s
    end = game.world.tick + 600
    while game.world.tick < end and not game.game_over:
        game._advance()
        if game.view.explosions and game.view.tick - game.view.explosions[-1][2] == 6:
            break
    game._draw()
    save("04_game_action", game.logical)
    game.set_paused(True)
    game._draw()
    save("05_paused", game.logical)
    game.set_paused(False)
    # Game over: nave ferma, senza sparo e senza scudo, all'ultima vita
    game.input.policy = lambda obs: {'vertical': 0, 'horizontal': 0, 'shoot': False,
                                     'missile': False, 'bomb': False}
    p = game.player
    p.lives = 1
    p.shield_hp = 0
    for _ in range(60 * 600):
        if game.game_over:
            break
        game._advance()
    game.player_name = "ACE"
    for _ in range(12):  # l'esplosione della nave avanza sotto il velo
        game.view.idle_step()
    game._draw()
    save("06_game_over", game.logical)
    for path in saved:
        print(path)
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
    group.add_argument("--shots", metavar="DIR",
                       help="screenshot headless di menu, partita, pausa e game over in DIR")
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
    elif args.shots:
        sys.exit(take_shots(args.shots))
    main()
