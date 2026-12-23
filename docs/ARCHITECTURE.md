# Yellow Star: code structure

Where things are, the game constants, and how rendering and audio work. The simulation core and its rules of determinism are described in [AI_SYSTEM.md](AI_SYSTEM.md#architecture-overview).

- [Project Structure](#project-structure)
- [Configuration Reference](#configuration-reference)
  - [Display](#display)
  - [Player](#player)
  - [Projectiles & Weapons](#projectiles--weapons)
  - [Asteroids](#asteroids)
  - [Power-ups](#power-ups)
- [Technical Details](#technical-details)
  - [Display Scaling](#display-scaling)
  - [Rendering](#rendering)
  - [Audio](#audio)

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
├── docs/                    # Manual, campaign, AI training and system, this page; media/ for the README
├── .github/workflows/       # CI, Windows release, training dashboard on GitHub Pages
├── packaging/               # PyInstaller spec of the Windows executable
├── assets_src/              # Sources of the sprite atlas (built by tools/build_assets.py)
├── tools/                   # Asset and audio builders, reports, golden recorder, README capture
├── tests/                   # pytest suite and golden replays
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
│   │   └── obs.py           # build_observation — the 40-value network input (version 5)
│   ├── content/
│   │   ├── stages.py        # The 7 campaign stages (timed waves, fields, drops, mid-boss)
│   │   └── bosses.py        # The 8 boss fights (airframes, parts, phases, attacks)
│   ├── save.py              # save.json: unlocked stages, per-stage records, campaign settings
│   ├── ai/
│   │   ├── controller.py    # decode_actions, NetworkController, threshold_policy
│   │   ├── evolution.py     # NEAT extras: inherited mutation scale, fitness estimate
│   │   ├── layered.py       # 40-32-5 network <-> NEAT genome
│   │   └── ppo.py           # PPO maths (numpy)
│   ├── gfx/                 # Renderer, atlas, bitmap font, bloom, fx, biomes/, City biome,
│   │                        # view.py (WorldView: world + events -> frame), placeholder.py,
│   │                        # contrast.py (high contrast option, HUD plates layer)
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
│   ├── powerup.py           # 4 power-up types (Engine, Weapon, Shield, Bomb)
│   ├── upgrades.py          # UpgradeManager — 4 tracks × 5 levels
│   ├── parallax.py          # Background manager: biome rotation, crossfade, prebuild
│   ├── scores.py            # Leaderboards, schema 2 with migration
│   ├── sounds.py            # GameAudio: simulation events -> effects, biome music
│   ├── game_env.py          # GameEnv — training wrapper on World, per-step reward
│   ├── neat_trainer.py      # NeatTrainer — Train Watch, record and confirmation (I/O via TrainerUI)
│   ├── ppo_trainer.py       # PpoTrainer — Train Fast
│   ├── training_dashboard.py  # History and live state for the HTML dashboard
│   └── human_recorder.py    # Records sessions (seed + inputs) and replays them
│
├── ai/
│   ├── neat_config.txt      # NEAT hyperparameter configuration
│   ├── best_genome.pkl      # Best validated genome (for Coop mode, created by training)
│   ├── best_genome_meta.json  # Validation record of best_genome.pkl (created by training)
│   ├── training_history.jsonl # Per-generation training history (created by training)
│   ├── start_genome.pkl     # The imitated network (starting point of the training)
│   ├── ppo-checkpoint.pkl   # Train Fast checkpoint (created by training)
│   ├── neat-checkpoint-*    # Population checkpoints (every 10 generations, last 2 kept)
│   ├── human_sessions/      # Recorded human play sessions (.pkl, version 4)
│   └── archive_obs1/, archive_obs2/  # State of the previous observation versions
│
└── assets/
    ├── gfx/                 # Sprite atlas (sprites.png, emissive page, sprites.json), icons
    └── audio/               # Pre-generated SFX (.wav) and music (.ogg) with manifest.json
```

---

## Configuration Reference

All game constants are defined in [settings.py](../settings.py) (NEAT parameters are in `ai/neat_config.txt`; training constants such as `MAX_EPISODE_SECONDS`, `EARLY_STOP_*`, `HEADLESS_POP_SIZE`, `EPISODES_PER_GENOME`, `VALIDATION_*`, `IMITATION_*` and `FITNESS_VERSION` are at the top of `src/neat_trainer.py`). Speeds are in px per frame at 60 FPS:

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
- explosions are renderer effects triggered by `enemy_killed` / `asteroid_destroyed` / `game_over` events (`explosion_s` / `_m` / `_l` by target size in four orientations, plus particles), not simulation sprites, and are drawn below the ships and every bullet; shake, flash and particles (`src/gfx/fx.py`) have their own RNG and can be switched off (`WorldView(bloom=..., shake=..., flash=..., particles=...)`);
- every target breaks into its own pieces (`src/gfx/shards.py`): when the first `WorldView` is created they are cut from the enemy's atlas sprite (charger ram, weaver manta wings, gunner disc arcs and barrel, bulwark plates...) and pre-rendered in 8 rotation steps and 4 palette stages (glowing edge, cold metal, dark, almost black), so they stay pixel-crisp, never blink and allocate no surfaces in flight. Each type has its own motion (`DEBRIS`: speed, momentum, gravity, spin, lifetime), sparks and delayed secondary blasts; missiles and rams push the pieces to the right, the bomb pushes half of them away from its centre when the wave arrives. Elites keep burning orange edges and add a ring and an extra blast; asteroids give rock chips and a grey dust cloud (`dust_s` / `dust_m`) instead of fire. At most 120 pieces are alive (`MAX_SHARDS`, the oldest go first), none with `particles=False`;
- the bomb is a shockwave (`Fx.ring`) that crosses the screen: its victims are already dead in the simulation, but the renderer keeps their sprite and delays each explosion (up to 12 steps) until the wave gets there;
- bosses: sparks on every hit (grey, without the white flash, when the armour absorbs it), shockwave and wreckage on `boss_phase`, and a death in three beats (killing blow, chain of blasts, final explosion when the boss leaves the world); `Game` adds a freeze of 8 steps and 60 steps at half speed by skipping `World.step`, like the hit-stop. Lasers are `boss_laser` tiles (`warn` variant during the telegraph) as thick as the hitbox;
- boss damage: `boss_damage_stage(boss)` (`src/gfx/view.py`) turns `hp / hp_max` into stage 0, 1 or 2 (`DAMAGE_STEPS` 0.66 / 0.33, 0.83 / 0.5 for the Eclipse) and the hull, serpent segments and tail switch to their `d1` / `d2` variants (even segments lag one stage); the wounds puff grey smoke and orange sparks from the sprite's `smoke<stage>_<i>` anchors (`WorldView._boss_wear`, no sparks with reduced flashes, nothing with particles off);
- enemy bullets are drawn above ships, explosions and particles (`WorldView.top_items`), and boss bullets use the red `boss` variant;
- the background is the biome manager (`src/parallax.py`: 7 neon biomes of 5 layers, own RNG each, rotated every 60 s with a 3 s crossfade or fixed by a `biome_change` event); shield bubble, bomb field and the dark veil of pause and game over are pre-rendered, so drawing a frame allocates no surfaces. A full game frame takes about 1.7 ms on average (2.7 ms p95) on the development machine;
- high contrast (`src/gfx/contrast.py`, `WorldView.high_contrast`): `Underlay` draws background, dimming and HUD plates below the sprites, `PlayfieldContrast` holds one prepared outline per sprite frame, built once when the option is switched on and blitted by `Renderer.draw_item` under the sprite;
- the HUD uses the bitmap fonts of the atlas (`src/gfx/bitmap_font.py`; 5x7 and 8x8 with real descenders for `g j p q y , ;`, drawn in the line gap so layouts keep their metrics): score and hi-score, level (the rank), upgrade levels, lives, shield, missiles and bombs, AI lives in Coop.

**Boss art kit**: `assets_src/bosses.py` builds five bosses in the enemy style (neutral plated hulls, dark outline, emissive only on lines, lights and cores), facing left: `boss_frigate` (96x56 warship with dorsal/ventral turrets), `boss_carrier` (128x72 catamaran carrier whose drones launch from the open hangar between the two bows), `boss_serpent` (40x32 pincer head) with `boss_serpent_segment` (24x20) and `boss_serpent_tail`, `boss_fortress` (112x96 citadel with two crenellated towers and a big reactor) and `boss_eclipse` (160x128 final boss: a dark sphere with corona and a crescent of blades, three phases as the `phase2` and `phase3` variants: armour torn off, then cracked and white-hot). Every boss has a white `flash` variant and a red `enrage` variant (the Eclipse also `phase2_flash`, `phase2_enrage`, `phase3_flash`, `phase3_enrage`), a pulsing core attached at the `core` anchor (the suggested weak point), magenta engine flames and `muzzle<i>` anchors for the guns. Damaged hulls are generated, not redrawn: `assets_src/boss_damage.py` carves a list of wounds per sprite (`WOUNDS`: holes, missing pieces, cracks, burns) into the finished frames and gives the `d1` and `d2` variants, combined with the tones (`d1_flash`, `d2_mk2`, `d1_enrage`) and with the Eclipse phases (`phase2_d1`, `phase2_d2`, `phase3_d2`); the core housing is never touched and identical frames are stored once in the atlas. Suggested hitboxes, weak points and muzzles are in `assets_src/archetypes.py` (`BOSSES`) and in `sprites.json`. `python tools/boss_preview.py` writes `build/art_preview/bosses_sheet.png` (two biomes at 1x and x3, then every variant at x2 with hitbox, weak point and muzzles).

`python main.py --shots DIR` runs the App headless (dummy video driver, silent audio, settings in memory, user data redirected to a temporary folder) and saves a PNG of every scene at 1x and 2x: title, attract mode, menu, quit dialog, endless setup, gameplay (solo, action, last life, co-op, ally down), pause, options over the pause, results, name entry, leaderboard, leaderboards, the five options tabs, the four how to play pages, credits, AI Lab (with and without a genome), how it works, the training confirmation, the three training screens (stats, watch, validation), and the campaign (select, stage intro, a stage, the boss warning, a boss fight with its bar, stage clear, continue, campaign results, the final boss and the victory screen). It then walks the scene graph with synthetic actions (`src/scenes/tour.py`, also run by the tests): every scene must be reachable and leavable.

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
