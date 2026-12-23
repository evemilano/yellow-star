# Yellow Star - Gameplay

This page describes the game as a player sees it: the two modes, the
campaign with its seven stages and eight boss fights, and the rules shared
by both modes. The README covers the Endless rules in depth (enemy
archetypes, power-ups, rank and waves, difficulty table, balance); this page
focuses on the **Campaign** (milestone M6). When this page and the code
disagree, the code wins: stages are data in `src/content/stages.py`, bosses
in `src/content/bosses.py`, the engine in `src/sim/stage_director.py` and
`src/sim/boss.py`.

All distances are logical pixels of the 640x360 screen, all times are
simulation time (60 steps per second): pause and hit-stop freeze them.

## Modes

| Mode | Goal | Leaderboard table |
|---|---|---|
| **Campaign** | Clear 7 scripted stages, each ending with a boss, and defeat the Eclipse | `campaign:<difficulty>:solo` |
| **Endless** | Survive as long as possible while the rank rises every 25 s | `endless:<difficulty>:solo` / `:coop` |

Both modes run on the same simulation core (`World`), with the same ship,
weapons, upgrades, enemies, damage rules and difficulty table. The trained
AI plays only Endless (alone, in the AI Lab, or as your co-op wingman); the
campaign is single player.

## Campaign flow

1. **Campaign Select**: choose the difficulty (Easy, Normal, Hard; saved)
   and the stage to start from. Stage 1 is always available; every other
   stage unlocks when you clear the one before it, on any difficulty. Each
   row shows your best end-of-stage score on the selected difficulty.
2. **Stage intro**: stage number, name, tagline and the boss you are
   hunting, over the stage's biome. Confirm skips it.
3. **The stage** (about 3:30): roughly 2:15 of scripted waves, then a
   **WARNING** banner and the boss, in a slower-scrolling arena.
4. **Stage Clear**: score, clear bonus, no-miss bonus, time, kills, boss
   result; records and unlocks are written to `save.json`. *Next Stage*
   goes to the next intro.
5. After stage 7: **Mission Complete**, then the Results, Name Entry (top
   10) and the campaign Leaderboard.

Your ship carries everything from one stage to the next: score, lives,
upgrade levels, missiles, bombs and shield. Starting from a later stage in
Campaign Select gives a stage-appropriate loadout instead (stage `n`:
weapon level `min(9, n+1)`, engine and shield `min(3, (n-1)//2)`, bomb
`min(2, (n-1)//3)`, `min(3, 1+(n-1)//2)` missiles, full bombs and shield).

### Checkpoints and continues

- There are two **checkpoints** per stage: the start of the stage and the
  boss warning. The boss checkpoint stores your ship as it was when the
  warning appeared.
- When you lose your last life you get a **CONTINUE?** screen with a 10 s
  countdown. Each run has **3 continues**. Continuing restarts from the
  last checkpoint with full lives, bombs and shield, your upgrades from
  the checkpoint, and **the score reset to zero** (classic arcade rule:
  the leaderboard rewards clean runs). Giving up, or letting the timer
  run out, ends the run and goes to the Results.
- *Restart* in the pause menu restarts the stage from the last checkpoint
  without spending a continue.

### Scoring

| Source | Points |
|---|---|
| Enemies, asteroids, pickups | as in Endless (difficulty multiplier included) |
| Boss damage | 10 per hit point removed |
| Boss destroyed | the boss bonus (10,000 for the Heron up to 60,000 for the Eclipse) |
| Stage clear | 2,000 x stage number |
| No miss (no life lost in the stage, no continue) | 5,000 x stage number |

A boss that escapes (see *Timeout*) gives no bonus. Extra lives follow the
same score thresholds as Endless (20,000, 50,000, 100,000, then every
100,000).

## Stages

Each stage fixes its **biome** (the background does not rotate) and its
music track; the boss fight switches to `boss` (or `boss_final` for the
Eclipse).

