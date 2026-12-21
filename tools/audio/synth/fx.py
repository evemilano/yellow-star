"""Effetti e master: sidechain, chorus, delay ping-pong, riverberi, soft-clip, limiter.

Il riverbero e' a convoluzione con una risposta all'impulso sintetica
(rumore con decadimento per bande): con `oaconvolve` costa poco anche su
due giri di un brano, a differenza di comb e allpass ricorsivi lunghi.
"""

import numpy as np
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.signal import oaconvolve

from .core import SR, db_to_lin, rng, samples, time_axis
from .filters import highpass, lowpass, one_pole_lp


def _stereo(x: np.ndarray) -> np.ndarray:
    return x if x.ndim == 2 else np.stack([x, x], axis=1)


# ── Dinamica a tempo ───────────────────────────────────────

def sidechain_gain(n: int, hits_s, depth: float = 0.5, release: float = 0.28,
                   attack: float = 0.004) -> np.ndarray:
    """Curva di "pump": a ogni colpo il guadagno scende di `depth` e risale.

    La discesa dura `attack` (niente clic), la risalita segue una smoothstep
    lunga `release`. Con colpi ravvicinati vale il minimo delle curve.
    """
    g = np.ones(n)
    seg_len = samples(attack + release)
    tau = np.arange(seg_len) / SR
    down = np.clip(tau / attack, 0.0, 1.0)
    u = np.clip((tau - attack) / release, 0.0, 1.0)
    up = 1.0 - (u * u * (3.0 - 2.0 * u))
    shape = 1.0 - depth * np.where(tau < attack, down, up)
    for h in hits_s:
        a = samples(h)
        if a >= n or a + seg_len <= 0:
            continue
        s0 = max(0, -a)
        b = min(n, a + seg_len)
        g[a + s0:b] = np.minimum(g[a + s0:b], shape[s0:b - a])
    return g


# ── Modulazione e spazio ───────────────────────────────────

def chorus(x: np.ndarray, rate: float = 0.6, depth_ms: float = 3.0,
           base_ms: float = 12.0, mix: float = 0.45) -> np.ndarray:
    """Chorus stereo a due linee modulate in quadratura (uscita stereo).

    Per un loop senza cuciture `rate` deve fare un numero intero di cicli
    nella durata del loop: lo sceglie chi chiama (vedi `loop_rate`).
    """
    xs = _stereo(x)
    n = len(xs)
    t = time_axis(n)
    idx = np.arange(n, dtype=np.float64)
    out = np.empty_like(xs)
    for ch, ph in ((0, 0.0), (1, np.pi / 2.0)):
        d = (base_ms + depth_ms * np.sin(2 * np.pi * rate * t + ph)) * SR / 1000.0
        src = xs[:, ch] if ch < xs.shape[1] else xs[:, 0]
        wet = np.interp(idx - d, idx, src, left=0.0)
        out[:, ch] = src * (1.0 - mix) + wet * mix
    return out


def loop_rate(target_hz: float, loop_s: float) -> float:
    """Frequenza vicina a `target_hz` con un numero intero di cicli nel loop."""
    cycles = max(1, round(target_hz * loop_s))
    return cycles / loop_s


def pingpong(x: np.ndarray, delay_s: float, feedback: float = 0.45, taps: int = 8,
             damp_hz: float = 4500.0) -> np.ndarray:
    """Delay ping-pong (solo segnale ritardato, stereo).

    Ogni ripetizione alterna sinistra e destra, si attenua di `feedback` e
    passa da un passa-basso in piu' (le eco si scuriscono come su nastro).
    """
    mono = x.mean(axis=1) if x.ndim == 2 else x
    n = len(mono)
    out = np.zeros((n, 2))
    d = samples(delay_s)
    tap = mono.copy()
    gain = 1.0
    for k in range(1, taps + 1):
        tap = one_pole_lp(tap, damp_hz)
        gain *= feedback
        shift = d * k
        if shift >= n:
            break
        out[shift:, (k - 1) % 2] += tap[:n - shift] * gain
    return out


def reverb_ir(seconds: float = 2.2, predelay: float = 0.012, seed: str = "rev",
              hf_ratio: float = 0.45, width: float = 1.0, density: float = 1.0) -> np.ndarray:
    """Risposta all'impulso stereo: rumore con RT60 = `seconds` sui bassi e
    `seconds * hf_ratio` sugli acuti, predelay e riflessioni iniziali."""
    n = samples(seconds * 1.2 + predelay)
    t = time_axis(n)
    gen = rng("reverb_ir", seed)
    ir = np.zeros((n, 2))
    pre = samples(predelay)
    for ch in range(2):
        nz = gen.standard_normal(n)
        if density < 1.0:
            nz *= gen.uniform(size=n) < density
        lo = lowpass(nz, 2500.0)
        hi = nz - lo
        env_lo = 10.0 ** (-3.0 * t / seconds)
        env_hi = 10.0 ** (-3.0 * t / (seconds * hf_ratio))
        tail = lo * env_lo + hi * env_hi
        tail[:pre] = 0.0
        # riflessioni iniziali sparse nei primi 40 ms
        for _ in range(6):
            pos = pre + int(gen.uniform(0.002, 0.04) * SR)
            if pos < n:
                tail[pos] += gen.uniform(-1.5, 1.5)
        ir[:, ch] = tail
    # larghezza: mescola i canali verso il mid
    mid = ir.mean(axis=1, keepdims=True)
    ir = mid + (ir - mid) * width
    ir /= np.sqrt((ir ** 2).sum() / 2.0)
    return highpass(ir, 120.0)


