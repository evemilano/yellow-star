"""Progetti degli effetti sonori (mono, 44.1 kHz).

Ogni funzione ritorna il segnale grezzo in float: livello, limiter, rifinitura
della coda e fade li applica `build_audio.finish_sfx`, uguale per tutti.
Le varianti (sparo per tier, esplosione media) cambiano altezza, tempi e
seed del rumore: suonate a caso dal mixer evitano l'effetto "mitragliatrice"
della ripetizione.

Stessa tavolozza della musica: La minore, timbri polyBLEP e supersaw, code
nel riverbero a convoluzione. Gli stinger (game over compreso) sono in
content/stingers.py.

S3 aggiunge interfaccia, nave alleata, colpi non letali, boss, power-up per
tipo e l'allarme dell'ultima vita (in loop, `LOOP_SFX`). Gerarchia: gli
effetti frequenti (sparo nemico, colpo non letale, tick, tasti) durano meno
di 100 ms e i volumi di SOUND_DEFS li tengono sotto gli altri
(tests/test_audio.py).
"""

import numpy as np

from tools.audio.synth.core import adsr, fade, glide, note_hz, rng, samples, time_axis
from tools.audio.synth.filters import (bandpass, highpass, highpass_tv, lowpass,
                                       lowpass_tv)
from tools.audio.synth.fx import (bitcrush, convolve_full, drive, drive_os, pingpong,
                                  reverb_ir)
from tools.audio.synth.osc import phase, pulse, saw, sine, supersaw, triangle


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


# (il game over e' diventato uno stinger stereo in .ogg: content/stingers.py)


# ── S3: interfaccia ────────────────────────────────────────
#
# Suoni brevi e puliti, sulle note del La (maggiore per confermare, discesa
# per tornare indietro), timbri pulse e sinusoide come gli spari. I piu'
# frequenti (ui_move, name_key, score_tick) durano meno di 70 ms.

def _taper(x, length_s):
    """Chiusura cubica degli ultimi `length_s`: la coda arriva sotto -60 dBFS
    anche se l'inviluppo del suono non e' ancora del tutto spento."""
    n = len(x)
    m = min(n, samples(length_s))
    y = x.copy()
    y[n - m:] *= np.linspace(1.0, 0.0, m) ** 3
    return y


def _blip(hz, n, tau, duty=0.25, bright=6000.0, t0=0.0):
    """Nota breve: sinusoide piu' pulse filtrato, decadimento esponenziale."""
    t = time_axis(n)
    tt = np.clip(t - t0, 0, None)
    x = sine(hz, n) * 0.65 + lowpass(pulse(hz, n, duty), bright) * 0.35
    return x * np.exp(-tt / tau) * (t >= t0) * np.clip(tt / 0.0006, 0, 1)


def ui_move() -> np.ndarray:
    """Spostamento nel menu: blip di Mi6, ~100 ms."""
    n = samples(0.14)
    t = time_axis(n)
    gen = rng("ui_move")
    click = highpass(gen.uniform(-1, 1, n), 4000.0) * np.exp(-t / 0.0015) * 0.3
    return _blip(note_hz("E6"), n, 0.016) + click


def ui_accept() -> np.ndarray:
    """Conferma: quinta ascendente La5 -> Mi6 con un'eco corta."""
    n = samples(0.6)
    dry = _blip(note_hz("A5"), n, 0.04, duty=0.5) * 0.9
    dry += _blip(note_hz("E6"), n, 0.07, duty=0.5, t0=0.055)
    dry += _blip(note_hz("E7"), n, 0.03, t0=0.055) * 0.15
    echo = _mono(pingpong(dry, 0.11, feedback=0.3, taps=2, damp_hz=4000.0))
    return dry + echo * 0.35


def ui_back() -> np.ndarray:
    """Indietro: discesa Mi6 -> La5, piu' scura e corta."""
    n = samples(0.5)
    dry = _blip(note_hz("E6"), n, 0.03, bright=3500.0) * 0.85
    dry += _blip(note_hz("A5"), n, 0.06, bright=3000.0, t0=0.05)
    return dry


