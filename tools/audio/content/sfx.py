"""Progetti degli effetti sonori (mono, 44.1 kHz).

Ogni funzione ritorna il segnale grezzo in float: livello, limiter, rifinitura
della coda e fade li applica `build_audio.finish_sfx`, uguale per tutti.
Le varianti (sparo per tier, esplosione media) cambiano altezza, tempi e
seed del rumore: suonate a caso dal mixer evitano l'effetto "mitragliatrice"
della ripetizione.

Stessa tavolozza della musica: La minore, timbri polyBLEP e supersaw, code
nel riverbero a convoluzione; il game over e' uno stinger col tema del title.
"""

import numpy as np

from tools.audio.synth.core import adsr, fade, glide, note_hz, rng, samples, time_axis
from tools.audio.synth.filters import (bandpass, highpass, highpass_tv, lowpass,
                                       lowpass_tv)
from tools.audio.synth.fx import (bitcrush, convolve_full, drive, drive_os, pingpong,
                                  reverb_ir)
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


# â”€â”€ Armi â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
#
# Uno sparo per tier della nave (livelli arma 0-1, 2-3, 4-5, 6-7, 8-9, 10),
# in crescendo di carattere piu' che di volume: si sentono 4-6 volte al
# secondo, quindi la loudness ponderata cresce di poco (la fissano i volumi
# di SOUND_DEFS) mentre crescono gli strati. Il mono non ha larghezza
# stereo: lo "spessore" viene dallo spettro (piu' bande occupate, sub-click,
# corpo a dente di sega, armoniche FM) e da un transiente piu' deciso.
#   t1 laser sottile; t2 laser doppio in quinta + sub-click; t3 corpo saw;
#   t4 plasma con FM; t5 blaster pesante; t6 STAR: scintilla in maggiore
#   che sale (gli altri scendono), timbro riconoscibile.
# Ogni tier ha 2 varianti (a/b) micro-diverse: altezza, tempi e rumore.

# Parametri per tier: durata, laser (f0, f1, tau, duty, amp), sub (f0, f1,
# tau, amp), corpo saw (f0, f1, voci, detune, amp), fm (amp), spit
# (amp, banda bassa), crack (amp), star (amp), drive
_TIERS = {
    1: dict(dur=0.13, laser=(2600.0, 900.0, 0.016, 0.2, 1.0), env=0.034,
            sub=None, saw=None, fm=0.0, spit=(0.1, 5000.0), crack=0.0, star=0.0, drive=0.0),
    2: dict(dur=0.15, laser=(2300.0, 720.0, 0.018, 0.22, 0.9), env=0.038,
            fifth=0.45, sub=(330.0, 160.0, 0.018, 0.35), saw=None, fm=0.0,
            spit=(0.12, 4500.0), crack=0.0, star=0.0, drive=0.0),
    3: dict(dur=0.17, laser=(2000.0, 560.0, 0.02, 0.2, 0.8), env=0.036, fifth=0.3,
            sub=(260.0, 110.0, 0.026, 0.5), saw=(1040.0, 280.0, 2, 0.012, 0.45),
            fm=0.0, spit=(0.2, 3500.0), crack=0.0, star=0.0, drive=0.0),
    4: dict(dur=0.19, laser=(1800.0, 470.0, 0.022, 0.24, 0.7), env=0.04, fifth=0.25,
            sub=(220.0, 85.0, 0.034, 0.65), saw=(930.0, 235.0, 3, 0.014, 0.5),
            fm=0.32, spit=(0.42, 3000.0), crack=0.18, star=0.0, drive=1.15),
    5: dict(dur=0.21, laser=(1600.0, 400.0, 0.025, 0.28, 0.6), env=0.044, fifth=0.2,
            sub=(190.0, 66.0, 0.042, 0.8), saw=(820.0, 195.0, 5, 0.018, 0.6),
            fm=0.38, spit=(0.45, 2500.0), crack=0.3, star=0.0, drive=1.3),
    6: dict(dur=0.23, laser=(1500.0, 375.0, 0.026, 0.3, 0.5), env=0.048, fifth=0.2,
            sub=(180.0, 55.0, 0.048, 0.9), saw=(880.0, 220.0, 5, 0.02, 0.55),
            fm=0.3, spit=(0.42, 2500.0), crack=0.35, star=0.42, drive=1.4),
}
# (altezza, tempi); "c" serve solo all'alias shoot_3
_SHOT_VARIANTS = {"a": (1.0, 1.0), "b": (0.965, 1.08), "c": (1.035, 0.93)}


