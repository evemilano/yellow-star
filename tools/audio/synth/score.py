"""Partiture come dati Python, lint di scala e metrica, rendering in loop e stem.

Una `Score` ha tonalita', BPM, progressione (un accordo per battuta),
pattern nominati e tracce che dicono quale pattern suona in ogni battuta.

Pattern melodici: lista di `(step, durata, nota[, velocity])` sulla griglia
di sedicesimi. La nota e' assoluta (`'E5'`) o relativa all'accordo della
battuta: `'c0'` fondamentale, `'c1'` terza, `'c2'` quinta, `'c3'` settima (o
fondamentale all'ottava sopra se l'accordo e' una triade), con spostamento
d'ottava opzionale (`'c0+1'`, `'c2-1'`); `'chord'` suona l'accordo intero
con una condotta delle voci a movimento minimo (pad).

Pattern di batteria: dict voce -> stringa di `steps_per_bar` caratteri,
`.` pausa, `x` colpo, `X` accento, `g` ghost note.

Loop: `render_loop` renderizza due giri consecutivi e tiene il secondo, che
contiene gia' le code (riverbero, delay, rilasci) del primo; il rumore e le
fasi casuali dipendono da (traccia, battuta, evento) e non dal giro, quindi i
due giri sono identici e la giunzione del loop e' continua.

Strumenti: pad, bass, arp, lead, drums (S1) e, da S3:
- `bell`: campana FM (portante e modulante 1:2 con indice che decade), per
  arpeggi e contromelodie ariose;
- `riser`: rumore in banda con centro che sale da `lo` a `hi` e volume che
  cresce, per i build prima di un drop; puo' durare piu' battute (l'evento
  esce dalla battuta: il lint lo permette solo a questo strumento).

Parametri di traccia generici (da S3, assenti nel title):
- `kit` (batteria): {voce: kwargs} che sostituiscono i colpi del kit
  standard; le voci `P` (clap) e `B` (boom, sub lungo per i drop) sono
  sempre disponibili oltre a quelle di `drums.drum_kit`;
- `drive`: saturazione tanh sovracampionata dello strumento (lead del boss);
- `sweep`: [(battuta_da, battuta_a, fc_da, fc_a)] passa-basso che si apre
  (o si chiude) tra due battute, a ogni giro (build e intro filtrate).
"""

from dataclasses import dataclass, field

import numpy as np

from . import drums as drum_lib
from .core import (SR, adsr, midi_to_hz, midi_to_name, note_to_midi, pitch_class,
                   rng, samples, to_stereo)
from .filters import dc_block, highpass, lowpass, lowpass_tv
from .fx import (chorus, convolve, drive_os, loop_rate, master, pingpong, reverb_ir,
                 sidechain_gain)
from .osc import fm_bass, lead_line, phase, pluck, supersaw

