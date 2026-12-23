"""PPO in numpy: la matematica del training TRAIN FAST (src/ppo_trainer.py).

PPO (Proximal Policy Optimization) migliora una sola rete invece di una
popolazione. La rete gioca con un po' di rumore sui comandi; una seconda rete,
il critico, impara quanti punti ci si aspetta da ogni situazione; le mosse
andate meglio del previsto diventano piu' probabili, le altre meno, a piccoli
passi. Impara cosi' da ogni momento della partita, non solo dal totale finale.

Politica: la stessa rete 40-32-5 del gioco. I comandi si decidono confrontando
le uscite con le soglie di decode_actions; in allenamento alle uscite (prima
della tanh finale) si somma un rumore logistico di ampiezza TAU, e la
probabilita' di ogni comando e' esatta (differenza di due sigmoidi). Senza
rumore la rete gioca esattamente come nel gioco.

Questo modulo richiede numpy: lo importa solo il training veloce.
"""

import math

import numpy as np

from src.ai.controller import scripted_human
from src.ai.layered import GAIN
from src.game_env import GameEnv
from src.sim.obs import OBS_SIZE

DECISION_STEPS = 3      # in allenamento un comando dura 3 passi (0,05 s)
GAMMA = 0.997           # sconto per comando: orizzonte di circa 17 s
LAM = 0.98              # GAE
REWARD_SCALE = 100.0    # punti di fitness per unita' di ricompensa
TAU = 0.08              # ampiezza del rumore sui comandi
CLIP = 0.15             # quanto puo' cambiare la probabilita' di una mossa per giro
LEARNING_RATE = 3e-4
CRITIC_RATE = 1e-3
EPOCHS = 4
CRITIC_EPOCHS = 3
WARMUP_CRITIC_EPOCHS = 8
KL_STOP = 0.015         # ferma le epoche se la politica si e' gia' mossa molto
BATCH = 8192
CRITIC_BATCH = 4096
WEIGHT_LIMIT = 5.0      # weight_max_value di neat
CRITIC_LAYERS = (OBS_SIZE, 64, 64, 1)

# Soglie di decode_actions riportate prima della tanh: due per gli assi
# (indietro / fermo / avanti), una per i tasti
_INF = 1e9
_AXIS, _FIRE, _KEY = math.atanh(0.2), math.atanh(0.3), math.atanh(0.5)
LOW = np.array([-_AXIS, -_AXIS, _FIRE, _KEY, _KEY], np.float32)
HIGH = np.array([_AXIS, _AXIS, _INF, _INF, _INF], np.float32)


# ── partite ────────────────────────────────────────────────

def decode(level):
    """Comandi del World dai livelli scelti (0, 1, 2 per gli assi; 0, 1 per i tasti)."""
    return {'vertical': int(level[0]) - 1, 'horizontal': int(level[1]) - 1,
            'shoot': bool(level[2]), 'missile': bool(level[3]), 'bomb': bool(level[4])}


def rollout(args):
    """Una partita di allenamento, con rumore sui comandi (top-level per il Pool).

    args = (indice, pesi, seed, coop, max_frames). La ricompensa di un comando
    e' quanto e' salita la fitness mentre durava: la somma su tutta la partita
    e' la fitness finale. Ritorna (indice, osservazioni, comandi, ricompense,
    finita, fitness, env_stats); le osservazioni sono una in piu' dei comandi.
    """
    from src.neat_trainer import _compute_fitness
    index, params, seed, coop, max_frames = args
    rng = np.random.default_rng(seed)
    (w1, b1), (w2, b2) = params
    w1, w2 = w1.T.copy(), w2.T.copy()
    env = GameEnv(partner=scripted_human, seat=1) if coop else GameEnv()
    obs = env.reset(seed=seed)
    xs, levels, rewards = [], [], []
    before = _compute_fitness(env)[0]
    done = False
    while not done and env.frame_count < max_frames:
        x = np.array(obs, np.float32)
        out = GAIN * (w2 @ np.tanh(GAIN * (w1 @ x + b1)) + b2)
        u = np.clip(rng.random(5), 1e-6, 1 - 1e-6)
        out = out + TAU * np.log(u / (1 - u))
        level = (out > LOW).astype(np.int8) + (out > HIGH)
        action = decode(level)
        for _ in range(DECISION_STEPS):
            obs, _reward, done = env.step(action)
            if done:
                break
        after = _compute_fitness(env)[0]
        xs.append(x)
        levels.append(level)
        rewards.append(after - before)
        before = after
    xs.append(np.array(obs, np.float32))
    fitness, stats = _compute_fitness(env)
    env.close()
    return (index, np.array(xs), np.array(levels),
            np.array(rewards, np.float32) / REWARD_SCALE, done, fitness, stats)


