"""Progetti degli effetti sonori (mono, 44.1 kHz).

Ogni funzione ritorna il segnale grezzo in float: livello, limiter, rifinitura
della coda e fade li applica `build_audio.finish_sfx`, uguale per tutti.
Le varianti (shoot, explosion) cambiano altezza, tempi e seed del rumore:
suonate a caso dal mixer evitano l'effetto "mitragliatrice" della ripetizione.

Stessa tavolozza della musica: La minore, timbri polyBLEP e supersaw, code
nel riverbero a convoluzione; il game over e' uno stinger col tema del title.
"""

import numpy as np

from tools.audio.synth.core import adsr, fade, glide, note_hz, rng, samples, time_axis
from tools.audio.synth.filters import (bandpass, highpass, highpass_tv, lowpass,
                                       lowpass_tv)
from tools.audio.synth.fx import bitcrush, convolve_full, drive, pingpong, reverb_ir
from tools.audio.synth.osc import (fm_bass, lead_line, phase, pulse, saw, sine,
                                   supersaw)


def _mono(x):
    return x.mean(axis=1) if x.ndim == 2 else x


def _pad_to(x, n):
    if len(x) >= n:
        return x[:n]
    return np.concatenate([x, np.zeros(n - len(x))])


def _with_reverb(dry, seconds, mix, seed, predelay=0.008):
    # chiusura del segnale secco: niente tagli netti che il riverbero allungherebbe
    dry = fade(dry, fade_out=0.06)
    wet = _mono(convolve_full(dry, reverb_ir(seconds, predelay=predelay, seed=seed)))
    out = _pad_to(dry, len(wet))
    return out + wet * mix


# ── Armi ───────────────────────────────────────────────────

_SHOOT = [  # (f_start, f_end, sweep_tau, duty, seed)
    (1650.0, 380.0, 0.028, 0.25, "a"),
    (1880.0, 440.0, 0.024, 0.30, "b"),
    (1450.0, 340.0, 0.032, 0.22, "c"),
]


def shoot(variant: int) -> np.ndarray:
    """Laser: pulse stretto con pitch che crolla, click iniziale, coda corta."""
    f0, f1, tau, duty, seed = _SHOOT[variant]
    # 0.24 s con fade finale di 60 ms: l'inviluppo e' gia' a -50 dB; piu' lungo
    # occuperebbe solo voci (4 colpi al secondo) con una coda che non si sente
    n = samples(0.24)
    t = time_axis(n)
    f = f1 + (f0 - f1) * np.exp(-t / tau)
    body = pulse(f, n, duty) * 0.6 + saw(f * 1.5, n) * 0.25 * np.exp(-t / 0.02)
    body = lowpass_tv(body, 1800.0 + 9000.0 * np.exp(-t / 0.03), q=1.6)
    env = np.exp(-t / 0.042) * np.clip(t / 0.0006, 0, 1)
    gen = rng("shoot", seed)
    click = highpass(gen.uniform(-1, 1, n), 4000.0) * np.exp(-t / 0.002) * 0.5
    return fade(drive(body * env + click, 1.5), fade_out=0.06)


_EXPL = [  # (durata, thump_hi, thump_lo, filter_tau, seed)
    (0.95, 120.0, 42.0, 0.09, "a"),
    (1.05, 100.0, 36.0, 0.12, "b"),
    (0.85, 140.0, 48.0, 0.07, "c"),
]


def explosion(variant: int) -> np.ndarray:
    """Esplosione: colpo sub, rumore che si chiude, schegge crepitanti, coda in sala."""
    dur, f_hi, f_lo, ftau, seed = _EXPL[variant]
    n = samples(dur)
    t = time_axis(n)
    gen = rng("explosion", seed)
    nz = gen.uniform(-1, 1, n)
    roar = lowpass_tv(nz, 250.0 + 7000.0 * np.exp(-t / ftau), q=1.3)
    roar *= np.exp(-t / 0.22) * np.clip(t / 0.001, 0, 1)
    f = f_lo + (f_hi - f_lo) * np.exp(-t / 0.05)
    thump = np.sin(2 * np.pi * phase(f, n)[0]) * np.exp(-t / 0.16) * np.clip(t / 0.002, 0, 1)
    # crepitio: impulsi sparsi sempre piu' rari
    dens = 0.004 * np.exp(-t / 0.25)
    imp = (gen.uniform(size=n) < dens) * gen.uniform(-1, 1, n)
    crackle = bandpass(imp, 1500.0, 7000.0) * 2.5
    dry = drive(roar * 1.1 + thump * 0.9 + crackle * 0.5, 2.2)
    return _with_reverb(dry, 0.9, 0.22, "expl" + seed)


