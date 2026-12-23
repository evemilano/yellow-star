# Yellow Star: player's manual

Menus, controls, HUD and the rules of the Endless mode, with the exact numbers. The campaign (stages, bosses, scoring) is in [GAMEPLAY.md](GAMEPLAY.md).

- [Menus](#menus)
- [Game Modes](#game-modes)
  - [0. Campaign](#0-campaign)
  - [1. Endless (Solo)](#1-endless-solo)
  - [2. AI Lab: Train Fast (PPO)](#2-ai-lab-train-fast-ppo)
  - [3. AI Lab: Train Watch (NEAT)](#3-ai-lab-train-watch-neat)
  - [4. Co-op with AI](#4-co-op-with-ai)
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

---

## Menus

The game opens on the **Title** screen (`PRESS START`; after 20 s without input an attract-mode demo plays, any input returns to the title). The **Main Menu** offers *Campaign*, *Endless*, *AI Lab*, *Leaderboards*, *Options*, *How to Play*, *Credits* and *Quit* (with confirmation). Disabled entries stay visible and explain why when focused or selected.

The menus scroll over the game's biomes: every 40 s they crossfade to the next one, built in a background thread. Campaign Select shows the biome of the highlighted stage (once the selection rests for 0.16 s, one build at a time), Stage Clear and Mission Complete the stage's own, and dialogs keep the one underneath. Menus and game share the biomes already built.

**How to Play** has four pages (left/right, LB/RB or a click on a tab; confirm goes to the next page and closes the last): *Basics* (controls with the active bindings, lives, hits and extra lives), *Pickups* (upgrades, limits, weapons), *Threats* (warnings, enemies, asteroids) and *Bosses* (weak point, armor, lasers, campaign rules). Its numbers are read from the game constants (`howto_facts()` in `src/scenes/info.py`).

| Key | Gamepad | Action |
|-----|---------|--------|
| Arrows (or `W` / `S` / `A` / `D`) | D-pad, left stick | Move the focus, change values and tabs |
| `ENTER` | `A` | Select |
| `ESC` | `B` | Back (from the Main Menu: quit, with confirmation) |
| `PAGE UP` / `PAGE DOWN` | `LB` / `RB` | Previous / next tab |
| Mouse | | Hover focuses, click selects |
| `F11` | | Toggle fullscreen (everywhere) |

The menu keys are fixed: rebinding the game controls can never lock you out of the menus.

## Game Modes

### 0. Campaign
*Campaign* opens **Campaign Select**: the difficulty (Easy, Normal, Hard, saved in `save.json`) and the 7 stages, each with its best end-of-stage score; locked stages say which stage to clear first. A run goes **Stage Intro** (name, tagline, target boss) → the stage (scripted waves, asteroid fields and drops on a fixed biome with its music track; then a WARNING banner, the boss and its health bar with phase ticks in a slower-scrolling arena) → **Stage Clear** (score, clear and no-miss bonuses, time, kills; unlocks the next stage and saves the record) → the next intro, and after stage 7 **Mission Complete** → Results → Name Entry → the `campaign:<difficulty>:solo` leaderboard. Score, lives and upgrades carry over between stages. Losing the last life opens **Continue?** (10 s countdown, 3 continues per run): continuing restarts from the last checkpoint (stage start, or the boss warning) with full lives and the score reset to zero; giving up ends the run. *Restart* in the pause menu also goes back to the last checkpoint, with the ship and score of that moment, without using a continue. The campaign is single player and is not recorded for the AI.

Stages are dataclasses in `src/content/stages.py` played by the `StageDirector` (`src/sim/stage_director.py`); bosses are data in `src/content/bosses.py` driven by `src/sim/boss.py`: parts sharing one health pool (hull, weak point, turrets or segments), phases at health thresholds that can never be skipped, attacks (aimed, fan, spiral, rain, laser, minions, dash) always telegraphed for at least 0.5 s, bombs limited to 4% of the boss's health, enrage at 120 s, and an escape at 200 s so a stage can never softlock. The full design (stage table, difficulty curve, every boss and its phases, scoring, checkpoints) is in **[docs/GAMEPLAY.md](GAMEPLAY.md)**.

### 1. Endless (Solo)
*Endless* opens the setup screen: *Players* (Solo, or Co-op with AI, disabled with the reason when there is no compatible trained genome) and *Difficulty* (Easy, Normal, Hard). The difficulty is saved in `settings.json`: each one has its own rules (see [Difficulty Levels](#difficulty-levels)) and its own leaderboard.

Keyboard or gamepad gameplay. Solo games are **recorded** for imitation learning (seed + one input byte per simulation step; Options > Gameplay > *Record my runs for the AI*, on by default, a discreet `REC` mark in the HUD) and saved to `ai/human_sessions/` when they end with a game over (quitting from the pause menu discards the recording). Up to 20 sessions are retained (oldest deleted first).

`P`, `ESC` or Start open the **Pause** menu (the world is frozen): *Resume*, *Restart* and *Quit to Menu* (both with confirmation), *Options* and *How to Play* over the paused game. After the game over the **Results** screen shows score, rank (the stage in the campaign), time, kills, accuracy and lives lost; a top-10 score goes to **Name Entry** (an arcade letter selector: up/down change the letter, left/right move, confirm advances, `OK` or Start saves; on a keyboard you can also just type; the last name used is proposed), then the **Leaderboard** with the new row highlighted, *Play Again* or *Main Menu*.

### 2. AI Lab: Train Fast (PPO)
Background training with no game rendering, started from the AI Lab after a confirmation dialog (greyed out if numpy is missing). It improves **one** network with PPO, a reinforcement learning method, playing on `cpu_count - 1` worker processes: see [Fast Training (PPO)](AI_SYSTEM.md#fast-training-ppo). The game window shows a 640x360 summary screen drawn with the UI kit (phase and progress, record, how the record plays, fitness of the training games, last check against the record, fitness chart) and the detailed dashboard opens in the browser (see [Training Dashboard](AI_SYSTEM.md#training-dashboard)). `D` reopens the dashboard; `ESC` or closing the window stops the training and returns to the AI Lab: at most the iteration in progress (about a minute) is lost. The trainer is blocking, but it does not draw or read events itself: it receives a `TrainerUI` (`src/scenes/training.py`) with `poll()` and `present(view_model)`.

### 3. AI Lab: Train Watch (NEAT)
NEAT evolution, with the genomes evaluated serially in the main process with live rendering of each genome playing (the game renderer at 640x360: City background, sprites, effects, HUD; plus top and bottom bars with generation, genome, run, record and score). Only 1 frame out of 4 is drawn (`TRAIN_RENDER_SKIP = 4`) and there is no frame-rate cap. Every genome of a generation plays the same episodes. The population size comes from the NEAT config (150 in `ai/neat_config.txt`). It is there to be watched: to get a better pilot use Train Fast. The end-of-generation validation runs in the main process without rendering, with a progress screen.

The AI Lab also shows the status of the saved genome (from `ai/best_genome_meta.json`: record fitness, iteration or generation, average score and survival, save time, number of your recorded runs), *Watch AI Play* (a demo run played by the trained genome, or by the hand-written threshold policy when there is none: no training, no leaderboard), *Open Dashboard* and *How It Works* (a one-page explanation).

### 4. Co-op with AI
Human and a trained AI agent play **simultaneously** on the same screen (Endless setup, or *Play Co-op with AI* in the AI Lab). Requires a saved `ai/best_genome.pkl` from prior training (otherwise the entry is disabled and explains why). If the file exists but cannot be used (corrupted pickle, or a genome for another observation version or incompatible with `ai/neat_config.txt`), the error is printed to the console and the game starts without the AI ship, showing "NO COMPATIBLE AI GENOME - PLAYING SOLO" for 5 seconds. The repository ships an AI pilot from the start: the **imitated network** (see Imitated Network), replaced by the champion of a training run that beats it. Both ships share the game world and the score; each ship has its own lives, upgrades, missiles and bombs, and power-ups go to whichever ship picks them up. The AI ship uses the lime-green `ai` sprite variant and its lives and shield are shown under the player's in the top-left corner. When the AI loses its 3 lives it is removed (an "ALLY DOWN" toast); the game ends only when the human loses. Coop scores go to their own leaderboard table (`endless:normal:coop`).

The AI ship is the second ship of the same simulation core (`World`) used for training, so it plays by exactly the rules it was trained on:
- each step the network sees the state at the end of the previous step; then both ships (human first) move, shoot and use missile/bomb before enemies, asteroids and bullets move;
- then the bullets, missiles and pickups of both ships are resolved (human first), then the extra-life check, then the collisions of both ships;
- its bullets damage asteroids and are absorbed by them, after the bullet-enemy check as for the human;
- its bombs use its own bomb level: the spawn freeze (lv3+) applies to both ships, the lv5 protective field protects only the ship that dropped the bomb;
- a drop is weighted towards the lowest upgrade track of the ship that made the kill; extra lives go to every ship still in play.

Chargers lock onto and Gunners aim at the nearest ship still in play at the moment they lock or aim, so the human is also targeted less often when the AI is closer. Coop games are **not** recorded for imitation learning: the shared score includes the AI's kills. In training, one episode out of four (for the genomes that reach it, see Training Pipeline) is played as the ally of a simulated human, with points taken off for grabbing the human's upgrades or flying on top of the human.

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

Options has five tabs: **Audio** (master, music and effects volume), **Video** (fullscreen, window scale auto/1x-4x, vsync, applied after a restart, screen shake, reduced flashes, high contrast, bloom), **Controls** (above), **Gameplay** (record my runs for the AI) and **Data** (reset the leaderboards or all settings, both with confirmation). Changes apply at once and are saved to `settings.json` in the user data folder (the repository root from source, `%LOCALAPPDATA%\YellowStar` from the executable): versioned, written atomically, tolerant of missing or invalid values (they fall back to the defaults; an unreadable file is renamed to `settings.json.bak`).

**High contrast** (off by default) also applies to a running game when Options is opened from the pause. The HUD gets near-solid panels with a full border and brighter labels; in play the background is dimmed and partly desaturated and what matters gets an outline that differs by shape as well as colour: a detached white ring on enemy bullets, a continuous orange outline on enemies and bosses, a double yellow one on a boss weak point, an ice-white one on your ship (light green on the AI ship), corner brackets on pickups, a grey one on asteroids. Your own shots have none, so they stay in the background. Outlines never blink and do not depend on bloom, so the option combines with *Reduced flashes* and *Bloom*. Hitboxes and rules do not change.

### HUD

Every group sits on a dark plate drawn between the background and the sprites, so it lifts the text off the scenery without ever covering an enemy or a bullet; text, icons and bars are drawn on top of everything with a dark outline. Top left: lives (a red ship and `LAST LIFE` on the last one) and shield segments, hollow when lost (in co-op the AI panel below). Top center: the rank ("RANK n" in Endless, `STAGE n` with the stage progress in the campaign) with a progress bar; during a boss fight the same slot holds the boss bar (name, health, a tick for every phase threshold, dimmed once passed, a blinking ENRAGED after 120 s, steady with reduced flashes). Top right: 7-digit score with dimmed leading zeros and the high score. Bottom left: missiles and bombs in large digits with the key glyph; the icon fades at zero. Bottom right: the four upgrades with one pip per level up to the cap of the track (missing levels show only the base of the pip), in two rows of five when the cap is above 5 (campaign weapon). A pickup label rises next to the ship, a red vignette pulses on the last life (steady with reduced flashes), toasts report "ALLY DOWN".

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
| **Charger** (24x16) | 2 | 200 | 3 | Enters following the height of the nearest ship, stops at 72% of the width, keeps tracking for 20 frames, then a 0.5 s telegraph (locked height) and a 5 px/frame charge along its lane. Two Chargers never share a lane: at least 2 px stay free between them, the one that arrived later steps aside at 2 px/frame and waits up to 40 more frames for a free lane before aiming | The charge |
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

The Endless content comes from `EndlessDirector` (`src/sim/director.py`). The **rank** starts at 1 and rises by one every **25 s** of game time (never from score). Up to rank 30 it scales (per rank above 1): enemy speed +3%, enemy fire rate +18%, enemy bullet speed +3.5% (2.8 px/frame at rank 1 on Normal), wave budget +3 threat points (5 at rank 1), wave interval -5 frames (130 at rank 1, at least 45), asteroid field density; beyond rank 30 only the **elite share** keeps growing (0 up to rank 2, then +3% per rank up to rank 30, +1% per rank after it, at most 90%). Every 2 ranks the director emits a `biome_change` event; every rank a `level_up` event (the HUD says RANK).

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

`tools/balance_report.py` plays `GameEnv` on every difficulty with the three reference policies of the golden (random, always-shoot standing still, and the hand-written `threshold_policy` that dodges by lanes), 20 seeds each, episodes capped at 300 s. Targets on Normal: random 25-40 s, always-shoot 30-50 s, threshold 150-300 s on average, i.e. the game is beatable for a long time by a player that dodges. Table on rules version 4 (seeds 5000-5019):

| difficulty | policy | mean s | median s | min-max s | reached 300 s | score | rank | kills |
|---|---|---|---|---|---|---|---|---|
| easy | random | 57.1 | 51.2 | 38-84 | 0/20 | 2757 | 2.8 | 39 |
| easy | shoot | 55.4 | 48.8 | 29-120 | 0/20 | 2532 | 2.6 | 32 |
| easy | threshold | 282.6 | 291.6 | 232-300 | 6/20 | 95799 | 11.8 | 703 |
| normal | random | 31.2 | 31.4 | 12-57 | 0/20 | 2092 | 1.7 | 16 |
| normal | shoot | 36.1 | 32.6 | 15-69 | 0/20 | 2196 | 2.0 | 15 |
| normal | threshold | 241.3 | 268.4 | 82-300 | 5/20 | 132036 | 10.3 | 524 |
| hard | random | 26.7 | 25.2 | 9-53 | 0/20 | 3108 | 1.6 | 14 |
| hard | shoot | 26.5 | 23.4 | 9-58 | 0/20 | 2060 | 1.6 | 8 |
| hard | threshold | 196.0 | 191.0 | 46-300 | 1/20 | 164293 | 8.3 | 398 |

Rules version 4 only changed how Chargers queue for a lane: before it, two of them following the same ship overlapped in 17% of the frames in which two were in play and looked like one enemy (now 1%, only while entering the screen). The threshold policy went from 253.4 to 241.3 s on Normal, from 188.6 to 196.0 s on Hard and from 272.4 to 282.6 s on Easy.