# ── reti ───────────────────────────────────────────────────

def init_layers(sizes, rng, scale=0.4):
    return [[rng.normal(0, scale / math.sqrt(n), (n, m)).astype(np.float32),
             np.zeros(m, np.float32)] for n, m in zip(sizes, sizes[1:])]


def forward(layers, x):
    """Attivazioni di ogni strato; l'ultimo resta prima della tanh."""
    out = [x]
    for i, (w, b) in enumerate(layers):
        z = GAIN * (out[-1] @ w + b)
        out.append(z if i == len(layers) - 1 else np.tanh(z))
    return out


def backward(layers, acts, delta):
    """Gradienti [W1, b1, W2, b2, ...] dal gradiente sull'ultimo strato."""
    grads = [None] * (2 * len(layers))
    for i in range(len(layers) - 1, -1, -1):
        if i < len(layers) - 1:
            delta = delta * (1 - acts[i + 1] ** 2)
        delta = delta * GAIN
        grads[2 * i] = acts[i].T @ delta
        grads[2 * i + 1] = delta.sum(0)
        delta = delta @ layers[i][0].T
    return grads


class Adam:
    """Adam con norma del gradiente limitata a 1; aggiorna i pesi sul posto."""

    def __init__(self, layers, limit=None):
        flat = [p for layer in layers for p in layer]
        self.m = [np.zeros_like(p) for p in flat]
        self.v = [np.zeros_like(p) for p in flat]
        self.t = 0
        self.limit = limit

    def step(self, layers, grads, rate):
        norm = math.sqrt(sum(float((g * g).sum()) for g in grads))
        k = min(1.0, 1.0 / (norm + 1e-8))
        self.t += 1
        for i, (p, g) in enumerate(zip((p for layer in layers for p in layer), grads)):
            g = g * k
            self.m[i] = 0.9 * self.m[i] + 0.1 * g
            self.v[i] = 0.999 * self.v[i] + 0.001 * g * g
            p -= rate * (self.m[i] / (1 - 0.9 ** self.t)) / (
                np.sqrt(self.v[i] / (1 - 0.999 ** self.t)) + 1e-7)
            if self.limit:
                np.clip(p, -self.limit, self.limit, out=p)

    def state(self):
        return {'m': self.m, 'v': self.v, 't': self.t}

    def load(self, state):
        self.m, self.v, self.t = state['m'], state['v'], state['t']


def _sigmoid(u):
    return 1 / (1 + np.exp(-np.clip(u, -40, 40)))


def log_prob(out, level, grad=False):
    """Log-probabilita' dei comandi scelti (somma sui 5) e gradiente sulle uscite."""
    lo = np.where(level == 0, -_INF, np.where(level == 1, LOW, HIGH))
    hi = np.where(level == 0, LOW, np.where(level == 1, HIGH, _INF))
    a, b = _sigmoid((lo - out) / TAU), _sigmoid((hi - out) / TAU)
    p = np.maximum(b - a, 1e-7)
    logp = np.log(p).sum(1)
    if not grad:
        return logp
    return logp, (a * (1 - a) - b * (1 - b)) / (TAU * p)


def advantages(rewards, values, done):
    """GAE: quanto ogni comando e' andato meglio del previsto. `values` ha un
    valore in piu' (la situazione finale), azzerato se la partita e' finita."""
    values = values.copy()
    if done:
        values[-1] = 0
    delta = rewards + GAMMA * values[1:] - values[:-1]
    adv = np.empty_like(delta)
    g = 0.0
    for i in range(len(delta) - 1, -1, -1):
        g = delta[i] + GAMMA * LAM * g
        adv[i] = g
    return adv, adv + values[:-1]