def shoot_tier(tier: int, variant: str = "a") -> np.ndarray:
    """Sparo del tier `tier` (1-6), variante 'a' o 'b'."""
    p = _TIERS[tier]
    ps, ts = _SHOT_VARIANTS[variant]
    gen = rng("shoot_tier", tier, variant)
    n = samples(p["dur"])
    t = time_axis(n)
    att = np.clip(t / 0.0006, 0, 1)
    out = np.zeros(n)
    # laser: pulse stretto con pitch che crolla e filtro che si chiude
    f0, f1, tau, duty, amp = p["laser"]
    f = (f1 + (f0 - f1) * np.exp(-t / (tau * ts))) * ps
    las = pulse(f, n, duty + gen.uniform(-0.01, 0.01))
    if p.get("fifth"):
        las += pulse(f * 1.5, n, duty) * p["fifth"]
    las = lowpass_tv(las, 1500.0 + 9000.0 * np.exp(-t / 0.025), q=1.2)
    out += las * np.exp(-t / (p["env"] * ts)) * amp
    # sub-click: sinusoide che cade, da' peso al colpo senza allungarlo
    if p["sub"]:
        s0, s1, stau, samp = p["sub"]
        fs = (s1 + (s0 - s1) * np.exp(-t / 0.012)) * ps
        out += sine(fs, n) * np.exp(-t / (stau * ts)) * samp
    # corpo: dente di sega a piu' voci leggermente scordate
    if p["saw"]:
        c0, c1, voices, det, camp = p["saw"]
        fc = (c1 + (c0 - c1) * np.exp(-t / (0.03 * ts))) * ps
        body = np.zeros(n)
        for k in range(voices):
            off = (k - (voices - 1) / 2) * det
            body += saw(fc * (1 + off), n, gen.uniform())
        body = lowpass_tv(body / np.sqrt(voices), 900.0 + 5000.0 * np.exp(-t / 0.03), q=0.9)
        out += body * np.exp(-t / (0.05 * ts)) * camp
    # armoniche FM: anello metallico del plasma
    if p["fm"]:
        fc = f * 2.0
        idx = 2.6 * np.exp(-t / 0.02)
        mod = np.sin(2 * np.pi * phase(fc * 1.5, n)[0])
        out += np.sin(2 * np.pi * phase(fc, n)[0] + idx * mod) * np.exp(-t / (0.03 * ts)) * p["fm"]
    # spit: soffio di rumore all'attacco
    samp, lo = p["spit"]
    out += highpass(gen.uniform(-1, 1, n), lo) * np.exp(-t / 0.003) * samp
    # crack: transiente largo, a banda piena sopra i 1200 Hz
    if p["crack"]:
        out += bandpass(gen.uniform(-1, 1, n), 1200.0, 12000.0) * np.exp(-t / 0.0015) * p["crack"]
    # STAR: triade maggiore (4:5:6) che sale, con tremolo: l'unico sparo che sale
    if p["star"]:
        base = glide(t, [(0.0, 1760.0), (0.06, 2350.0), (p["dur"], 2640.0)]) * ps
        star = sum(sine(base * r, n, gen.uniform()) * g
                   for r, g in ((1.0, 1.0), (1.25, 0.7), (1.5, 0.55), (2.0, 0.3)))
        trem = 0.75 + 0.25 * np.sin(2 * np.pi * 38.0 * t)
        senv = np.clip(t / 0.004, 0, 1) * np.exp(-t / (0.06 * ts))
        out += star * trem * senv * p["star"] / 2.5
    # senza sub il laser non ha niente sotto i 150 Hz: il passa-alto toglie
    # l'offset che il pulse asimmetrico lascia sotto l'inviluppo
    out = highpass(out * att, 150.0 if not p["sub"] else 30.0)
    if p["drive"]:
        # saturazione leggera e sovracampionata: niente aliasing
        out = drive_os(out / np.abs(out).max(), p["drive"])
    return fade(out, fade_out=0.03)


# â”€â”€ Esplosioni â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
#
# Colpo breve e secco, distinto dalla bomba: crack di rumore acuto (pochi ms),
# corpo di rumore in banda media (150-800 Hz per la media) con un "punch"
# tonale che cade ma resta sopra i 50 Hz, detriti come grani brevi filtrati
# (non impulsi di un campione) e una stanza piccola. Niente drive: il
# vecchio progetto saturava con tanh (x2.2, senza sovracampionamento) la
# somma di rumore, sinusoide e impulsi, 5-6 dB di compressione nei primi
# 100 ms: rumore schiacciato, aliasing e crepitio "gracchiante".