def missile() -> np.ndarray:
    """Lancio missile: accensione, getto di rumore che sale, motore a dente di sega."""
    n = samples(0.75)
    t = time_axis(n)
    gen = rng("missile")
    nz = gen.uniform(-1, 1, n)
    fc = glide(t, [(0.0, 500.0), (0.35, 3800.0), (0.75, 2400.0)])
    jet = lowpass_tv(highpass_tv(nz, fc * 0.4, q=0.9), fc * 1.8, q=1.0)
    env_j = adsr(n, 0.015, 0.2, 0.55, 0.35, gate=0.32)
    f = glide(t, [(0.0, 110.0), (0.4, 420.0), (0.75, 380.0)])
    motor = lowpass(saw(f, n) + saw(f * 1.01, n), 1800.0) * adsr(n, 0.004, 0.3, 0.4, 0.3, gate=0.3)
    ign = highpass(gen.uniform(-1, 1, n), 1500.0) * np.exp(-t / 0.006)
    return drive(jet * env_j * 1.2 + motor * 0.35 + ign * 0.8, 1.4)


def bomb() -> np.ndarray:
    """Bomba: schiocco, caduta sub lunghissima, muro di rumore che si chiude, sala grande."""
    n = samples(2.8)
    t = time_axis(n)
    gen = rng("bomb")
    crack = highpass(gen.uniform(-1, 1, n), 2000.0) * np.exp(-t / 0.012)
    # caduta fermata a 40 Hz: sotto i 30 Hz la coda non la riproduce quasi
    # nessun impianto e consumava il margine di livello (81% dell'energia < 60 Hz)
    f = glide(t, [(0.0, 90.0), (0.08, 60.0), (1.2, 42.0), (2.8, 40.0)])
    sub = np.sin(2 * np.pi * phase(f, n)[0]) * np.exp(-t / 0.55) * np.clip(t / 0.002, 0, 1)
    wall = lowpass_tv(gen.uniform(-1, 1, n), 120.0 + 5000.0 * np.exp(-t / 0.18), q=1.1)
    wall *= np.exp(-t / 0.45) * np.clip(t / 0.003, 0, 1)
    dry = drive(crack * 0.7 + sub * 1.1 + wall * 1.2, 2.0)
    return _with_reverb(dry, 2.2, 0.3, "bomb", predelay=0.02)


# ── Nave e progressione ────────────────────────────────────

def powerup() -> np.ndarray:
    """Raccolta: arpeggio di La maggiore a pulse con scintilla e eco ping-pong."""
    notes = ["A5", "C#6", "E6", "A6"]
    step = 0.055
    n = samples(1.1)
    out = np.zeros(n)
    for i, name in enumerate(notes):
        m = samples(0.16)
        tt = time_axis(m)
        hz = note_hz(name)
        x = pulse(hz, m, 0.5) * 0.5 + sine(hz * 2, m) * 0.3
        x = lowpass(x, 7000.0) * np.exp(-tt / 0.06) * np.clip(tt / 0.0008, 0, 1)
        a = samples(i * step)
        out[a:a + m] += x[:n - a] * (0.8 + 0.07 * i)
    t = time_axis(n)
    shimmer = sine(glide(t, [(0.0, 2000.0), (0.3, 5200.0)]), n) * np.exp(-t / 0.12) * 0.12
    dry = out + shimmer
    echo = _mono(pingpong(dry, 0.75 * 0.6 / 2, feedback=0.35, taps=3, damp_hz=5000.0))
    return dry + echo * 0.6