def ui_error() -> np.ndarray:
    """Errore: due ronzii gravi a tritono (Sib3 + Mi4)."""
    n = samples(0.3)
    t = time_axis(n)
    out = np.zeros(n)
    for t0 in (0.0, 0.1):
        tt = np.clip(t - t0, 0, None)
        x = saw(note_hz("A#3"), n) + saw(note_hz("E4"), n) * 0.8
        env = (t >= t0) * np.clip(tt / 0.0008, 0, 1) * np.where(tt < 0.06, 1.0,
                                                                   np.exp(-(tt - 0.06) / 0.012))
        env *= 0.7 + 0.3 * np.exp(-tt / 0.01)
        out += lowpass(x, 1800.0) * env
    return out * 0.5


def pause_in() -> np.ndarray:
    """Pausa: nota che scende come un nastro che rallenta, filtro che si chiude."""
    n = samples(0.32)
    t = time_axis(n)
    f = glide(t, [(0.0, 1320.0), (0.28, 330.0), (0.32, 300.0)])
    x = pulse(f, n, 0.35) * 0.6 + sine(f * 0.5, n) * 0.4
    x = lowpass_tv(x, glide(t, [(0.0, 8000.0), (0.3, 700.0), (0.32, 600.0)]), q=1.2)
    env = np.clip(t / 0.0008, 0, 1) * np.exp(-t / 0.12)
    gen = rng("pause_in")
    click = highpass(gen.uniform(-1, 1, n), 3000.0) * np.exp(-t / 0.002) * 0.3
    return _taper(x * env + click, 0.1)


def pause_out() -> np.ndarray:
    """Ripresa: nota che risale, filtro che si apre (inverso di pause_in)."""
    n = samples(0.3)
    t = time_axis(n)
    f = glide(t, [(0.0, 330.0), (0.24, 1320.0), (0.3, 1400.0)])
    x = pulse(f, n, 0.35) * 0.6 + sine(f * 0.5, n) * 0.4
    x = lowpass_tv(x, glide(t, [(0.0, 1500.0), (0.25, 9000.0), (0.3, 9000.0)]), q=1.2)
    env = np.clip(t / 0.0008, 0, 1) * np.exp(-t / 0.13)
    gen = rng("pause_out")
    click = highpass(gen.uniform(-1, 1, n), 3000.0) * np.exp(-t / 0.002) * 0.35
    return _taper(x * env + click, 0.1)


_KEY_VARIANTS = {"a": 1.0, "b": 1.06, "c": 0.944}


def name_key(variant: str = "a") -> np.ndarray:
    """Tasto dell'inserimento nome: clic da tastiera e un tono minuscolo."""
    ps = _KEY_VARIANTS[variant]
    n = samples(0.13)
    t = time_axis(n)
    gen = rng("name_key", variant)
    click = bandpass(gen.uniform(-1, 1, n), 2000.0, 7000.0) * np.exp(-t / 0.0025)
    return click * 0.8 + _blip(1760.0 * ps, n, 0.015, duty=0.5) * 0.6


def score_tick(variant: str = "a") -> np.ndarray:
    """Conteggio del punteggio: tick acuto, ~80 ms con la coda."""
    hz = {"a": note_hz("E7"), "b": note_hz("A7")}[variant]
    n = samples(0.12)
    t = time_axis(n)
    gen = rng("score_tick", variant)
    click = highpass(gen.uniform(-1, 1, n), 6000.0) * np.exp(-t / 0.001) * 0.4
    return sine(hz, n) * np.exp(-t / 0.014) * np.clip(t / 0.0004, 0, 1) + click


# ── S3: nave alleata (AI) ──────────────────────────────────
#
# La nave AI suona sopra al giocatore senza coprirlo: spari piu' acuti e
# piu' corti del tier 1 (niente corpo sotto i 400 Hz), volume basso in
# SOUND_DEFS.

def ally_shoot(variant: str = "a") -> np.ndarray:
    ps, ts = _SHOT_VARIANTS[variant]
    gen = rng("ally_shoot", variant)
    n = samples(0.15)
    t = time_axis(n)
    f = (1400.0 + 2600.0 * np.exp(-t / (0.012 * ts))) * ps
    las = pulse(f, n, 0.18 + gen.uniform(-0.01, 0.01)) + pulse(f * 2.0, n, 0.3) * 0.25
    las = lowpass_tv(las, 2500.0 + 9000.0 * np.exp(-t / 0.015), q=1.1)
    out = las * np.exp(-t / (0.02 * ts)) * np.clip(t / 0.0006, 0, 1)
    out += highpass(gen.uniform(-1, 1, n), 6000.0) * np.exp(-t / 0.002) * 0.12
    return highpass(out, 400.0)