class Learner:
    """Politica, critico e i loro ottimizzatori: tutto lo stato che impara."""

    def __init__(self, params, rng):
        self.rng = rng
        self.policy = [[np.array(w, np.float32), np.array(b, np.float32)] for w, b in params]
        self.policy_opt = Adam(self.policy, WEIGHT_LIMIT)
        self.critic = init_layers(CRITIC_LAYERS, rng)
        self.critic_opt = Adam(self.critic)
        self.value_mean = 0.0
        self.value_scale = 1.0
        self.updates = 0         # giri dall'inizio del critico (i primi sono di riscaldamento)

    def update(self, games, warmup, tick=lambda: None):
        """Un giro di apprendimento sulle partite di `rollout`.

        Nei primi `warmup` giri impara solo il critico: con un critico a caso
        la politica imparerebbe rumore. `tick` viene chiamata spesso (eventi
        dell'interfaccia). Ritorna le diagnostiche per la dashboard.
        """
        xs, levels, advs, returns = [], [], [], []
        for _i, x, level, reward, done, _f, _s in games:
            v = forward(self.critic, x)[-1][:, 0] * self.value_scale + self.value_mean
            adv, ret = advantages(reward, v, done)
            xs.append(x[:-1])
            levels.append(level)
            advs.append(adv)
            returns.append(ret)
        x, level = np.concatenate(xs), np.concatenate(levels)
        adv, ret = np.concatenate(advs), np.concatenate(returns)
        explained = 1 - float(np.var(adv)) / max(float(np.var(ret)), 1e-9)
        tick()
        learning = self.updates >= warmup
        if self.updates == 0:
            self.value_mean, self.value_scale = float(ret.mean()), float(ret.std()) + 1e-6
        self._fit_critic(x, (ret - self.value_mean) / self.value_scale,
                         CRITIC_EPOCHS if learning else WARMUP_CRITIC_EPOCHS, tick)
        kl, epochs = self._fit_policy(x, level, adv, tick) if learning else (0.0, 0)
        self.updates += 1
        return {'explained': explained, 'kl': kl, 'epochs': epochs, 'decisions': len(x),
                'warmup': not learning}

    def _batches(self, n, size):
        return np.array_split(self.rng.permutation(n), max(1, n // size))

    def _fit_critic(self, x, target, epochs, tick):
        for _ in range(epochs):
            for idx in self._batches(len(x), CRITIC_BATCH):
                acts = forward(self.critic, x[idx])
                delta = (acts[-1][:, 0] - target[idx])[:, None] / len(idx)
                self.critic_opt.step(self.critic, backward(self.critic, acts, delta), CRITIC_RATE)
            tick()

    def _fit_policy(self, x, level, adv, tick):
        old = log_prob(forward(self.policy, x)[-1], level)
        adv = np.clip((adv - adv.mean()) / (adv.std() + 1e-8), -5, 5)
        kl = 0.0
        for epoch in range(1, EPOCHS + 1):
            for idx in self._batches(len(x), BATCH):
                acts = forward(self.policy, x[idx])
                logp, grad = log_prob(acts[-1], level[idx], True)
                ratio, a = np.exp(logp - old[idx]), adv[idx]
                # Oltre il limite di CLIP una mossa non spinge piu'
                use = ~(((a > 0) & (ratio > 1 + CLIP)) | ((a < 0) & (ratio < 1 - CLIP)))
                delta = -(a * ratio * use)[:, None] * grad / len(idx)
                self.policy_opt.step(self.policy, backward(self.policy, acts, delta),
                                     LEARNING_RATE)
            kl = float(np.mean(old - log_prob(forward(self.policy, x)[-1], level)))
            tick()
            if kl > KL_STOP:
                break
        return kl, epoch

    def state(self):
        return {'policy': self.policy, 'policy_opt': self.policy_opt.state(),
                'critic': self.critic, 'critic_opt': self.critic_opt.state(),
                'value_mean': self.value_mean, 'value_scale': self.value_scale,
                'updates': self.updates, 'rng': self.rng.bit_generator.state}

    def load(self, state):
        self.policy, self.critic = state['policy'], state['critic']
        self.policy_opt.load(state['policy_opt'])
        self.critic_opt.load(state['critic_opt'])
        self.value_mean, self.value_scale = state['value_mean'], state['value_scale']
        self.updates = state['updates']
        self.rng.bit_generator.state = state['rng']

    def finite(self):
        return all(np.isfinite(p).all() for layer in self.policy + self.critic for p in layer)
