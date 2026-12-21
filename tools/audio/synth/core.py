"""Fondamenta della sintesi: frequenza di campionamento, note, decibel, inviluppi.

Convenzioni di tutta la libreria:
- i segnali sono array float64; mono = shape (n,), stereo = shape (n, 2);
- il tempo e' in secondi, convertito in campioni con `samples(sec)`;
- nessuno stato globale casuale: chi serve rumore riceve un
  `numpy.random.Generator` costruito da un seed esplicito (`rng(seed)`).
"""

import hashlib
import re

import numpy as np

SR = 44100

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}
_NOTE_RE = re.compile(r"^([A-G])([#b]?)(-?\d)$")


def samples(sec: float) -> int:
    """Secondi -> numero intero di campioni (arrotondato)."""
    return int(round(sec * SR))


def pitch_class(name: str) -> int:
    """'A', 'C#', 'Bb' -> 0..11."""
    name = _FLATS.get(name, name)
    return NOTE_NAMES.index(name)


def note_to_midi(note: str) -> int:
    """'A4' -> 69, 'C#5' -> 73, 'Bb2' -> 46."""
    m = _NOTE_RE.match(note)
    if not m:
        raise ValueError(f"nota non valida: {note!r}")
    letter, acc, octave = m.groups()
    pc = pitch_class(letter + acc)
    return pc + 12 * (int(octave) + 1)


def midi_to_hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def note_hz(note: str) -> float:
    return midi_to_hz(note_to_midi(note))


def midi_to_name(midi: int) -> str:
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def lin_to_db(x: float, floor: float = -200.0) -> float:
    if x <= 0:
        return floor
    return max(floor, 20.0 * np.log10(x))


def rng(*parts) -> np.random.Generator:
    """Generatore deterministico da una chiave qualsiasi (stringhe, interi).

    La chiave passa da sha256: lo stesso nome produce sempre lo stesso rumore,
    indipendentemente dall'ordine di rendering delle altre note.
    """
    key = "/".join(str(p) for p in parts).encode()
    seed = int.from_bytes(hashlib.sha256(key).digest()[:8], "little")
    return np.random.default_rng(seed)


def time_axis(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.float64) / SR


# ── Inviluppi ──────────────────────────────────────────────

def adsr(n: int, attack: float, decay: float, sustain: float, release: float,
         gate: float | None = None, curve: float = 4.0) -> np.ndarray:
    """Inviluppo ADSR lungo n campioni.

    `gate` (secondi) e' quando inizia il rilascio; senza gate il rilascio
    occupa la fine del buffer. Decay e release sono esponenziali (curve =
    costanti di tempo nella durata), l'attacco e' lineare: niente clic.
    """
    t = time_axis(n)
    if gate is None:
        gate = max(0.0, n / SR - release)
    env = np.empty(n)
    a = max(attack, 1e-4)
    # attacco
    m_att = t < a
    env[m_att] = t[m_att] / a
    # decay verso il sustain
    m_dec = (~m_att) & (t < gate)
    td = (t[m_dec] - a) / max(decay, 1e-4)
    env[m_dec] = sustain + (1.0 - sustain) * np.exp(-curve * td)
    # livello al gate (per un rilascio continuo anche se il gate cade
    # durante l'attacco o il decay)
    if gate < a:
        lvl = gate / a
    else:
        lvl = sustain + (1.0 - sustain) * np.exp(-curve * (gate - a) / max(decay, 1e-4))
    m_rel = t >= gate
    tr = (t[m_rel] - gate) / max(release, 1e-4)
    env[m_rel] = lvl * np.exp(-curve * tr) * np.clip(1.0 - tr, 0.0, 1.0)
    return env


def exp_decay(n: int, tau: float, attack: float = 0.001) -> np.ndarray:
    """Attacco lineare brevissimo e decadimento esponenziale (costante tau)."""
    t = time_axis(n)
    env = np.exp(-t / max(tau, 1e-5))
    if attack > 0:
        env *= np.clip(t / attack, 0.0, 1.0)
    return env


def fade(x: np.ndarray, fade_in: float = 0.0, fade_out: float = 0.0) -> np.ndarray:
    """Rampe agli estremi (in secondi), per bordi senza clic."""
    y = x.copy()
    n = len(y)
    fi, fo = min(samples(fade_in), n), min(samples(fade_out), n)
    if fi > 0:
        r = np.linspace(0.0, 1.0, fi, endpoint=False)
        y[:fi] = (y[:fi].T * r).T
    if fo > 0:
        r = np.linspace(1.0, 0.0, fo) ** 2
        y[n - fo:] = (y[n - fo:].T * r).T
    return y


def glide(times: np.ndarray, points: list[tuple[float, float]]) -> np.ndarray:
    """Curva per punti (t, valore) con interpolazione esponenziale in log.

    Utile per gli sweep di frequenza: i valori devono essere > 0.
    """
    ts = np.array([p[0] for p in points])
    vs = np.log(np.array([p[1] for p in points]))
    return np.exp(np.interp(times, ts, vs))


# ── Mix ────────────────────────────────────────────────────

def to_stereo(x: np.ndarray, pan: float = 0.0) -> np.ndarray:
    """Mono -> stereo con pan a potenza costante (-1 sinistra, +1 destra)."""
    if x.ndim == 2:
        return x
    theta = (np.clip(pan, -1.0, 1.0) + 1.0) * np.pi / 4.0
    g = np.sqrt(2.0)
    return np.stack([x * np.cos(theta) * g, x * np.sin(theta) * g], axis=1)


def add_at(buf: np.ndarray, x: np.ndarray, start: int) -> None:
    """Somma x dentro buf a partire dal campione `start` (taglia l'eccesso)."""
    if start >= len(buf) or start + len(x) <= 0:
        return
    s0 = max(0, -start)
    end = min(len(buf), start + len(x))
    buf[start + s0:end] += x[s0:end - start]


def pcm16(x: np.ndarray) -> np.ndarray:
    """Float [-1, 1] -> int16 con arrotondamento (il limiter evita il clip)."""
    return np.clip(np.round(x * 32767.0), -32768, 32767).astype(np.int16)


def pcm_hash(pcm: np.ndarray) -> str:
    """sha256 dei campioni int16 little endian."""
    return hashlib.sha256(np.ascontiguousarray(pcm, dtype="<i2").tobytes()).hexdigest()