def ally_missile() -> np.ndarray:
    """Lancio del missile dell'AI: come il missile, piu' acuto, leggero e corto."""
    n = samples(0.5)
    t = time_axis(n)
    gen = rng("ally_missile")
    nz = gen.uniform(-1, 1, n)
    fc = glide(t, [(0.0, 900.0), (0.22, 6000.0), (0.5, 4000.0)])
    jet = lowpass_tv(highpass_tv(nz, fc * 0.5, q=0.9), fc * 1.6, q=1.0)
    env_j = adsr(n, 0.01, 0.15, 0.5, 0.25, gate=0.2)
    f = glide(t, [(0.0, 220.0), (0.25, 820.0), (0.5, 760.0)])
    motor = lowpass(saw(f, n) + saw(f * 1.01, n), 3000.0) * adsr(n, 0.003, 0.2, 0.35, 0.2,
                                                                   gate=0.18)
    ign = highpass(gen.uniform(-1, 1, n), 2500.0) * np.exp(-t / 0.004)
    return highpass(jet * env_j + motor * 0.3 + ign * 0.8, 250.0)


# ── S3: colpi e nemici ─────────────────────────────────────

def missile_hit() -> np.ndarray:
    """Impatto del missile: tonfo, anello metallico FM e crack, piu' tonale
    dell'esplosione (il nemico, se muore, aggiunge la sua esplosione)."""
    n = samples(0.42)
    t = time_axis(n)
    gen = rng("missile_hit")
    thump = np.sin(2 * np.pi * phase(70.0 + 130.0 * np.exp(-t / 0.02), n)[0]) * np.exp(-t / 0.06)
    idx = 3.5 * np.exp(-t / 0.03) + 0.3
    ring = np.sin(2 * np.pi * phase(620.0, n)[0]
                  + idx * np.sin(2 * np.pi * phase(620.0 * 1.41, n)[0])) * np.exp(-t / 0.07)
    crack = highpass(gen.uniform(-1, 1, n), 3000.0) * np.exp(-t / 0.003)
    body = bandpass(gen.uniform(-1, 1, n), 400.0, 3000.0) * np.exp(-t / 0.035)
    dry = (thump * 0.8 + ring * 0.45 + crack * 0.6 + body * 0.7) * np.clip(t / 0.0006, 0, 1)
    return _with_reverb(dry, 0.45, 0.12, "missile_hit")


_ENEMY_SHOT_VARIANTS = {"a": 1.0, "b": 0.92, "c": 1.08}


def enemy_shoot(variant: str = "a") -> np.ndarray:
    """Sparo nemico: "pew" tenue a triangolo che scende, 80 ms, banda media."""
    ps = _ENEMY_SHOT_VARIANTS[variant]
    n = samples(0.16)
    t = time_axis(n)
    gen = rng("enemy_shoot", variant)
    f = (420.0 + 700.0 * np.exp(-t / 0.018)) * ps
    x = triangle(f, n) * 0.8 + pulse(f, n, 0.4) * 0.2
    x = lowpass(x, 3200.0) * np.exp(-t / 0.022) * np.clip(t / 0.0008, 0, 1)
    x += bandpass(gen.uniform(-1, 1, n), 1500.0, 5000.0) * np.exp(-t / 0.002) * 0.15
    return highpass(x, 200.0)


def enemy_hit(variant: str = "a") -> np.ndarray:
    """Colpo non letale su un nemico: "tink" metallico da 70 ms."""
    ps = {"a": 1.0, "b": 1.12}[variant]
    n = samples(0.11)
    t = time_axis(n)
    gen = rng("enemy_hit", variant)
    fc = 2400.0 * ps
    idx = 2.5 * np.exp(-t / 0.008)
    ping = np.sin(2 * np.pi * phase(fc, n)[0]
                  + idx * np.sin(2 * np.pi * phase(fc * 2.76, n)[0])) * np.exp(-t / 0.014)
    click = bandpass(gen.uniform(-1, 1, n), 3000.0, 9000.0) * np.exp(-t / 0.0015)
    knock = sine(380.0 * ps, n) * np.exp(-t / 0.008) * 0.5
    return (ping * 0.7 + click * 0.6 + knock) * np.clip(t / 0.0004, 0, 1)


