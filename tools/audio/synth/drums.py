"""Batteria sintetica anni '80: kick, snare con riverbero gated, hi-hat, tom.

Ogni colpo e' un one-shot mono deterministico (seed dal nome): il sequencer
lo renderizza una volta e lo copia su ogni step, quindi i due giri di un
loop sono identici campione per campione.
"""

import numpy as np

from .core import SR, rng, samples, time_axis
from .filters import bandpass, highpass, lowpass
from .fx import convolve_full, drive, gated_ir
from .osc import phase, pulse


def kick(length: float = 0.42, f_hi: float = 160.0, f_lo: float = 50.0,
         pitch_tau: float = 0.035, tau: float = 0.12, click: float = 0.35,
         seed: str = "kick") -> np.ndarray:
    n = samples(length)
    t = time_axis(n)
    f = f_lo + (f_hi - f_lo) * np.exp(-t / pitch_tau)
    ph, _ = phase(f, n)
    body = np.sin(2 * np.pi * ph)
    env = np.exp(-t / tau) * np.clip(t / 0.0015, 0, 1)
    # coda: fade finale per chiudere a zero
    env *= np.clip((length - t) / 0.03, 0, 1)
    gen = rng("kick_click", seed)
    clk = highpass(gen.uniform(-1, 1, n), 2500.0) * np.exp(-t / 0.003)
    y = drive(body * env * 1.2, 1.6) + clk * click
    return y * 0.95


def snare(length: float = 0.24, tone_hz: float = 185.0, noise_amt: float = 0.8,
          gate_s: float = 0.26, gate_mix: float = 0.55, seed: str = "snare") -> np.ndarray:
    """Rullante: corpo a due toni piu' rumore, poi riverbero gated (coda inclusa)."""
    n = samples(length)
    t = time_axis(n)
    gen = rng("snare", seed)
    body = (np.sin(2 * np.pi * phase(tone_hz * (1 + 0.5 * np.exp(-t / 0.01)), n)[0]) * 0.7
            + np.sin(2 * np.pi * phase(tone_hz * 1.62, n)[0]) * 0.35)
    body *= np.exp(-t / 0.05)
    nz = bandpass(gen.uniform(-1, 1, n), 1200.0, 9000.0) * np.exp(-t / 0.075)
    dry = (body + nz * noise_amt * 1.6) * np.clip(t / 0.0008, 0, 1)
    dry = drive(dry, 1.3)
    wet = convolve_full(dry, gated_ir(gate_s, seed)).mean(axis=1)
    out = np.zeros(len(wet))
    out[:n] += dry
    out += wet * gate_mix * 0.5
    fall = samples(0.01)
    out[-fall:] *= np.linspace(1, 0, fall) ** 2
    return out


def hat(open_: bool = False, seed: str = "hat") -> np.ndarray:
    """Hi-hat metallico: sei quadre inarmoniche (come la 808) piu' rumore."""
    length = 0.32 if open_ else 0.07
    n = samples(length)
    t = time_axis(n)
    gen = rng("hat", seed, open_)
    metal = np.zeros(n)
    for f in (205.3, 304.4, 369.6, 522.7, 540.0, 800.0):
        metal += pulse(f * 1.95, n, 0.5, gen.uniform())
    x = metal * 0.15 + gen.uniform(-1, 1, n) * 0.6
    x = highpass(bandpass(x, 6000.0, 16000.0), 7000.0)
    tau = 0.09 if open_ else 0.014
    env = np.exp(-t / tau) * np.clip(t / 0.0005, 0, 1)
    env *= np.clip((length - t) / 0.01, 0, 1)
    return x * env * 1.4


def crash(length: float = 1.8, seed: str = "crash") -> np.ndarray:
    """Piatto crash: rumore e parziali metalliche, coda lunga che si scurisce."""
    n = samples(length)
    t = time_axis(n)
    gen = rng("crash", seed)
    metal = np.zeros(n)
    for f in gen.uniform(3000.0, 9000.0, 9):
        metal += pulse(f, n, 0.5, gen.uniform())
    x = gen.uniform(-1, 1, n) * 0.7 + metal * 0.06
    bright = highpass(x, 5000.0)
    dark = bandpass(x, 2500.0, 7000.0)
    env_b = np.exp(-t / 0.35)
    env_d = np.exp(-t / 0.7)
    y = bright * env_b + dark * env_d * 0.6
    y *= np.clip(t / 0.001, 0, 1) * np.clip((length - t) / 0.2, 0, 1)
    return y


