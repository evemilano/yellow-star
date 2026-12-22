# Training the Yellow Star AI

The AI pilot is a small feed-forward neural network evolved with [NEAT](https://neat-python.readthedocs.io/) (`neat-python`). It plays the **Endless** mode on Normal and is the ally ship of **Co-op**. This guide explains how to train it from the game, how long it takes, what to watch in the dashboard and when to stop.

Technical details (observation layout, fitness formula, hyperparameters) are in the README, section *AI / Machine Learning System*.

## Before you start

- A fresh clone has **no trained genome** for the current observation layout (version 4, 36 inputs). Until one exists, *Co-op* is greyed out and *Watch AI Play* uses the hand-written baseline policy.
- Training runs on your CPU only (no GPU). *Train Fast* uses every core but one, at below-normal priority, so the PC stays usable for light work.
- Optional: play a few **solo Endless** runs first. With *Options > Gameplay > Record my runs for the AI* on (the default), each run that ends with a game over is saved to `ai/human_sessions/`. From generation 10 the trainer gives a small bonus (up to +300) to networks that move and shoot like your five best runs. It is a nudge, not a requirement.

## Starting

1. Main Menu > **AI LAB**.
2. Choose:
   - **TRAIN FAST**: headless, 200 genomes per generation, all cores but one. This is the one to use.
   - **TRAIN WATCH**: every genome plays on screen, one at a time, 150 genomes per generation. Fun to look at, many times slower; use it for a few minutes to see what the population does, not for the real run.
3. Confirm the dialog. The dashboard opens in your browser (press **D** in the training screen to reopen it).
4. **ESC** (or closing the window) stops the training at any time: a checkpoint of the current generation is saved and you return to the AI Lab.

Training **resumes automatically**: the next TRAIN FAST continues from the most recent checkpoint in `ai/` (`neat-checkpoint-N`, the last two are kept, one every 10 generations and one on every stop). You can stop and resume as often as you like. Checkpoints and genomes of an older observation or a different input count are ignored, so an old run never mixes with a new one.

## What a generation does

1. Every genome plays the **same 2 runs** (seeds shared by the whole generation, so they are compared on equal terms).
2. The better half plays **2 more runs**, the last one beside a scripted wingman (the baseline policy as a second ship, like Co-op). This *successive halving* skips the long, pointless runs of mediocre genomes.
3. A genome's fitness is the mean of its runs, averaged again over every generation it survived as an elite.
4. **Validation**: the 5 genomes with the best game fitness play 10 fixed runs; if the best of them beats the record, it plays 40 more fixed *confirmation* runs. Only a better confirmation mean replaces `ai/best_genome.pkl`: that is the **record** shown everywhere.
5. NEAT breeds the next generation: species, crossover, mutations, new nodes and links.

The episode cap grows from 30 s of game time in generation 0 to 300 s at generation 50; validation always plays full 300 s runs.

## How long it takes

Measured on an 8-core machine (7 workers). Times grow with how long the genomes survive, because a run that lasts longer costs more steps:

| Phase | Typical time per generation | What happens |
|---|---|---|
| Generations 0-10 | 1-4 min | Networks die in 20-60 s; the record climbs from below 0 to ~3000 |
| Generations 10-50 | 3-8 min | The cap rises to 300 s; the first genomes survive several minutes |
| After 50 | 5-10 min | Most good genomes reach the cap; validation adds ~1 min when a record candidate is confirmed |

A useful run is **one night** (8-10 hours, roughly 80-150 generations). A 10-generation test with 60 genomes took about 6.5 minutes. The simulation runs about 10,000 steps per second per core with simple policies (`tools/bench_sim.py`).

## What to watch in the dashboard

The page (`dashboard/index.html`, works offline) refreshes by itself. In order of importance:

1. **Record** (the confirmation mean of `best_genome.pkl`): the only number that matters for the saved AI. It rises in steps; long flat stretches are normal.
2. **Population fitness** (mean, with the 10-90% band): it should trend upwards. The trend badge says *stable* when the change is within the generation-to-generation noise.
3. **How the record plays**: survival seconds, score, lives lost, kills per weapon. A good genome survives most of the 300 s, loses few lives and kills with bullets, missiles and bombs.
4. **Fitness breakdown**: what the population is being rewarded for. Healthy signs: *Bullet kills*, *Rank reached* and *Upgrades collected* growing; *Lives lost* and *Idling* shrinking; *Wasted missiles* and *Wasted bombs* close to zero.
5. **Species**: the trainer keeps 5-10 species by adapting the compatibility threshold. A single species for many generations means the population has collapsed onto one idea.
6. **Networks**: the inputs used. Early networks read a handful of the 36 inputs; the number should grow.

For reference, the hand-written baseline policy (`threshold_policy`) scores about **13,700** on the 40 confirmation runs (245 s of survival on average). A record above that means the network plays better than the hand-written rules.

## When to stop

Stop (ESC) when one of these holds:

- the record is above ~14,000 and has not improved for **50 generations**, and the population trend is *stable*;
- the record's survival is close to 300 s on the confirmation runs (it cannot get much better at Normal within the episode cap);
- you need the PC back: stop, the next TRAIN FAST resumes where it left off.

Keep going while the record still improves every 10-20 generations. Do not restart from scratch to "try again": delete nothing in `ai/` unless you really want a new run (then move `ai/neat-checkpoint-*`, `ai/best_genome.pkl`, `ai/best_genome_meta.json` and `ai/training_history.jsonl` aside).

## After training

- **WATCH AI PLAY** in the AI Lab plays a demo run with the saved genome.
- **Co-op** (Endless setup or *PLAY CO-OP WITH AI*) is enabled as soon as a compatible genome exists.
- The training state in `ai/` (`best_genome.pkl`, its `best_genome_meta.json`, the checkpoints, `training_history.jsonl` and your recorded sessions) is meant to be committed, so training can move between PCs and the trained genome ships with the release.