def asteroid_break(variant: str = "a") -> np.ndarray:
    """Asteroide che si spacca: tonfo, sgretolamento di grani rocciosi, rombo."""
    ps = {"a": 1.0, "b": 0.88}[variant]
    n = samples(0.55)
    t = time_axis(n)
    gen = rng("asteroid_break", variant)
    thud = np.sin(2 * np.pi * phase((60.0 + 70.0 * np.exp(-t / 0.03)) * ps, n)[0]) \
        * np.exp(-t / 0.07)
    rumble = lowpass(gen.uniform(-1, 1, n), 500.0 * ps) * np.exp(-t / 0.12)
    crack = bandpass(gen.uniform(-1, 1, n), 800.0, 5000.0) * np.exp(-t / 0.004)
    dry = thud * 0.9 + rumble * 1.4 + crack * 0.7
    for _ in range(34):
        u = gen.uniform() ** 1.4
        t0 = 0.005 + u * 0.3
        a = samples(t0)
        m = samples(gen.uniform(0.004, 0.018))
        if a + m >= n:
            continue
        fc = gen.uniform(300.0, 2600.0) * ps
        dry[a:a + m] += _grain(gen, m, fc * 0.6, fc * 1.5) * gen.uniform(0.3, 1.0) \
            * np.exp(-t0 / 0.15) * 1.6
    dry *= np.clip(t / 0.0006, 0, 1)
    return _with_reverb(dry, 0.4, 0.1, f"asteroid_break{variant}")


def telegraph() -> np.ndarray:
    """Avviso di carica o di mira nemica: ping acuto pulsante che sale, 0.45 s.

    Timbro unico nel gioco (pulse con tremolo a 28 Hz sopra i 1.6 kHz): si
    riconosce anche nel mezzo delle esplosioni senza essere forte.
    """
    n = samples(0.45)
    t = time_axis(n)
    f = glide(t, [(0.0, 1600.0), (0.4, 2100.0), (0.45, 2100.0)])
    x = lowpass(pulse(f, n, 0.3), 7000.0) * 0.6 + sine(f, n) * 0.4
    trem = 0.55 + 0.45 * (np.sin(2 * np.pi * 28.0 * t) > -0.2)
    trem = lowpass(trem, 400.0)
    env = np.clip(t / 0.0008, 0, 1) * np.clip((0.45 - t) / 0.1, 0, 1) ** 3 \
        * (0.8 + 0.4 * np.exp(-t / 0.008))
    return x * trem * env


def boss_hit(variant: str = "a") -> np.ndarray:
    """Colpo sul boss: clangore di metallo pesante con un tonfo, 0.2 s."""
    ps = {"a": 1.0, "b": 0.9}[variant]
    n = samples(0.35)
    t = time_axis(n)
    gen = rng("boss_hit", variant)
    fc = 330.0 * ps
    idx = 4.0 * np.exp(-t / 0.025) + 0.4
    clank = np.sin(2 * np.pi * phase(fc, n)[0]
                   + idx * np.sin(2 * np.pi * phase(fc * 1.41, n)[0])) * np.exp(-t / 0.05)
    thump = np.sin(2 * np.pi * phase((70.0 + 60.0 * np.exp(-t / 0.015)) * ps, n)[0]) \
        * np.exp(-t / 0.045)
    crack = bandpass(gen.uniform(-1, 1, n), 2000.0, 9000.0) * np.exp(-t / 0.002)
    return (clank * 0.6 + thump * 0.7 + crack * 0.5) * np.clip(t / 0.0005, 0, 1)


def boss_phase() -> np.ndarray:
    """Cambio di fase del boss: impatto, ruggito che sale e accordo d'allarme."""
    n = samples(1.4)
    t = time_axis(n)
    gen = rng("boss_phase")
    sub = np.sin(2 * np.pi * phase(35.0 + 60.0 * np.exp(-t / 0.08), n)[0]) * np.exp(-t / 0.4)
    crack = highpass(gen.uniform(-1, 1, n), 2000.0) * np.exp(-t / 0.008)
    f = glide(t, [(0.0, 55.0), (0.9, 110.0), (1.4, 116.0)])
    roar = sum(saw(f * (1 + d), n, gen.uniform()) for d in (-0.012, 0.0, 0.009, 0.5))
    roar = lowpass_tv(roar, glide(t, [(0.0, 300.0), (0.9, 3500.0), (1.4, 2500.0)]), q=1.4)
    roar *= adsr(n, 0.05, 0.4, 0.8, 0.4, gate=1.0) * 0.16
    chord = np.zeros(n)
    a = samples(0.12)
    m = n - a
    for nm in ("D4", "F4", "A4", "C#5"):
        chord[a:] += _mono(supersaw(note_hz(nm), m, gen, detune=0.25))
    chord[a:] = lowpass(chord[a:], 3500.0) * adsr(m, 0.01, 0.3, 0.6, 0.5, gate=0.6) * 0.18
    dry = (sub * 1.1 + crack * 1.2) * np.clip(t / 0.001, 0, 1) + roar + chord
    return _with_reverb(fade(dry, fade_out=0.2), 1.2, 0.2, "boss_phase", predelay=0.015)