def tom(hz: float = 110.0, length: float = 0.45, seed: str = "tom") -> np.ndarray:
    """Tom sintetico (Simmons): sinusoide con pitch che scende e un po' di rumore."""
    n = samples(length)
    t = time_axis(n)
    gen = rng("tom", seed, hz)
    f = hz * (1.0 + 0.6 * np.exp(-t / 0.05))
    body = np.sin(2 * np.pi * phase(f, n)[0]) * np.exp(-t / 0.16)
    nz = lowpass(gen.uniform(-1, 1, n), 3000.0) * np.exp(-t / 0.02) * 0.25
    env = np.clip(t / 0.001, 0, 1) * np.clip((length - t) / 0.03, 0, 1)
    return drive((body + nz) * env, 1.4) * 0.9


def clap(length: float = 0.3, seed: str = "clap") -> np.ndarray:
    """Clap: tre schiocchi di rumore ravvicinati e una coda in banda."""
    n = samples(length)
    t = time_axis(n)
    gen = rng("clap", seed)
    nz = bandpass(gen.uniform(-1, 1, n), 900.0, 7000.0)
    env = np.zeros(n)
    for k, off in enumerate((0.0, 0.011, 0.022)):
        tt = t - off
        env += np.where(tt >= 0, np.exp(-np.clip(tt, 0, None) / 0.006), 0.0) * (0.8 + 0.1 * k)
    env += np.where(t >= 0.022, np.exp(-np.clip(t - 0.022, 0, None) / 0.07), 0.0) * 0.6
    env *= np.clip(t / 0.0005, 0, 1) * np.clip((length - t) / 0.02, 0, 1)
    return nz * env * 1.3


def boom(length: float = 1.4, f_hi: float = 110.0, f_lo: float = 36.0,
         seed: str = "boom") -> np.ndarray:
    """Boom da drop: kick lungo con sub che scende fino a 36 Hz."""
    n = samples(length)
    t = time_axis(n)
    f = f_lo + (f_hi - f_lo) * np.exp(-t / 0.09)
    body = np.sin(2 * np.pi * phase(f, n)[0])
    env = np.exp(-t / 0.45) * np.clip(t / 0.002, 0, 1) * np.clip((length - t) / 0.1, 0, 1)
    gen = rng("boom_click", seed)
    clk = highpass(gen.uniform(-1, 1, n), 2000.0) * np.exp(-t / 0.004)
    return (body * env + clk * 0.3) * 0.95


EXTRA_VOICES = {"P": clap, "B": boom}
_STANDARD = {"K": kick, "S": snare, "C": crash}


def extra_voices(seed: str, overrides: dict | None = None) -> dict[str, np.ndarray]:
    """Voci aggiunte da S3 (P clap, B boom) e colpi del kit con parametri propri.

    `overrides` = {voce: kwargs}; le voci K, S, C, P, B accettano i parametri
    delle loro funzioni, h/o quelli di `hat` (senza `open_`).
    """
    overrides = overrides or {}
    out = {v: fn(seed=seed, **overrides.get(v, {})) for v, fn in EXTRA_VOICES.items()}
    for v, kw in overrides.items():
        if v in _STANDARD:
            out[v] = _STANDARD[v](seed=seed, **kw)
        elif v in ("h", "o"):
            out[v] = hat(v == "o", seed=kw.get("seed", seed))
    return out


def drum_kit(seed: str = "kit") -> dict[str, np.ndarray]:
    """Kit standard del brano: chiavi usate dai pattern di batteria."""
    return {
        "K": kick(seed=seed),
        "S": snare(seed=seed),
        "h": hat(False, seed=seed),
        "o": hat(True, seed=seed),
        "C": crash(seed=seed),
        "T": tom(147.0, seed=seed),   # tom alto
        "M": tom(110.0, seed=seed),   # tom medio
        "L": tom(82.0, seed=seed),    # tom basso
    }
