"""Stinger (non in loop, stereo, .ogg): avvisi e chiusure musicali.

Sono piccole partiture (`Score` a un giro, con la coda) piu' qualche strato
sintetizzato a mano (impatti, sirena). Ognuno parte con un colpo sul primo
campione utile (l'analisi chiede l'attacco entro 5 ms) e finisce in
silenzio alla durata indicata in `STINGERS`; livello e limiter li applica
`build_audio.finish_stinger`.

- boss_warning (3 s, Re minore armonico, 140 BPM come il boss): impatto, la
  testa del tema in ottoni gravi (Re-Fa-La, Sol-Fa) e una semicadenza su La7
  che resta sospesa, sopra una sirena a due toni;
- stage_clear (4 s, La maggiore, 126 BPM): il tema in maggiore sopra Re, poi
  il La tenuto con piatto (cadenza plagale IV-I);
- game_over (3.6 s, La minore): impatto, la testa del tema rovesciata
  (Mi-Re-Do che cade sul La) sopra Fa -> La minore, lenta;
- victory (12 s, La maggiore, 126 BPM): il tema intero in maggiore, cinque
  battute che salgono e un La finale tenuto con boom e piatto;
- new_record (2 s): scintilla, La-Do#-Mi in campane e lead che si apre.
"""

import numpy as np

from tools.audio.content.soundtrack import CRASH, DRUM_LEVELS, FOUR, HAT8, beat
from tools.audio.synth.core import note_hz, rng, samples, time_axis, to_stereo
from tools.audio.synth.filters import highpass, lowpass, lowpass_tv
from tools.audio.synth.osc import phase, pulse
from tools.audio.synth.score import Score, Track, lint, render_oneshot


def _render(s: Score) -> np.ndarray:
    """Lint della partitura (un errore e' un'eccezione) e rendering a un giro con la coda."""
    errors, _ = lint(s)
    if errors:
        raise ValueError(f"lint di {s.name} fallito: " + "; ".join(errors))
    return render_oneshot(s)


def _fit(x: np.ndarray, length_s: float, fade_s: float) -> np.ndarray:
    """Taglia o allunga a `length_s` e chiude con una dissolvenza di `fade_s`."""
    n = samples(length_s)
    if len(x) < n:
        x = np.concatenate([x, np.zeros((n - len(x), 2))])
    x = x[:n].copy()
    f = samples(fade_s)
    x[n - f:] *= (np.linspace(1.0, 0.0, f) ** 2)[:, None]
    return x


def _impact(n: int, seed: str, sub_hz=(110.0, 38.0), amp: float = 1.0,
            sub_amp: float = 0.9) -> np.ndarray:
    """Impatto d'apertura: crack, sub che cade e soffio, stereo."""
    t = time_axis(n)
    gen = rng("stinger_impact", seed)
    f = sub_hz[1] + (sub_hz[0] - sub_hz[1]) * np.exp(-t / 0.08)
    sub = np.sin(2 * np.pi * phase(f, n)[0]) * np.exp(-t / 0.35) * np.clip(t / 0.0015, 0, 1)
    crack = highpass(gen.uniform(-1, 1, (n, 2)), 2500.0) * np.exp(-t / 0.006)[:, None]
    air = lowpass_tv(gen.uniform(-1, 1, (n, 2)), 400.0 + 7000.0 * np.exp(-t / 0.06))
    air *= np.exp(-t / 0.25)[:, None]
    return (to_stereo(sub) * sub_amp + crack * 0.5 + air * 0.35) * amp


def _drums(bars, **extra) -> Track:
    return Track("drums", "drums", bars, stem="drums", gain=0.8, reverb=0.12,
                 params={"levels": DRUM_LEVELS, **extra})