def boss_death() -> np.ndarray:
    """Morte del boss (2.5 s): catena di esplosioni che si avvicinano, poi lo
    scoppio grande con sub lungo e una pioggia di detriti."""
    dur = 2.5
    n = samples(dur)
    out = np.zeros(n)
    chain = [(0.0, 1.0, 1.0, "a", 0.75), (0.22, 1.12, 0.9, "b", 0.6),
             (0.42, 0.92, 1.05, "c", 0.65), (0.6, 1.2, 0.85, "d", 0.55),
             (0.75, 1.0, 1.0, "e", 0.7)]
    for t0, ps, ts, seed, amp in chain:
        x = explosion_sized("m", ps, ts, seed)
        a = samples(t0)
        m = min(n - a, len(x))
        out[a:a + m] += x[:m] * amp
    big = explosion_sized("l", 0.85, 1.25, "boss")
    a = samples(0.95)
    m = min(n - a, len(big))
    out[a:a + m] += big[:m] * 1.1
    t = time_axis(n)
    gen = rng("boss_death")
    tt = np.clip(t - 0.95, 0, None)
    sub = np.sin(2 * np.pi * phase(32.0 + 60.0 * np.exp(-tt / 0.1), n)[0]) * np.exp(-tt / 0.5)
    out += sub * (t >= 0.95) * np.clip(tt / 0.002, 0, 1) * 0.9
    for _ in range(40):
        t0 = 1.0 + gen.uniform() ** 1.3 * 1.2
        a = samples(t0)
        m = samples(gen.uniform(0.003, 0.012))
        if a + m >= n:
            continue
        fc = gen.uniform(800.0, 5000.0)
        out[a:a + m] += _grain(gen, m, fc * 0.7, fc * 1.4) * gen.uniform(0.2, 0.7) \
            * np.exp(-(t0 - 1.0) / 0.8)
    wet = _with_reverb(fade(out, fade_out=0.3), 1.6, 0.18, "boss_death", predelay=0.02)
    return fade(_pad_to(wet, n), fade_out=0.35)


# ── S3: nave del giocatore ─────────────────────────────────

def player_death() -> np.ndarray:
    """Morte del giocatore (ultima vita): scoppio, la nave che crolla (cluster
    di saw che precipita), schegge di vetro e un sub lungo."""
    n = samples(1.7)
    t = time_axis(n)
    gen = rng("player_death")
    blast = explosion_sized("l", 1.05, 1.1, "player")
    out = _pad_to(blast, n) * 0.9
    drop = glide(t, [(0.0, 1.0), (0.7, 0.18), (1.7, 0.12)])
    cl = sum(saw(hz * drop, n, gen.uniform()) for hz in (330.0, 352.0, 494.0))
    cl = lowpass_tv(cl, 300.0 + 6000.0 * np.exp(-t / 0.15), q=1.6)
    out += cl * adsr(n, 0.002, 0.3, 0.5, 0.6, gate=0.6) * 0.28
    sub = np.sin(2 * np.pi * phase(30.0 + 50.0 * np.exp(-t / 0.12), n)[0]) * np.exp(-t / 0.5)
    out += sub * np.clip(t / 0.002, 0, 1) * 0.8
    for _ in range(28):
        hz = gen.uniform(2500.0, 9000.0)
        off = samples(0.02 + gen.uniform() ** 1.6 * 0.4)
        m = n - off
        tt = time_axis(m)
        out[off:] += np.sin(2 * np.pi * hz * tt + gen.uniform(0, 6.28)) * np.exp(-tt / gen.uniform(0.02, 0.12)) \
            * gen.uniform(0.05, 0.18) * np.clip(tt / 0.0004, 0, 1)
    return _with_reverb(fade(out, fade_out=0.3), 1.4, 0.16, "player_death", predelay=0.015)


LOW_LIFE_LOOP_S = 1.6


