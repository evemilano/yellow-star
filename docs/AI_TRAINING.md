# Training the Yellow Star AI

The AI pilot is a small neural network (40 inputs, 32 neurons, 5 commands). It plays the **Endless** mode on Normal and is the ally ship of **Co-op**. The AI Lab can train it in two ways:

- **TRAIN FAST** uses PPO, a reinforcement learning method: one network plays, sees which moves went better than expected and does them more often. **This is the one to use.**
- **TRAIN WATCH** uses [NEAT](https://neat-python.readthedocs.io/), which evolves a population of networks while you watch them play. Nice to look at, far too slow to beat a good pilot.

Technical details (observation, fitness, parameters) are in the README, section *AI / Machine Learning System*.

## Before you start

- The repository already contains a trained pilot (`ai/best_genome.pkl`): co-op and *Watch AI Play* work without training. Training continues from it.
- Training runs on the CPU only. The training games use every core but one, at below-normal priority, so the PC stays usable for light work.
- TRAIN FAST needs `numpy` (it is in `requirements.txt`). Without it the entry is greyed out.

## Starting

1. Main Menu > **AI LAB** > **TRAIN FAST**, then confirm. The dashboard opens in your browser (press **D** in the training screen to reopen it).
2. **ESC** (or closing the window) stops the training at any time. Everything learnt up to the last finished iteration is already saved: you lose about a minute, or about 5 if a check was running.

The next TRAIN FAST **resumes** from `ai/ppo-checkpoint.pkl`. The two trainings have separate checkpoints but share the record: whichever finds a better pilot replaces it.

## What an iteration does

1. The network plays **56 new games**, with small random variations in its moves. One game in 8 is flown beside a simulated human, like Co-op.
2. It learns from every move of those games. In the first 3 iterations of a new training only the *critic* learns (a helper network that predicts how many points a situation is worth).
3. Every **10 iterations** it plays, without random variations, up to 200 fixed test games against the saved pilot, compared game by game. It takes its place only if the advantage is larger than the noise.

## How long it takes

On 8 cores (your PC may differ):

| | Time |
|---|---|
| One iteration | about 1 minute |
| A check against the record (every 10 iterations) | 4-5 minutes more |
| 10 iterations with their check | about 14 minutes |
| 100 iterations | about 2 hours and 20 minutes |

Three test trainings of 30 iterations (36-44 minutes each) all found a better pilot than the starting one, the first time at iteration 20. How much better changes from one training to the next. Do not worry if a check brings no new record. The pilot in the repository comes from one of these trainings, and TRAIN FAST continues it from iteration 30. The better the record, the longer the next one takes.

## What to watch in the dashboard

The page (`dashboard/index.html`, works offline) refreshes by itself. In order of importance:

1. **Record**: the mean of the saved pilot over the 200 test games. The only number that matters for the AI you play with. It rises in steps.
2. **Checks** (purple dots): how the network in training compares with the record, every 10 iterations. Dots above the line that do not become a record are better, but not by enough to be sure.
3. **Training games fitness**: should trend upwards. It is lower than the record because of the random variations, and it swings because the games are always new. The badge says *stable* when the change is within the noise.
4. **Learning**: *Critic accuracy* should climb above 80% in the first iterations and stay there. *Change per iteration* should be small and steady; peaks well above 15 together with a falling fitness mean the training is unstable (the record is safe anyway).
5. **How it plays** and **Fitness breakdown**: survival, score, kills per weapon, upgrades, and what the points come from.

For reference, on the 200 test games the network that copies the hand-written pilot scores **17,477** and the pilot in the repository **21,798**.

## When to stop

- The record has not improved for **100 iterations** and the training fitness is *stable*: it has learnt what it can with these settings.
- You need the PC back: stop, the next TRAIN FAST continues from there.

To start over from the imitated network, move `ai/ppo-checkpoint.pkl`, `ai/best_genome.pkl`, `ai/best_genome_meta.json` and `ai/training_history.jsonl` out of `ai/`.

## After training

- **WATCH AI PLAY** in the AI Lab plays a demo run with the saved pilot.
- **Co-op** (Endless setup or *PLAY CO-OP WITH AI*) uses it as your ally.
- The training state in `ai/` is meant to be committed, so training can move between PCs and the trained pilot ships with the release.