def gated_ir(gate_s: float = 0.28, seed: str = "gate", fall_s: float = 0.02) -> np.ndarray:
    """Riverbero "gated" anni '80: coda densa e piatta tagliata di netto."""
    n = samples(gate_s + fall_s)
    t = time_axis(n)
    gen = rng("gated_ir", seed)
    env = np.where(t < gate_s, 1.0 - 0.35 * t / gate_s,
                   0.65 * np.clip(1.0 - (t - gate_s) / fall_s, 0.0, 1.0) ** 2)
    ir = gen.standard_normal((n, 2)) * env[:, None]
    ir = lowpass(ir, 7000.0)
    ir /= np.sqrt((ir ** 2).sum() / 2.0)
    return ir


def convolve(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """Convoluzione (uscita stereo, lunga quanto l'ingresso: la coda si taglia)."""
    xs = _stereo(x)
    irs = _stereo(ir)
    n = len(xs)
    out = np.empty((n, 2))
    for ch in range(2):
        out[:, ch] = oaconvolve(xs[:, ch], irs[:, ch], mode="full")[:n]
    return out


def convolve_full(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """Come `convolve` ma con la coda intera (effetti one-shot)."""
    xs = _stereo(x)
    irs = _stereo(ir)
    return np.stack([oaconvolve(xs[:, ch], irs[:, ch], mode="full") for ch in range(2)], axis=1)


# ── Saturazione e master ───────────────────────────────────

def soft_clip(x: np.ndarray, knee: float = 0.7) -> np.ndarray:
    """Lineare fino a `knee`, poi curva tanh che tende a 1: niente spigoli."""
    a = np.abs(x)
    over = a > knee
    y = x.copy()
    k = 1.0 - knee
    y[over] = np.sign(x[over]) * (knee + k * np.tanh((a[over] - knee) / k))
    return y


def drive(x: np.ndarray, amount: float) -> np.ndarray:
    """Saturazione tanh normalizzata (amount > 0)."""
    return np.tanh(x * amount) / np.tanh(amount)


def drive_os(x: np.ndarray, amount: float, factor: int = 4) -> np.ndarray:
    """Come `drive` ma con sovracampionamento: le armoniche della tanh oltre
    Nyquist non si ripiegano nella banda udibile (aliasing)."""
    from scipy.signal import resample_poly
    up = resample_poly(x, factor, 1, axis=0)
    return resample_poly(np.tanh(up * amount) / np.tanh(amount), 1, factor, axis=0)[:len(x)]


def bitcrush(x: np.ndarray, bits: int = 8, hold: int = 2) -> np.ndarray:
    """Riduzione di bit e sample-and-hold: grana lo-fi per gli impatti."""
    q = 2.0 ** (bits - 1)
    y = np.round(x * q) / q
    if hold > 1:
        idx = (np.arange(len(y)) // hold) * hold
        y = y[idx]
    return y


def limiter(x: np.ndarray, ceiling_db: float = -1.5, window_ms: float = 6.0,
            circular: bool = False) -> np.ndarray:
    """Limiter a lookahead senza superamenti.

    Guadagno richiesto per campione, minimo su una finestra centrata di
    `window_ms` e media mobile su meta' finestra: la media resta sotto il
    guadagno richiesto in ogni picco, quindi l'uscita non supera il ceiling.
    Con `circular` il segnale e' un loop e le finestre girano sul bordo.
    """
    ceil = db_to_lin(ceiling_db)
    peak = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    req = np.minimum(1.0, ceil / np.maximum(peak, 1e-12))
    if req.min() >= 1.0:
        return x.copy()
    w = max(3, samples(window_ms / 1000.0) | 1)
    mode = "wrap" if circular else "nearest"
    g = minimum_filter1d(req, size=w, mode=mode)
    g = uniform_filter1d(g, size=max(1, w // 2), mode=mode)
    y = (x.T * g).T if x.ndim == 2 else x * g
    # sicurezza numerica: la media puo' superare di un ulp il richiesto
    return np.clip(y, -ceil, ceil)


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x))))


def normalize_rms(x: np.ndarray, target_db: float) -> np.ndarray:
    r = rms(x)
    return x if r <= 0 else x * (db_to_lin(target_db) / r)


def normalize_peak(x: np.ndarray, target_db: float) -> np.ndarray:
    p = float(np.abs(x).max())
    return x if p <= 0 else x * (db_to_lin(target_db) / p)


def master(x: np.ndarray, rms_db: float, ceiling_db: float = -1.5, knee: float = 0.8,
           circular: bool = False, max_iter: int = 4) -> np.ndarray:
    """Catena di master: RMS al target, soft-clip, limiter al ceiling.

    Il limiter abbassa un po' l'RMS: qualche iterazione riporta il livello
    al target senza superare il ceiling.
    """
    y = normalize_rms(x, rms_db)
    ceil = db_to_lin(ceiling_db)
    out = y
    gain = 1.0
    for _ in range(max_iter):
        z = soft_clip(y * gain / ceil, knee) * ceil
        out = limiter(z, ceiling_db, circular=circular)
        err = rms_db - 20.0 * np.log10(max(rms(out), 1e-12))
        if abs(err) < 0.1:
            break
        gain *= db_to_lin(err)
    return out