| # | Stage | Biome | Music | Boss | Enemy speed | Fire rate | Bullet speed | Elite share | Enemy HP | Boss attack pace | Weapon cap |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | MOUNTAIN PASS | mountain | stage_a | HERON FRIGATE | x1.00 | x1.00 | x1.00 | 0% | x1 | x1.00 | 5 |
| 2 | OPEN SEA | sea | stage_b | LEVIATHAN | x1.06 | x1.15 | x1.05 | 4% | x1.5 | x1.05 | 6 |
| 3 | DEEP JUNGLE | jungle | stage_a | MAMBA | x1.12 | x1.35 | x1.10 | 8% | x2 | x1.10 | 7 |
| 4 | DUNE SEA | desert | stage_c | BASTION | x1.19 | x1.55 | x1.16 | 12% | x2.5 | x1.15 | 8 |
| 5 | FROZEN SHELF | arctic | stage_b | GLACIER FRIGATE | x1.26 | x1.80 | x1.22 | 17% | x3 | x1.20 | 9 |
| 6 | NEON CITY | city | stage_c | SKYHOLD | x1.33 | x2.05 | x1.28 | 22% | x4 | x1.25 | 10 |
| 7 | ECLIPSE | space | stage_d | HYDRA (mid-stage), ECLIPSE | x1.40 | x2.30 | x1.34 | 28% | x5 | x1.30 | 10 |

From stage 2 on, waves also get bigger (x1.25 in stage 2 up to x2 in stage 7,
at most 9 enemies per wave) and every stage adds reinforcement waves between
the scripted ones, on top of those of the stages before it. Stage 1 is the
baseline. `tools/campaign_report.py` measures the curve with a scripted pilot.

### Weapon levels 6-10

In the campaign the weapon keeps growing past level 5. The cap rises with the
stage (last column above); levels 6-10 do not exist in Endless.

| Level | Volley | Delay |
|---|---|---|
| 5 | 4 shots | 180 ms |
| 6 | 4 shots + 2 diagonal wing shots from the pods | 178 ms |
| 7 | 2 shots + 1 plasma bolt (2 damage) + wings | 174 ms |
| 8 | 2 shots + 2 plasma bolts + wings | 168 ms |
| 9 | 3 plasma bolts + wings | 162 ms |
| 10 | 3 plasma bolts + 4 wing shots (second pair of pods) | 150 ms |

The bolts change colour with the weapon level too: yellow (0-1), cyan (2-3),
blue (4 and up). Losing a life still costs one weapon level (not on Easy).

### Multipliers and caps

The stage multipliers stack with the difficulty table (Easy, Normal, Hard:
bullet speed, fire rate, telegraph length, extra elite share, starting
lives, auto-bomb, score multiplier, weapon loss on death). Enemy and bullet
speeds keep the Endless caps (no threat faster than 4 px per step, so you
always get at least 0.5 s to react over 120 px).

### Script

A stage is a list of timed events (seconds of *script time*):

- **Wave**: `count` enemies of one archetype in a formation (`line`,
  `column`, `vee`, `stagger`, `pincer`) around a height (a fraction of the
  screen, or random); each enemy can roll the stage's elite share;
- **Field**: an asteroid field for a few seconds (density, sizes and speed
  per stage: a rockfall in the mountains, a long sandstorm in the desert,
  many small ice shards on the arctic shelf);
- **Drop**: a power-up enters from the right (weapon, shield, weapon, bomb,
  engine at fixed points of every stage);
- **MidBoss**: a boss in the middle of the stage (stage 7): the script
  pauses until it is gone.

Missile pickups arrive every 10 s as in Endless. When the script ends the
game waits for the screen to clear (at most 8 s), then shows the boss
warning (3 s) and the boss enters.

**Stage 1** (the vertical slice) is hand-written: drones only for the first
15 s, then weavers and divers, a rockfall at 56 s, the first charger and
gunner at 65-76 s, a Bulwark with its guaranteed drop at 101 s and a
mixed finale. Stages 2-7 share one choreography in six movements
(opening, build-up, field, peak, breather, finale) filled with the
archetypes of their biome (more weavers in the jungle, chargers in the
city, gunners and divers on the arctic shelf), plus a few extra set pieces.

### Reading a kill

Every archetype breaks into its own pieces, so the debris tells you what
died. It is only visual: pieces never hit anything and are drawn below
ships, missiles and bullets.

