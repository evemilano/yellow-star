# Yellow Star

A side-scrolling space shooter built with **Pygame-CE** featuring a full **NEAT neuroevolution** pipeline that evolves neural networks to play the game autonomously. Includes human demonstration recording, imitation learning, cooperative human+AI gameplay, and a real-time training dashboard.

---

## Table of Contents

- [Features](#features)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Game Modes](#game-modes)
- [Gameplay Mechanics](#gameplay-mechanics)
  - [Player Controls](#player-controls)
  - [Options and settings](#options-and-settings)
  - [HUD](#hud)
  - [Enemies](#enemies)
  - [Obstacles](#obstacles)
  - [Power-ups & Upgrades](#power-ups--upgrades)
  - [Weapons](#weapons)
  - [Rank and Waves](#rank-and-waves)
  - [Difficulty Levels](#difficulty-levels)
  - [Balance](#balance)
- [AI / Machine Learning System](#ai--machine-learning-system)
  - [Architecture Overview](#architecture-overview)
  - [Neural Network I/O](#neural-network-io)
  - [Fitness Function](#fitness-function)
  - [Imitation Learning](#imitation-learning)
  - [Training Pipeline](#training-pipeline)
  - [Training Dashboard](#training-dashboard)
  - [Anti-Stagnation Mechanisms](#anti-stagnation-mechanisms)
  - [Checkpointing & Persistence](#checkpointing--persistence)
- [Project Structure](#project-structure)
- [Configuration Reference](#configuration-reference)
- [Technical Details](#technical-details)
  - [Display Scaling](#display-scaling)
  - [Rendering](#rendering)
  - [Audio](#audio)
  - [Legacy assets](#legacy-assets)
- [Requirements](#requirements)
- [License](#license)

---

## Features

- **Campaign**: 7 scripted stages of about 3:30 (Mountain, Sea, Jungle, Desert, Arctic, City, Space), 7 boss encounters on 4 airframes plus the 3-phase Eclipse finale, checkpoints, 3 continues per run, stage unlocks and per-stage records in `save.json` (details in [docs/GAMEPLAY.md](docs/GAMEPLAY.md))
- **Full menu UI**: Title with attract mode, Main Menu, Campaign select, Endless setup (Solo or Co-op with AI, Easy/Normal/Hard), Pause, Results, arcade Name Entry, Leaderboards, Options (audio, video, controls with rebinding, gameplay, data), How to Play, Credits and the AI Lab (co-op, watch the AI, training, dashboard), all at 640x360 with the bitmap font and the neon palette
- **NEAT Neuroevolution**: Evolving neural network topologies with speciation and crossover
- **Imitation Learning**: Human gameplay sessions are recorded and used to guide evolution
- **Multiprocess Training**: Parallel genome evaluation on `cpu_count - 1` worker processes (headless mode)
- **Training Dashboard**: An HTML page (opened in the browser when training starts) with the full training history: validation record, population trends, gameplay and behavior metrics, fitness breakdown, species, network complexity, explanations of every metric; plus a summary screen in the game window
- **640x360 pixel art**: Logical resolution scaled by whole multiples (`pygame.SCALED` + vsync: x2 at 720p, x3 at 1080p), `F11` for fullscreen; a single renderer with a sprite atlas, bloom, screen shake, flash and particles (`src/gfx/`)
- **Pre-generated Audio**: Sound effects and music are files in `assets/audio/` synthesized by `tools/audio/`, played by an `AudioManager` with voice limits, pan and ducking, driven by simulation events
- **Neon biomes**: 7 procedural night biomes with 5 parallax layers each (Neon City, Sunset Grid desert, Magenta Tide sea, Glowing Jungle, Violet Peaks mountains, Aurora Ice arctic, Deep Space) in `src/gfx/biomes/` and `src/gfx/city.py`; `src/parallax.py` rotates them with a crossfade in Endless (the next one is prebuilt in a thread) or keeps one fixed
- **Keyboard, gamepad and mouse**: Abstract input actions (`src/input.py`), rebindable keys and buttons with conflict swapping and anti-lockout, mouse in the menus, pause (`P` / `ESC` / Start)
- **Upgrade System**: 4 upgrade tracks (Engine, Weapon, Shield, Bomb) with 5 visible levels each; the ship sprite follows the weapon level (6 tiers)
- **6 Enemy Archetypes**: Drone, Weaver, Diver, Charger, Gunner and Bulwark, each with its own HP, movement and attack (telegraphed charges and aimed shots), plus an elite modifier
- **Endless Director**: a rank that rises every 25 s, threat-budget waves in reusable formations, asteroid fields, Easy / Normal / Hard

---

## Installation

```bash
# Clone the repository
git clone https://github.com/evemilano/yellow-star.git
cd yellow-star

# Create and activate virtual environment
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / macOS
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Requirements

| Package | Version | Purpose |
|---------|---------|---------|
| `pygame-ce` | >= 2.5.0 | Game engine (Community Edition fork of Pygame) |
| `neat-python` | unpinned (latest) | NEAT neuroevolution library |
| Python | >= 3.10 | Runtime |

---

## Quick Start

```bash
# Run the game (activates venv automatically on Windows)
run.bat

# Or manually
python main.py
```

The game opens on the **Title** screen (`PRESS START`; after 20 s without input an attract-mode demo plays, any input returns to the title). The **Main Menu** offers *Campaign*, *Endless*, *AI Lab*, *Leaderboards*, *Options*, *How to Play*, *Credits* and *Quit* (with confirmation). Disabled entries stay visible and explain why when focused or selected.

| Key | Gamepad | Action |
|-----|---------|--------|
| Arrows (or `W` / `S` / `A` / `D`) | D-pad, left stick | Move the focus, change values and tabs |
| `ENTER` | `A` | Select |
| `ESC` | `B` | Back (from the Main Menu: quit, with confirmation) |
| `PAGE UP` / `PAGE DOWN` | `LB` / `RB` | Previous / next tab |
| Mouse | | Hover focuses, click selects |
| `F11` | | Toggle fullscreen (everywhere) |

The menu keys are fixed: rebinding the game controls can never lock you out of the menus.

---

## Game Modes

### 0. Campaign
*Campaign* opens **Campaign Select**: the difficulty (Easy, Normal, Hard, saved in `save.json`) and the 7 stages, each with its best end-of-stage score; locked stages say which stage to clear first. A run goes **Stage Intro** (name, tagline, target boss) → the stage (scripted waves, asteroid fields and drops on a fixed biome with its music track; then a WARNING banner, the boss and its health bar with phase ticks in a slower-scrolling arena) → **Stage Clear** (score, clear and no-miss bonuses, time, kills; unlocks the next stage and saves the record) → the next intro, and after stage 7 **Mission Complete** → Results → Name Entry → the `campaign:<difficulty>:solo` leaderboard. Score, lives and upgrades carry over between stages. Losing the last life opens **Continue?** (10 s countdown, 3 continues per run): continuing restarts from the last checkpoint (stage start, or the boss warning) with full lives and the score reset to zero; giving up ends the run. *Restart* in the pause menu also goes back to the last checkpoint, with the ship and score of that moment, without using a continue. The campaign is single player and is not recorded for the AI.

Stages are dataclasses in `src/content/stages.py` played by the `StageDirector` (`src/sim/stage_director.py`); bosses are data in `src/content/bosses.py` driven by `src/sim/boss.py`: parts sharing one health pool (hull, weak point, turrets or segments), phases at health thresholds that can never be skipped, attacks (aimed, fan, spiral, rain, laser, minions, dash) always telegraphed for at least 0.5 s, bombs limited to 4% of the boss's health, enrage at 120 s, and an escape at 200 s so a stage can never softlock. The full design (stage table, difficulty curve, every boss and its phases, scoring, checkpoints) is in **[docs/GAMEPLAY.md](docs/GAMEPLAY.md)**.

### 1. Endless (Solo)
*Endless* opens the setup screen: *Players* (Solo, or Co-op with AI, disabled with the reason when there is no compatible trained genome) and *Difficulty* (Easy, Normal, Hard). The difficulty is saved in `settings.json` and passed to the simulation when it supports it; until the endless director arrives every run uses the Normal rules (the setup says so) and scores go to the Normal tables.

Keyboard or gamepad gameplay. Solo games are **recorded** for imitation learning (seed + one input byte per simulation step; Options > Gameplay > *Record my runs for the AI*, on by default, a discreet `REC` mark in the HUD) and saved to `ai/human_sessions/` when they end with a game over (quitting from the pause menu discards the recording). Up to 20 sessions are retained (oldest deleted first).

`P`, `ESC` or Start open the **Pause** menu (the world is frozen): *Resume*, *Restart* and *Quit to Menu* (both with confirmation), *Options* and *How to Play* over the paused game. After the game over the **Results** screen shows score, level, time, kills, accuracy and lives lost; a top-10 score goes to **Name Entry** (an arcade letter selector: up/down change the letter, left/right move, confirm advances, `OK` or Start saves; on a keyboard you can also just type; the last name used is proposed), then the **Leaderboard** with the new row highlighted, *Play Again* or *Main Menu*.

### 2. AI Lab: Train Fast (Headless)
Background NEAT training with no game rendering, started from the AI Lab after a confirmation dialog. Uses **multiprocessing** to evaluate genomes (and to validate the best ones) in parallel on `cpu_count - 1` worker processes; the population size is forced to **200** (`HEADLESS_POP_SIZE`). The game window shows a 640x360 summary screen drawn with the UI kit (phase and progress, validation record, how the record plays, population fitness trend, species, fitness chart) and the detailed dashboard opens in the browser (see Training Dashboard); neat-python's `StdOutReporter` also prints per-generation statistics to the console. `D` reopens the dashboard; `ESC` or closing the window interrupts training (saving a checkpoint) and returns to the AI Lab. The trainer is still blocking, but it no longer draws or reads events itself: it receives a `TrainerUI` (`src/scenes/training.py`) with `poll()` and `present(view_model)`.

### 3. AI Lab: Train Watch (Visual)
Same NEAT training, but genomes are evaluated serially in the main process with live rendering of each genome playing (the game renderer at 640x360: City background, sprites, effects, HUD; plus top and bottom bars with generation, genome, run, record and score). Only 1 frame out of 4 is drawn (`TRAIN_RENDER_SKIP = 4`) and there is no frame-rate cap. Each genome plays the same episodes as in headless mode (same seeds, same fitness). The population size comes from the NEAT config (150 in `ai/neat_config.txt`, also when resuming a headless checkpoint: its first generation still evaluates the restored population). The end-of-generation validation runs in the main process without rendering, with a progress screen.

The AI Lab also shows the status of the saved genome (from `ai/best_genome_meta.json`: record fitness, generation, average score and survival, save time, number of your recorded runs), *Watch AI Play* (a demo run played by the trained genome, or by the hand-written threshold policy when there is none: no training, no leaderboard), *Open Dashboard* and *How It Works* (a one-page explanation).

### 4. Co-op with AI
Human and a trained AI agent play **simultaneously** on the same screen (Endless setup, or *Play Co-op with AI* in the AI Lab). Requires a saved `ai/best_genome.pkl` from prior training (otherwise the entry is disabled and explains why). If the file exists but cannot be used (corrupted pickle, or a genome for another observation version or incompatible with `ai/neat_config.txt`), the error is printed to the console and the game starts without the AI ship, showing "NO COMPATIBLE AI GENOME - PLAYING SOLO" for 5 seconds. With observation version 4 there is no trained genome yet (the version 2 one is archived in `ai/archive_obs2/`; no version 3 genome was ever trained), so Coop is greyed out until the AI is trained (see [docs/AI_TRAINING.md](docs/AI_TRAINING.md)); a genome saved by the trainer enables it right away. Both ships share the game world and the score; each ship has its own lives, upgrades, missiles and bombs, and power-ups go to whichever ship picks them up. The AI ship uses the lime-green `ai` sprite variant and its lives and shield are shown under the player's in the top-left corner. When the AI loses its 3 lives it is removed (an "ALLY DOWN" toast); the game ends only when the human loses. Coop scores go to their own leaderboard table (`endless:normal:coop`).

The AI ship is the second ship of the same simulation core (`World`) used for training, so it plays by exactly the rules it was trained on:
- each step the network sees the state at the end of the previous step; then both ships (human first) move, shoot and use missile/bomb before enemies, asteroids and bullets move;
- then the bullets, missiles and pickups of both ships are resolved (human first), then the extra-life check, then the collisions of both ships;
- its bullets damage asteroids and are absorbed by them, after the bullet-enemy check as for the human;
- its bombs use its own bomb level: the spawn freeze (lv3+) applies to both ships, the lv5 protective field protects only the ship that dropped the bomb;
- a drop is weighted towards the lowest upgrade track of the ship that made the kill; extra lives go to every ship still in play.

Chargers lock onto and Gunners aim at the nearest ship still in play at the moment they lock or aim, so the human is also targeted less often when the AI is closer. Coop games are **not** recorded for imitation learning: the shared score includes the AI's kills. In training, one episode out of four (for the genomes that reach it, see Training Pipeline) is played beside a scripted wingman (the threshold policy as ship 1), so the network has seen another ship stealing kills and pickups and drawing enemy fire.

---

## Gameplay Mechanics

### Player Controls

| Keyboard | Gamepad | Action |
|----------|---------|--------|
| Arrow keys / `WASD` | Left stick / D-pad | Move (4 directions) |
| `SPACE` / `Z` (hold) | `A` / right trigger (hold) | Shoot |
| `M` / `X` | `X` / `RB` | Fire missile (one per press) |
| `B` / `C` | `B` / `LB` | Detonate bomb (one per press) |
| `P` / `ESC` | Start | Pause menu (`P`, `ESC` or Start again resume) |
| `F11` | | Toggle fullscreen |

Input goes through `InputManager` (`src/input.py`): abstract actions (`MOVE_*`, `FIRE`, `MISSILE`, `BOMB`, `PAUSE` and `UI_*`), game controllers through `pygame._sdl2.controller` with a fallback to `pygame.joystick`. `game_actions()` returns the action dict of a ship (with opposite directions held, down and right win). Options > Controls rebinds the primary key of every game action and the gamepad buttons of fire, missile and bomb: press confirm on a row, then the new key or button (`ESC` cancels). A key already used by another action is swapped with it; the menu keys (`ENTER`, `ESC`, `BACKSPACE`, `F11`) are reserved, `ESC` always pauses and Start is always pause on the gamepad. *Reset controls to default* restores the table. The HUD and How to Play show the glyphs of the active bindings (keyboard or gamepad, whichever was used last).

### Options and settings

Options has five tabs: **Audio** (master, music and effects volume), **Video** (fullscreen, window scale auto/1x-4x, vsync, applied after a restart, screen shake, reduced flashes, bloom), **Controls** (above), **Gameplay** (record my runs for the AI) and **Data** (reset the leaderboards or all settings, both with confirmation). Changes apply at once and are saved to `settings.json` in the user data folder (the repository root from source, `%LOCALAPPDATA%\YellowStar` from the executable): versioned, written atomically, tolerant of missing or invalid values (they fall back to the defaults; an unreadable file is renamed to `settings.json.bak`).

### HUD

Top left: lives and shield segments (in co-op the AI panel below). Top center: the rank ("RANK n" in Endless, `STAGE n` with the stage progress in the campaign) with a progress bar; during a boss fight the same slot holds the boss bar (name, health, a tick for every phase threshold, a blinking ENRAGED after 120 s). Top right: 7-digit score with dimmed leading zeros and the high score. Bottom left: missiles and bombs with the key glyph. Bottom right: the four upgrades with one pip per level, up to the cap of the track. A pickup label rises next to the ship, a red vignette pulses on the last life (steady with reduced flashes), toasts report "ALLY DOWN".

Each simulation step is a `World.step` (the same one `GameEnv` uses): movement first, then shot, missile and bomb (missile/bomb presses are collected once per rendered frame and applied at the next step), then the rest of the world moves. Human missiles and bombs follow the presses (one per press, no minimum interval). **Pause** and **hit-stop** (5 steps frozen when the human ship loses a life) simply do not call `World.step`: every game timer is in simulation ticks, so they stay frozen.

All distances below are in logical pixels of the 640x360 screen (halved in December 2026 from the former 1280x740 window, rules version 2). The rules described here are the final Endless rules (rules version 3, `RULES_VERSION` in `src/sim/world.py`), the ones the AI is trained on (difficulty Normal).

- **Speed**: Base 3 px/frame (at 60 FPS), +8% per engine level up to +40% (4.2 px/frame); fractional speeds are kept with sub-pixel movement, so every engine level is effective
- **Hitbox**: fixed 22x10 px (`src/dims.py`), independent of the sprite and of the weapon level
- **Health**: 3 lives on Normal (5 on Easy, 2 on Hard), at most 5 with extra lives, plus shield points (0-3) from shield upgrades; the shield absorbs hits before lives
- **Invincibility**: 2.0–3.0 seconds after any hit (shield or life): 2 s base, +0.2 s per shield level
- **Losing a life** clears every enemy bullet in flight and costs one weapon level (not on Easy); on Easy, a hit that would cost a life detonates a bomb instead, if the ship has one
- **Extra lives** at 20,000, 50,000 and 100,000 points, then every 100,000 (cap 5 lives)

### Enemies

Six archetypes (`src/sim/enemies.py`; hitboxes in `src/dims.py`, the same as the sprite data in `assets_src/archetypes.py`, checked by a test). Speeds are at rank 1 and grow with the rank; fire delays are at Normal and rank 1:

| Archetype (hitbox) | HP | Points | Threat cost | Movement | Attack |
|---|---|---|---|---|---|
| **Drone** (18x14) | 1 | 100 | 1 | Straight, 1.7 px/frame, in formation | None |
| **Weaver** (20x14) | 1 | 150 | 2 | 1.2 px/frame on a sine wave (±26 px, 140-frame period) | Straight shot every 2.0 s |
| **Diver** (22x8) | 1 | 150 | 2 | Diagonal, 2.0 px/frame forward and 1.2 px/frame across the lanes, bouncing off the top and bottom edges | None |
| **Charger** (24x16) | 2 | 200 | 3 | Enters following the height of the nearest ship, stops at 72% of the width, keeps tracking for 20 frames, then a 0.5 s telegraph (locked height) and a 5 px/frame charge along its lane | The charge |
| **Gunner** (22x20) | 3 | 300 | 4 | Enters, holds at 75% of the width (28 px further left for each Gunner already holding in the same lane, up to 4 times, so two Gunners never stack), leaves after its shots | 3 aimed shots, each telegraphed 0.5 s (aim locked at the start of the telegraph), every 1.5 s |
| **Bulwark** (38x30) | 6 | 500 | 7 | Slow, 0.55 px/frame | 3-bullet fan (-15, 0, +15 degrees) every 2.2 s; always drops a power-up |

**Elite** modifier: HP x2, fire delays x0.7, double points, `:elite` sprite variant (orange); the elite Gunner fires 3 aimed bullets in a ±10 degree fan and one extra volley, the elite Bulwark a 5-bullet fan. Enemies fire only when fully on screen, the first shot is staggered by 0.4-1.2 s, and no enemy fires while 150 enemy bullets are in flight (`ENEMY_BULLET_CAP`).

**Telegraphs** are events (`telegraph_start`, with the target point and the duration): the renderer blinks the enemy and draws a dashed red line that marches to the target (Gunner, with a reticle closing on the aim point) or along the lane (Charger), brighter and blinking in the last third. The line is a primitive of the view, not particles, so it stays visible with particles off; it follows the aiming enemy and disappears if the enemy dies. They last at least 0.5 s on every difficulty (1.5x on Easy).

**Damage** goes through a single function (`World.damage_enemy`): a bullet deals 1, a missile spends its 5 damage points on the enemies it crosses, a bomb and ramming kill outright. On a kill it awards the points (half when rammed, x2 for elites, x2 for bomb kills from bomb level 4), updates the per-weapon counter, rolls the drop and emits `enemy_killed` with its cause (`bullet`, `missile`, `bomb`, `ram`). A hit that does not kill emits `enemy_hit` and the enemy flashes. Ramming an enemy destroys it (half points, no drop) and damages the ship.

### Obstacles

**Asteroids** are destructible and come in **fields** (hazard events), not one at a time: the first field at 15 s, then one every 28-40 s; a field lasts 5 s and drops an asteroid every 26 frames (one less per rank, down to 14), at 0.9-1.6 px/frame (scaled by the rank) with a slight vertical drift; waves planned during a field get half their budget.

| Size (hitbox) | HP | Spawn weight |
|---|---|---|
| `asteroid_s` (10x10) | 2 | 45% |
| `asteroid_m` (16x16) | 4 | 35% |
| `asteroid_l` (26x26) | 8 | 20% |

Asteroids absorb bullets (each bullet deals 1 damage and disappears), give 25 points when destroyed, and a large one splits into two small ones drifting apart. Missiles ignore them. A bomb always destroys every asteroid (25 points each, no split). Colliding with an asteroid damages the ship without destroying the asteroid.

### Power-ups & Upgrades

Enemies destroyed by bullets or missiles have a **10% drop chance**, with a **pity** rule: the 12th kill in a row without a drop always drops one (`POWERUP_PITY_KILLS`). The Bulwark always drops (also when bombed); other bomb kills and rams never drop. The type is weighted towards the lowest track of the ship that made the kill: weight `base × (5 - level + 1)²`, with base 1 for engine, weapon and shield and 0.5 for bomb. Power-ups (12x12 hitbox) drift left at 1 px/frame (clamped only vertically) and disappear past the left edge. A power-up of a track already at level 5 (or a missile pickup with 5 missiles in stock) gives 250 points instead; shield and bomb pickups still add 1 shield point / 1 bomb.

| Type | Effect per level (0 → 5) |
|------|--------|
| **Engine** | Speed +8% per level (x1.40 at level 5) |
| **Weapon** | Bullets per volley 1-2-2-3-3-4, fire delay 250-240-225-210-195-180 ms; the weapon tier (ship sprite `ship_t1`..`ship_t6`, muzzle flash, shot sound) is level + 1 |
| **Shield** | Shield points 0-1-1-2-2-3 (a pickup adds 1 point), invincibility 2.0 s + 0.2 s per level |
| **Bomb** | Bomb capacity 0-1-1-1-2-2 (a pickup adds 1 bomb); level 3: spawn freeze 1 s; level 4: double score on bomb kills; level 5: protective field 2 s |

The bullets of a volley are spread vertically (offsets 0 / ±5 / 0, ±9 / ±5, ±13 px), so more bullets mean more coverage more than more damage on one target.

### Weapons

- **Bullets**: 6 px/frame, 10x4 hitbox, fired from `rect.right + MUZZLE_DX` (2 px), 1 damage. Each bullet hits the first living enemy it touches, otherwise the first asteroid
- **Missiles**: light homing and piercing (`src/missile.py`): 5 px/frame, turning at most 3 degrees per frame towards the nearest enemy ahead that it has not hit yet; 5 damage points in total, spent on the enemies it crosses (each takes what it needs, up to what is left), 4 s of life. Ammo comes from missile pickups that spawn from the right edge every 10 s (constant), at most 5 missiles in stock
- **Bombs**: kill every enemy (points, x2 from bomb level 4), clear every enemy bullet and destroy every asteroid; bomb level 3+ freezes the director (waves and fields slide, missile pickups do not) for 1 s, level 5 gives the ship a 2 s protective field

### Rank and Waves

The Endless content comes from `EndlessDirector` (`src/sim/director.py`). The **rank** starts at 1 and rises by one every **25 s** of game time (never from score). Up to rank 30 it scales (per rank above 1): enemy speed +3%, enemy fire rate +18%, enemy bullet speed +3.5% (2.8 px/frame at rank 1 on Normal), wave budget +3 threat points (5 at rank 1), wave interval -5 frames (130 at rank 1, at least 45), asteroid field density; beyond rank 30 only the **elite share** keeps growing (0 up to rank 2, then +3% per rank up to rank 30, +1% per rank after it, at most 90%). Every 2 ranks the director emits a `biome_change` event; every rank a `level_up` event (the HUD still says LEVEL).

**Waves**: every interval the director spends the wave budget on up to 3 groups, 45 frames apart. Each group is one archetype among those unlocked (Drone, Weaver, Diver and Gunner from rank 1, Charger from rank 2, Bulwark from rank 3), drawn with weights that shift towards Gunners and Chargers as the rank grows, in a **formation** from `src/sim/patterns.py`: `line` (a vertical wall), `column` (single file in one lane), `vee`, `stagger` (zig-zag) and `pincer` (half from the top edge, half from the bottom, used by Divers). Formations are pure functions (count and height to spawn slots), reused by the campaign. The maximum group size grows with the rank (e.g. Gunners 2, +1 every 4 ranks).

**Speed caps**: no threat moves faster than 4 px/frame (it takes at least 0.5 s to cover 120 px); the Charger's charge (capped at 6 px/frame) is always preceded by its 0.5 s telegraph.

### Difficulty Levels

`World(difficulty=...)` (`src/sim/difficulty.py`); training always uses Normal:

| | Easy | Normal | Hard |
|---|---|---|---|
| Starting lives | 5 | 3 | 2 |
| Enemy bullet speed | x0.8 | x1 | x1.2 |
| Enemy fire rate | x0.7 | x1 | x1.3 |
| Telegraph duration | x1.5 | x1 (0.5 s) | x1 (never below 0.5 s) |
| Auto-bomb on a lethal hit | yes | no | no |
| Extra elite share | 0 | 0 | +15% |
| Score multiplier | x0.5 | x1 | x1.5 |
| -1 weapon level on death | no | yes | yes |

### Balance

`tools/balance_report.py` plays `GameEnv` on every difficulty with the three reference policies of the golden (random, always-shoot standing still, and the hand-written `threshold_policy` that dodges by lanes), 20 seeds each, episodes capped at 300 s. Targets on Normal: random 25-40 s, always-shoot 30-50 s, threshold 150-300 s on average, i.e. the game is beatable for a long time by a player that dodges (the threshold band was 120-240 s with observation version 3; the same idea of policy on the version 4 vector survives much longer on the same rules, and its lower bound is also the gate before training). Table on observation version 3 (M3, seeds 5000-5019; random and always-shoot do not read the observation and are unchanged on version 4):

| difficulty | policy | mean s | median s | min-max s | reached 300 s | score | rank | kills |
|---|---|---|---|---|---|---|---|---|
| easy | random | 57.4 | 51.4 | 38-82 | 0/20 | 2823 | 2.8 | 40 |
| easy | shoot | 55.4 | 48.8 | 29-120 | 0/20 | 2532 | 2.6 | 32 |
| easy | threshold | 250.3 | 273.3 | 107-300 | 4/20 | 91134 | 10.6 | 637 |
| normal | random | 31.3 | 31.4 | 12-60 | 0/20 | 2100 | 1.7 | 16 |
| normal | shoot | 36.1 | 32.6 | 15-69 | 0/20 | 2196 | 2.0 | 15 |
| normal | threshold | 166.6 | 127.1 | 33-300 | 2/20 | 92208 | 7.2 | 356 |
| hard | random | 27.3 | 25.2 | 9-53 | 0/20 | 3192 | 1.6 | 15 |
| hard | shoot | 26.5 | 23.4 | 9-58 | 0/20 | 2060 | 1.6 | 8 |
| hard | threshold | 113.2 | 91.2 | 18-296 | 0/20 | 76959 | 5.0 | 196 |

On 60 seeds Normal gives random 35.2 s, always-shoot 36.3 s and threshold 188.8 s (9 of 60 reach 300 s). Without bombs the threshold policy averages ~137 s: bombs (rarer drops, capacity 2) are its panic button.

With observation version 4 (M4: time-to-impact lanes, target lanes, telegraph warning; rules unchanged) the threshold policy, same 20 seeds, averages **253.4 s** on Normal against 166.6 s for the version 3 policy (random and always-shoot rows unchanged):

| difficulty | policy | mean s | median s | min-max s | reached 300 s | score | rank | kills |
|---|---|---|---|---|---|---|---|---|
| easy | threshold | 272.4 | 286.4 | 155-300 | 8/20 | 91690 | 11.6 | 666 |
| normal | threshold | 253.4 | 276.3 | 82-300 | 6/20 | 154012 | 10.8 | 587 |
| hard | threshold | 188.6 | 188.9 | 46-300 | 1/20 | 141997 | 8.2 | 357 |

---

## AI / Machine Learning System---

## AI / Machine Learning System

### Architecture Overview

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
│  │  │  own RNG) │  │ (36-dim)   │  │                     │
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
- `GameEnv` (`src/game_env.py`): a thin training wrapper around a one-ship `World` (`reset(seed)` / `step(actions) -> (obs, reward, done)`; with `partner=policy` a two-ship `World` whose second ship is driven by that policy), adding only the per-step reward, the wasted missile/bomb counters of the fitness and, with `render=True`, the same renderer as the game (`WorldView`);
- `Game` (`src/game.py`) single player: a one-ship `World` driven by `InputManager`;
- `Game` coop: a two-ship `World`, the second ship driven by the network through `NetworkController` (`src/ai/controller.py`, the only decoder of the network outputs).

Rendering, effects, audio, HUD, hit-stop and pause stay outside the core: `WorldView` (`src/gfx/view.py`) turns the entities into sprite items for `Renderer` (`src/gfx/renderer.py`: atlas sprites centred on the hitbox, emissive layer and bloom, palette placeholders for kinds without a sprite) and turns events into explosions, particles, shake and flash (with their own RNG); `GameAudio` (`src/sounds.py`) turns events into sound effects. A test checks that the state hash is identical with rendering, events, effects and bloom on or off. `tools/record_golden.py --check` replays 24 recorded episodes (`tests/golden/golden_v3.json`, rules version 3) (8 seeds × 3 policies: random, always-shoot and the hand-written threshold policy) and checks the state hash every second of game time bit for bit, so a rule change cannot slip in unnoticed; another test replays episodes in separate processes and gets the same hashes. The hash includes the observation, so the file was re-recorded for observation version 4 with the rules unchanged: the random and always-shoot episodes (which do not read the observation) kept the same observation-free hashes and final values. `GameEnv` runs about 10,800 steps per second with the always-shoot policy (`tools/bench_sim.py`, one core of an 8-core machine, measured side by side with the code before M4, which made ~9,800): the `World` step alone went from ~16,700 to ~21,900 steps per second (+31%), while the 36-value observation costs about the same as the old 28-value one (~30 µs per step), so most of the gain of the core is spent on the richer observation. Entities derive from `SimSprite` with `rect` as a plain attribute instead of pygame's property, groups are `SimGroup` (`bool`/`len`/iteration without temporary lists, `src/sim/sprites.py`), collisions with the ship use one `Rect.collidelist`, and the observation is built in a single pass per group with an early horizon check.

The simulation advances in fixed steps of `1000 / FPS` ms with `dt = 1.0`: each `GameEnv.step()` is one step, while `Game.run()` accumulates real time and runs one step per elapsed `1000 / FPS` ms (at most 5 per rendered frame; after a stall the excess time is dropped, so the game slows down instead of letting entities jump through each other). Entities keep a sub-pixel remainder and move their rect by `round()`, so fractional speeds (enemies, asteroids, angled enemy bullets, engine upgrades) are not truncated: effective speeds match the declared values and are identical in play and in training. Game timers (spawns, cooldowns, invincibility) use the world's ticks everywhere.

### Neural Network I/O

**36 Inputs** (observation layout version 4, the final one, `OBS_VERSION` / `OBS_SIZE` in `src/sim/obs.py`; built by `build_observation()`, shared by `GameEnv`, session replay, the Coop AI ship and the demos; positions are divided by the logical screen size 640x360, other values are scaled to 0-1, missing entities are zero-padded):

| Index | Group | Description |
|-------|-------|-------------|
| 0-11 | Player state | Position (x, y), lives / 5 (`LIVES_CAP`), shield HP / max, invincibility flag, missiles / 5 (`MISSILE_CAP`), bombs / 2, rank / 30 (the director's soft cap), shoot cooldown, weapon/engine/shield upgrade levels (/5) |
| 12-18 | Lane danger (time to impact) | Horizontal bands `LANE_HEIGHT` (20 px) high, centred on the ship (index 15) and 3 above / 3 below: `1 - t / 1.5 s` for the first enemy, asteroid or enemy bullet that will reach the ship's front edge in that band, where `t` is the gap divided by its closing speed (`IMPACT_HORIZON` = 90 steps) and the band is the one the threat will be in at that moment (its `vy` projected: aimed bullets, Divers, drifting asteroids); 1 when already overlapping; standing bodies (a holding Gunner, an aiming Charger) count with a minimum closing speed of 0.5 px/step, so they matter only when close; bands outside the screen read 1 (blocked) |
| 19-25 | Target lanes | Same bands (ship = 22): `1 - distance / 640` of the nearest enemy ahead in the band, i.e. where a straight shot would hit |
| 26-27 | Nearest enemy | Relative dx, dy |
| 28-30 | Nearest upgrade power-up | Present flag, relative dx, dy (weapon/engine/shield/bomb drops) |
| 31-32 | Nearest missile pickup | Relative dx, dy |
| 33 | `missile_value` | HP of the on-screen enemies ahead of the ship / 5 (a missile's damage), capped at 1 |
| 34 | `screen_threat` | (enemies + enemy bullets + asteroids on screen) / 30, capped at 1: what a bomb would clear |
| 35 | Telegraph | 0 if no telegraph threatens the ship, else 0.5 + 0.5 × progress of the most advanced one (1 = about to fire or charge): Gunners aiming within 24 px of the ship's centre, Chargers locked on its height |

Enemy velocities are derived from the archetype and its state (a Charger's charge, a Gunner holding or leaving, a Diver's vertical speed); an unknown kind uses its `vx`/`vy` if it has them. Compared with version 3 (the version 2 layout with 28 values on the 640x360 world), distance lanes treated a fast bullet far away like a slow asteroid nearby, never cleared for a holding Gunner and showed an aimed bullet in the lane where it was instead of where it would arrive; the hand-written threshold policy on the version 4 vector survives 253 s on average on Normal against 167 s on version 3 (see Balance).

Version 1 (52 inputs: 3 nearest enemies, asteroids and bullets by distance with dx, dy, speed and size, one power-up of any kind) left "is something coming at me in my lane?" to the network: after ~800 generations the population still sat at the left edge, read a median of 6-14 inputs and collected ~1 power-up per game. A hand-written threshold policy that reads only the version 2 vector scores 8427 points and survives 171 s on average (24 fresh seeds, 12 power-ups per game), against 3482 points and 60 s for the best version 1 genome. Genomes, checkpoints and human sessions carry the observation version (`genome.obs_version`, the checkpoint config's `obs_version`, the session's `obs_version`): those of another version are ignored by the trainer and refused by Coop mode. The version 1 state was moved to `ai/archive_obs1/`, the version 2 state (checkpoints, `best_genome.pkl` and sidecar, history, human session) to `ai/archive_obs2/`. The `threshold_policy` in `src/ai/controller.py` (always fire; dodge to the safer adjacent lane when the ship's lane is about to be hit or a telegraph aims at it; otherwise chase pickups or line up with the best reachable target lane; missile when `missile_value` is high; bomb when the three central lanes are blocked or the screen is full) is the reference for the golden, the balance report, the demos without a genome and the training wingman.

**5 Outputs** (decoded by `decode_actions` in `src/ai/controller.py`, for training and for the Coop AI ship):

| Output | Threshold | Action |
|--------|-----------|--------|
| `out[0]` | < -0.2 / > 0.2 | Move up / Move down |
| `out[1]` | < -0.2 / > 0.2 | Move left / Move right |
| `out[2]` | > 0.3 | Shoot |
| `out[3]` | > 0.5 | Fire missile (held, at most one every 0.5 s) |
| `out[4]` | > 0.5 | Detonate bomb (rising edge) |

In `GameEnv._apply_actions` and for the Coop AI ship, a missile is fired whenever the decoded action is True and at least `AI_MISSILE_INTERVAL` (500 ms) have passed since the previous AI missile, so a network that keeps the output high uses its missiles as it collects them. The bomb fires only on the step in which the decoded action goes from False to True, like a human key press: holding the output high does not empty the stock on consecutive steps. `tanh` is the only `activation_options` value, so activation mutations can no longer turn an output into `sigmoid` ([0, 1]) or `relu` ([0, ∞)), which cannot go below -0.2 (no up/left); nodes of older genomes that already use them still load and run, and are replaced by `tanh` when their activation mutates.

### Fitness Function

Fitness is computed by `_compute_fitness(env)` in `src/neat_trainer.py` from the statistics counters of `GameEnv` at the end of each episode; a genome's fitness is the **mean over the episodes it played** (2 or 4 per generation, see Training Pipeline). Multi-component fitness with 18 terms (the game score itself is not a term); the weights are constants at the top of `src/neat_trainer.py` (`KILL_WEIGHT`, `RANK_WEIGHT`, ...). Time-based terms are in seconds of game time (`frames / FPS`), so the weights do not depend on `settings.FPS`:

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
        - idle_seconds × 5             # time in which the ship did not move
        + dodges × 4                   # close passes survived (see below)
        + near_misses × 1              # sprites that came within 30 px
        + max(0, approach_seconds) × 10 # net time spent moving towards the nearest power-up
        - shots_fired × 0.01
```

The weights were calibrated on the threshold policy (8 seeds, 262 s on average): bullet kills ~5600 (+1600 accuracy), rank ~3400, power-ups ~4100, bombs ~1400, survival ~800, lives ~-1100, idle ~-700, about 19,300 in total (17,800 in the wingman episode); random and always-shoot score between -600 and +100. With version 8 (×50 per kill, `level² × 50` on the stepped rank) kills were worth ten times survival and rank, and the rank term was a staircase with 25 s steps.

`FITNESS_VERSION` (currently 9, M4: rules version 3, observation version 4, the weights above, the continuous rank, wasted missiles/bombs, the wingman episode and successive halving; 8 was the version 7 formula on the 640x360 rules, version 6 that formula with observation version 2, version 7 raised the episode cap from 180 s to 300 s) identifies this formula together with the `GameEnv` rules, the evaluation protocol and the validation suites; it must be incremented whenever any of them changes (see Checkpointing & Persistence).

How the counters are measured (per ship, in `World`; `GameEnv` exposes those of its ship):
- **Kills**: `enemies_killed` counts bullet kills, `missile_kills` missile kills, `bomb_kills` the enemies cleared by a bomb (all counted by `World.damage_enemy`); rammed enemies go to `ram_kills`, which the fitness does not use, and destroyed asteroids to `asteroids_destroyed`.
- **Wasted missiles and bombs** (counted by `GameEnv`, not by the `World`): a missile is wasted when it leaves its group (off screen or at the end of its 4 s life) without having hit anything; a bomb is wasted when the step it was dropped in killed no enemy, destroyed no asteroid and there were no enemy bullets to clear.
- **Idle**: a frame is idle when the ship's rect did not change after the movement and the screen clamp, so holding a direction against an edge counts as idle.
- **Power-up approach**: a net counter: `+1` for a frame in which the ship's own movement brings it closer to the nearest power-up, `-1` for a frame in which it moves it away, measured against the power-up's position before it drifts (power-ups drifting towards a still ship do not count). Oscillating near a power-up therefore earns nothing; the fitness uses the balance clipped at 0.
- **Near-miss**: an enemy, asteroid or enemy bullet counts once, the first time its center comes within 30 px of the ship's center (the mark is a per-ship bit stored on the sprite).
- **Dodges**: an enemy or asteroid that leaves the screen after a near-miss without having hit the ship; enemies destroyed by any weapon or by ramming never count, nor do asteroids that hit the ship.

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

**Early termination** (constants in seconds converted with `FPS`, `EARLY_STOP_*`, shared by headless workers and visual mode through `_early_stop()`): from 6 s (`EARLY_STOP_MIN_FRAME`, 360 frames) the episode is checked every 5 s (`EARLY_STOP_INTERVAL`, 300 frames), i.e. at frame 600, 900, 1200, … The genome is stopped if, from generation 10 (`EARLY_STOP_LIVES_GEN`), it has lost 2 of its 3 lives (`EARLY_STOP_MAX_LIVES_LOST`), or if it has been idle (not moving, edges included) for at least 70% of the frames (`EARLY_STOP_IDLE_RATIO`) and has already lost a life. Standing still alone does not stop a run: the threshold policy is idle for 90-95% of its first 10 s and 60-80% of its first two minutes (it only moves to dodge and line up), and with the idle ratio alone it was cut at 10 s (fitness ~130 instead of ~10,000), which rewarded jitter over dodging. Validation episodes have no early termination.

### Imitation Learning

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

### Training Pipeline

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
2. For each generation:
   a. Evaluate the genomes on the same 4 episodes (common random numbers: seeds generation × 1000 + k,
      new each generation; EPISODES_PER_GENOME), in two rounds (successive halving, HALVING):
      - round 1: every genome plays the first 2 episodes (solo)
      - round 2: the best half by round-1 mean (HALVING_KEEP) plays the other 2; the last one
        (PARTNER_EPISODE = 3) is a co-op episode beside a scripted wingman (threshold_policy as
        ship 1: enemies aim at the nearest ship, the wingman kills, picks up and dies; the
        network stays ship 0, the primary one)
      - fitness = mean of the episodes played (2 or 4): an unbiased estimate of the same mean,
        just noisier for the genomes that were already below the median
      - headless: persistent multiprocessing.Pool, imap_unordered (chunksize=1), one task per
        genome and round; the imitation bonus is computed in round 1
      - visual: serial, in-process, rendering 1 frame out of 4, same rounds
      - Each evaluation: compile the genome's FeedForwardNetwork into a generated Python function
        (same outputs as neat's activate(), about 2x faster) → run the GameEnv episodes
      - Episode length cap: 30 s → 300 s of game time (1800 → 18000 frames at FPS = 60),
        linear over the first 50 generations (180 s up to fitness version 6: with observation
        version 2 the best genomes survived 165-171 s and the population score stopped
        improving once the cap was reached, at generation 50)
      - Integer ticks and the World's private RNG make every evaluation deterministic
   b. Apply imitation learning bonus (from gen 10; headless: computed in the workers)
   c. Validation in two stages, full episodes (18000 frames, no early termination, no imitation):
      - selection: the 5 genomes with the highest game fitness (without imitation) play the
        10 fixed VALIDATION_SEEDS
      - confirmation: if the best selection mean beats the record, that genome plays the 40
        fixed CONFIRMATION_SEEDS and replaces ai/best_genome.pkl if its confirmation mean beats
        the record (the record is the confirmation mean of best_genome.pkl)
      (headless: in the Pool; genomes already played in the session, e.g. elites, are cached)
   d. Adjust the compatibility threshold towards 5-10 species (Anti-Stagnation)
   e. Append the generation to ai/training_history.jsonl and refresh the dashboard data
   f. NEAT reproduction + speciation (neat-python)
   g. Checkpoint every 10 generations (only the last 2 kept), and on interruption
```

**Parallelization**: The `Pool` is created once per training run. Each worker process initializes with `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy` and a 1×1 display for headless Pygame operation, receives the imitation samples and the human action frequencies through the pool initializer, and lowers its priority to `BELOW_NORMAL` on Windows. Genome evaluation and validation episodes are distributed via `pool.imap_unordered()`; the summary screen is redrawn (and `ESC`/`D` polled) every 5 completed genomes and after every validation episode.

**Cost** (8-core machine, 7 workers, measured on the checkpoint-80 population): about 150 worker-µs per game frame; a generation of 200 genomes × 2 episodes took ~13 s plus ~5 s of validation while genomes die early (~1500 frames per episode), and would take ~95 s plus up to ~12 s of validation if every episode reached the 180 s cap. With 4 episodes per genome the evaluation time doubles; a confirmation (40 full episodes) adds roughly 8 s to the generations that need one. With observation version 2 and the 180 s cap, a generation took ~200 s from generation 50 on (most of the top genomes reached the cap); the 300 s cap makes the late generations longer, in proportion to how long the genomes survive. With M4 (observation version 4, ~25% faster simulation) the wingman episode costs ~1.4× a solo episode (second ship and its observation, slightly longer runs: +~10% per generation), while successive halving saves the last two episodes of the worse half of the population (the genomes that survive without scoring are the expensive ones; those that die fast are already cut by the early stop). Measured on the generation-11 population of the dry run below, with every genome playing all 4 episodes: halving plays 23% fewer steps, and none of the 10 best genomes by 4-episode mean would have been cut after round 1. The wingman episode averaged a slightly higher fitness than the solo ones (690 against 591: the wingman draws fire), a small bonus that only the genomes of round 2 receive.

**Dry run** (M4, `train()` from a script with every path redirected to a temporary folder, 60 genomes, 7 workers shared with other jobs, 10 generations in 389 s; resumed from `neat-checkpoint-10` for 2 more generations with the record read back from the sidecar):

| gen | mean fitness | median | best | selection mean | record | survival s | kills | species | s/gen |
|---|---|---|---|---|---|---|---|---|---|
| 0 | -374.0 | -364.0 | 121.8 | 31.7 | -202.4 | 19.5 | 1.7 | 1 | 20 |
| 1 | -228.1 | -144.4 | 247.3 | 383.5 | 259.3 | 20.7 | 2.6 | 1 | 19 |
| 2 | -190.5 | -111.3 | 315.8 | 835.9 | 627.7 | 25.2 | 5.3 | 1 | 22 |
| 3 | -71.4 | -54.1 | 672.5 | 835.9 | 627.7 | 33.0 | 9.0 | 1 | 21 |
| 4 | -116.5 | -123.3 | 786.8 | 1346.1 | 1189.5 | 37.1 | 10.5 | 1 | 37 |
| 5 | 164.4 | 155.1 | 1042.3 | 1846.6 | 1876.1 | 46.7 | 20.5 | 1 | 52 |
| 6 | 86.1 | -26.7 | 1222.6 | 1846.6 | 1876.1 | 49.0 | 21.3 | 3 | 31 |
| 7 | 289.4 | 218.3 | 1263.2 | 2532.1 | 2480.0 | 49.6 | 27.7 | 5 | 53 |
| 8 | 437.4 | 429.7 | 1470.5 | 2473.8 | 2480.0 | 60.3 | 34.4 | 5 | 53 |
| 9 | 372.7 | 128.1 | 1707.3 | 3199.6 | 2857.1 | 58.5 | 32.8 | 8 | 78 |

(population means of survival and kills; the hand-written threshold policy scores ~13,700 on the confirmation suite). How to run the real training, how long it takes and when to stop: [docs/AI_TRAINING.md](docs/AI_TRAINING.md).

### Training Dashboard

`dashboard/index.html` is a self-contained page (vanilla JavaScript and SVG charts, no external libraries, works offline from `file://`). Training opens it in the default browser (`DASHBOARD_AUTO_OPEN`) and `D` in the training window reopens it. It reads two scripts that `src/training_dashboard.py` writes next to it, atomically, loaded with `<script>` tags because browsers block `fetch` on `file://`:
- `dashboard/data.js` (`window.YS_DATA`), rewritten at the end of every generation: the whole history, the detail of the last generation (top 10 genomes, species table, record with per-seed fitness and fitness breakdown) and the training parameters, including the fitness components with their weights and descriptions (`FITNESS_COMPONENTS` in `neat_trainer.py`, kept next to `_compute_fitness`);
- `dashboard/live.js` (`window.YS_LIVE`), rewritten at most once per second: phase (`avvio`, `rivalutazione`, `valutazione`, `validazione`, `fermo`), progress, generation and the stamp of `data.js`.

The page polls `live.js` every 3 s and reloads `data.js` only when its stamp changes. The history is kept in `ai/training_history.jsonl` (one JSON line per generation, appended, committed like the other training state), so the dashboard also shows previous sessions; if a generation appears twice (resume from an older checkpoint) the last line wins. Each line holds: generation, fitness version, session, duration, episode cap, population fitness summary (mean, median, 10th/90th percentile, min, max, sd), game statistics averaged over the population and over the top 10% by fitness (score, survival seconds, level, lives lost, kills per weapon, missiles collected/fired, bombs used, power-ups, idle %, accuracy), mean fitness components, the generation's best genome, the best of the selection stage (mean, sd and game statistics on the validation seeds), the confirmation played in the generation if any (same fields, on the confirmation seeds), the record and the record's game statistics, species (count, threshold, max stagnation, size per species) and network size (mean/max nodes and enabled connections).

Sections: status bar (live phase and progress), a plain-language verdict (record improvements, population trend, how the record plays, behavior warnings, species, speed), six indicator cards with sparklines, progress (record, best of the selection stage and confirmations, population fitness with rolling mean and 10–90% band, the record's per-seed confirmation fitness), gameplay (score, survival, level, kills per weapon), behavior (idle time, accuracy, lives lost, missiles, bombs, power-ups), fitness breakdown (record vs population mean, and the main components over time), species (stacked sizes and table with stagnation), networks and timing, the last generation's top 10, and a glossary with the training parameters. Trend badges compare the mean of the last 15 generations with the previous 15 and report "stable" when the difference is within the generation-to-generation noise (|z| < 2); the verdict and the trends use only the current `FITNESS_VERSION`, and charts mark version changes and resumed sessions with dashed lines. The range selector (last 50, last 200, all generations) and the theme (auto, light, dark) are stored in the browser's `localStorage`. The page is in English (`lang="en"`): from fitness version 9 the labels, weights and descriptions in `FITNESS_COMPONENTS` are in English and `COMPONENTS_EN` in the page repeats them by key (plus the components of older versions, whose Italian weights are translated word by word), falling back to the trainer text for a key it does not know. The training parameters also carry the wingman episode and the halving settings, and every history line the halving round of its generation (`halving`: episodes per round, genomes in round 2).

### NEAT Hyperparameters

From `ai/neat_config.txt`:

| Parameter | Value | Notes |
|-----------|-------|-------|
| Population size | 150 | Forced to 200 in headless training (`HEADLESS_POP_SIZE`) |
| Fitness criterion | max | `fitness_threshold = 99999`, `no_fitness_termination = True`, `reset_on_extinction = True` |
| Initial topology | 36→5 fully connected (`full_direct`) | No hidden nodes, feed-forward (`num_inputs` = `OBS_SIZE`) |
| Activation | tanh | Only option (`activation_options = tanh`): sigmoid/relu nodes of older genomes mutate back to tanh |
| Aggregation | sum | Not mutated |
| Weight mutation rate | 40% | Power 0.5, replace rate 10%, range ±5 |
| Bias mutation rate | 70% | Power 0.5, replace rate 10%, range ±5 |
| Connection add prob | 70% | Structural growth (was 40%: after pruning most new links go to the inputs, and a single input link to the vertical output was worth up to +600 fitness) |
| Node add prob | 35% | Hidden neuron insertion |
| Connection delete prob | 20% | Pruning |
| Node delete prob | 10% | Simplification |
| Compatibility threshold | 3.0 | Initial species boundary for a new run (adjusted at runtime towards 5-10 species; a resumed run keeps the adapted value) |
| Compatibility coefficients | disjoint 1.0, weight 0.5 | |
| Stagnation limit | 25 gens | Per-species patience (`species_fitness_func = mean`) |
| Species elitism | 3 | Species protected from stagnation removal |
| Elitism | 3 | Top genomes preserved per species |
| Survival threshold | 20% | Only top 20% reproduce |
| Min species size | 3 | Prevents tiny species |

### Anti-Stagnation Mechanisms

1. **Speciation control** (`_check_and_fix_stagnation()`, after every generation): the compatibility threshold keeps the number of species between `SPECIES_TARGET_MIN` (5) and `SPECIES_TARGET_MAX` (10). It is calibrated on the pairwise distance matrix of the generation just evaluated: a greedy speciation from scratch (same rule as `DefaultSpeciesSet`) gives, by bisection, the thresholds that would form 10, 7 and 5 species. With fewer than 5 species the threshold drops to the 7-species value, with more than 10 it rises to it (existing species stay and disappear only through stagnation), otherwise it is clamped between the 10- and 5-species values (bounds 0.3-8.0). It never drops by more than `THRESHOLD_MAX_DROP` (15%) per generation, while it may rise freely: mutated children are farther apart than the parents the calibration is computed on, and an extra species lives at least `max_stagnation` generations (on a fresh start, with near-identical distances, a single drop from 3.0 to 0.56 created 36 species out of 60 genomes). The change applies to the next speciation, also after a resume. A fixed 5% step per generation reacted to the species count, which changes late, and made it oscillate between 3 and 12
2. **Pruning of unexpressed genes** (`_prune_unexpressed()`, after the evaluation): disabled connections, hidden nodes with no path to an output and their links are deleted. The compiled network is bit-identical; without pruning genomes carried ~90 nodes and ~440 connections with only ~13 expressed, `mutate_add_connection` (which picks the target among all nodes) almost always hit dead genes, and the population read a median of 6 of the 52 inputs. The history field `net.inputs_mean` (dashboard chart "Input usati") tracks it
3. **Species stagnation** (neat-python `DefaultStagnation`): species whose mean fitness does not improve on their best for 25 generations are removed (the 3 best species by current mean fitness are always protected)
4. **Noise reduction**: common seeds for the whole generation and a 4-episode mean make species fitness and elites less dependent on a lucky episode (with 2 episodes, only 6 of the top 20 genomes on one pair of seeds were in the top 20 on another pair). On top of that (`_average_fitness()`), a genome's fitness is the mean over every generation it has played: elites are carried over unchanged and replay the new seeds, so their fitness converges while new genomes keep their 4-episode mean. Even on common seeds the fitness difference between two networks varies by ~1100 per episode (the game diverges as soon as the actions differ), so a useful mutation worth ~+600 was about one standard error

The former injection of fresh/mutated genomes on fitness plateaus was removed: it ran inside the evaluation callback, left genomes without fitness (neat-python's `Population.run()` raises `RuntimeError`) and the injected genomes never reached reproduction.

### Checkpointing & Persistence

| File | Format | Content |
|------|--------|---------|
| `ai/neat-checkpoint-{N}` | gzip-compressed pickle | Full NEAT state: generation, config (with `fitness_version`), population, species, random state |
| `ai/best_genome.pkl` | Pickle | The genome with the best confirmation mean (used for Coop mode) |
| `ai/best_genome_meta.json` | JSON | Validation record of `best_genome.pkl` on the confirmation suite: `validation_mean`, per-seed fitness, mean statistics (`validation_stats`), `validation_seeds` (the confirmation seeds), `max_frames`, `fitness_version`, `genome_key`, generation, timestamp |
| `ai/training_history.jsonl` | JSON Lines | One line per evaluated generation, read by the training dashboard (see Training Dashboard) |
| `ai/human_sessions/session_*.pkl` | Pickle | Session version 4: `{version, rules_version, seed, inputs, score, num_frames, timestamp, obs_version}`, `inputs` one byte per step |
| `ai/archive_obs1/`, `ai/archive_obs2/` | | State of the previous observation versions (not used at run time) |
| `scores.json` | JSON | Leaderboards, schema 2: `{"version": 2, "tables": {"endless:normal:solo": [...], "endless:normal:coop": [...]}}`, top 10 per table (`name`, `score`), UTF-8, written atomically (temporary file + `os.replace`). Personal data, **not versioned** (ignored by git; from the executable it lives in `%LOCALAPPDATA%\YellowStar`). A version 1 file (one list) is migrated once into `endless:normal:solo` and copied to `scores_v1.json`. A missing, empty or invalid file reads as empty leaderboards (malformed entries are skipped); an unparsable file is renamed to `scores.json.bak` before the next save; if the file cannot be written the score is not saved and the game goes on |

Checkpoints are saved every 10 generations by `_RollingCheckpointer` (the first one right after the first generation of a resumed run), and also when training is interrupted with `ESC`, by closing the window or with Ctrl+C, if at least one generation was completed in the session. Each checkpoint is written to a temporary file (`neat-checkpoint-tmp`) and renamed, so an interrupted write never leaves a truncated checkpoint; the rotation keeps the 2 most recent up to the one just saved (`MAX_CHECKPOINTS = 2`). On startup the readable checkpoint with the highest generation is resumed: unreadable files are skipped with a warning and non-numeric suffixes (e.g. `.bak`) are ignored.

`ai/best_genome.pkl` (same format as before: a pickled `DefaultGenome`) and its sidecar are written atomically whenever a confirmed genome beats the record. If the sidecar is missing, refers to another genome, or was written with another `FITNESS_VERSION`, confirmation seeds or episode cap, the existing `best_genome.pkl` is re-validated at startup to set the record. These files are committed to the repository so training can continue across machines.

---

## Project Structure

```
Yellow-Star/
├── main.py                  # Entry point — initializes Pygame, runs the App (--shots, --selftest)
├── settings.py              # All game constants and configuration values
├── requirements.txt         # Python dependencies
├── run.bat                  # Windows launcher (activates venv + runs main.py)
├── scores.json              # Leaderboards (schema 2, generated, not versioned)
├── settings.json            # User settings (generated, not versioned)
├── save.json                # Campaign progress (generated, not versioned)
├── docs/GAMEPLAY.md         # Modes, campaign stages, bosses and mechanics
├── generate_enemies.py      # Utility: procedurally generates 16 enemy sprites (overwrites the PNGs)
├── CLAUDE.md                # Guidance for Claude Code (commands, architecture notes)
├── dashboard/
│   └── index.html           # Training dashboard (data.js and live.js are generated)
│
├── src/
│   ├── __init__.py
│   ├── sim/
│   │   ├── world.py         # World — the single simulation core (rules, damage, N ships)
│   │   ├── ship.py          # Ship — per-ship state and statistics counters
│   │   ├── enemies.py       # The 6 enemy archetypes (data and behaviors), elite modifier
│   │   ├── director.py      # EndlessDirector — rank, waves, asteroid fields, missile pickups
│   │   ├── patterns.py      # Reusable formations (line, column, vee, stagger, pincer)
│   │   ├── difficulty.py    # Easy / Normal / Hard table
│   │   ├── sprites.py       # SimSprite / SimGroup — fast pygame sprite and group, same semantics
│   │   ├── stage_director.py  # StageDirector (campaign script, boss, checkpoints), Loadout
│   │   ├── boss.py          # Boss engine: parts, phases, attacks, lasers, enrage, timeout
│   │   └── obs.py           # build_observation — the 36-value network input (version 4)
│   ├── content/
│   │   ├── stages.py        # The 7 campaign stages (timed waves, fields, drops, mid-boss)
│   │   └── bosses.py        # The 8 boss fights (airframes, parts, phases, attacks)
│   ├── save.py              # save.json: unlocked stages, per-stage records, campaign settings
│   ├── ai/
│   │   └── controller.py    # decode_actions, NetworkController, threshold_policy
│   ├── gfx/                 # Renderer, atlas, bitmap font, bloom, fx, biomes/, City biome,
│   │                        # view.py (WorldView: world + events -> frame), placeholder.py
│   ├── dims.py              # Fixed hitboxes per entity kind (logical px)
│   ├── display.py           # 640x360 SCALED + vsync display, F11 fullscreen
│   ├── input.py             # InputManager: keyboard + gamepad -> abstract actions
│   ├── audio.py             # AudioManager: pre-generated SFX and music, buses, ducking
│   ├── app.py               # App (one loop, one event.get, one flip), Scene, SceneManager
│   ├── scenes/              # Title, menu, campaign (select, intro, stage clear, continue,
│   │                        # victory), endless setup, gameplay, pause, results,
│   │                        # leaderboards, options, info pages, AI Lab, training, tour
│   ├── ui/                  # UI kit: theme, text, layout (8 px grid), widgets, hud.py
│   ├── strings.py           # Every UI string (English)
│   ├── user_settings.py     # settings.json: versioned, atomic, tolerant defaults
│   ├── game.py              # Game session on World (no own loop): input, listeners, pause, hit-stop
│   ├── player.py            # Player rect, movement, shooting, shield/bomb logic
│   ├── enemy.py             # Compatibility re-export of src/sim/enemies.py
│   ├── bullet.py            # Player bullet rect
│   ├── enemy_bullet.py      # Enemy projectile with angle-based movement
│   ├── missile.py           # Homing piercing missile + missile pickup
│   ├── asteroid.py          # Destructible asteroid (size, HP, drift)
│   ├── explosion.py         # Old procedural explosion (unused since the renderer effects)
│   ├── powerup.py           # 4 power-up types (Engine, Weapon, Shield, Bomb)
│   ├── upgrades.py          # UpgradeManager — 4 tracks × 5 levels
│   ├── parallax.py          # Background manager: biome rotation, crossfade, prebuild
│   ├── scores.py            # Leaderboards, schema 2 with migration
│   ├── sounds.py            # GameAudio: simulation events -> effects, biome music
│   ├── ship_sprites.py      # Old player ship sprites (unused)
│   ├── game_env.py          # GameEnv — training wrapper on World, per-step reward
│   ├── neat_trainer.py      # NeatTrainer — evolution loop, multiprocessing (I/O via TrainerUI)
│   ├── training_dashboard.py  # History and live state for the HTML dashboard
│   └── human_recorder.py    # Records sessions (seed + inputs) and replays them
│
├── ai/
│   ├── neat_config.txt      # NEAT hyperparameter configuration
│   ├── best_genome.pkl      # Best validated genome (for Coop mode, created by training)
│   ├── best_genome_meta.json  # Validation record of best_genome.pkl (created by training)
│   ├── training_history.jsonl # Per-generation training history (created by training)
│   ├── neat-checkpoint-*    # Population checkpoints (every 10 generations, last 2 kept)
│   ├── human_sessions/      # Recorded human play sessions (.pkl, version 4)
│   └── archive_obs1/, archive_obs2/  # State of the previous observation versions
│
└── assets/
    ├── gfx/                 # Sprite atlas (sprites.png, emissive page, sprites.json), icons
    ├── audio/               # Pre-generated SFX (.wav) and music (.ogg) with manifest.json
    └── images/              # Old PNG sprites (no longer loaded by the game)
```

---

## Configuration Reference

All game constants are defined in [settings.py](settings.py) (NEAT parameters are in `ai/neat_config.txt`; training constants such as `MAX_EPISODE_SECONDS`, `EARLY_STOP_*`, `HEADLESS_POP_SIZE`, `EPISODES_PER_GENOME`, `VALIDATION_*`, `IMITATION_*` and `FITNESS_VERSION` are at the top of `src/neat_trainer.py`). Speeds are in px per frame at 60 FPS:

### Display

| Constant | Value | Description |
|----------|-------|-------------|
| `SCREEN_WIDTH` | 640 | Logical width in pixels (the window is an integer multiple) |
| `SCREEN_HEIGHT` | 360 | Logical height in pixels |
| `FPS` | 60 | Target frame rate and simulation step (`1000 / FPS` ms) of both the game and the training virtual clock |

### Player

| Constant | Value | Description |
|----------|-------|-------------|
| `PLAYER_SPEED` | 3 | Base movement speed (px/frame) |
| `PLAYER_SHOOT_DELAY` | 250 | Base milliseconds between shots |
| `PLAYER_LIVES` | 3 | Starting lives of a `Ship` (the World passes the difficulty's lives) |
| `PLAYER_INVINCIBLE_TIME` | 2000 | Base post-hit invincibility (ms) |
| `LIVES_CAP` | 5 | Maximum lives |
| `EXTRA_LIFE_SCORES` / `EXTRA_LIFE_STEP` | (20000, 50000, 100000) / 100000 | Extra life thresholds |

Enemy archetypes, the director and the difficulty table are module constants of `src/sim/enemies.py` (`ARCHETYPES`, behaviors, `SPEED_CAP`), `src/sim/director.py` (`RANK_SECONDS`, `UNLOCK_RANK`, `WEIGHT`, wave budget and interval, elite share, hazard fields) and `src/sim/difficulty.py`.

### Projectiles & Weapons

| Constant | Value | Description |
|----------|-------|-------------|
| `BULLET_SPEED` | 6 | Player bullet speed (px/frame) |
| `ENEMY_BULLET_SPEED` | 2.8 | Enemy bullet speed at rank 1 on Normal (px/frame) |
| `ENEMY_BULLET_CAP` | 150 | Maximum enemy bullets in flight |
| `MISSILE_SPEED` | 5 | Missile speed (px/frame) |
| `MISSILE_TURN_DEG` | 3.0 | Maximum missile turn per frame (degrees) |
| `MISSILE_DAMAGE` | 5 | Total damage points of a missile |
| `MISSILE_LIFETIME` | 240 | Missile life (frames) |
| `MISSILE_POWERUP_INTERVAL` | 600 | Frames between two missile pickups (10 s) |
| `MISSILE_CAP` | 5 | Missiles in stock at most |

### Asteroids

| Constant | Value | Description |
|----------|-------|-------------|
| `ASTEROID_HP` | s 2, m 4, l 8 | HP per size |
| `ASTEROID_POINTS` | 25 | Points per destroyed asteroid |

### Power-ups

| Constant | Value | Description |
|----------|-------|-------------|
| `POWERUP_DROP_CHANCE` | 0.10 | 10% drop on enemy kill (bullet or missile) |
| `POWERUP_PITY_KILLS` | 12 | Guaranteed drop at the 12th kill in a row without one |
| `POWERUP_SPEED` | 1 | Drift speed (px/frame); the power-up disappears past the left edge |
| `MAXED_PICKUP_POINTS` | 250 | Points for a pickup of a maxed track |
| `BOMB_FREEZE_DURATION` | 1000 | Spawn freeze on bomb, bomb level 3+ (ms) |
| `BOMB_FIELD_DURATION` | 2000 | Protective field on bomb, bomb level 5 (ms) |

---

## Technical Details

### Display Scaling

`src/display.py` opens the window at the logical resolution 640x360 with `pygame.SCALED` and vsync (SDL picks the whole scale factor: x2 in a 1280x720 window, x3 in 1080p fullscreen) and sets `SDL_WINDOWS_DPI_AWARENESS=permonitorv2` and nearest scaling before `pygame.init()`. `F11` toggles fullscreen; going back to a window restores the window size saved before the toggle (SDL would leave it as large as the desktop), and the toggle is ignored where it is not supported (dummy video driver). Measurements are in `docs/spikes/display_640x360.md`.

### Rendering

`Game` and `GameEnv(render=True)` draw with the same `WorldView` (`src/gfx/view.py`) on a 640x360 surface:
- `Renderer` (`src/gfx/renderer.py`) takes items `(kind, rect, variant, frame)` and centres each sprite of the atlas (`assets/gfx/sprites.png`, built by `tools/build_assets.py`) on the entity's hitbox; emissive pixels go to a second buffer that the bloom (1/4 resolution) adds back as a glow. Kinds without a sprite yet are drawn with palette placeholders (`src/gfx/placeholder.py`: dark fill and emissive outline, built once per kind and size);
- the player ship sprite follows the weapon tier (`ship_t1`..`ship_t6` when present in the atlas), banks with the vertical movement, uses the `ai` variant for the Coop ship and a white `flash` variant right after a hit;
- enemies use their archetype sprite (`drone` ... `bulwark`, `:elite` variant), asteroids `asteroid_<size><shape>`; an enemy or asteroid that takes a non-lethal hit shows the white `flash` variant for 4 frames, an enemy in its telegraph lights up only its outline (`<kind>_charge` sprite drawn on top, 3 Hz, steady with reduced flashes), and `telegraph_start` draws a marching dashed red line to the target (independent of particles);
- explosions are renderer effects triggered by `enemy_killed` / `asteroid_destroyed` / `game_over` events (`explosion_s` / `_m` / `_l` by target size, plus particles), not simulation sprites; shake, flash and particles (`src/gfx/fx.py`) have their own RNG and can be switched off (`WorldView(bloom=..., shake=..., flash=..., particles=...)`);
- the bomb is a shockwave (`Fx.ring`) that crosses the screen: its victims are already dead in the simulation, but the renderer keeps their sprite and delays each explosion (up to 12 steps) until the wave gets there;
- bosses: sparks on every hit (grey, without the white flash, when the armour absorbs it), shockwave and wreckage on `boss_phase`, and a death in three beats (killing blow, chain of blasts, final explosion when the boss leaves the world); `Game` adds a freeze of 8 steps and 60 steps at half speed by skipping `World.step`, like the hit-stop. Lasers are `boss_laser` tiles (`warn` variant during the telegraph) as thick as the hitbox;
- enemy bullets are drawn above ships, explosions and particles (`WorldView.top_items`), and boss bullets use the red `boss` variant;
- the background is the biome manager (`src/parallax.py`: 7 neon biomes of 5 layers, own RNG each, rotated every 60 s with a 3 s crossfade or fixed by a `biome_change` event); shield bubble, bomb field and the dark veil of pause and game over are pre-rendered, so drawing a frame allocates no surfaces. A full game frame takes about 1.7 ms on average (2.7 ms p95) on the development machine;
- the HUD uses the bitmap fonts of the atlas (`src/gfx/bitmap_font.py`; 5x7 and 8x8 with real descenders for `g j p q y , ;`, drawn in the line gap so layouts keep their metrics): score and hi-score, level (the rank), upgrade levels, lives, shield, missiles and bombs, AI lives in Coop.

**Boss art kit** (ready for the campaign, M6): `assets_src/bosses.py` builds five bosses in the enemy style (neutral plated hulls, dark outline, emissive only on lines, lights and cores), facing left: `boss_frigate` (96x56 warship with dorsal/ventral turrets), `boss_carrier` (128x72 catamaran carrier whose drones launch from the open hangar between the two bows), `boss_serpent` (40x32 pincer head) with `boss_serpent_segment` (24x20) and `boss_serpent_tail`, `boss_fortress` (112x96 citadel with two crenellated towers and a big reactor) and `boss_eclipse` (160x128 final boss: a dark sphere with corona and a crescent of blades, three phases as the `phase2` and `phase3` variants: armour torn off, then cracked and white-hot). Every boss has a white `flash` variant and a red `enrage` variant (the Eclipse also `phase2_flash`, `phase2_enrage`, `phase3_flash`, `phase3_enrage`), a pulsing core attached at the `core` anchor (the suggested weak point), magenta engine flames and `muzzle<i>` anchors for the guns. Suggested hitboxes, weak points and muzzles are in `assets_src/archetypes.py` (`BOSSES`) and in `sprites.json`. `python tools/boss_preview.py` writes `build/art_preview/bosses_sheet.png` (two biomes at 1x and x3, then every variant at x2 with hitbox, weak point and muzzles).

`python main.py --shots DIR` runs the App headless (dummy video driver, silent audio, settings in memory, user data redirected to a temporary folder) and saves a PNG of every scene at 1x and 2x: title, attract mode, menu, quit dialog, endless setup, gameplay (solo, action, last life, co-op, ally down), pause, options over the pause, results, name entry, leaderboard, leaderboards, the five options tabs, how to play, credits, AI Lab (with and without a genome), how it works, the training confirmation, the three training screens (stats, watch, validation), and the campaign (select, stage intro, a stage, the boss warning, a boss fight with its bar, stage clear, continue, campaign results, the final boss and the victory screen). It then walks the scene graph with synthetic actions (`src/scenes/tour.py`, also run by the tests): every scene must be reachable and leavable.

### Audio

Effects and music are pre-generated files in `assets/audio/` (`tools/audio/`, with a `manifest.json` and automatic analysis). `AudioManager` (`src/audio.py`) plays them with 24 channels (8 reserved), master/music/sfx buses, per-sound voice limits, stereo pan by x position and music ducking on strong events; it falls back to a silent backend when the mixer cannot open.

`GameAudio` (`src/sounds.py`) is the listener of the simulation events (the full event-to-sound table is in its docstring and in `tools/audio/README.md`):
- **your ship**: shots per weapon tier (`shoot_t1`..`shoot_t6`), missile, non-lethal hits on enemies and asteroids (`missile_hit` for a missile), pickups per type (engine, weapon, shield, bomb, missile), extra life, shield hit/break, life lost, death and the game over stinger;
- **the AI ally** in co-op: quieter shots and missiles (`ally_shoot`, `ally_missile`) and `ally_down` when it is out; its hits, pickups and shield are silent;
- **the world**: enemy shots (soft, at most 4 voices), explosions sized by enemy (small, elite medium, Bulwark large; none for bomb and ram kills, the bomb and the hit cover them), asteroid breaks, telegraphs of chargers and gunners, bomb, level up;
- **last life**: a two-beep alarm starts once when you enter your last life and stops by itself after 8 s (or at once with an extra life or at game over);
- **new record**: a stinger the first time in a run your score passes the table's best;
- **campaign** (events ready for the boss stages): boss warning stinger with ducking, boss music on spawn (`boss_final` for the Eclipse), boss hit, phase change, boss death, stage clear and victory stingers.

Music: `title` on the Title screen (the attract mode demo is silent), `menu` in the menus, results, name entry and leaderboards (the two stems of the same group crossfade in time), silence during training. In Endless the music follows the biome: Mountain/Jungle `stage_a`, Sea/Arctic `stage_b`, City/Desert `stage_c`, Space `stage_d`, with a 1.2 s crossfade at each biome change (a run starts in the City). In the campaign each stage plays its own track (`stage_a`..`stage_d` by biome), switching to `boss` / `boss_final` when the boss enters; continue and stage clear are silent, left to the stingers, and the victory screen brings back `title`. Pause suspends the effects and lowers the music by 12 dB instead of stopping it, with `pause_in` / `pause_out` (a biome crossfade already under way still completes during the pause). Menus have interface sounds (focus, confirm, back, disabled item, sliders and tabs), name entry has a key click per letter and the Results score counts up with a tick. Volumes come from Options > Audio.

### Legacy assets

`src/explosion.py`, `src/ship_sprites.py`, `generate_enemies.py` and `assets/images/` belong to the previous renderer: they are no longer used by the game and will be removed once all the new sprite families exist.

---

## Requirements

- **Python** >= 3.10
- **OS**: Windows (tested), Linux/macOS (should work with Pygame-CE)
- **Hardware**: Multi-core CPU recommended for headless training (uses `cpu_count - 1` workers)

```
pygame-ce>=2.5.0
neat-python
```

Local development environment (`venv/`, not versioned): Python 3.14.0, pygame-ce 2.5.6, neat-python 1.1.0.

---

## License

This project is provided as-is for educational and research purposes.