SCALES = {
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "major": (0, 2, 4, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
}

CHORD_TYPES = {
    "": (0, 4, 7),
    "m": (0, 3, 7),
    "7": (0, 4, 7, 10),
    "m7": (0, 3, 7, 10),
    "maj7": (0, 4, 7, 11),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "add9": (0, 4, 7, 14),
    "madd9": (0, 3, 7, 14),
}

DRUM_VEL = {"x": 0.85, "X": 1.0, "g": 0.4}
DRUM_VOICES = set("KShoCTMLPB")
# strumenti i cui eventi possono attraversare la stanghetta
LONG_EVENT_INSTRUMENTS = {"riser"}
MAX_LONG_EVENT_BARS = 8

TAIL_S = 4.0  # coda renderizzata oltre l'ultimo giro


def parse_chord(name: str) -> tuple[int, tuple[int, ...]]:
    """'Am' -> (9, (0, 3, 7)); 'F#m7' -> (6, (0, 3, 7, 10))."""
    root = name[0]
    rest = name[1:]
    if rest[:1] in ("#", "b"):
        root += rest[0]
        rest = rest[1:]
    if rest not in CHORD_TYPES:
        raise ValueError(f"accordo non riconosciuto: {name!r}")
    return pitch_class(root), CHORD_TYPES[rest]


@dataclass
class Track:
    name: str
    instrument: str                 # pad | bass | arp | lead | drums
    bars: list                      # nome del pattern per battuta (None = pausa)
    stem: str                       # gruppo dello stem (drums, bass, harmony, lead)
    octave: int = 4                 # ottava delle note relative all'accordo
    gain: float = 1.0
    pan: float = 0.0
    reverb: float = 0.0             # mandata al riverbero dello stem
    delay: float = 0.0              # mandata al ping-pong (ottavo puntato)
    sidechain: float = 0.0          # profondita' del pump dai kick
    chorus: float = 0.0             # mix del chorus (0 = spento)
    mono: bool = False              # lint: niente sovrapposizioni
    allow: tuple = ()               # note fuori scala permesse (nomi di classe)
    params: dict = field(default_factory=dict)


@dataclass
class Score:
    name: str
    key: str
    mode: str
    bpm: float
    progression: list
    patterns: dict
    tracks: list
    beats_per_bar: int = 4
    steps_per_beat: int = 4
    seed: str = ""
    reverb_s: float = 2.4

    @property
    def bars(self) -> int:
        return len(self.progression)

    @property
    def steps_per_bar(self) -> int:
        return self.beats_per_bar * self.steps_per_beat

    @property
    def step_s(self) -> float:
        return 60.0 / self.bpm / self.steps_per_beat

    @property
    def bar_s(self) -> float:
        return self.step_s * self.steps_per_bar

    @property
    def loop_s(self) -> float:
        return self.bar_s * self.bars

    @property
    def loop_samples(self) -> int:
        return samples(self.loop_s)

    def scale_pcs(self) -> set:
        root = pitch_class(self.key)
        return {(root + i) % 12 for i in SCALES[self.mode]}


# ── Risoluzione delle note ─────────────────────────────────

def _chord_tones(chord: str, octave: int) -> list[int]:
    root, ivs = parse_chord(chord)
    base = root + 12 * (octave + 1)
    tones = [base + i for i in ivs]
    if len(tones) == 3:
        tones.append(base + 12)
    return tones


def resolve_note(token: str, chord: str, octave: int) -> int:
    """Token di nota -> numero MIDI."""
    if token.startswith("c") and len(token) >= 2 and token[1].isdigit():
        idx = int(token[1])
        shift = 0
        if len(token) > 2:
            shift = int(token[2:])
        tones = _chord_tones(chord, octave)
        return tones[idx % len(tones)] + 12 * (shift + idx // len(tones))
    return note_to_midi(token)


def voice_chord(chord: str, prev: list[int] | None, low: int = 52, high: int = 74) -> list[int]:
    """Triade o quadriade in posizione stretta piu' vicina al voicing precedente."""
    root, ivs = parse_chord(chord)
    pcs = [(root + i) % 12 for i in ivs]
    cands = []
    for inv in range(len(pcs)):
        order = pcs[inv:] + pcs[:inv]
        for base_oct in range(2, 6):
            notes = []
            cur = order[0] + 12 * base_oct
            for pc in order:
                while cur % 12 != pc:
                    cur += 1
                notes.append(cur)
                cur += 1
            if notes[0] >= low and notes[-1] <= high:
                cands.append(notes)
    if not cands:
        raise ValueError(f"nessun voicing per {chord}")
    if prev is None:
        centre = (low + high) / 2.0
        return min(cands, key=lambda v: abs(np.mean(v) - centre))
    return min(cands, key=lambda v: sum(abs(a - b) for a, b in zip(sorted(v), sorted(prev)))
               + abs(np.mean(v) - np.mean(prev)) * 0.1)


# ── Lint ───────────────────────────────────────────────────

def lint(score: Score) -> tuple[list[str], list[str]]:
    """Controlli di scala e metrica. Ritorna (errori, avvisi)."""
    errors, warnings = [], []
    scale = score.scale_pcs()
    spb = score.steps_per_bar
    step_samples = score.step_s * SR
    if abs(step_samples - round(step_samples)) > 1e-6:
        errors.append(f"{score.name}: il sedicesimo non e' un numero intero di campioni "
                      f"({step_samples:.3f}); il loop non cadrebbe sulla griglia")
    for i, ch in enumerate(score.progression):
        try:
            root, ivs = parse_chord(ch)
        except ValueError as e:
            errors.append(f"battuta {i + 1}: {e}")
            continue
        for iv in ivs:
            if (root + iv) % 12 not in scale:
                errors.append(f"battuta {i + 1}: l'accordo {ch} esce dalla scala "
                              f"{score.key} {score.mode}")
                break
    for tr in score.tracks:
        if len(tr.bars) != score.bars:
            errors.append(f"{tr.name}: {len(tr.bars)} battute invece di {score.bars}")
            continue
        allow = {pitch_class(a) for a in tr.allow}
        for b, pname in enumerate(tr.bars):
            if pname is None:
                continue
            if pname not in score.patterns:
                errors.append(f"{tr.name} battuta {b + 1}: pattern {pname!r} inesistente")
                continue
            pat = score.patterns[pname]
            where = f"{tr.name} battuta {b + 1} ({pname})"
            if tr.instrument == "drums":
                if not isinstance(pat, dict):
                    errors.append(f"{where}: un pattern di batteria e' un dict voce -> stringa")
                    continue
                for voice, s in pat.items():
                    if voice not in DRUM_VOICES:
                        errors.append(f"{where}: voce di batteria sconosciuta {voice!r}")
                    if len(s) != spb:
                        errors.append(f"{where}: voce {voice} lunga {len(s)} invece di {spb}")
                    bad = set(s) - set(DRUM_VEL) - {"."}
                    if bad:
                        errors.append(f"{where}: simboli sconosciuti {sorted(bad)}")
                continue
            chord = score.progression[b]
            last_end = -1
            for ev in sorted(pat, key=lambda e: e[0]):
                step, length, token = ev[0], ev[1], ev[2]
                limit = spb * (MAX_LONG_EVENT_BARS if tr.instrument in LONG_EVENT_INSTRUMENTS
                               else 1)
                if not (0 <= step < spb) or length < 1 or step + length > limit:
                    errors.append(f"{where}: evento {ev} fuori dalla battuta "
                                  f"(step 0..{spb - 1}, fine <= {spb})")
                if tr.mono and step < last_end:
                    errors.append(f"{where}: evento {ev} si sovrappone al precedente "
                                  "in una traccia monofonica")
                last_end = max(last_end, step + length)
                if token == "chord":
                    continue
                try:
                    midi = resolve_note(token, chord, tr.octave)
                except ValueError as e:
                    errors.append(f"{where}: {e}")
                    continue
                pc = midi % 12
                if pc not in scale and pc not in allow:
                    errors.append(f"{where}: {midi_to_name(midi)} fuori dalla scala "
                                  f"{score.key} {score.mode}")
                if tr.instrument == "lead" and step == 0:
                    root, ivs = parse_chord(chord)
                    if pc not in {(root + i) % 12 for i in ivs}:
                        warnings.append(f"{where}: {midi_to_name(midi)} sul tempo forte "
                                        f"non e' una nota di {chord}")
    return errors, warnings


# ── Eventi ─────────────────────────────────────────────────

@dataclass
class Event:
    start: float     # secondi
    dur: float       # secondi
    midi: list       # una o piu' note (pad)
    vel: float
    key: str         # chiave per il rumore deterministico (uguale tra i giri)


def track_events(score: Score, tr: Track, cycles: int) -> list[Event]:
    events = []
    prev_voicing = None
    # il voicing del pad dipende dall'accordo precedente: si calcola sul
    # giro intero partendo dall'ultimo accordo, cosi' battuta 1 e' uguale
    # in ogni giro
    if tr.instrument == "pad":
        prev_voicing = voice_chord(score.progression[-1], None)
        for b in range(score.bars):
            prev_voicing = voice_chord(score.progression[b], prev_voicing)
    voicings = {}
    for b in range(score.bars):
        if tr.instrument == "pad":
            prev_voicing = voice_chord(score.progression[b], prev_voicing)
            voicings[b] = prev_voicing
    for c in range(cycles):
        for b, pname in enumerate(tr.bars):
            if pname is None:
                continue
            pat = score.patterns[pname]
            chord = score.progression[b]
            bar_t = (c * score.bars + b) * score.bar_s
            for i, ev in enumerate(pat):
                step, length, token = ev[0], ev[1], ev[2]
                vel = ev[3] if len(ev) > 3 else 1.0
                if token == "chord":
                    notes = voicings.get(b) or voice_chord(chord, None)
                else:
                    notes = [resolve_note(token, chord, tr.octave)]
                events.append(Event(bar_t + step * score.step_s, length * score.step_s,
                                    notes, vel, f"{score.seed}/{tr.name}/{b}/{i}"))
    events.sort(key=lambda e: e.start)
    return events


def drum_hits(score: Score, tr: Track, cycles: int) -> list[tuple[float, str, float]]:
    hits = []
    for c in range(cycles):
        for b, pname in enumerate(tr.bars):
            if pname is None:
                continue
            bar_t = (c * score.bars + b) * score.bar_s
            for voice, s in score.patterns[pname].items():
                for step, ch in enumerate(s):
                    if ch in DRUM_VEL:
                        hits.append((bar_t + step * score.step_s, voice, DRUM_VEL[ch]))
    return hits


# ── Strumenti ──────────────────────────────────────────────

def _render_pad(events, n, tr):
    p = tr.params
    out = np.zeros((n, 2))
    for ev in events:
        rel = p.get("release", 0.7)
        m = samples(ev.dur + rel)
        env = adsr(m, p.get("attack", 0.18), 0.6, 0.8, rel, gate=ev.dur)
        t = np.arange(m) / SR
        fc = p.get("cutoff", 1600.0) * (1.0 + 0.6 * np.exp(-t / 0.5))
        voice = np.zeros((m, 2))
        for j, midi in enumerate(ev.midi):
            gen = rng(ev.key, j)
            voice += supersaw(midi_to_hz(midi), m, gen, detune=p.get("detune", 0.3))
        voice = lowpass_tv(voice, fc, q=0.8) * env[:, None] * ev.vel / len(ev.midi) ** 0.5
        a = samples(ev.start)
        b = min(n, a + m)
        out[a:b] += voice[:b - a]
    return out


def _render_bass(events, n, tr):
    p = tr.params
    out = np.zeros(n)
    for ev in events:
        gate = ev.dur * p.get("gate", 0.85)
        rel = 0.05
        m = samples(gate + rel)
        t = np.arange(m) / SR
        hz = midi_to_hz(ev.midi[0])
        x = fm_bass(hz, m, gate, index=p.get("index", 2.0), index_tau=p.get("index_tau", 0.09))
        env = adsr(m, 0.003, 0.15, 0.7, rel, gate=gate)
        fc = 220.0 + p.get("cutoff", 2200.0) * np.exp(-t / p.get("filter_tau", 0.08))
        x = lowpass_tv(x, fc, q=1.1) * env * ev.vel
        a = samples(ev.start)
        b = min(n, a + m)
        out[a:b] += x[:b - a]
    return out


def _render_arp(events, n, tr):
    p = tr.params
    out = np.zeros(n)
    for ev in events:
        m = samples(max(ev.dur, 0.05) + p.get("ring", 0.25))
        x = pluck(midi_to_hz(ev.midi[0]), m, rng(ev.key), bright=p.get("bright", 0.8),
                  tau=p.get("tau", 0.12))
        x[-samples(0.01):] *= np.linspace(1, 0, samples(0.01))
        a = samples(ev.start)
        b = min(n, a + m)
        out[a:b] += x[:b - a] * ev.vel
    return out


def _render_lead(events, n, tr, loop_n=None):
    p = tr.params
    notes = [(ev.start, ev.dur * p.get("gate", 0.96), midi_to_hz(ev.midi[0]), ev.vel)
             for ev in events]
    return lead_line(notes, n, glide_s=p.get("glide", 0.055), cutoff=p.get("cutoff", 3600.0),
                     vib_cents=p.get("vib_cents", 14.0), loop_n=loop_n)


def _render_bell(events, n, tr):
    """Campana FM: rapporto 1:2 (armonica, vetrosa), indice che decade, coda lunga."""
    p = tr.params
    out = np.zeros(n)
    ratio = p.get("ratio", 2.0)
    for ev in events:
        m = samples(max(ev.dur, 0.05) + p.get("ring", 0.9))
        t = np.arange(m) / SR
        hz = midi_to_hz(ev.midi[0])
        gen = rng(ev.key)
        ph0 = gen.uniform()
        idx = p.get("index", 2.2) * np.exp(-t / p.get("index_tau", 0.12)) + 0.15
        mod = np.sin(2 * np.pi * (phase(hz * ratio, m)[0] + ph0))
        car = np.sin(2 * np.pi * phase(hz, m)[0] + idx * mod)
        env = np.exp(-t / p.get("tau", 0.45)) * np.clip(t / 0.002, 0, 1)
        env[-samples(0.02):] *= np.linspace(1, 0, samples(0.02))
        a = samples(ev.start)
        b = min(n, a + m)
        out[a:b] += (car * env)[:b - a] * ev.vel
    return out


def _render_riser(events, n, tr):
    """Riser di rumore stereo: banda che sale e volume che cresce fino al taglio."""
    p = tr.params
    out = np.zeros((n, 2))
    lo, hi = p.get("lo", 300.0), p.get("hi", 9000.0)
    for ev in events:
        m = samples(ev.dur)
        t = np.arange(m) / SR
        u = t / max(ev.dur, 1e-3)
        fc = lo * (hi / lo) ** u
        gen = rng(ev.key)
        nz = gen.uniform(-1, 1, (m, 2))
        x = lowpass_tv(nz, fc * 1.6, q=1.6)
        x = x - lowpass_tv(x, fc * 0.5, q=0.7)
        env = u ** p.get("curve", 2.0)
        env[-samples(0.03):] *= np.linspace(1, 0, samples(0.03)) ** 2
        a = samples(ev.start)
        b = min(n, a + m)
        out[a:b] += (x * env[:, None])[:b - a] * ev.vel
    return out


def _sweep_curve(score: Score, n: int, sweeps, cycles: int) -> np.ndarray:
    """Cutoff per campione dai tratti `sweep`; fuori dai tratti il filtro e' aperto."""
    fc = np.full(n, SR * 0.45)
    for c in range(cycles + 1):
        for bf, bt, f0, f1 in sweeps:
            a = samples((c * score.bars + bf) * score.bar_s)
            b = min(n, samples((c * score.bars + bt) * score.bar_s))
            if a >= n or b <= a:
                continue
            u = np.linspace(0.0, 1.0, samples((bt - bf) * score.bar_s), endpoint=False)[:b - a]
            fc[a:b] = f0 * (f1 / f0) ** u
    return fc


def _render_drums(hits, n, tr, kit):
    out = np.zeros(n)
    for t0, voice, vel in hits:
        x = kit[voice]
        a = samples(t0)
        b = min(n, a + len(x))
        out[a:b] += x[:b - a] * vel * tr.params.get("levels", {}).get(voice, 1.0)
    return out


# ── Rendering ──────────────────────────────────────────────

def _uses_extra_voices(score: Score, tr: Track) -> bool:
    return any(set(score.patterns[p]) & set(drum_lib.EXTRA_VOICES)
               for p in tr.bars if p is not None)


def render_stems(score: Score, cycles: int = 2) -> dict[str, np.ndarray]:
    """Renderizza `cycles` giri piu' la coda: stem stereo con effetti inclusi."""
    n = samples(cycles * score.loop_s + TAIL_S)
    kit = drum_lib.drum_kit(score.seed or score.name)
    # tempi dei kick per il sidechain
    kick_times = []
    for tr in score.tracks:
        if tr.instrument == "drums":
            kick_times += [t for t, v, _ in drum_hits(score, tr, cycles) if v == "K"]
    stems: dict[str, np.ndarray] = {}
    sends: dict[str, np.ndarray] = {}
    delay_s = 0.75 * 60.0 / score.bpm  # ottavo puntato
    chorus_hz = loop_rate(0.5, score.loop_s)
    for tr in score.tracks:
        if tr.instrument == "drums":
            tkit = kit
            if "kit" in tr.params or _uses_extra_voices(score, tr):
                tkit = dict(kit, **drum_lib.extra_voices(score.seed or score.name,
                                                         tr.params.get("kit", {})))
            x = _render_drums(drum_hits(score, tr, cycles), n, tr, tkit)
        else:
            evs = track_events(score, tr, cycles)
            if tr.instrument == "lead":
                x = _render_lead(evs, n, tr, score.loop_samples if cycles >= 2 else None)
            else:
                x = {"pad": _render_pad, "bass": _render_bass, "arp": _render_arp,
                     "bell": _render_bell, "riser": _render_riser}[tr.instrument](evs, n, tr)
        if "drive" in tr.params:
            x = drive_os(x, tr.params["drive"])
        if "sweep" in tr.params:
            x = lowpass_tv(x, _sweep_curve(score, n, tr.params["sweep"], cycles), q=1.0)
        if "highpass" in tr.params:
            x = highpass(x, tr.params["highpass"])
        if "lowpass" in tr.params:
            x = lowpass(x, tr.params["lowpass"])
        if tr.sidechain > 0 and kick_times:
            x = (x.T * sidechain_gain(n, kick_times, tr.sidechain)).T
        if tr.chorus > 0:
            x = chorus(x, rate=chorus_hz, mix=tr.chorus)
        x = to_stereo(x, tr.pan) * tr.gain
        if tr.delay > 0:
            x = x + pingpong(x, delay_s, feedback=tr.params.get("feedback", 0.42)) * tr.delay
        stems[tr.stem] = stems.get(tr.stem, 0) + x
        if tr.reverb > 0:
            sends[tr.stem] = sends.get(tr.stem, 0) + x * tr.reverb
    for stem, s in sends.items():
        stems[stem] = stems[stem] + convolve(s, reverb_ir(score.reverb_s, seed=score.name))
    return stems


def render_oneshot(score: Score, exclude=()) -> np.ndarray:
    """Un giro solo con la coda intera (stinger): mix stereo non masterizzato."""
    stems = render_stems(score, cycles=1)
    mix = sum(v for k, v in stems.items() if k not in exclude)
    return dc_block(mix)


def extract_cycle(x: np.ndarray, score: Score, cycle: int = 1) -> np.ndarray:
    L = score.loop_samples
    return x[cycle * L:(cycle + 1) * L].copy()


def render_loop(score: Score, exclude=(), rms_db: float = -18.0, ceiling_db: float = -1.5,
                stems: dict | None = None) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Mix in loop (secondo giro) masterizzato; ritorna anche gli stem del giro."""
    if stems is None:
        stems = render_stems(score, cycles=2)
    keep = [k for k in stems if k not in exclude]
    mix = sum(stems[k] for k in keep)
    mix = dc_block(mix)
    loop = extract_cycle(mix, score, 1)
    out = master(loop, rms_db, ceiling_db, circular=True)
    cycle_stems = {k: extract_cycle(v, score, 1) for k, v in stems.items()}
    return out, cycle_stems