| Target | Debris |
|---|---|
| Drone | nose, tail and fins, scattered fast and gone in half a second |
| Weaver | violet manta wings and tail ribbons that flutter down |
| Diver | the spear snaps and its pieces keep flying forward |
| Charger | the steel ram and hull plates carry the charge forward |
| Gunner | the disc opens into spinning arcs, plus the long barrel |
| Bulwark | large, slow, falling plates and a chain of small blasts |
| Asteroid | rock chips and grey dust, no fire |

Elites burn orange, with a ring and one extra blast.

## Bosses

Seven encounters on four airframes, plus the Eclipse finale. Repeated
airframes come back with a new colour variant (`mk2`), more phases and
harder patterns.

| Boss | Stage | Airframe | HP (Normal) | Phases (HP thresholds) | Weak point |
|---|---|---|---|---|---|
| HERON FRIGATE | 1 | frigate | 360 | 2 (50%) | core x2 |
| LEVIATHAN | 2 | carrier | 950 | 3 (60%, 25%) | hangar core x2 |
| MAMBA | 3 | serpent | 520 | 2 (50%) | head core x2; body segments absorb shots |
| BASTION | 4 | fortress | 1250 | 3 (60%, 30%) | core x2 only while open; the wall absorbs shots |
| GLACIER FRIGATE | 5 | frigate mk2 | 1400 | 3 (66%, 33%) | core x2 |
| SKYHOLD | 6 | carrier mk2 | 2200 | 3 (66%, 33%) | hangar core x2 |
| HYDRA | 7 (mid) | serpent mk2 | 950 | 2 (50%) | head core x2 |
| ECLIPSE | 7 (final) | eclipse | 2400 | 3 (66%, 33%) | core x1 / x2 / x3; the shell absorbs shots in phase 1 |

Boss HP is x0.8 on Easy and x1.2 on Hard.

### Common rules

- **Entrance**: the boss flies in from the right and is invulnerable until
  it reaches its position. Its health bar (name, health, a tick for every
  phase threshold) replaces the stage label at the top of the HUD.
- **Shared health**: all parts (hull, weak point, turrets or segments)
  share one health pool; each part multiplies the damage it takes by its
  armour (0 absorbs the shot, 1 normal, 2-3 weak point).
- **Phases**: when the health crosses a threshold the boss changes phase
  (new movement, new attack rotation) and is invulnerable for about 0.8 s.
  A single big hit can never skip a phase: the health stops on the
  threshold.
- **Weapons against bosses**: bullets deal 1 x armour; a missile spends its
  5 damage points on the boss; a **bomb deals only 4% of the boss's maximum
  health** (once per bomb, not per part) but still clears every bullet and
  cancels the current attack and lasers; **ramming** a boss hurts you and
  not the boss.
- **Telegraphs**: every attack is announced for at least 0.5 s (1.5x on
  Easy): the outline of the hull and guns lights up red (blinking at 3 Hz,
  steady with *Reduced flashes*) while the core stays readable, and dotted
  red lines show where the shots or the charge will go; lasers mark the two
  edges of their lane for the whole telegraph before the beam turns on, and
  the beam is exactly as thick as the area that hurts.
- **Hit feedback**: a damaging hit throws yellow sparks and flashes the part
  white; a hit absorbed by the armour only throws grey sparks. A phase change
  sends out a shockwave and wreckage. The killing blow freezes the game for a
  moment, then runs at half speed for about a second while the boss breaks up.
- **Visible damage**: the hull falls apart as the health drops. At 66% and
  33% new holes with torn plates and glowing conduits open up, pieces of the
  silhouette go missing and the wounds start to smoke, more heavily at the
  second stage. The Eclipse already changes shape with its phases at 66% and
  33%, so its damage steps are at 83% and 50%. The weak point and the guns
  never change, and the hitboxes stay the same. With *Reduced flashes* the
  wounds only smoke, without sparks; with particles off only the hull changes.
- **Enrage**: after 120 s of fighting the boss enrages (an ENRAGED label
  blinks next to the bar): shorter pauses between attacks, tighter
  volleys, faster bullets and movement.
