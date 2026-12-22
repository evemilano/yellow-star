"""Curva di difficolta' della campagna, misurata stage per stage.

Una politica a soglie (src/ai/controller.py) gioca ogni stage su piu' seed
con vite sempre piene, senza perdere livelli dell'arma: contano i colpi presi
nelle ondate e contro il boss, i nemici presenti in media sullo schermo, la
durata del boss e il livello dell'arma a fine stage. I colpi presi non sono
quelli di una persona, ma dicono se gli stage crescono. Il bot non insegue il
punto debole: la durata del boss e' indicativa.

    venv/Scripts/python.exe tools/campaign_report.py [seed per stage]
"""

import os
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"

FULL_LIVES = 4


def play(job):
    stage, seed = job
    from settings import FPS
    from src.ai.controller import threshold_policy
    from src.sim.stage_director import Loadout
    from src.sim.world import World
    world = World(seed=seed, mode="campaign", stage=stage, listen=False,
                  loadout=Loadout.for_stage(stage))
    p = world.ships[0].player
    levels = p.upgrades.levels
    waves = boss = enemies = shots = steps = boss_ticks = 0
    for _ in range(FPS * 420):
        p.lives = FULL_LIVES
        shield, weapon = p.shield_hp, levels["weapon"]
        world.step([threshold_policy(world.observation(0))])
        hit = p.lives < FULL_LIVES or p.shield_hp < shield
        levels["weapon"] = max(weapon, levels["weapon"])
        if world.boss is not None:
            boss += hit
            boss_ticks += 1
        else:
            waves += hit
            steps += 1
            enemies += len(world.enemies)
            shots += len(world.enemy_bullets)
        if world.cleared:
            break
    escaped = sum(r != "killed" for _k, r in world.director.bosses)
    return (stage, waves, boss, enemies / max(1, steps), shots / max(1, steps),
            boss_ticks / FPS, levels["weapon"], escaped)


def main():
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    jobs = [(s, k) for s in range(1, 8) for k in range(seeds)]
    with ProcessPoolExecutor(min(8, max(1, (os.cpu_count() or 2) - 2))) as pool:
        rows = list(pool.map(play, jobs))
    print("stage  hits waves  hits boss  enemies  bullets  boss s  weapon  escaped")
    for s in range(1, 8):
        r = [x for x in rows if x[0] == s]
        m = [sum(x[i] for x in r) / len(r) for i in range(1, 8)]
        print(f"{s:5d}  {m[0]:10.1f}  {m[1]:9.1f}  {m[2]:7.1f}  {m[3]:7.1f}  {m[4]:6.0f}"
              f"  {m[5]:6.1f}  {m[6]:7.1f}")


if __name__ == "__main__":
    main()
