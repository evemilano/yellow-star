# Yellow Star: the AI system

How the pilot sees, acts and learns: observation, fitness, both trainers, dashboard and saved files. To just run a training, read [AI_TRAINING.md](AI_TRAINING.md).

- [Architecture Overview](#architecture-overview)
- [Neural Network I/O](#neural-network-io)
- [Fitness Function](#fitness-function)
- [Imitation Learning](#imitation-learning)
- [Imitated Network](#imitated-network)
- [Fast Training (PPO)](#fast-training-ppo)
- [NEAT Training Pipeline](#neat-training-pipeline)
- [Training Dashboard](#training-dashboard)
- [NEAT Hyperparameters](#neat-hyperparameters)
- [Anti-Stagnation Mechanisms](#anti-stagnation-mechanisms)
- [Checkpointing & Persistence](#checkpointing--persistence)

---

## Architecture Overview

Two trainers share the game environment, the fitness, the record with its confirmation suite, the dashboard and the format of the saved network (`ai/best_genome.pkl`, an ordinary NEAT genome used by co-op and demos): `PpoTrainer` (`src/ppo_trainer.py`, Train Fast) extends `NeatTrainer` (`src/neat_trainer.py`, Train Watch), shown here.

```
┌──────────────────────────────────────────────────────────┐
│                       NeatTrainer                        │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────┐   │
│  │  NEAT Config │  │  Population  │  │  Checkpoints  │   │
│  │ (neat_config │  │ (150 config, │  │ (every 10     │   │
│  │   .txt)      │  │ 200 headless)│  │  gens, last 2)│   │
│  └──────┬───────┘  └──────┬───────┘  └───────────────┘   │
│         │                 │                              │
│         ▼                 ▼                              │
│  ┌─────────────────────────────────┐                     │
│  │   Multiprocess Evaluation Pool  │                     │
│  │   (headless: cpu_count - 1      │                     │
│  │    workers; visual: serial)     │                     │
│  └──────────────┬──────────────────┘                     │
│                 │                                        │
│                 ▼                                        │
│  ┌─────────────────────────────────┐                     │
│  │          GameEnv                │                     │
│  │  ┌───────────┐  ┌────────────┐  │                     │
│  │  │ World     │  │ Observation│  │                     │
│  │  │ (ticks,   │  │ Builder    │  │                     │
│  │  │  own RNG) │  │ (40-dim)   │  │                     │
│  │  └───────────┘  └────────────┘  │                     │
│  └─────────────────────────────────┘                     │
│                                                          │
│  ┌─────────────────────────────────┐                     │
│  │      Imitation Learning         │                     │
│  │  ┌──────────────────────────┐   │                     │
│  │  │  Human Sessions (.pkl)   │   │                     │
│  │  │  Action similarity bonus │   │                     │
│  │  └──────────────────────────┘   │                     │
│  └─────────────────────────────────┘                     │
└──────────────────────────────────────────────────────────┘
```

All game rules live in one simulation core, `World` (`src/sim/world.py`, with the archetypes in `src/sim/enemies.py`, the director in `src/sim/director.py`, the formations in `src/sim/patterns.py` and the difficulty table in `src/sim/difficulty.py`), with one `Ship` per ship (`src/sim/ship.py`: player, own bullets and missiles, bomb field, missile/bomb input state and statistics counters). `World.reset(seed)` starts a game, `World.step(actions)` advances one step with one action dict per ship. Time is an integer `tick` (`now_ms()` = `tick × 1000 / FPS` is passed to the entities, no global clock), randomness comes from the private `world.rng = random.Random(seed)` (the global `random` is never read or reseeded), and cosmetic variants come from spawn counters without consuming RNG. Entities are pure rectangles with a `kind` and a `variant` (`src/dims.py` holds the fixed hitboxes): the simulation loads no images. Each step fills `world.events` with `(type, x, y, ship, data)` tuples (`shot_fired`, `enemy_hit`, `enemy_killed` with its cause, `telegraph_start`, `asteroid_hit`/`asteroid_destroyed`, `ship_hit`, `weapon_down`, `extra_life`, `shield_hit`/`shield_break`, `bomb_used`, `pickup_collected`, `level_up` (new rank), `biome_change`, `hazard_start`, `game_over`, ...); with nobody listening (`listen=False`, headless training) `emit` is a no-op. Three users share it:
- `GameEnv` (`src/game_env.py`): a thin training wrapper around a one-ship `World` (`reset(seed)` / `step(actions) -> (obs, reward, done)`; with `partner=policy` a two-ship `World` whose other ship is driven by that policy, and `seat` choosing which of the two ships `step()` drives), adding only the per-step reward, the fitness counters the `World` does not keep (wasted missiles and bombs, upgrades taken from the ally, overlap) and, with `render=True`, the same renderer as the game (`WorldView`);
- `Game` (`src/game.py`) single player: a one-ship `World` driven by `InputManager`;
- `Game` coop: a two-ship `World`, the second ship driven by the network through `NetworkController` (`src/ai/controller.py`, the only decoder of the network outputs).

Rendering, effects, audio, HUD, hit-stop and pause stay outside the core: `WorldView` (`src/gfx/view.py`) turns the entities into sprite items for `Renderer` (`src/gfx/renderer.py`: atlas sprites centred on the hitbox, emissive layer and bloom, palette placeholders for kinds without a sprite) and turns events into explosions, particles, shake and flash (with their own RNG); `GameAudio` (`src/sounds.py`) turns events into sound effects. A test checks that the state hash is identical with rendering, events, effects and bloom on or off. `tools/record_golden.py --check` replays 24 recorded episodes (`tests/golden/golden_v4.json`, rules version 4) (8 seeds × 3 policies: random, always-shoot and the hand-written threshold policy) and checks the state hash every second of game time bit for bit, so a rule change cannot slip in unnoticed; another test replays episodes in separate processes and gets the same hashes. The hash includes the observation, so a new observation layout alone also requires re-recording it (after checking that the final values do not change). `GameEnv` runs about 10,800 steps per second with the always-shoot policy (`tools/bench_sim.py`, one core of an 8-core machine, measured side by side with the code before M4, which made ~9,800): the `World` step alone went from ~16,700 to ~21,900 steps per second (+31%), while the observation costs ~30 µs per step, so most of the gain of the core is spent on the richer observation. Entities derive from `SimSprite` with `rect` as a plain attribute instead of pygame's property, groups are `SimGroup` (`bool`/`len`/iteration without temporary lists, `src/sim/sprites.py`), collisions with the ship use one `Rect.collidelist`, and the observation is built in a single pass per group with an early horizon check.

The simulation advances in fixed steps of `1000 / FPS` ms with `dt = 1.0`: each `GameEnv.step()` is one step, while `Game.run()` accumulates real time and runs one step per elapsed `1000 / FPS` ms (at most 5 per rendered frame; after a stall the excess time is dropped, so the game slows down instead of letting entities jump through each other). Entities keep a sub-pixel remainder and move their rect by `round()`, so fractional speeds (enemies, asteroids, angled enemy bullets, engine upgrades) are not truncated: effective speeds match the declared values and are identical in play and in training. Game timers (spawns, cooldowns, invincibility) use the world's ticks everywhere.

## Neural Network I/O

**40 Inputs** (observation layout version 5, `OBS_VERSION` / `OBS_SIZE` in `src/sim/obs.py`; built by `build_observation()`, shared by `GameEnv`, session replay, the Coop AI ship and the demos; positions are divided by the logical screen size 640x360, other values are scaled to 0-1, missing entities are zero-padded):

| Index | Group | Description |
|-------|-------|-------------|
| 0-11 | Player state | Position (x, y), lives / 5 (`LIVES_CAP`), shield HP / max, invincibility flag, missiles / 5 (`MISSILE_CAP`), bombs / 2, rank / 30 (the director's soft cap), shoot cooldown, weapon/engine/shield upgrade levels (/5) |
| 12-18 | Lane danger (time to impact) | Horizontal bands `LANE_HEIGHT` (20 px) high, centred on the ship (index 15) and 3 above / 3 below: `1 - t / 1.5 s` for the first enemy, asteroid or enemy bullet that will reach the ship's front edge in that band, where `t` is the gap divided by its closing speed (`IMPACT_HORIZON` = 90 steps) and the band is the one the threat will be in at that moment (its `vy` projected: aimed bullets, Divers, drifting asteroids); 1 when already overlapping; standing bodies (a holding Gunner, an aiming Charger) count with a minimum closing speed of 0.5 px/step, so they matter only when close; bands outside the screen read 1 (blocked) |
| 19-25 | Target lanes | Same bands (ship = 22): `1 - distance / 640` of the nearest enemy ahead in the band, i.e. where a straight shot would hit |
| 26-27 | Nearest enemy | Relative dx, dy |
| 28-30 | Nearest upgrade power-up | Present flag, relative dx, dy (weapon/engine/shield/bomb drops) |
| 31-32 | Nearest missile pickup | Relative dx, dy |
| 33 | `missile_value` | `hp / (hp + 5)`, with `hp` the total HP of the on-screen enemies ahead of the ship (0.5 = one missile's damage) |
| 34 | `screen_threat` | `n / (n + 15)`, with `n` = enemies + enemy bullets + asteroids on screen: what a bomb would clear |
| 35 | Telegraph | 0 if no telegraph threatens the ship, else 0.5 + 0.5 × progress of the most advanced one (1 = about to fire or charge): Gunners aiming within 24 px of the ship's centre, Chargers locked on its height |
| 36-38 | Ally ship | Present flag, relative dx, dy of the other ship still in play (0 when playing alone) |
| 39 | Ally closer | 1 if the ally is closer than this ship to the nearest upgrade power-up, i.e. the drop is the ally's |

Enemy velocities are derived from the archetype and its state (a Charger's charge, a Gunner holding or leaving, a Diver's vertical speed); an unknown kind uses its `vx`/`vy` if it has them. Version 5 added the ally ship (before it, the co-op network could not see the human: it flew on top of them and took their upgrades) and replaced the two capped scales of 33 and 34, which stayed at 1 for most of a late game. Playing alone, the threshold policy makes exactly the same moves on version 4 and version 5. Version 4 introduced the time-to-impact lanes: with distance lanes (version 3) a fast bullet far away looked like a slow asteroid nearby and an aimed bullet appeared in the lane where it was instead of where it would arrive; the same policy survived 167 s on version 3 and 253 s on version 4.

Version 1 (52 inputs: 3 nearest enemies, asteroids and bullets by distance with dx, dy, speed and size, one power-up of any kind) left "is something coming at me in my lane?" to the network: after ~800 generations the population still sat at the left edge, read a median of 6-14 inputs and collected ~1 power-up per game. A hand-written threshold policy that reads only the version 2 vector scores 8427 points and survives 171 s on average (24 fresh seeds, 12 power-ups per game), against 3482 points and 60 s for the best version 1 genome. Genomes, checkpoints and human sessions carry the observation version (`genome.obs_version`, the checkpoint config's `obs_version`, the session's `obs_version`): those of another version are ignored by the trainer and refused by Coop mode. The version 1 state was moved to `ai/archive_obs1/`, the version 2 state (checkpoints, `best_genome.pkl` and sidecar, history, human session) to `ai/archive_obs2/`. The `threshold_policy` in `src/ai/controller.py` (always fire; dodge to the safer adjacent lane when the ship's lane is about to be hit or a telegraph aims at it; otherwise chase pickups or line up with the best reachable target lane; missile when `missile_value` is high; bomb when the three central lanes are blocked or the screen is full) is the reference for the golden, the balance report, the demos without a genome and the imitated network (`tools/imitate.py`). In co-op it leaves the ally the upgrades closer to the ally, does not line up in the ally's lane and moves away when the two ships overlap. `scripted_human` is the same policy blind to the ally and without bombs: it plays the human in the co-op training episodes and in `tools/coop_report.py`.

**5 Outputs** (decoded by `decode_actions` in `src/ai/controller.py`, for training and for the Coop AI ship):

| Output | Threshold | Action |
|--------|-----------|--------|
| `out[0]` | < -0.2 / > 0.2 | Move up / Move down |
| `out[1]` | < -0.2 / > 0.2 | Move left / Move right |
| `out[2]` | > 0.3 | Shoot |
| `out[3]` | > 0.5 | Fire missile (held, at most one every 0.5 s) |
| `out[4]` | > 0.5 | Detonate bomb (rising edge) |

In `GameEnv._apply_actions` and for the Coop AI ship, a missile is fired whenever the decoded action is True and at least `AI_MISSILE_INTERVAL` (500 ms) have passed since the previous AI missile, so a network that keeps the output high uses its missiles as it collects them. The bomb fires only on the step in which the decoded action goes from False to True, like a human key press: holding the output high does not empty the stock on consecutive steps. `tanh` is the only `activation_options` value, so activation mutations can no longer turn an output into `sigmoid` ([0, 1]) or `relu` ([0, ∞)), which cannot go below -0.2 (no up/left); nodes of older genomes that already use them still load and run, and are replaced by `tanh` when their activation mutates.

## Fitness Function

Fitness is computed by `_compute_fitness(env)` in `src/neat_trainer.py` from the statistics counters of `GameEnv` at the end of each episode; a genome's fitness is the **mean over the episodes it played** (2 or 4 per generation, see Training Pipeline). Multi-component fitness with 18 terms (the co-op one is 0 when playing alone) (the game score itself is not a term); the weights are constants at the top of `src/neat_trainer.py` (`KILL_WEIGHT`, `RANK_WEIGHT`, ...). Time-based terms are in seconds of game time (`frames / FPS`), so the weights do not depend on `settings.FPS`:

```
fitness = enemies_killed × 12          # bullet kills
        + missile_kills × 20           # enemies killed by missiles (one pickup every 10 s)
        + bomb_kills × 8               # enemies cleared by a bomb (easy kills)
        - missiles_wasted × 30         # missiles that left the screen or burned out without a hit
        - bombs_wasted × 100           # bombs dropped with no enemy, bullet or asteroid to clear
        + accuracy × enemies_killed × 5  # shots_hit / shots_fired, bullet kills only
        + seconds × 3                  # survival time
        + 25 × (1 + seconds / 25)²     # rank reached, continuous (the rank rises every 25 s: ~13 at 300 s)
        - lives_lost × 300             # death penalty
        + powerups_collected × 80      # weapon/engine/shield/bomb drops
        + missiles_collected × 40
        + total_upgrade_levels × 20    # levels held at the end (a lost life costs a weapon level)
        - shield_hits × 10
        - shield_breaks × 60
        + dodges × 4                   # close passes survived (see below)
        + near_misses × 1              # sprites that came within 30 px
        + max(0, approach_seconds) × 10 # net time spent moving towards the nearest power-up
        - shots_fired × 0.01
        - pickups_taken × 160          # co-op: upgrades that were the ally's
        - overlap_seconds × 10         # co-op: time spent on top of the ally
```

The weights were calibrated on the threshold policy (version 9, 8 seeds, 262 s on average): bullet kills ~5600 (+1600 accuracy), rank ~3400, power-ups ~4100, bombs ~1400, survival ~800, lives ~-1100, about 20,000 in total; random and always-shoot score between -600 and +100. With version 8 (×50 per kill, `level² × 50` on the stepped rank) kills were worth ten times survival and rank, and the rank term was a staircase with 25 s steps.

`FITNESS_VERSION` (currently 10: rules version 4, observation version 5, no early termination, no idle penalty, constant episode length, the co-op episode as ship 1 with its teamwork term, 600 s validation runs and the significance test on the record; 9 was M4) identifies this formula together with the `GameEnv` rules, the evaluation protocol and the validation suites; it must be incremented whenever any of them changes (see Checkpointing & Persistence).

How the counters are measured (per ship, in `World`; `GameEnv` exposes those of its ship):
- **Kills**: `enemies_killed` counts bullet kills, `missile_kills` missile kills, `bomb_kills` the enemies cleared by a bomb (all counted by `World.damage_enemy`); rammed enemies go to `ram_kills`, which the fitness does not use, and destroyed asteroids to `asteroids_destroyed`.
- **Wasted missiles and bombs** (counted by `GameEnv`, not by the `World`): a missile is wasted when it leaves its group (off screen or at the end of its 4 s life) without having hit anything; a bomb is wasted when the step it was dropped in killed no enemy, destroyed no asteroid and there were no enemy bullets to clear.
- **Idle**: a frame is idle when the ship's rect did not change after the movement and the screen clamp, so holding a direction against an edge counts as idle. It is only shown in the dashboard: standing still costs nothing by itself, because the threshold policy stands still about half of the time and moves only to dodge, line up or collect.
- **Power-up approach**: a net counter: `+1` for a frame in which the ship's own movement brings it closer to the nearest power-up, `-1` for a frame in which it moves it away, measured against the power-up's position before it drifts (power-ups drifting towards a still ship do not count). Oscillating near a power-up therefore earns nothing; the fitness uses the balance clipped at 0.
- **Near-miss**: an enemy, asteroid or enemy bullet counts once, the first time its center comes within 30 px of the ship's center (the mark is a per-ship bit stored on the sprite).
- **Dodges**: an enemy or asteroid that leaves the screen after a near-miss without having hit the ship; enemies destroyed by any weapon or by ramming never count, nor do asteroids that hit the ship.
- **Upgrades taken and overlap** (co-op episodes only, counted by `GameEnv`): an upgrade is the ally's if the ally was closer to it for more than half of its time on screen; collecting it costs twice what it yields (-160 against +80). Overlap counts the steps in which the two hitboxes touch.

Fitness is not clipped at 0. `shots_fired` counts volleys, `shots_hit` counts bullets that hit at least one enemy. A genome whose evaluation raises an exception gets a fitness of -10000 (with no imitation bonus) and the traceback is printed to the console. The imitation bonus (below) is added on top.

**Per-step reward** (`GameEnv.step()`): `step()` also returns a shaped reward, which `NeatTrainer` does not use (fitness comes only from `_compute_fitness`):
- Survival bonus: `+0.02` per frame
- Kill: `+5` per enemy (bullet, missile or bomb)
- Death penalty: `-200` per life lost
- Shot penalty: `-0.01` per volley fired
- Shield: `-15` per shield hit, `-60` per shield break
- Pickups: `+10` per upgrade power-up, `+5` per missile pickup, `+5` per upgrade level gained
- Rank up: `+rank² × 5`
- Near-miss bonus: `+3.0` the first time an enemy, asteroid or enemy bullet comes within 30 px of the player
- Power-up approach: `+0.1` per frame in which the ship moves closer to the nearest power-up, `-0.1` per frame in which it moves away

**No early termination**: an episode ends at the game over or at the 300 s cap. Up to version 9 a run was cut when the ship had been idle for 70% of the frames and had lost a life, or after 2 lives lost: it saved little, because bad networks die by themselves in 20-60 s, and it stopped good pilots, which stand still to shoot. The threshold policy was worth 9900 points in training against 15,960 for the same games played to the end, so evolution was selecting nervous movement.

## Imitation Learning

Human gameplay is recorded during **Play** mode only via the `HumanRecorder` class (one input byte per simulation step: pause and hit-stop record nothing). Coop games are not recorded.

**Recording format** (session version 4): the seed of the game, the rules version (`RULES_VERSION` of `World`) and, for every step, the action dict the `World` received, packed in one byte (vertical and horizontal 2 bits each, shoot, missile, bomb). No observations are stored: `replay_session()` replays the game with the same seed and inputs and rebuilds the observation of the end of the previous step, the pair the network sees in `GameEnv`. A session therefore stays usable for any observation layout as long as the rules do not change; sessions of another rules version (or of the old formats 1-3, archived with their observation in `ai/archive_obs1/` and `ai/archive_obs2/`) are skipped. A test replays a recorded session and gets the same score, and the same observations in `GameEnv`.

**Sessions stored**: `ai/human_sessions/session_{timestamp}.pkl`, a dict `{version, rules_version, seed, inputs, score, num_frames, timestamp, obs_version}`, written atomically at game over (max 20 retained).

**Bonus application** (from generation 10, `IMITATION_START_GEN`, computed for every genome: in headless mode by the worker process right after the episodes, in visual mode in the main process):
1. Load the human sessions once per training run, before the worker pool is created, and use the 5 valid sessions with the highest score (`IMITATION_TOP_SESSIONS`; ties go to the most recent), each weighted by `min(4, ln(1 + score / 1000))`, so that no single game dominates; unreadable, malformed or non-replayable sessions are skipped with a warning
2. Replay each session and keep 200 evenly spaced steps (`IMITATION_SAMPLES_PER_SESSION`; fewer if the session is shorter), computing the observation only there; only these are kept in memory and passed to the workers
3. Feed each observation to the evolved network
4. Compare the network's decoded action with the recorded human action on movement and shooting only: movement axes 1 (match) / 0.5 (off by one) / 0 (opposite), shoot 1 if equal; average → 0-1. Missile and bomb are excluded: human presses are so rare that comparing them would only reward never using them
5. Subtract the similarity expected by chance: `sim_chance` is the similarity that a policy with the genome's own action frequencies would get if it ignored the observation (weighted Cohen's kappa, computed from the genome's and the humans' weighted action frequencies)
6. Apply bonus: `max(0, sim - sim_chance) / (1 - sim_chance) × 300` (max 300 fitness points)

Any constant policy (standing still, always shooting, holding a direction) and any random policy independent of the state get a bonus of 0: only acting like the human in the same situations is rewarded. With the 15 sessions in the repository and the checkpoint-80 population, the bonus is between 0 and ~11 (the evolved genomes show almost no state-dependent agreement with the human player yet); a baseline equal to the best constant policy would have given 0 to every genome, a baseline equal to "do nothing" would have given 188 to "always shoot".

This acts as a **soft behavioral prior** — once the bonus is active, genomes that play like humans receive a fitness bonus, steering evolution away from degenerate strategies.

## Imitated Network

`tools/imitate.py` builds a network that already plays well, without evolution: a 40-32-5 `tanh` network trained to copy the moves of `threshold_policy` (DAgger: the network plays, the policy says what it would have done in those situations, the examples are added and the network is trained again; 5 rounds of 42 games, solo and co-op, on the three difficulties). It takes about 5 minutes on 8 cores and saves an ordinary NEAT genome.

```
venv/Scripts/python.exe tools/imitate.py --out build/imitated.pkl            # train
venv/Scripts/python.exe tools/imitate.py --out build/imitated.pkl --check    # 200 unseen games against the policy
venv/Scripts/python.exe tools/imitate.py --out build/imitated.pkl --install  # copy to ai/best_genome.pkl with its record
venv/Scripts/python.exe tools/coop_report.py --genome build/imitated.pkl     # how good an ally it is
```

Measured on 200 games never used for training (600 s cap): network **17,647** fitness, 276 s, against **15,562**, 257 s for the policy; paired difference +2085 ± 1493 (95%). As an ally (60 seeds beside `scripted_human`) it makes the game last 81 ± 15 s longer than playing alone (209 s), the human collects 93% more upgrades than alone and the two ships overlap for 9.4% of the time. It is the starting point of the training: a copy ships as `ai/start_genome.pkl`.

## Fast Training (PPO)

`src/ppo_trainer.py` (loop, checkpoint, record, dashboard) and `src/ai/ppo.py` (maths, in numpy). NEAT changes a network at random and keeps the lucky changes; once a network plays well almost every random change makes it worse. PPO (Proximal Policy Optimization) uses what happened after each move to decide which way to change, so it learns from every moment of a game instead of from its final score.

**Network**: the 40-32-5 `tanh` network of the imitated pilot, converted to and from a NEAT genome by `src/ai/layered.py`. During training a logistic noise (`TAU` = 0.08) is added to the outputs before the final `tanh`: with the thresholds of `decode_actions` this gives an exact probability for every command. Without the noise the network plays exactly as in the game. A second network, the *critic* (40-64-64-1, only used here), predicts the points still to come from a situation.

**One iteration** (about a minute on 8 cores):
1. 56 new games (`GAMES_PER_ITERATION`, 300 s cap, Normal), one in 8 in co-op as ship 1 beside `scripted_human`. A command lasts 3 steps. The reward of a command is how much the fitness of the game grew while it lasted (/ 100), so the rewards of a game add up to its fitness: both trainers optimise the same thing.
2. The critic is fitted to the returns (GAE, `GAMMA` = 0.997, `LAM` = 0.98), then the network makes up to 4 passes over the ~290,000 commands: those that went better than predicted become more likely, the others less, within a 15% change (`CLIP`); it stops early if the policy has already moved a lot (`KL_STOP`). In the first 3 iterations of a new training only the critic learns.
3. Every 10 iterations (`CHECK_EVERY`) the network, without noise, challenges the record on the 200 `CONFIRMATION_SEEDS` (600 s cap), with the paired test described in the next section.
4. `ai/ppo-checkpoint.pkl` is saved (networks, optimisers, random state, counters; atomic).

**Where it starts**: the checkpoint; without one, `ai/best_genome.pkl`; if that is a network grown by NEAT, which this layout cannot hold, `ai/start_genome.pkl`. The training games use seeds above 5 × 10^9 and never repeat; validation, confirmation and tool seeds are all below.

**Results** (December 2026): three trainings of 30 iterations (36-44 minutes each) from the imitated network, with different training games. The best network of each, measured on 200 games used neither for training nor for the record (600 s cap):

| Pilot | Record (200 confirmation games) | 200 unseen games | Survival | Paired difference from the imitated network (95%) |
|---|---|---|---|---|
| `threshold_policy` | - | 16,192 | 262 s | -1112 ± 1692 |
| Imitated network | 17,477 | 17,304 | 274 s | - |
| PPO, run 1 (the pilot in `ai/`) | 21,798 | **21,459** | 297 s | **+4154 ± 1383** |
| PPO, run 2 | 19,128 | 19,478 | 287 s | +2174 ± 1545 |
| PPO, run 3 | 20,439 | 19,743 | 287 s | +2439 ± 1487 |

All three improve, by different amounts. As an ally (60 seeds beside `scripted_human`) the pilot of run 1 makes the game last 81 ± 17 s longer than playing alone, like the imitated network: training has improved its solo play, not its help. `ai/ppo-checkpoint.pkl` is the end of run 1, so Train Fast continues from there.

## NEAT Training Pipeline

Used by Train Watch. The headless mode of `NeatTrainer` (process pool, 200 genomes) is still there for scripts, but the AI Lab no longer starts it: from the imitated network, 40 minutes on the same machine were 4 generations and no new record.

```
1. Load NEAT config + latest readable checkpoint (if any)
   - pop_size is set first: 200 in headless (HEADLESS_POP_SIZE), the config value (150) in visual
   - a resumed run uses ai/neat_config.txt (restore_checkpoint(new_config=...)), keeping the
     compatibility threshold adapted in the checkpoint; the restored species set is re-bound to
     the live species_set_config so threshold changes take effect
   - if the checkpoint was saved with a different FITNESS_VERSION, the species fitness
     history is reset (it would otherwise be on the old scale and mark every species stagnant)
   - the validation record of ai/best_genome.pkl is read from ai/best_genome_meta.json, or
     recomputed with the confirmation suite if the sidecar is missing or stale
   - without a checkpoint, the population starts from mutated copies of ai/best_genome.pkl if it is
     compatible (_seed_from_best: the imitated network or an earlier champion), else from random nets
2. For each generation:
   a. Evaluate the genomes on the same 4 episodes (common random numbers: seeds generation × 1000 + k,
      new each generation; EPISODES_PER_GENOME), in two rounds (successive halving, HALVING):
      - round 1: every genome plays the first 2 episodes (solo)
      - round 2: the best half by round-1 mean (HALVING_KEEP) plays the other 2; the last one
        (PARTNER_EPISODE = 3) is a co-op episode as ship 1 beside a simulated human
        (scripted_human): it ends when the human loses the last life, so helping pays
      - fitness = mean of the episodes played (2 or 4): an unbiased estimate of the same mean,
        just noisier for the genomes that were already below the median
      - headless: persistent multiprocessing.Pool, imap_unordered (chunksize=1), one task per
        genome and round; the imitation bonus is computed in round 1
      - visual: serial, in-process, rendering 1 frame out of 4, same rounds
      - Each evaluation: compile the genome's FeedForwardNetwork into a generated Python function
        (same values as neat's activate() up to the last digits, with math.sumprod) → run the GameEnv episodes
      - Episode length cap: 300 s of game time (18000 steps) in every generation, no early termination
      - Integer ticks and the World's private RNG make every evaluation deterministic
   b. Apply imitation learning bonus (from gen 10; headless: computed in the workers)
   c. Estimated fitness (evolution.estimate_fitness): see Anti-Stagnation, noise reduction
   d. Validation in two stages, full episodes (600 s cap, no imitation):
      - selection: the 5 genomes with the highest estimated fitness play the 10 fixed VALIDATION_SEEDS
      - confirmation: the best of them plays the 200 fixed CONFIRMATION_SEEDS in blocks of 40, and
        stops as soon as it is behind the record by more than half a standard error; it replaces
        ai/best_genome.pkl only if, over all 200 games, the paired difference with the record is
        positive by more than 1.645 standard errors (a genome of equal strength passes at most 5%
        of the times)
      (headless: in the Pool; genomes already played in the session, e.g. elites, are cached)
   e. Adjust the compatibility threshold towards 5-10 species, merge the most similar ones above 10
   f. Append the generation to ai/training_history.jsonl and refresh the dashboard data
   g. NEAT reproduction + speciation (neat-python)
   h. Checkpoint every 10 generations (only the last 2 kept), and on interruption
```

**Parallelization**: The `Pool` is created once per training run. Each worker process initializes with `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy` and a 1×1 display for headless Pygame operation, receives the imitation samples and the human action frequencies through the pool initializer, and lowers its priority to `BELOW_NORMAL` on Windows. Genome evaluation and validation episodes are distributed via `pool.imap_unordered()`; the summary screen is redrawn (and `ESC`/`D` polled) every 5 completed genomes and after every validation episode.

**Cost** (8-core machine, 7 workers): with networks that survive for minutes a headless generation of 200 genomes takes about 10 minutes. How to run the training, how long it takes and when to stop: [docs/AI_TRAINING.md](AI_TRAINING.md).

## Training Dashboard

`dashboard/index.html` is a self-contained page (vanilla JavaScript and SVG charts, no external libraries, works offline from `file://`). It shows the method of the last session: Train Fast writes one point per *iteration* (`method: "ppo"`), Train Watch one per *generation* (`method: "neat"`, or no field in older lines), in the same history file; the lines of the other method are ignored. Training opens it in the default browser (`DASHBOARD_AUTO_OPEN`) and `D` in the training window reopens it. It reads two scripts that `src/training_dashboard.py` writes next to it, atomically, loaded with `<script>` tags because browsers block `fetch` on `file://`:
- `dashboard/data.js` (`window.YS_DATA`), rewritten at the end of every generation: the whole history, the detail of the last generation (top 10 genomes, species table, record with per-seed fitness and fitness breakdown) and the training parameters, including the fitness components with their weights and descriptions (`FITNESS_COMPONENTS` in `neat_trainer.py`, kept next to `_compute_fitness`);
- `dashboard/live.js` (`window.YS_LIVE`), rewritten at most once per second: phase (`avvio`, `rivalutazione`, `valutazione`, `validazione`, `conferma`, `partite`, `apprendimento`, `fermo`), progress, generation and the stamp of `data.js`.

The page polls `live.js` every 3 s and reloads `data.js` only when its stamp changes. The history is kept in `ai/training_history.jsonl` (one JSON line per generation, appended, committed like the other training state), so the dashboard also shows previous sessions; if a generation appears twice (resume from an older checkpoint) the last line wins. Each line holds: generation, fitness version, session, duration, episode cap, population fitness summary (mean, median, 10th/90th percentile, min, max, sd), game statistics averaged over the population and over the top 10% by fitness (score, survival seconds, level, lives lost, kills per weapon, missiles collected/fired, bombs used, power-ups, idle %, accuracy), mean fitness components, the generation's best genome, the best of the selection stage (mean, sd and game statistics on the validation seeds), the confirmation played in the generation if any (same fields, on the confirmation seeds), the record and the record's game statistics, species (count, threshold, max stagnation, size per species) and network size (mean/max nodes and enabled connections).

A Train Fast line holds instead: the fitness summary and the game statistics of the solo training games, the mean fitness of the co-op games (`coop_fit`), the check against the record if one was played (`conf`, with `gain`, `runs`, `won` and `estimate`: the record plus the paired gain, comparable even when the check stopped early), the total games played and the health of the learning (`ppo`: share of the returns explained by the critic, KL × 1000, epochs, commands). Its page has no species and no genome ranking, and the *Learning* section takes the place of *Networks and timing*.

Sections (NEAT): status bar (live phase and progress), a plain-language verdict (record improvements, population trend, how the record plays, behavior warnings, species, speed), six indicator cards with sparklines, progress (record, best of the selection stage and confirmations, population fitness with rolling mean and 10–90% band, the record's per-seed confirmation fitness), gameplay (score, survival, level, kills per weapon), behavior (idle time, accuracy, lives lost, missiles, bombs, power-ups), fitness breakdown (record vs population mean, and the main components over time), species (stacked sizes and table with stagnation), networks and timing, the last generation's top 10, and a glossary with the training parameters. Trend badges compare the mean of the last 15 generations with the previous 15 and report "stable" when the difference is within the generation-to-generation noise (|z| < 2); the verdict and the trends use only the current `FITNESS_VERSION`, and charts mark version changes and resumed sessions with dashed lines. The range selector (last 50, last 200, all generations) and the theme (auto, light, dark) are stored in the browser's `localStorage`. The page is in English (`lang="en"`): from fitness version 9 the labels, weights and descriptions in `FITNESS_COMPONENTS` are in English and `COMPONENTS_EN` in the page repeats them by key (plus the components of older versions, whose Italian weights are translated word by word), falling back to the trainer text for a key it does not know. The training parameters also carry the wingman episode and the halving settings, and every history line the halving round of its generation (`halving`: episodes per round, genomes in round 2).

## NEAT Hyperparameters

From `ai/neat_config.txt`:

| Parameter | Value | Notes |
|-----------|-------|-------|
| Population size | 150 | Forced to 200 in headless training (`HEADLESS_POP_SIZE`) |
| Fitness criterion | max | `fitness_threshold = 99999`, `no_fitness_termination = True`, `reset_on_extinction = True` |
| Initial topology | 40→5 fully connected (`full_direct`) | Without a compatible `best_genome.pkl`; otherwise mutated copies of it (`num_inputs` = `OBS_SIZE`) |
| Activation | tanh | Only option (`activation_options = tanh`): sigmoid/relu nodes of older genomes mutate back to tanh |
| Aggregation | sum | Not mutated |
| Weight and bias mutation rate | 10% | Power 0.5 × the genome's own scale (0.01-1, see below), no replacement, range ±5 |
| Connection add / delete prob | 30% / 10% | Structural growth and pruning |
| Node add / delete prob | 10% / 5% | |
| Compatibility threshold | 3.0 | Initial species boundary for a new run (adjusted at runtime towards 5-10 species; a resumed run keeps the adapted value) |
| Compatibility coefficients | disjoint 1.0, weight 0.5 | |
| Stagnation limit | 25 gens | Per-species patience (`species_fitness_func = mean`) |
| Species elitism | 3 | Species protected from stagnation removal |
| Elitism | 2 | Top genomes preserved per species |
| Survival threshold | 20% | Only top 20% reproduce |
| Min species size | 3 | Prevents tiny species |

## Anti-Stagnation Mechanisms

1. **Speciation control** (`_check_and_fix_stagnation()`, after every generation): the compatibility threshold keeps the number of species between `SPECIES_TARGET_MIN` (5) and `SPECIES_TARGET_MAX` (10). It is calibrated on the pairwise distance matrix of the generation just evaluated: a greedy speciation from scratch (same rule as `DefaultSpeciesSet`) gives, by bisection, the thresholds that would form 10, 7 and 5 species. With fewer than 5 species the threshold drops to the 7-species value, with more than 10 it rises to it (existing species stay and disappear only through stagnation), otherwise it is clamped between the 10- and 5-species values (bounds 0.0005-8.0, on a sample of 60 genomes). It never drops by more than `THRESHOLD_MAX_DROP` (15%) per generation, while it may rise freely: mutated children are farther apart than the parents the calibration is computed on, and an extra species lives at least `max_stagnation` generations (on a fresh start, with near-identical distances, a single drop from 3.0 to 0.56 created 36 species out of 60 genomes). The change applies to the next speciation, also after a resume. A fixed 5% step per generation reacted to the species count, which changes late, and made it oscillate between 3 and 12. Species above the target are merged with the most similar one (`evolution.merge_species`)
2. **Pruning of unexpressed genes** (`_prune_unexpressed()`, after the evaluation): disabled connections, hidden nodes with no path to an output and their links are deleted. The compiled network is bit-identical; without pruning genomes carried ~90 nodes and ~440 connections with only ~13 expressed, `mutate_add_connection` (which picks the target among all nodes) almost always hit dead genes, and the population read a median of 6 of the 52 inputs. The history field `net.inputs_mean` (dashboard chart "Input usati") tracks it
3. **Species stagnation** (neat-python `DefaultStagnation`): species whose mean fitness does not improve on their best for 25 generations are removed (the 3 best species by current mean fitness are always protected)
4. **Noise reduction** (`estimate_fitness()` in `src/ai/evolution.py`): the fitness of a strong network varies by ~6000 from one game to the next, so the mean of 4 games mostly ranks luck. Each genome's fitness is an estimate that also uses what is already known: a child is expected to be worth its parents' estimate minus the average cost of a mutation in that generation, an elite its own previous estimate, and the games just played correct the expectation in proportion to how reliable they are (a scalar Kalman filter; the noise and the real spread of the children are measured from the data of the generation). In a random population the games are reliable and the estimate is the plain mean
5. **Inherited mutation scale** (`evolution.DefaultGenome`): with the old mutations (40% of the weights, 10% replaced) none of 72 children of a strong network came close to the parent. Measured on the imitated network (24 children × 8 games), children keep on average 55% of the parent's fitness with scale 0.03, 21% with 0.1 and nothing with 1, while a random network needs large steps. The scale is therefore part of the genome: a child inherits it from its better parent with a log-normal variation, 15% of the children draw a new one, and selection keeps what works

The former injection of fresh/mutated genomes on fitness plateaus was removed: it ran inside the evaluation callback, left genomes without fitness (neat-python's `Population.run()` raises `RuntimeError`) and the injected genomes never reached reproduction.

## Checkpointing & Persistence

| File | Format | Content |
|------|--------|---------|
| `ai/neat-checkpoint-{N}` | gzip-compressed pickle | Full NEAT state: generation, config (with `fitness_version`), population, species, random state |
| `ai/ppo-checkpoint.pkl` | Pickle | Train Fast: network, critic, optimisers, random state, iteration, games played, versions; one file, saved after every iteration |
| `ai/start_genome.pkl` | Pickle | The imitated network, starting point when the record cannot be one (read only) |
| `ai/best_genome.pkl` | Pickle | The network with the best confirmation mean, from either training (used by co-op and demos) |
| `ai/best_genome_meta.json` | JSON | Validation record of `best_genome.pkl` on the confirmation suite: `validation_mean`, per-seed fitness, `method`, mean statistics (`validation_stats`), `validation_seeds` (the confirmation seeds), `max_frames`, `fitness_version`, `genome_key`, generation, timestamp |
| `ai/training_history.jsonl` | JSON Lines | One line per iteration or generation, read by the training dashboard (see [Training Dashboard](#training-dashboard)) |
| `ai/human_sessions/session_*.pkl` | Pickle | Session version 4: `{version, rules_version, seed, inputs, score, num_frames, timestamp, obs_version}`, `inputs` one byte per step |
| `ai/archive_obs1/`, `ai/archive_obs2/` | | State of the previous observation versions (not used at run time) |
| `scores.json` | JSON | Leaderboards, schema 2: `{"version": 2, "tables": {"endless:normal:solo": [...], "endless:normal:coop": [...]}}`, top 10 per table (`name`, `score`), UTF-8, written atomically (temporary file + `os.replace`). Personal data, **not versioned** (ignored by git; from the executable it lives in `%LOCALAPPDATA%\YellowStar`). A version 1 file (one list) is migrated once into `endless:normal:solo` and copied to `scores_v1.json`. A missing, empty or invalid file reads as empty leaderboards (malformed entries are skipped); an unparsable file is renamed to `scores.json.bak` before the next save; if the file cannot be written the score is not saved and the game goes on |

Checkpoints are saved every 10 generations by `_RollingCheckpointer` (the first one right after the first generation of a resumed run), and also when training is interrupted with `ESC`, by closing the window or with Ctrl+C, if at least one generation was completed in the session. Each checkpoint is written to a temporary file (`neat-checkpoint-tmp`) and renamed, so an interrupted write never leaves a truncated checkpoint; the rotation keeps the 2 most recent up to the one just saved (`MAX_CHECKPOINTS = 2`). On startup the readable checkpoint with the highest generation is resumed: unreadable files are skipped with a warning and non-numeric suffixes (e.g. `.bak`) are ignored.

`ai/best_genome.pkl` (same format as before: a pickled `DefaultGenome`) and its sidecar are written atomically whenever a confirmed genome beats the record. If the sidecar is missing, refers to another genome, or was written with another `FITNESS_VERSION`, confirmation seeds or episode cap, the existing `best_genome.pkl` is re-validated at startup to set the record. These files are committed to the repository so training can continue across machines.