def low_life_alarm() -> np.ndarray:
    """Ultima vita (loop da 1.6 s): due bip morbidi La5 -> Mi5, poi silenzio.

    Il file dura esattamente un giro e finisce in silenzio: suonato in loop
    (SoundDef.loop) ripete il segnale senza cuciture. Revisione S3: il primo
    disegno (Mi6 -> Si5 con onda quadra e transiente, ogni secondo, all'infinito)
    era il classico allarme che stanca; ora e' un'ottava piu' basso, quasi
    sinusoidale (seconda armonica leggera, un accento di 6 ms sull'attacco
    perche' il bip si stacchi dalla musica), un giro ogni 1.6 s e un numero
    limitato di ripetizioni (`SoundDef.loop_count`).
    """
    n = samples(LOW_LIFE_LOOP_S)
    t = time_axis(n)
    out = np.zeros(n)
    for t0, name, g in ((0.0, "A5", 1.0), (0.2, "E5", 0.8)):
        tt = np.clip(t - t0, 0, None)
        hz = note_hz(name)
        x = sine(hz, n) + 0.18 * sine(2 * hz, n)
        env = (t >= t0) * np.clip(tt / 0.003, 0, 1) * np.where(
            tt < 0.12, np.exp(-tt / 0.09), np.exp(-0.12 / 0.09) * np.exp(-(tt - 0.12) / 0.012))
        out += x * env * g * (1.0 + 0.9 * np.exp(-tt / 0.006))
    return out


def shield_recharge() -> np.ndarray:
    """Scudo che si ricarica: scintilla FM che sale con un tremolo, 0.7 s."""
    n = samples(0.7)
    t = time_axis(n)
    gen = rng("shield_recharge")
    f = glide(t, [(0.0, 600.0), (0.55, 2400.0), (0.7, 2600.0)])
    idx = 1.4 + 0.8 * np.sin(2 * np.pi * 6.0 * t)
    x = np.sin(2 * np.pi * phase(f, n)[0] + idx * np.sin(2 * np.pi * phase(f * 2.0, n)[0]))
    trem = 0.75 + 0.25 * np.sin(2 * np.pi * 18.0 * t)
    env = np.clip(t / 0.001, 0, 1) * np.exp(-t / 0.3) * np.clip((0.7 - t) / 0.12, 0, 1) ** 3 \
        * (1.0 + 0.8 * np.exp(-t / 0.006))
    zap = highpass(gen.uniform(-1, 1, n), 5000.0) * np.exp(-t / 0.004) * 0.8
    dry = x * trem * env + zap
    return _with_reverb(dry, 0.6, 0.15, "shield_recharge")


def extra_life() -> np.ndarray:
    """Vita extra: la testa del tema in maggiore (La-Do#-Mi) e il La acuto
    tenuto, in campane FM con vibrato, 1 s."""
    n = samples(1.0)
    out = np.zeros(n)
    gen = rng("extra_life")
    seq = [(0.0, "A5", 0.06), (0.06, "C#6", 0.06), (0.12, "E6", 0.06), (0.2, "A6", 0.45)]
    for t0, name, tau_extra in seq:
        a = samples(t0)
        m = n - a
        tt = time_axis(m)
        hz = note_hz(name) * (1.0 + 0.004 * np.sin(2 * np.pi * 6.0 * tt) * np.clip((tt - 0.1) / 0.1, 0, 1))
        idx = 2.0 * np.exp(-tt / 0.05) + 0.3
        bell = np.sin(2 * np.pi * phase(hz, m)[0] + idx * np.sin(2 * np.pi * phase(hz * 2.0, m)[0]))
        tone = lowpass(pulse(hz, m, 0.5), 6000.0) * 0.3
        env = np.clip(tt / 0.0006, 0, 1) * np.exp(-tt / (0.05 + tau_extra))
        out[a:] += (bell + tone) * env * 0.7
    t = time_axis(n)
    spark = highpass(gen.uniform(-1, 1, n), 7000.0) * np.exp(-t / 0.05) * 0.15
    dry = out + spark
    echo = _mono(pingpong(dry, 0.16, feedback=0.3, taps=3, damp_hz=5000.0))
    return _taper(dry + echo * 0.3, 0.3)


