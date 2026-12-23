"""GIF e immagini del README (docs/media/), registrate dal gioco vero.

L'App gira headless con i dati dirottati in una cartella temporanea; la nave
e' guidata dal pilota allenato in Endless e dalla politica a soglie nella
campagna. Serve Pillow (requirements-dev.txt).

    venv/Scripts/python.exe tools/capture.py [nome ...]
"""

import os
import sys
import tempfile

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools._headless import ROOT  # noqa: E402

MEDIA = os.path.join(ROOT, "docs", "media")
EVERY = 4            # un frame ogni 4 passi: 15 fps
COLORS = 256


def _frame(app):
    import pygame
    from PIL import Image
    surf = app.logical
    return Image.frombytes("RGB", surf.get_size(), pygame.image.tobytes(surf, "RGB"))


def record(app, seconds, keep=None):
    """Fa girare l'App per `seconds` e ritorna i frame; `keep(game)` a ogni passo."""
    from src.scenes import tour as tr
    frames = []
    for i in range(int(seconds * 60)):
        if keep is not None:
            keep(app.scenes.top.game)
        app.tick(tr.FRAME_MS)
        if i % EVERY == 0:
            frames.append(_frame(app))
    return frames


def save_gif(name, frames):
    # palette unica per tutta la GIF: niente sfarfallio e delta piu' piccoli
    from PIL import Image
    sheet = Image.new("RGB", (640, 360 * 6))
    for k in range(6):
        sheet.paste(frames[k * (len(frames) - 1) // 5], (0, 360 * k))
    # octree: tiene i colori vivi ma rari (HUD, scafi) che il median cut perde
    pal = sheet.quantize(COLORS, method=Image.Quantize.FASTOCTREE)
    out = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    path = os.path.join(MEDIA, name + ".gif")
    out[0].save(path, save_all=True, append_images=out[1:], loop=0, optimize=True,
                duration=round(1000 * EVERY / 60))
    print(f"{path}: {len(out)} frame, {os.path.getsize(path) / 1e6:.1f} MB")


def _full_lives(game):
    game.player.lives = max(game.player.lives, 3)


def _trained_policy():
    """Il pilota allenato distribuito col gioco."""
    import pickle
    import neat
    from src.ai.controller import NetworkController
    from src.neat_trainer import CONFIG_PATH, compile_network
    config = neat.Config(neat.DefaultGenome, neat.DefaultReproduction,
                         neat.DefaultSpeciesSet, neat.DefaultStagnation, CONFIG_PATH)
    with open(os.path.join(ROOT, "ai", "best_genome.pkl"), "rb") as f:
        genome = pickle.load(f)
    return NetworkController(compile_network(genome, config))


def endless(app):
    """Il pilota allenato dopo due minuti di Endless."""
    from src.scenes import tour as tr
    from src.scenes.gameplay import GameScene
    from src.scenes.title import TitleScene
    app.scenes.reset(TitleScene(app))
    app.scenes.push(GameScene(app, record=False))
    game = app.scenes.top.game
    tr.drive(game, _trained_policy())._glyphs = app.input
    for _ in range(125 * 60):
        _full_lives(game)
        game._advance()
    tr.settle(app, 30)
    save_gif("endless", record(app, 6, _full_lives))


def _campaign(app, stage, boss_seconds=None, seconds=6):
    from src.ai.controller import threshold_policy
    from src.scenes import tour as tr
    from src.scenes.title import TitleScene
    from src.scenes.menu import MainMenuScene
    app.scenes.reset(TitleScene(app))
    app.scenes.push(MainMenuScene(app))
    tr.unlock_all_stages()
    tr.choose(app, "campaign")
    tr.choose(app, f"stage_{stage}")
    from src import input as inp
    tr.press(app, inp.UI_CONFIRM)
    game = app.scenes.top.game
    tr.drive(game, threshold_policy)._glyphs = app.input
    if boss_seconds is not None:
        tr.reach_boss(game)
    for _ in range(int((boss_seconds or 34) * 60)):
        _full_lives(game)
        game._advance()
    tr.settle(app, 30)
    return record(app, seconds, _full_lives)


def campaign(app):
    save_gif("campaign", _campaign(app, 5))


def boss(app):
    save_gif("boss", _campaign(app, 7, boss_seconds=12))


def title(app):
    from src.scenes import tour as tr
    from src.scenes.title import TitleScene
    app.scenes.reset(TitleScene(app))
    tr.settle(app, 20)
    path = os.path.join(MEDIA, "title.png")
    from PIL import Image
    _frame(app).resize((1280, 720), Image.Resampling.NEAREST).quantize(128).save(path, optimize=True)
    print(path)


SHOTS = {"title": title, "endless": endless, "campaign": campaign, "boss": boss}


def main():
    os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
    from src import display
    display.prepare()
    import pygame
    pygame.init()
    from src.scenes import tour as tr
    os.makedirs(MEDIA, exist_ok=True)
    names = sys.argv[1:] or list(SHOTS)
    with tempfile.TemporaryDirectory(prefix="yellowstar_capture_") as tmp:
        for name in names:
            SHOTS[name](tr.make_headless_app(os.path.join(tmp, name)))
    pygame.quit()


if __name__ == "__main__":
    main()