_EXPL_SIZES = {
    # dur, punch (f0, f1, tau, amp), corpo (lo, hi, tau, amp), crack amp,
    # detriti (n, span, amp), stanza (s, mix), secondo colpo (t, amp)
    "s": dict(dur=0.42, punch=(210.0, 115.0, 0.03, 0.55), body=(300.0, 1400.0, 0.065, 1.0),
              crack=0.45, debris=(9, 0.22, 0.3), room=(0.35, 0.10), second=None),
    "m": dict(dur=0.6, punch=(160.0, 72.0, 0.055, 0.8), body=(150.0, 800.0, 0.11, 1.0),
              crack=0.5, debris=(16, 0.38, 0.32), room=(0.5, 0.13), second=None),
    "l": dict(dur=0.85, punch=(150.0, 68.0, 0.07, 0.8), body=(140.0, 760.0, 0.14, 1.0),
              crack=0.75, debris=(26, 0.55, 0.34), room=(0.7, 0.15), second=(0.075, 0.6)),
}
_EXPL_M_VARIANTS = [(1.0, 1.0, "a"), (0.9, 1.1, "b"), (1.1, 0.92, "c")]  # altezza, tempi


def _grain(gen, n_len: int, lo: float, hi: float) -> np.ndarray:
    g = bandpass(gen.uniform(-1, 1, n_len + 64), lo, hi)[64:]
    return g * np.hanning(n_len)


def explosion_sized(size: str, pitch: float = 1.0, tscale: float = 1.0,
                    seed: str = "a") -> np.ndarray:
    """Esplosione piccola (s), media (m) o grande (l)."""
    p = _EXPL_SIZES[size]
    gen = rng("explosion2", size, seed)
    n = samples(p["dur"])
    t = time_axis(n)
    blo, bhi, btau, bamp = p["body"]

    def hit(t0: float, amp: float) -> np.ndarray:
        a = samples(t0)
        m = n - a
        tt = time_axis(m)
        x = np.zeros(m)
        # crack: rumore acuto di pochi millisecondi
        x += highpass(gen.uniform(-1, 1, m), 2500.0) * np.exp(-tt / 0.004) * p["crack"]
        # corpo: banda media che si chiude, decadimento rapido piu' una coda lenta
        nz = highpass(gen.uniform(-1, 1, m), blo * pitch)
        body = lowpass_tv(nz, bhi * pitch * (1.0 + 4.0 * np.exp(-tt / (0.03 * tscale))), q=0.8)
        benv = (np.exp(-tt / (btau * tscale)) * 0.75 + np.exp(-tt / (btau * 2.8 * tscale)) * 0.25)
        x += body * benv * bamp * 1.6
        # punch tonale: cade ma resta sopra i 50 Hz (il sub lungo e' della bomba)
        f0, f1, ptau, pamp = p["punch"]
        fp = (f1 + (f0 - f1) * np.exp(-tt / 0.025)) * pitch
        x += np.sin(2 * np.pi * phase(fp, m)[0]) * np.exp(-tt / (ptau * tscale)) * pamp
        x *= np.clip(tt / 0.0008, 0, 1)
        out = np.zeros(n)
        out[a:] = x * amp
        return out

    dry = hit(0.0, 1.0)
    if p["second"]:
        dry += hit(p["second"][0] * tscale, p["second"][1])
    # detriti: grani brevi filtrati, sempre piu' radi e scuri
    count, span, damp = p["debris"]
    for _ in range(count):
        u = gen.uniform() ** 1.6
        t0 = 0.02 + u * span * tscale
        a = samples(t0)
        m = samples(gen.uniform(0.003, 0.012))
        if a + m >= n:
            continue
        fc = gen.uniform(900.0, 4200.0) * (1.0 - 0.5 * u)
        g = _grain(gen, m, fc * 0.7, fc * 1.4)
        dry[a:a + m] += g * damp * gen.uniform(0.4, 1.0) * np.exp(-t0 / (span * 0.6)) * 2.0
    dry = fade(dry, fade_out=0.08)
    rs, mix = p["room"]
    return _with_reverb(dry, rs, mix, f"expl2{size}{seed}")


def explosion(variant: int) -> np.ndarray:
    """Esplosione media, variante 0-2 (explosion_1..3, compatibilita')."""
    ps, ts, seed = _EXPL_M_VARIANTS[variant]
    return explosion_sized("m", ps, ts, seed)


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


BOMB_IMPACT_S = 0.11