def player_hit() -> np.ndarray:
    """Colpo subito: cluster di saw che crolla, rumore, grana bitcrush."""
    n = samples(0.55)
    t = time_axis(n)
    gen = rng("player_hit")
    drop = glide(t, [(0.0, 1.0), (0.35, 0.35), (0.55, 0.3)])
    cl = sum(saw(hz * drop, n, gen.uniform()) for hz in (170.0, 181.0, 254.0))
    cl = lowpass_tv(cl, 600.0 + 5000.0 * np.exp(-t / 0.06), q=2.0)
    env = adsr(n, 0.001, 0.12, 0.5, 0.3, gate=0.18)
    burst = bandpass(gen.uniform(-1, 1, n), 600.0, 8000.0) * np.exp(-t / 0.025)
    thump = np.sin(2 * np.pi * phase(70.0 + 120.0 * np.exp(-t / 0.03), n)[0]) * np.exp(-t / 0.08)
    x = cl * env * 0.45 + burst * 0.8 + thump * 0.7
    return drive(bitcrush(drive(x, 1.6), bits=7, hold=3) * 0.7 + x * 0.3, 1.3)


def shield_hit() -> np.ndarray:
    """Colpo assorbito: campana FM inarmonica, cristallina e breve."""
    n = samples(0.45)
    t = time_axis(n)
    gen = rng("shield_hit")
    fc = 1320.0
    idx = 3.0 * np.exp(-t / 0.04) + 0.4
    mod = np.sin(2 * np.pi * phase(fc * 1.41, n)[0])
    bell = np.sin(2 * np.pi * phase(fc, n)[0] + idx * mod) * np.exp(-t / 0.09)
    bell2 = np.sin(2 * np.pi * phase(fc * 2.76, n)[0]) * np.exp(-t / 0.04) * 0.3
    zap = highpass(gen.uniform(-1, 1, n), 6000.0) * np.exp(-t / 0.004) * 0.6
    dry = (bell + bell2) * np.clip(t / 0.0005, 0, 1) + zap
    return _with_reverb(dry, 0.6, 0.18, "shield_hit")


def shield_break() -> np.ndarray:
    """Rottura scudo: schegge di vetro sparse, tono che crolla, coda breve."""
    n = samples(1.0)
    t = time_axis(n)
    gen = rng("shield_break")
    glass = np.zeros(n)
    for _ in range(42):
        hz = gen.uniform(2200.0, 9500.0)
        off = samples(gen.uniform(0.0, 0.09) ** 1.5 * 2.5)
        tau = gen.uniform(0.03, 0.2)
        m = n - off
        tt = time_axis(m)
        glass[off:] += np.sin(2 * np.pi * hz * tt + gen.uniform(0, 6.28)) * np.exp(-tt / tau) \
            * gen.uniform(0.3, 1.0) * np.clip(tt / 0.0004, 0, 1)
    glass /= 6.0
    burst = highpass(gen.uniform(-1, 1, n), 3000.0) * np.exp(-t / 0.03)
    f = glide(t, [(0.0, 1400.0), (0.5, 220.0), (1.0, 180.0)])
    fall = lowpass(saw(f, n) + pulse(f * 1.5, n, 0.4), 3000.0) * adsr(n, 0.002, 0.2, 0.4, 0.3, gate=0.35)
    dry = glass + burst * 0.7 + fall * 0.35
    return _with_reverb(dry, 1.0, 0.2, "shield_break")


def level_up() -> np.ndarray:
    """Level up: arpeggio supersaw di La maggiore che si apre in un accordo tenuto."""
    notes = ["A4", "C#5", "E5", "A5"]
    step = 0.07
    n = samples(1.3)
    t = time_axis(n)
    out = np.zeros((n, 2))
    gen = rng("level_up")
    for i, name in enumerate(notes):
        last = i == len(notes) - 1
        gate = 0.55 if last else 0.09
        m = samples(gate + 0.4)
        x = supersaw(note_hz(name), m, gen, detune=0.25)
        x += supersaw(note_hz(name) * 2, m, gen, detune=0.2) * 0.4
        env = adsr(m, 0.002, 0.12, 0.7, 0.35, gate=gate)
        x = lowpass(x, 6500.0) * env[:, None]
        a = samples(i * step)
        b = min(n, a + m)
        out[a:b] += x[:b - a] * 0.8
    # accordo finale con la quinta e la decima sopra
    a = samples(3 * step)
    m = n - a
    chord = sum(supersaw(note_hz(nm), m, gen, detune=0.3) for nm in ("E5", "C#6"))
    chord = lowpass(chord, 4500.0) * adsr(m, 0.02, 0.3, 0.6, 0.45, gate=0.5)[:, None] * 0.35
    out[a:] += chord
    sparkle = sine(glide(t, [(0, 3000.0), (0.4, 6000.0)]), n) * np.exp(-t / 0.15) * 0.1
    dry = _mono(out) + sparkle
    return _with_reverb(dry, 1.6, 0.25, "level_up")


