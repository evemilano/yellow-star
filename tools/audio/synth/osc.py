"""Oscillatori band-limited (polyBLEP) e strumenti di base.

Tutti gli oscillatori accettano una frequenza scalare o un array per campione
(sweep, portamento, vibrato): la fase e' l'integrale della frequenza, quindi
le variazioni non producono salti.
"""

import numpy as np
from scipy.signal import lfilter

from .core import SR, time_axis
from .filters import lowpass_tv

# Offset dei 7 oscillatori del supersaw (JP-8000, normalizzati a detune = 1)
SUPERSAW_OFFSETS = np.array([-0.11002313, -0.06288439, -0.01952356, 0.0,
                             0.01991221, 0.06216538, 0.10745242])


def _as_freq(freq, n: int) -> np.ndarray:
    f = np.asarray(freq, dtype=np.float64)
    if f.ndim == 0:
        f = np.full(n, float(f))
    return f


def phase(freq, n: int, phase0: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Fase in [0, 1) e incremento per campione (dt = f / SR)."""
    f = _as_freq(freq, n)
    dt = f / SR
    ph = (phase0 + np.concatenate(([0.0], np.cumsum(dt[:-1])))) % 1.0
    return ph, dt


def _blep(t: np.ndarray, dt: np.ndarray) -> np.ndarray:
    """Residuo polyBLEP di ordine 2 attorno alla discontinuita' in t = 0."""
    y = np.zeros_like(t)
    m1 = t < dt
    x = t[m1] / dt[m1]
    y[m1] = x + x - x * x - 1.0
    m2 = t > 1.0 - dt
    x = (t[m2] - 1.0) / dt[m2]
    y[m2] = x * x + x + x + 1.0
    return y


def saw(freq, n: int, phase0: float = 0.0) -> np.ndarray:
    ph, dt = phase(freq, n, phase0)
    return 2.0 * ph - 1.0 - _blep(ph, dt)


def pulse(freq, n: int, width=0.5, phase0: float = 0.0) -> np.ndarray:
    """Onda rettangolare con duty `width` (scalare o array), senza DC."""
    ph, dt = phase(freq, n, phase0)
    w = np.clip(_as_freq(width, n), 0.05, 0.95)
    y = np.where(ph < w, 1.0, -1.0)
    y += _blep(ph, dt)
    y -= _blep((ph - w) % 1.0, dt)
    return y - (2.0 * w - 1.0)


def sine(freq, n: int, phase0: float = 0.0) -> np.ndarray:
    ph, _ = phase(freq, n, phase0)
    return np.sin(2.0 * np.pi * ph)


def triangle(freq, n: int, phase0: float = 0.0) -> np.ndarray:
    """Triangolo naive: le armoniche calano di 12 dB/ottava, l'aliasing e' trascurabile."""
    ph, _ = phase(freq, n, phase0 + 0.25)
    return 4.0 * np.abs(ph - 0.5) - 1.0


def noise(n: int, gen: np.random.Generator) -> np.ndarray:
    return gen.uniform(-1.0, 1.0, n)


def gate_envelope(gate: np.ndarray, attack: float, release: float) -> np.ndarray:
    """Inviluppo da un gate 0/1: attacco e rilascio esponenziali.

    Lavora per segmenti di gate aperto (pochi per brano), quindi resta
    vettoriale; un attacco riparte dal livello lasciato dal rilascio precedente.
    """
    n = len(gate)
    env = np.zeros(n)
    g = gate > 0
    edges = np.flatnonzero(np.diff(np.concatenate(([0], g.view(np.int8), [0]))))
    starts, ends = edges[0::2], edges[1::2]
    level = 0.0
    prev_end = 0
    for a, b in zip(starts, ends):
        # rilascio dal segmento precedente fino all'inizio di questo
        if a > prev_end:
            tau = np.arange(a - prev_end) / SR
            env[prev_end:a] = level * np.exp(-tau / release)
            level = level * np.exp(-(a - prev_end) / SR / release)
        tau = np.arange(b - a) / SR
        env[a:b] = 1.0 - (1.0 - level) * np.exp(-tau / attack)
        level = env[b - 1]
        prev_end = b
    if prev_end < n:
        tau = np.arange(n - prev_end) / SR
        env[prev_end:] = level * np.exp(-tau / release)
    return env


# ── Strumenti ──────────────────────────────────────────────

def supersaw(freq, n: int, gen: np.random.Generator, detune: float = 0.35,
             side_gain: float = 0.6, spread: float = 0.8) -> np.ndarray:
    """Supersaw a 7 voci, stereo: le voci laterali si aprono sul panorama."""
    f = _as_freq(freq, n)
    out = np.zeros((n, 2))
    pans = np.linspace(-spread, spread, 7)
    for i, off in enumerate(SUPERSAW_OFFSETS):
        v = saw(f * (1.0 + off * detune), n, gen.uniform())
        g = 1.0 if off == 0.0 else side_gain
        theta = (pans[i] + 1.0) * np.pi / 4.0
        out[:, 0] += v * g * np.cos(theta)
        out[:, 1] += v * g * np.sin(theta)
    return out / (1.0 + 6.0 * side_gain) * 1.6


def fm_bass(freq, n: int, dur: float, index: float = 2.2, ratio: float = 1.0,
            index_tau: float = 0.12, sub: float = 0.5) -> np.ndarray:
    """Basso FM: portante sinusoidale modulata con indice che decade, piu' sub.

    L'indice alto all'attacco da' il "graffio", poi il suono si arrotonda.
    """
    f = _as_freq(freq, n)
    t = time_axis(n)
    idx = index * (0.35 + 0.65 * np.exp(-t / index_tau))
    ph_m, _ = phase(f * ratio, n)
    mod = np.sin(2 * np.pi * ph_m)
    ph_c, _ = phase(f, n)
    car = np.sin(2 * np.pi * ph_c + idx * mod)
    sub_osc = np.sin(2 * np.pi * phase(f * 0.5, n)[0])
    return car * 0.75 + sub_osc * sub


def pluck(freq, n: int, gen: np.random.Generator, bright: float = 1.0,
          tau: float = 0.18) -> np.ndarray:
    """Pluck sintetico: saw + pulse con filtro che si chiude in fretta."""
    f = _as_freq(freq, n)
    t = time_axis(n)
    x = saw(f, n, gen.uniform()) * 0.6 + pulse(f * 1.003, n, 0.3, gen.uniform()) * 0.4
    fc = 300.0 + (5200.0 * bright) * np.exp(-t / 0.07)
    y = lowpass_tv(x, fc, q=1.4)
    return y * np.exp(-t / tau)


def loop_lock(f: np.ndarray, loop_n: int | None) -> np.ndarray:
    """Riscala di pochissimo una traiettoria di frequenza perche' l'oscillatore
    compia un numero intero di periodi nel secondo giro di un loop.

    Un oscillatore libero (il lead suona su tutto il brano) altrimenti
    riprenderebbe il giro con un'altra fase e la giunzione avrebbe uno
    scalino. Su ~20000 periodi la correzione vale meno di 0.1 cent.
    """
    if not loop_n or len(f) < 2 * loop_n:
        return f
    p = float(f[loop_n:2 * loop_n].sum()) / SR
    if p < 1.0:
        return f
    return f * (round(p) / p)


def lead_line(notes: list[tuple[float, float, float, float]], n: int,
              glide_s: float = 0.06, vib_rate: float = 5.5, vib_cents: float = 14.0,
              vib_delay: float = 0.22, cutoff: float = 3800.0,
              loop_n: int | None = None) -> np.ndarray:
    """Lead monofonico con portamento.

    `notes` = [(start_s, dur_s, hz, vel)] ordinate. Con `loop_n` (campioni di
    un giro) gli oscillatori e il vibrato diventano periodici sul loop. Tra due note legate (la
    seconda parte quando la prima suona ancora o entro 30 ms) la frequenza
    scivola in `glide_s`; il gate resta aperto. Vibrato ritardato a ogni nota.
    """
    t = time_axis(n)
    if not notes:
        return np.zeros(n)
    # Traiettoria di frequenza: a gradini in semitoni, poi addolcita col glide
    log_f = np.full(n, np.log(notes[0][2]))
    gate = np.zeros(n)
    vel = np.zeros(n)
    note_start = np.zeros(n)
    for start, dur, hz, v in notes:
        a = int(round(start * SR))
        b = min(n, int(round((start + dur) * SR)))
        log_f[a:] = np.log(hz)
        gate[a:b] = 1.0
        vel[a:] = v
        note_start[a:] = start
    # glide: filtro a un polo sulla traiettoria logaritmica (portamento esponenziale)
    k =np.exp(-1.0 / max(1.0, glide_s * SR / 3.0))
    log_f = lfilter([1 - k], [1, -k], log_f - log_f[0]) + log_f[0]
    # vibrato che entra dopo vib_delay da ogni attacco
    since = t - note_start
    vib_amt = np.clip((since - vib_delay) / 0.25, 0.0, 1.0) * vib_cents / 1200.0
    if loop_n:
        # vibrato con un numero intero di cicli nel loop
        vib_rate = max(1, round(vib_rate * loop_n / SR)) * SR / loop_n
    f = np.exp(log_f) * 2.0 ** (vib_amt * np.sin(2 * np.pi * vib_rate * t))
    x = (saw(loop_lock(f, loop_n), n) * 0.55
         + pulse(loop_lock(f * 1.004, loop_n), n, 0.36) * 0.35
         + saw(loop_lock(f * 0.5, loop_n), n) * 0.18)
    env = gate_envelope(gate, attack=0.006, release=0.09) * (0.65 + 0.35 * vel)
    # filtro che si apre leggermente a ogni attacco
    fc = cutoff * (0.75 + 0.5 * np.exp(-np.clip(since, 0, None) / 0.15))
    return lowpass_tv(x, fc, q=0.9) * env