def ally_down() -> np.ndarray:
    """La nave AI e' fuori: tono che si spegne e scoppio smorzato, 0.9 s."""
    n = samples(0.9)
    t = time_axis(n)
    f = glide(t, [(0.0, 880.0), (0.6, 110.0), (0.9, 90.0)])
    x = lowpass_tv(pulse(f, n, 0.3) * 0.6 + saw(f * 0.5, n) * 0.4,
                   glide(t, [(0.0, 6000.0), (0.6, 600.0), (0.9, 400.0)]), q=1.3)
    x *= adsr(n, 0.002, 0.3, 0.6, 0.3, gate=0.55) * 0.5
    blast = lowpass(_pad_to(explosion_sized("s", 0.8, 1.1, "ally"), n), 2500.0)
    return x + blast * 0.8


# ── S3: power-up per tipo ──────────────────────────────────
#
# Un timbro per tipo, diversi tra loro anche nello spettro
# (test_pickups_are_distinct): motore = soffio e saw che salgono; arma =
# accordo di quinte saturato e ping metallico; scudo = campane vetrose;
# bomba = tonfo grave e miccia; missile = due scatti meccanici e un bip.

def pickup_engine() -> np.ndarray:
    n = samples(0.45)
    t = time_axis(n)
    gen = rng("pickup_engine")
    f = glide(t, [(0.0, 220.0), (0.3, 880.0), (0.45, 900.0)])
    x = sum(saw(f * (1 + d), n, gen.uniform()) for d in (-0.01, 0.0, 0.012))
    x = lowpass_tv(x, glide(t, [(0.0, 900.0), (0.3, 7000.0), (0.45, 5000.0)]), q=1.2) * 0.4
    wh = highpass_tv(gen.uniform(-1, 1, n), glide(t, [(0.0, 800.0), (0.3, 5000.0), (0.45, 5000.0)]),
                     q=1.0) * 0.35
    env = np.clip(t / 0.0008, 0, 1) * np.exp(-t / 0.2) * (0.8 + 0.2 * np.exp(-t / 0.01))
    click = highpass(gen.uniform(-1, 1, n), 3000.0) * np.exp(-t / 0.002) * 0.4
    return _taper((x + wh) * env + click, 0.12)


def pickup_weapon() -> np.ndarray:
    n = samples(0.45)
    t = time_axis(n)
    gen = rng("pickup_weapon")
    chord = sum(pulse(note_hz(nm), n, 0.3, gen.uniform()) for nm in ("A3", "E4", "A4"))
    chord = drive_os(lowpass(chord, 3500.0) / 3.0, 2.0) * np.exp(-t / 0.12) * 0.7
    thump = np.sin(2 * np.pi * phase(80.0 + 120.0 * np.exp(-t / 0.015), n)[0]) * np.exp(-t / 0.05)
    a = samples(0.07)
    m = n - a
    tt = time_axis(m)
    ping = np.zeros(n)
    ping[a:] = np.sin(2 * np.pi * phase(2637.0, m)[0]
                      + 1.5 * np.sin(2 * np.pi * phase(2637.0 * 1.5, m)[0])) * np.exp(-tt / 0.09)
    return _taper((chord + thump * 0.6 + ping * 0.35) * np.clip(t / 0.0006, 0, 1), 0.12)


def pickup_shield() -> np.ndarray:
    n = samples(0.6)
    t = time_axis(n)
    out = np.zeros(n)
    for k, nm in enumerate(("C#6", "E6", "A6")):
        a = samples(k * 0.035)
        m = n - a
        tt = time_axis(m)
        hz = note_hz(nm)
        idx = 1.6 * np.exp(-tt / 0.08) + 0.2
        out[a:] += np.sin(2 * np.pi * phase(hz, m)[0]
                          + idx * np.sin(2 * np.pi * phase(hz * 2.0, m)[0])) \
            * np.exp(-tt / 0.22) * np.clip(tt / 0.0006, 0, 1) * (1.0 - 0.15 * k)
    shimmer = sine(glide(t, [(0.0, 3500.0), (0.5, 6000.0)]), n) * np.exp(-t / 0.15) * 0.1
    return _with_reverb(out * 0.6 + shimmer, 0.7, 0.2, "pickup_shield")


def pickup_bomb() -> np.ndarray:
    n = samples(0.5)
    t = time_axis(n)
    gen = rng("pickup_bomb")
    thoom = np.sin(2 * np.pi * phase(45.0 + 55.0 * np.exp(-t / 0.05), n)[0]) * np.exp(-t / 0.18)
    low = np.zeros(n)
    for t0, nm in ((0.0, "A2"), (0.12, "E2")):
        a = samples(t0)
        m = n - a
        tt = time_axis(m)
        low[a:] += lowpass(pulse(note_hz(nm), m, 0.45), 1200.0) * np.exp(-tt / 0.08)
    fuse = highpass(gen.uniform(-1, 1, n), 5000.0) * (0.25 + 0.15 * np.sin(2 * np.pi * 37.0 * t)) \
        * np.exp(-t / 0.15)
    return _taper((thoom * 0.9 + low * 0.45 + fuse * 0.5) * np.clip(t / 0.0008, 0, 1), 0.12)