# â”€â”€ boss_warning â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def boss_warning() -> np.ndarray:
    p = {
        "brass": [(0, 3, "D3"), (3, 3, "F3"), (6, 2, "A3"), (8, 4, "G3"), (12, 4, "F3")],
        "brass2": [(0, 10, "E3")],
        "hi": [(0, 3, "D5"), (3, 3, "F5"), (6, 2, "A5"), (8, 4, "G5"), (12, 4, "F5")],
        "hi2": [(0, 10, "E5")],
        "stab": [(0, 2, "chord"), (8, 2, "chord", 0.7)],
        "hold": [(0, 10, "chord")],
        "bass": [(0, 6, "c0"), (6, 2, "c0"), (8, 8, "c0")],
        "bass2": [(0, 10, "c0")],
        "d1": beat(K="x.....x.x.......", C=CRASH, T="......x.........",
                   M="........x.......", L="............x..."),
        "d2": beat(K=CRASH, B=CRASH, C=CRASH),
    }
    tracks = [
        _drums(["d1", "d2"], kit={"K": {"f_hi": 170.0, "click": 0.45}}),
        Track("bass", "bass", ["bass", "bass2"], stem="bass", octave=2, gain=0.28, mono=True,
              params={"cutoff": 1800.0, "index": 2.6, "highpass": 30.0}),
        Track("stab", "pad", ["stab", "hold"], stem="harmony", gain=0.5, reverb=0.3,
              params={"cutoff": 2400.0, "attack": 0.003, "release": 0.4, "highpass": 150.0}),
        Track("brass", "lead", ["brass", "brass2"], stem="lead", octave=3, gain=0.3,
              reverb=0.25, mono=True,
              params={"cutoff": 2200.0, "glide": 0.03, "drive": 2.0, "highpass": 70.0}),
        Track("hi", "lead", ["hi", "hi2"], stem="lead", octave=5, gain=0.16, reverb=0.3,
              delay=0.2, mono=True, params={"cutoff": 5000.0, "glide": 0.03}),
    ]
    s = Score("boss_warning", "D", "harmonic_minor", 140.0, ["Dm", "A7"], p, tracks,
              seed="boss_warning-v1", reverb_s=1.6)
    x = _render(s)
    n = len(x)
    t = time_axis(n)
    # sirena: due toni (Re6 e Do#6) che si alternano a ottavi, con un vibrato veloce
    eighth = 60.0 / 140.0 / 2
    hz = np.where((t // eighth) % 2 == 0, note_hz("D6"), note_hz("C#6"))
    hz = lowpass(hz, 40.0) * (1.0 + 0.006 * np.sin(2 * np.pi * 11.0 * t))
    siren = lowpass(pulse(hz, n, 0.3), 4500.0)
    senv = np.clip((t - 0.05) / 0.2, 0, 1) * np.clip((2.7 - t) / 0.4, 0, 1)
    x += to_stereo(siren * senv * 0.2, 0.0) * np.array([0.9, 1.0])
    x[:samples(1.2)] += _impact(samples(1.2), "boss_warning", amp=1.0, sub_amp=0.3)
    return _fit(x, 3.0, 0.45)


# â”€â”€ stage_clear â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def stage_clear() -> np.ndarray:
    p = {
        "l1": [(0, 2, "A4"), (2, 2, "C#5"), (4, 4, "E5"), (8, 2, "F#5"), (10, 2, "E5"),
               (12, 2, "D5"), (14, 2, "E5")],
        "l2": [(0, 14, "A5")],
        "pad": [(0, 16, "chord")],
        "bell1": [(s, 2, tok) for s, tok in zip(range(0, 16, 2),
                                                ["c0", "c1", "c2", "c0+1", "c1+1", "c2+1",
                                                 "c0+2", "c2+1"])],
        "bell2": [(0, 2, "c0+1"), (2, 2, "c1+1"), (4, 2, "c2+1"), (6, 8, "c0+2")],
        "b1": [(0, 8, "c0"), (8, 4, "c0"), (12, 4, "E2")],
        "b2": [(0, 14, "c0")],
        "d1": beat(K=FOUR, S="....X.......X.xX", C=CRASH, h=HAT8),
        "d2": beat(K=CRASH, C=CRASH, B=CRASH),
    }
    tracks = [
        _drums(["d1", "d2"]),
        Track("bass", "bass", ["b1", "b2"], stem="bass", octave=2, gain=0.4, mono=True,
              params={"cutoff": 1600.0, "index": 1.6, "highpass": 30.0}),
        Track("pad", "pad", ["pad", "pad"], stem="harmony", gain=0.55, reverb=0.4, chorus=0.35,
              params={"cutoff": 3200.0, "attack": 0.02, "release": 0.9, "highpass": 160.0}),
        Track("bell", "bell", ["bell1", "bell2"], stem="harmony", octave=4, gain=0.2,
              pan=-0.25, delay=0.35, reverb=0.35, params={"tau": 0.5}),
        Track("lead", "lead", ["l1", "l2"], stem="lead", octave=5, gain=0.34, reverb=0.35,
              delay=0.3, chorus=0.25, mono=True, params={"cutoff": 5000.0, "glide": 0.04}),
    ]
    s = Score("stage_clear", "A", "major", 126.0, ["D", "A"], p, tracks,
              seed="stage_clear-v1", reverb_s=2.2)
    x = _render(s)
    x[:samples(0.8)] += _impact(samples(0.8), "stage_clear", sub_hz=(140.0, 50.0), amp=0.5)
    return _fit(x, 4.0, 0.6)


# â”€â”€ game_over â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def game_over() -> np.ndarray:
    p = {
        "l1": [(0, 4, "E5"), (4, 4, "D5"), (8, 8, "C5")],
        "l2": [(0, 12, "A4")],
        "pad": [(0, 16, "chord")],
        "b2": [(0, 12, "c0")],
        "d1": beat(B=CRASH, C=CRASH),
        "d2": beat(L=CRASH),
    }
    tracks = [
        _drums(["d1", "d2"], kit={"C": {"length": 1.4}}),
        Track("bass", "bass", [None, "b2"], stem="bass", octave=2, gain=0.4, mono=True,
              params={"cutoff": 700.0, "index": 1.2, "highpass": 30.0}),
        Track("pad", "pad", ["pad", "pad"], stem="harmony", gain=0.5, reverb=0.45, chorus=0.3,
              params={"cutoff": 1400.0, "attack": 0.12, "release": 1.0, "highpass": 120.0}),
        Track("lead", "lead", ["l1", "l2"], stem="lead", octave=5, gain=0.34, reverb=0.4,
              delay=0.3, mono=True,
              params={"cutoff": 2600.0, "glide": 0.09, "vib_cents": 20.0}),
    ]
    s = Score("game_over", "A", "minor", 100.0, ["F", "Am"], p, tracks,
              seed="game_over-v2", reverb_s=2.6)
    x = _render(s)
    x[:samples(1.5)] += _impact(samples(1.5), "game_over", sub_hz=(195.0, 55.0), amp=0.9)
    return _fit(x, 3.6, 0.7)


# â”€â”€ victory â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def victory() -> np.ndarray:
    p = {
        "v1": [(0, 2, "A4"), (2, 2, "C#5"), (4, 6, "E5"), (10, 2, "D5"), (12, 4, "C#5")],
        "v2": [(0, 4, "C#5"), (4, 6, "A4"), (12, 2, "G#4"), (14, 2, "A4")],
        "v3": [(0, 2, "F#5"), (2, 2, "A5"), (4, 4, "F#5"), (8, 4, "E5"), (12, 4, "D5")],
        "v4": [(0, 6, "E5"), (6, 2, "B4"), (8, 8, "G#4")],
        "v5": [(0, 2, "A5"), (2, 2, "C#6"), (4, 4, "E6"), (8, 4, "D6"), (12, 4, "C#6")],
        "v6": [(0, 16, "A5")],
        "pad": [(0, 16, "chord")],
        "arp": [(i, 1, tok, 1.0 if i % 4 == 0 else 0.7) for i, tok in
                enumerate(["c0", "c1", "c2", "c3", "c2", "c1", "c0", "c2",
                           "c0", "c1", "c2", "c3", "c2+1", "c2", "c1", "c2"])],
        "arp6": [(i, 1, tok) for i, tok in enumerate(["c0", "c1", "c2", "c0+1", "c1+1",
                                                      "c2+1", "c0+2"])],
        "bass": [(s, 2, "c0+1" if s in (6, 14) else "c0", 1.0 if s in (0, 8) else 0.8)
                 for s in range(0, 16, 2)],
        "bass6": [(0, 16, "c0")],
        "d1": beat(K=FOUR, S="....X.......X...", h=HAT8, C=CRASH),
        "d": beat(K=FOUR, S="....X.......X...", h=HAT8, o="..............x."),
        "d4": beat(K=FOUR, S="....X.......X.xg", h="x.x.x.x.x.x.x...",
                   T="............x...", M="..............x."),
        "d5": beat(K=FOUR, S="....X.......xxXX", h=HAT8, C=CRASH),
        "d6": beat(K=CRASH, C=CRASH, B=CRASH),
    }
    for k in ("v5", "v6"):
        p[k + "_lo"] = [(e[0], e[1], e[2][:-1] + str(int(e[2][-1]) - 1)) for e in p[k]]
    tracks = [
        _drums(["d1", "d", "d", "d4", "d5", "d6"]),
        Track("bass", "bass", ["bass"] * 5 + ["bass6"], stem="bass", octave=2, gain=0.4,
              sidechain=0.4, mono=True,
              params={"cutoff": 1800.0, "index": 1.8, "highpass": 32.0}),
        Track("pad", "pad", ["pad"] * 6, stem="harmony", gain=0.55, reverb=0.4,
              sidechain=0.45, chorus=0.35,
              params={"cutoff": 2800.0, "attack": 0.08, "release": 1.4, "highpass": 160.0}),
        Track("arp", "arp", ["arp"] * 5 + ["arp6"], stem="harmony", octave=4, gain=0.22,
              pan=0.25, delay=0.4, reverb=0.2, sidechain=0.3, mono=True,
              params={"bright": 1.0, "highpass": 250.0}),
        Track("lead", "lead", ["v1", "v2", "v3", "v4", "v5", "v6"], stem="lead", octave=5,
              gain=0.33, reverb=0.35, delay=0.3, chorus=0.25, mono=True,
              params={"cutoff": 5000.0, "glide": 0.05}),
        Track("lead2", "lead", [None] * 4 + ["v5_lo", "v6_lo"], stem="lead", octave=4,
              gain=0.16, pan=-0.2, reverb=0.3, mono=True, params={"cutoff": 3200.0}),
    ]
    s = Score("victory", "A", "major", 126.0, ["A", "F#m", "D", "E", "Dmaj7", "A"], p, tracks,
              seed="victory-v1", reverb_s=2.8)
    x = _render(s)
    x[:samples(0.8)] += _impact(samples(0.8), "victory", sub_hz=(140.0, 50.0), amp=0.45)
    return _fit(x, 12.0, 1.2)


# â”€â”€ new_record â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def new_record() -> np.ndarray:
    p = {
        "lead": [(0, 2, "A5"), (2, 2, "C#6"), (4, 10, "E6")],
        "bell": [(0, 1, "A5"), (1, 1, "C#6"), (2, 1, "E6"), (3, 1, "A6"), (4, 2, "E6"),
                 (6, 2, "A6"), (8, 6, "C#7")],
        "pad": [(0, 14, "chord")],
        "d": beat(K=CRASH, C=CRASH),
    }
    tracks = [
        _drums(["d"], kit={"C": {"length": 1.6}}),
        Track("pad", "pad", ["pad"], stem="harmony", gain=0.4, reverb=0.4, chorus=0.4,
              params={"cutoff": 4000.0, "attack": 0.01, "release": 0.6, "highpass": 200.0}),
        Track("bell", "bell", ["bell"], stem="harmony", octave=5, gain=0.28, pan=0.2,
              delay=0.4, reverb=0.35, params={"tau": 0.35, "index": 2.4}),
        Track("lead", "lead", ["lead"], stem="lead", octave=5, gain=0.3, reverb=0.35,
              delay=0.3, chorus=0.3, mono=True, params={"cutoff": 6000.0, "glide": 0.03}),
    ]
    s = Score("new_record", "A", "major", 126.0, ["A"], p, tracks, seed="new_record-v1",
              reverb_s=1.8)
    x = _render(s)
    gen = rng("new_record_sparkle")
    n = samples(0.5)
    t = time_axis(n)
    spark = highpass(gen.uniform(-1, 1, (n, 2)), 6000.0) * np.exp(-t / 0.08)[:, None] * 0.25
    x[:n] += spark
    return _fit(x, 2.0, 0.45)


# nome -> (funzione, durata nominale in secondi)
STINGERS = {
    "boss_warning": (boss_warning, 3.0),
    "stage_clear": (stage_clear, 4.0),
    "game_over": (game_over, 3.6),
    "victory": (victory, 12.0),
    "new_record": (new_record, 2.0),
}