def game_over() -> np.ndarray:
    """Stinger di game over: impatto, poi il tema del title che scende e si spegne.

    La testa del tema (La-Do-Mi) viene rovesciata: Mi-Re-Do che cade sul La,
    sopra Fa maggiore -> La minore; tempo largo e lead con portamento.
    """
    n = samples(4.6)
    t = time_axis(n)
    gen = rng("game_over")
    # impatto iniziale (attacco immediato) come una nota del tema "rotta"
    imp_f = 55.0 + 140.0 * np.exp(-t / 0.04)
    impact = np.sin(2 * np.pi * phase(imp_f, n)[0]) * np.exp(-t / 0.25) * np.clip(t / 0.001, 0, 1)
    impact += lowpass_tv(gen.uniform(-1, 1, n), 300.0 + 6000.0 * np.exp(-t / 0.05)) \
        * np.exp(-t / 0.3) * 0.6
    beat = 0.6 * 1.25  # 100 BPM rallentato
    lead_notes = [(0.12, beat * 0.95, note_hz("E5"), 1.0),
                  (0.12 + beat, beat * 0.95, note_hz("D5"), 0.9),
                  (0.12 + 2 * beat, beat * 0.95, note_hz("C5"), 0.85),
                  (0.12 + 3 * beat, 1.1, note_hz("A4"), 0.8)]
    lead = lead_line(lead_notes, n, glide_s=0.09, cutoff=2600.0, vib_cents=20.0)
    # pad: Fa maggiore poi La minore
    pad = np.zeros((n, 2))
    for start, dur, names in ((0.12, 2 * beat, ("F3", "A3", "C4")),
                              (0.12 + 2 * beat, 2.0, ("E3", "A3", "C4"))):
        a = samples(start)
        m = min(n - a, samples(dur + 0.9))
        x = sum(supersaw(note_hz(nm), m, gen, detune=0.28) for nm in names)
        env = adsr(m, 0.15, 0.5, 0.75, 0.9, gate=dur)
        pad[a:a + m] += lowpass(x, 1400.0) * env[:, None] * 0.35
    bass_a = samples(0.12 + 2 * beat)
    m = n - bass_a
    bass = np.zeros(n)
    bass[bass_a:] = lowpass(fm_bass(note_hz("A2"), m, 2.0, index=1.2), 600.0) \
        * adsr(m, 0.01, 0.5, 0.6, 1.0, gate=1.6)
    dry = impact * 0.9 + lead * 0.55 + _mono(pad) + bass * 0.45
    echo = _mono(pingpong(lead, 0.45, feedback=0.4, taps=5))
    return _with_reverb(dry + echo * 0.25, 2.6, 0.3, "game_over", predelay=0.02)


# Effetti prodotti: nome file (senza estensione) -> (funzione, categoria)
SFX = {
    "shoot_1": (lambda: shoot(0), "sfx"),
    "shoot_2": (lambda: shoot(1), "sfx"),
    "shoot_3": (lambda: shoot(2), "sfx"),
    "explosion_1": (lambda: explosion(0), "sfx"),
    "explosion_2": (lambda: explosion(1), "sfx"),
    "explosion_3": (lambda: explosion(2), "sfx"),
    "powerup": (powerup, "sfx"),
    "player_hit": (player_hit, "sfx"),
    "missile": (missile, "sfx"),
    "bomb": (bomb, "sfx"),
    "shield_hit": (shield_hit, "sfx"),
    "shield_break": (shield_break, "sfx"),
    "level_up": (level_up, "sfx"),
    "game_over": (game_over, "stinger"),
}