def pickup_missile() -> np.ndarray:
    n = samples(0.33)
    t = time_axis(n)
    gen = rng("pickup_missile")
    out = np.zeros(n)
    for t0, fc in ((0.0, 2500.0), (0.06, 3400.0)):
        a = samples(t0)
        m = samples(0.02)
        tt = time_axis(m)
        out[a:a + m] += bandpass(gen.uniform(-1, 1, m), fc * 0.6, fc * 1.6) * np.exp(-tt / 0.003)
        out[a:a + m] += np.sin(2 * np.pi * 900.0 * tt) * np.exp(-tt / 0.004) * 0.5
    a = samples(0.11)
    m = n - a
    tt = time_axis(m)
    f = glide(tt, [(0.0, 1200.0), (0.12, 1800.0), (0.22, 1800.0)])
    beep = lowpass(pulse(f, m, 0.5), 6000.0) * np.where(tt < 0.14, 1.0, np.exp(-(tt - 0.14) / 0.02))
    out[a:] += beep * np.clip(tt / 0.001, 0, 1) * 0.45
    return _taper(out, 0.08)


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
    # S3: interfaccia
    "ui_move": (ui_move, "sfx", "ui_move"),
    "ui_accept": (ui_accept, "sfx", "ui_accept"),
    "ui_back": (ui_back, "sfx", "ui_back"),
    "ui_error": (ui_error, "sfx", "ui_error"),
    "pause_in": (pause_in, "sfx", "pause_in"),
    "pause_out": (pause_out, "sfx", "pause_out"),
    **{f"name_key_{v}": ((lambda v=v: name_key(v)), "sfx", "name_key") for v in "abc"},
    **{f"score_tick_{v}": ((lambda v=v: score_tick(v)), "sfx", "score_tick") for v in "ab"},
    # S3: nave alleata
    **{f"ally_shoot_{v}": ((lambda v=v: ally_shoot(v)), "sfx", "ally_shoot") for v in "ab"},
    "ally_missile": (ally_missile, "sfx", "ally_missile"),
    "ally_down": (ally_down, "sfx", "ally_down"),
    # S3: colpi, nemici, boss
    "missile_hit": (missile_hit, "sfx", "missile_hit"),
    **{f"enemy_shoot_{v}": ((lambda v=v: enemy_shoot(v)), "sfx", "enemy_shoot") for v in "abc"},
    **{f"enemy_hit_{v}": ((lambda v=v: enemy_hit(v)), "sfx", "enemy_hit") for v in "ab"},
    **{f"asteroid_break_{v}": ((lambda v=v: asteroid_break(v)), "sfx", "asteroid_break")
       for v in "ab"},
    "telegraph": (telegraph, "sfx", "telegraph"),
    **{f"boss_hit_{v}": ((lambda v=v: boss_hit(v)), "sfx", "boss_hit") for v in "ab"},
    "boss_phase": (boss_phase, "sfx", "boss_phase"),
    "boss_death": (boss_death, "sfx", "boss_death"),
    # S3: nave del giocatore
    "player_death": (player_death, "sfx", "player_death"),
    "low_life_alarm": (low_life_alarm, "sfx", "low_life_alarm"),
    "shield_recharge": (shield_recharge, "sfx", "shield_recharge"),
    "extra_life": (extra_life, "sfx", "extra_life"),
    # S3: power-up per tipo
    "pickup_engine": (pickup_engine, "sfx", "pickup_engine"),
    "pickup_weapon": (pickup_weapon, "sfx", "pickup_weapon"),
    "pickup_shield": (pickup_shield, "sfx", "pickup_shield"),
    "pickup_bomb": (pickup_bomb, "sfx", "pickup_bomb"),
    "pickup_missile": (pickup_missile, "sfx", "pickup_missile"),
}

# Effetti in loop: nome file -> durata esatta del giro (niente rifilatura della coda)
LOOP_SFX = {"low_life_alarm": LOW_LIFE_LOOP_S}