- **Timeout**: after 200 s of fighting the boss escapes off the right edge.
  The stage still ends (no softlock), without the boss bonus.
- **Death**: chain explosions for about 1.7 s, every enemy bullet is
  cleared, then the stage clear.

### Attack catalogue

| Attack | What it does |
|---|---|
| Aimed | Each gun fires 1-3 bullets at your ship (small fan), in quick volleys |
| Fan | A spread of 5-9 bullets towards the left, rotating a little each volley (or aimed at you) |
| Spiral | 3-6 arms rotating around the core: find the gap and follow it |
| Rain | Shards falling from the top of the screen at random places |
| Laser | 1-3 horizontal beams: the first on your height, the others above and below; warning line, then a beam that lasts about 0.6-0.8 s |
| Minions | The boss launches a small formation (drones, weavers, divers, chargers or gunners); skipped when 8 minions are already alive |
| Dash | The hull charges along your height (telegraphed) and flies back |

### Encounters

- **HERON FRIGATE** (stage 1): a slow hover. Phase 1: aimed triplets and
  a 5-bullet fan. Phase 2: wider hover, aimed pairs, a single laser on
  your lane and a rotating 7-bullet fan.
- **LEVIATHAN** (stage 2): a carrier that fights with its wing. Phase 1:
  drone columns and fans. Phase 2: weaver vees, aimed bursts, two lasers.
  Phase 3: it tracks your height, spirals, diver pincers and aimed fans.
- **MAMBA** (stage 3): a serpent whose armoured body follows the head on a
  wide figure. Every segment is a gun for aimed shots, but its fan comes
  from one segment in three (from all six it was a 60-bullet wall that a
  lookahead bot could not dodge). Phase 2 adds the dash and spirals.
- **BASTION** (stage 4): a fortress wall on the right edge. Its core opens
  and closes on a cycle (open 3 s, closed 2 s; longer open in phase 3):
  damage it while it is open, dodge while it is shut. Two of its four
  turrets at a time fire the fans, all four the single aimed shots; then lasers, charger escorts and four-arm spirals.
- **GLACIER FRIGATE** (stage 5): the frigate again, colder. Ice rain from
  the top, double and triple lasers, a figure-eight phase and a tracking
  phase with five-arm spirals.
- **SKYHOLD** (stage 6): the carrier again: gunner escorts, dense spirals,
  diver pincers, triple lasers, charger escorts.
- **HYDRA** (stage 7, mid-stage): a longer serpent with eight segments,
  dashes and rain; the stage resumes when it falls.
- **ECLIPSE** (stage 7, finale, three phases): phase 1, a sealed shell with
  four orbiting turrets (spirals and aimed shots; the shell absorbs shots,
  shoot the core or the turrets); phase 2, the shell cracks: triple lasers,
  weaver escorts, wide fans; phase 3, it hunts your height: rain, dashes,
  six-arm spirals and lasers.

## Reference completion times

`tests/test_campaign.py` plays every stage with an invulnerable bot that
shoots all the time, aims at the weak point with a lead on its vertical
movement and picks up every power-up. Every boss dies (none escapes) and
goes through all its phases. Indicative timings with that bot on Normal
(the bot ends with high upgrade levels because it never loses one):

| Stage | Stage length | Boss fight |
|---|---|---|
| 1 | 3:08 | 44 s |
| 2 | 3:12 | 41 s |
| 3 | 3:31 | 59 s |
| 4 | 3:21 | 50 s |
| 5 | 3:35 | 65 s |
| 6 | 3:26 | 54 s |
| 7 | 5:21 | 74 s (Hydra) + 93 s (Eclipse) |

A human player with fewer upgrades and less perfect aim needs longer, and
the enrage at 120 s makes slow fights harder.

## Save data

`save.json` in the user data folder (the repository root when running from
source, `%LOCALAPPDATA%\YellowStar` from the executable): version, highest
unlocked stage, best end-of-stage score per difficulty and stage, campaign
cleared per difficulty, the last chosen difficulty. It is written
atomically; a missing or invalid value falls back to the default, and an
unreadable file is renamed to `save.json.bak` before the next save.
