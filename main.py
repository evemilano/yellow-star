import argparse
import multiprocessing
import sys


def main():
    import pygame
    from settings import SCREEN_WIDTH, SCREEN_HEIGHT, TITLE
    from src.paths import seed_user_data

    # Da eseguibile i dati scrivibili stanno in %LOCALAPPDATA%\YellowStar:
    # ci copia dashboard e genoma di partenza (da sorgente non fa niente)
    seed_user_data()

    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption(TITLE)

    from src.menu import MainMenu

    while True:
        choice = MainMenu(screen).run()

        if choice == 'quit':
            break
        elif choice == 'play':
            from src.game import Game
            Game(screen=screen, record_for_ai=True).run()
        elif choice == 'train_headless':
            from src.neat_trainer import NeatTrainer
            NeatTrainer(screen=screen).train(headless=True)
        elif choice == 'train_visual':
            from src.neat_trainer import NeatTrainer
            NeatTrainer(screen=screen).train(headless=False)
        elif choice == 'coop':
            from src.game import Game
            # Coop non registrata per l'imitation: lo score include le kill
            # dell'AI e l'alleato non esiste in GameEnv
            Game(screen=screen, coop_ai=True).run()

    pygame.quit()


def _parse_args(argv=None):
    from src.version import __version__
    parser = argparse.ArgumentParser(prog="YellowStar", description="Yellow Star")
    parser.add_argument("--version", action="version", version=f"Yellow Star {__version__}")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--selftest", action="store_true",
                       help="autodiagnosi headless (risorse, GameEnv, genoma), esito JSON")
    group.add_argument("--selftest-pool", action="store_true",
                       help="verifica che multiprocessing.Pool funzioni (anche da eseguibile)")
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
    main()