def bomb() -> np.ndarray:
    """Bomba: evento raro e cinematografico (~1.2 s).

    Scarica che parte subito (zap discendente) e soffio che sale per 110 ms,
    poi l'impatto: crack, sub che cade fino a 36 Hz con coda lunga e un'onda
    d'urto (rumore in banda che scende lentamente da 2.5 kHz a 120 Hz), in
    una sala grande. Niente saturazione: il peso viene dal sub e dalla durata.
    """
    dur = 1.25
    n = samples(dur)
    t = time_axis(n)
    gen = rng("bomb2")
    ti = BOMB_IMPACT_S
    a = samples(ti)
    # carica: zap che scende e soffio che sale fino all'impatto
    zap = sine(glide(t, [(0.0, 3200.0), (0.07, 700.0), (dur, 600.0)]), n)
    zap *= np.exp(-t / 0.03) * np.clip(t / 0.0008, 0, 1) * 0.55
    rise = np.clip(t / ti, 0, 1) ** 2 * (t < ti)
    whoosh = highpass_tv(gen.uniform(-1, 1, n), glide(t, [(0.0, 400.0), (ti, 3500.0), (dur, 3500.0)]),
                         q=1.4)
    whoosh = lowpass(whoosh, 9000.0) * rise * 0.5
    pre = (zap + whoosh) * np.clip(t / 0.0008, 0, 1)
    # impatto
    m = n - a
    tt = time_axis(m)
    crack = highpass(gen.uniform(-1, 1, m), 1800.0) * np.exp(-tt / 0.008) * 1.0
    fs = glide(tt, [(0.0, 85.0), (0.06, 58.0), (0.6, 40.0), (dur, 36.0)])
    sub = np.sin(2 * np.pi * phase(fs, m)[0]) * np.exp(-tt / 0.42) * np.clip(tt / 0.002, 0, 1)
    fw = glide(tt, [(0.0, 2500.0), (0.25, 900.0), (dur - ti, 120.0)])
    wave = lowpass_tv(highpass(gen.uniform(-1, 1, m), 60.0), fw, q=1.0)
    wenv = np.clip(tt / 0.004, 0, 1) * (np.exp(-tt / 0.12) * 0.6 + np.exp(-tt / 0.45) * 0.4)
    impact = crack + sub * 1.3 + wave * wenv * 1.2
    dry = pre
    dry[a:] += impact
    dry = fade(dry, fade_out=0.15)
    return _with_reverb(dry, 1.3, 0.24, "bomb2", predelay=0.02)


# â”€â”€ Nave e progressione â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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


SHOT_TIERS = tuple(range(1, 7))

# Effetti prodotti: nome file (senza estensione) -> (funzione, categoria, evento).
# L'evento e' il nome che suona il gioco (`AudioManager.play`): i file con lo
# stesso evento sono varianti scelte a caso.
# - shoot_t1..t6: un evento per tier, varianti _a/_b;
# - shoot_1..3: evento "shoot", alias del tier 1 (compatibilita');
# - explosion_s/m/l: piccola (nemico), media (elite, asteroide), grande
#   (Bulwark, boss); explosion_1..3: evento "explosion", varianti della media.
SFX = {
    **{f"shoot_t{k}_{v}": ((lambda k=k, v=v: shoot_tier(k, v)), "sfx", f"shoot_t{k}")
       for k in SHOT_TIERS for v in ("a", "b")},
    "shoot_1": (lambda: shoot_tier(1, "a"), "sfx", "shoot"),
    "shoot_2": (lambda: shoot_tier(1, "b"), "sfx", "shoot"),
    "shoot_3": (lambda: shoot_tier(1, "c"), "sfx", "shoot"),
    "explosion_s": (lambda: explosion_sized("s"), "sfx", "explosion_s"),
    "explosion_m": (lambda: explosion(0), "sfx", "explosion_m"),
    "explosion_l": (lambda: explosion_sized("l"), "sfx", "explosion_l"),
    "explosion_1": (lambda: explosion(0), "sfx", "explosion"),
    "explosion_2": (lambda: explosion(1), "sfx", "explosion"),
    "explosion_3": (lambda: explosion(2), "sfx", "explosion"),
    "powerup": (powerup, "sfx", "powerup"),
    "player_hit": (player_hit, "sfx", "player_hit"),
    "missile": (missile, "sfx", "missile"),
    "bomb": (bomb, "sfx", "bomb"),
    "shield_hit": (shield_hit, "sfx", "shield_hit"),
    "shield_break": (shield_break, "sfx", "shield_break"),
    "level_up": (level_up, "sfx", "level_up"),
    "game_over": (game_over, "stinger", "game_over"),
}
