"""Analisi automatica dei file audio generati.

Controlli (falliscono il comando e i test):
- picco <= -1 dBFS e nessun campione a fondo scala (clipping);
- DC offset sotto -60 dBFS;
- livello per categoria: musica RMS dell'intero file -18 +-2 dBFS; effetti e
  stinger come loudness a breve termine (RMS massimo su 50 ms) al target;
- musica: durata pari a un numero esatto di battute al BPM del manifest,
  giunzione del loop senza scalino (errore di predizione all'attacco e
  salto d'energia tra fine e inizio);
- effetti: attacco entro 5 ms, primo campione silenzioso, coda sotto -60 dBFS;
- effetti: distorsione (vedi sotto).

Distorsione degli effetti (`distortion_metrics`). Gli effetti escono tutti
alla stessa loudness a breve termine (RMS massimo su 50 ms): un effetto
saturato (tanh spinta, soft-clip o limiter che lavorano tanto) ha i picchi
schiacciati verso quell'RMS. Si misurano:
- `crest_db`: picco meno loudness a breve termine. Un colpo pulito con
  transiente sta sopra i 9 dB; le vecchie esplosioni (tanh x2.2 senza
  sovracampionamento, 5-6 dB di compressione nei primi 100 ms) stavano a
  5.3-6.2 dB, la vecchia bomba a 5.6. Sotto `CREST_MIN_DB` il controllo
  fallisce, tranne per gli eventi di `GRIT_EVENTS` (grana voluta);
- `near_limit_pct`: percentuale dei campioni attivi (inviluppo entro -20 dB
  dal massimo) sopra il ginocchio del soft-clip del master (-2.9 dBFS): se il
  limiter "cavalca" il segnale invece di toccare qualche picco, fallisce
  sopra `NEAR_LIMIT_MAX_PCT`;
- `flat_pct` (informativa): campioni attivi entro 1 dB dal picco locale su
  5 ms. Rumore gaussiano pulito ~1%, sinusoide ~30%, rumore saturato con
  tanh(3x) ~63%.

Distanza tra effetti (`spectral_distance`): differenza RMS in dB dei profili
a terzi d'ottava (40 Hz - 16 kHz, energia normalizzata). I test la usano per
tenere le esplosioni distinte dalla bomba.

Metriche solo informative: energia per bande, centroide spettrale e loudness
momentanea K-weighted (`momentary_lufs`, usata dai test per la gerarchia tra
effetti, per esempio sparo sotto l'esplosione).

Con `--png DIR` salva per ogni file un PNG con forma d'onda e spettrogramma
(disegnati con numpy e pygame, senza matplotlib).

Uso: python tools/audio/analyze.py [--png build/audio_analysis] [file ...]
Senza file analizza tutto quello che elenca assets/audio/manifest.json.
"""

import argparse
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

AUDIO_DIR = os.path.join(ROOT, "assets", "audio")
MANIFEST_PATH = os.path.join(AUDIO_DIR, "manifest.json")

PEAK_MAX_DB = -1.0
DC_MAX = 10 ** (-60 / 20)
CLIP_LEVEL = 32766 / 32768
ATTACK_MAX_MS = 5.0
TAIL_MAX_DB = -60.0
TAIL_WINDOW_S = 0.010
START_MAX_DB = -40.0
SEAM_STEP_MAX_DB = 12.0
SEAM_RATIO_MAX = 1.0

# Livello per categoria: (metrica, target, tolleranza)
LEVEL_TARGETS = {
    "music": ("rms_db", -18.0, 2.0),
    "sfx": ("short_term_db", -13.0, 3.0),
    "stinger": ("short_term_db", -16.0, 3.0),
}

BANDS = [("sub", 20, 60), ("low", 60, 250), ("lowmid", 250, 2000),
         ("highmid", 2000, 6000), ("high", 6000, 20000)]

# Distorsione degli effetti
CREST_MIN_DB = 6.5
# eventi con grana lo-fi voluta (bitcrush): il crest basso e' il timbro
GRIT_EVENTS = {"player_hit"}
SOFT_CLIP_KNEE_DB = -1.5 + 20 * np.log10(0.85)   # ginocchio del master (build_audio)
NEAR_LIMIT_MAX_PCT = 1.0
# Profili a terzi d'ottava per la distanza spettrale
THIRD_OCTAVES = 1000.0 * 2.0 ** (np.arange(-14, 13) / 3.0)   # 40 Hz - 16 kHz


def _db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-12)))


def _mono(x: np.ndarray) -> np.ndarray:
    return x.mean(axis=1) if x.ndim == 2 else x


def windowed_rms(mono: np.ndarray, sr: int, win_s: float, hop_s: float) -> np.ndarray:
    w = max(1, int(win_s * sr))
    hop = max(1, int(hop_s * sr))
    if len(mono) <= w:
        return np.array([np.sqrt(np.mean(mono ** 2))])
    c = np.concatenate(([0.0], np.cumsum(mono ** 2)))
    starts = np.arange(0, len(mono) - w + 1, hop)
    return np.sqrt((c[starts + w] - c[starts]) / w)


def k_weight(mono: np.ndarray, sr: int) -> np.ndarray:
    """Filtro K di ITU-R BS.1770 (scaffale +4 dB sugli acuti e passa-alto a 38 Hz).

    Coefficienti ricavati per `sr` dai prototipi del filtro, come pyloudnorm.
    """
    from scipy.signal import lfilter
    # scaffale alto
    g, q, fc = 3.99984385397, 0.7071752369554193, 1681.9744509555319
    a_ = 10 ** (g / 40)
    w0 = 2 * np.pi * fc / sr
    al = np.sin(w0) / (2 * q)
    c = np.cos(w0)
    sa = 2 * np.sqrt(a_) * al
    b1 = [a_ * ((a_ + 1) + (a_ - 1) * c + sa), -2 * a_ * ((a_ - 1) + (a_ + 1) * c),
          a_ * ((a_ + 1) + (a_ - 1) * c - sa)]
    a1 = [(a_ + 1) - (a_ - 1) * c + sa, 2 * ((a_ - 1) - (a_ + 1) * c),
          (a_ + 1) - (a_ - 1) * c - sa]
    # passa-alto
    q, fc = 0.5003270373253953, 38.13547087613982
    w0 = 2 * np.pi * fc / sr
    al = np.sin(w0) / (2 * q)
    c = np.cos(w0)
    b2 = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    a2 = [1 + al, -2 * c, 1 - al]
    return lfilter(b2, a2, lfilter(b1, a1, mono))


def momentary_lufs(mono: np.ndarray, sr: int) -> float:
    """Loudness momentanea massima (finestra 400 ms, K-weighting), in LUFS.

    A differenza dell'RMS pesa le frequenze come l'orecchio: confronta effetti
    con spettri diversi (sparo tutto in banda media, esplosione nel sub).
    """
    rms = windowed_rms(k_weight(mono, sr), sr, 0.4, 0.01).max()
    return float(-0.691 + 20 * np.log10(max(rms, 1e-12)))


def spectrum_metrics(mono: np.ndarray, sr: int) -> dict:
    nfft = 4096
    if len(mono) < nfft:
        mono = np.concatenate([mono, np.zeros(nfft - len(mono))])
    hop = nfft // 2
    win = np.hanning(nfft)
    frames = np.lib.stride_tricks.sliding_window_view(mono, nfft)[::hop]
    psd = (np.abs(np.fft.rfft(frames * win, axis=1)) ** 2).sum(axis=0)
    freqs = np.fft.rfftfreq(nfft, 1 / sr)
    total = psd[(freqs >= 20)].sum() or 1e-20
    bands = {name: round(float(psd[(freqs >= lo) & (freqs < hi)].sum() / total), 4)
             for name, lo, hi in BANDS}
    centroid = float((psd * freqs).sum() / max(psd.sum(), 1e-20))
    return {"bands": bands, "centroid_hz": round(centroid, 1)}


def distortion_metrics(mono: np.ndarray, sr: int) -> dict:
    """Indicatori di saturazione di un effetto one-shot (vedi docstring del modulo)."""
    from scipy.ndimage import maximum_filter1d
    a = np.abs(mono)
    peak = float(a.max())
    st = float(windowed_rms(mono, sr, 0.05, 0.001).max())
    env = maximum_filter1d(a, size=int(0.02 * sr) | 1, mode="nearest")
    active = env >= peak * 10 ** (-20 / 20)
    n_act = max(1, int(active.sum()))
    knee = 10 ** (SOFT_CLIP_KNEE_DB / 20)
    local = maximum_filter1d(a, size=int(0.005 * sr) | 1, mode="nearest")
    flat = (a >= local * 10 ** (-1 / 20)) & active
    return {
        "crest_db": round(_db(peak) - _db(st), 2),
        "near_limit_pct": round(float(((a >= knee) & active).sum()) / n_act * 100, 3),
        "flat_pct": round(float(flat.sum()) / n_act * 100, 2),
    }


def band_profile(mono: np.ndarray, sr: int) -> np.ndarray:
    """Energia per terzi d'ottava (40 Hz - 16 kHz) normalizzata, in dB."""
    nfft = 8192
    x = np.concatenate([mono, np.zeros(nfft)])
    frames = np.lib.stride_tricks.sliding_window_view(x, nfft)[::nfft // 2]
    psd = (np.abs(np.fft.rfft(frames * np.hanning(nfft), axis=1)) ** 2).sum(axis=0)
    f = np.fft.rfftfreq(nfft, 1 / sr)
    e = np.array([psd[(f >= c / 2 ** (1 / 6)) & (f < c * 2 ** (1 / 6))].sum()
                  for c in THIRD_OCTAVES])
    e = e / max(e.sum(), 1e-20)
    return 10 * np.log10(np.maximum(e, 1e-9))


def spectral_distance(a: np.ndarray, b: np.ndarray, sr: int) -> float:
    """Distanza RMS in dB tra i profili a terzi d'ottava (ogni banda limitata a 30 dB)."""
    d = band_profile(_mono(a), sr) - band_profile(_mono(b), sr)
    return float(np.sqrt(np.mean(np.clip(d, -30, 30) ** 2)))


def analyze_signal(x: np.ndarray, sr: int, category: str, bpm: float | None = None,
                   bars: int | None = None, beats_per_bar: int = 4,
                   event: str | None = None) -> tuple[dict, list[str]]:
    """Metriche e lista dei controlli falliti per un segnale float in [-1, 1]."""
    fails = []
    m = {}
    mono = _mono(x)
    peak = float(np.abs(x).max())
    m["peak_db"] = round(_db(peak), 2)
    m["clipped"] = int((np.abs(x) >= CLIP_LEVEL).sum())
    m["rms_db"] = round(_db(float(np.sqrt(np.mean(x ** 2)))), 2)
    m["short_term_db"] = round(_db(float(windowed_rms(mono, sr, 0.05, 0.01).max())), 2)
    m["momentary_lufs"] = round(momentary_lufs(mono, sr), 2)
    dc = np.abs(x.mean(axis=0)).max() if x.ndim == 2 else abs(x.mean())
    m["dc"] = float(f"{dc:.2e}")
    m["duration_s"] = round(len(x) / sr, 4)
    m.update(spectrum_metrics(mono, sr))
    if m["peak_db"] > PEAK_MAX_DB:
        fails.append(f"picco {m['peak_db']} dBFS > {PEAK_MAX_DB}")
    if m["clipped"]:
        fails.append(f"{m['clipped']} campioni a fondo scala")
    if dc > DC_MAX:
        fails.append(f"DC offset {dc:.2e} > {DC_MAX:.0e}")
    metric, target, tol = LEVEL_TARGETS[category]
    if abs(m[metric] - target) > tol:
        fails.append(f"{metric} {m[metric]} fuori da {target}+-{tol}")
    if category == "music":
        if bpm and bars:
            expect = bars * beats_per_bar * 60.0 / bpm * sr
            m["bars_exact"] = abs(len(x) - expect) < 0.5
            if not m["bars_exact"]:
                fails.append(f"{len(x)} campioni, {bars} battute a {bpm} BPM ne fanno {expect:.1f}")
        # giunzione: errore di predizione lineare sull'attacco del loop rispetto
        # alla distribuzione dello stesso errore dentro il brano
        d2 = np.abs(x[2:] - 2 * x[1:-1] + x[:-2])
        ref = np.percentile(d2, 99.9, axis=0)
        seam = np.abs(x[0] - 2 * x[-1] + x[-2])
        ratio = float(np.max(seam / np.maximum(ref, 1e-9)))
        m["seam_ratio"] = round(ratio, 3)
        w = int(0.1 * sr)
        step = _db(float(np.sqrt(np.mean(mono[:w] ** 2)))) - _db(float(np.sqrt(np.mean(mono[-w:] ** 2))))
        m["seam_step_db"] = round(step, 2)
        if ratio > SEAM_RATIO_MAX:
            fails.append(f"giunzione del loop: salto {ratio:.2f} volte il 99.9 percentile")
        if abs(step) > SEAM_STEP_MAX_DB:
            fails.append(f"giunzione del loop: scalino d'energia {step:.1f} dB")
    else:
        env = windowed_rms(mono, sr, 0.001, 1 / sr)
        thr = env.max() * 10 ** (-12 / 20)
        attack_ms = float(np.argmax(env >= thr) / sr * 1000.0)
        m["attack_ms"] = round(attack_ms, 2)
        tail = np.abs(x[-max(1, int(TAIL_WINDOW_S * sr)):]).max()
        m["tail_db"] = round(_db(float(tail)), 1)
        m["start_db"] = round(_db(float(np.abs(x[:1]).max())), 1)
        if attack_ms > ATTACK_MAX_MS:
            fails.append(f"attacco {attack_ms:.1f} ms > {ATTACK_MAX_MS}")
        if m["tail_db"] > TAIL_MAX_DB:
            fails.append(f"coda {m['tail_db']} dBFS > {TAIL_MAX_DB}")
        if m["start_db"] > START_MAX_DB:
            fails.append(f"primo campione a {m['start_db']} dBFS (clic d'attacco)")
        m.update(distortion_metrics(mono, sr))
        if m["crest_db"] < CREST_MIN_DB and event not in GRIT_EVENTS:
            fails.append(f"crest {m['crest_db']} dB < {CREST_MIN_DB}: picchi schiacciati (saturazione)")
        if m["near_limit_pct"] > NEAR_LIMIT_MAX_PCT:
            fails.append(f"{m['near_limit_pct']}% dei campioni sopra il ginocchio del limiter")
    return m, fails


def load_manifest(path: str = MANIFEST_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_audio(path: str) -> tuple[np.ndarray, int]:
    import soundfile as sf
    x, sr = sf.read(path, dtype="float64", always_2d=False)
    return x, sr


def analyze_file(path: str, entry: dict) -> tuple[dict, list[str]]:
    x, sr = read_audio(path)
    m, fails = analyze_signal(x, sr, entry["category"], entry.get("bpm"), entry.get("bars"),
                              entry.get("beats_per_bar", 4), entry.get("event"))
    if sr != 44100:
        fails.append(f"sample rate {sr}")
    want_ch = entry.get("channels")
    ch = 1 if x.ndim == 1 else x.shape[1]
    if want_ch and ch != want_ch:
        fails.append(f"{ch} canali invece di {want_ch}")
    if entry.get("samples") and len(x) != entry["samples"]:
        fails.append(f"{len(x)} campioni invece di {entry['samples']}")
    return m, fails


def analyze_all(manifest: dict | None = None, audio_dir: str = AUDIO_DIR):
    """Analizza ogni file del manifest: [(path relativo, metriche, falliti)]."""
    manifest = manifest or load_manifest(os.path.join(audio_dir, "manifest.json"))
    out = []
    for rel, entry in manifest["files"].items():
        path = os.path.join(audio_dir, rel)
        if not os.path.isfile(path):
            out.append((rel, {}, ["file mancante"]))
            continue
        m, fails = analyze_file(path, entry)
        out.append((rel, m, fails))
    return out


# ── PNG: forma d'onda e spettrogramma ──────────────────────

def _colormap(v: np.ndarray) -> np.ndarray:
    """0..1 -> RGB (nero, viola, magenta, arancio, giallo: stile synthwave)."""
    stops = np.array([[0, 0, 0], [40, 10, 80], [160, 20, 140], [250, 90, 60],
                      [255, 220, 90], [255, 255, 230]], dtype=np.float64)
    pos = np.linspace(0, 1, len(stops))
    v = np.clip(v, 0, 1)
    return np.stack([np.interp(v, pos, stops[:, c]) for c in range(3)], axis=-1).astype(np.uint8)


def render_png(x: np.ndarray, sr: int, path: str, title: str = "") -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    pygame.font.init()
    W, WAVE_H, SPEC_H, HEAD = 1000, 150, 320, 22
    mono = _mono(x)
    img = np.zeros((W, HEAD + WAVE_H + SPEC_H, 3), dtype=np.uint8)
    img[:, :] = (12, 10, 24)
    # forma d'onda: min/max per colonna, canali sovrapposti
    chans = [x[:, 0], x[:, 1]] if x.ndim == 2 else [x]
    colors = [(80, 220, 255), (255, 110, 200)]
    mid = HEAD + WAVE_H // 2
    edges = np.linspace(0, len(mono), W + 1).astype(int)
    for ci, ch in enumerate(chans):
        for col in range(W):
            seg = ch[edges[col]:max(edges[col] + 1, edges[col + 1])]
            lo, hi = seg.min(), seg.max()
            y0 = int(mid - hi * (WAVE_H / 2 - 4))
            y1 = int(mid - lo * (WAVE_H / 2 - 4))
            c = colors[ci]
            if ci == 1:
                img[col, y0:y1 + 1] = (np.array(img[col, y0:y1 + 1], dtype=np.int32)
                                       + np.array(c)) // 2
            else:
                img[col, y0:y1 + 1] = c
    # linee a -1 dBFS e a zero
    lim = 10 ** (-1 / 20)
    for yy in (int(mid - lim * (WAVE_H / 2 - 4)), int(mid + lim * (WAVE_H / 2 - 4))):
        img[:, yy] = (255, 60, 60)
    img[:, mid] = (60, 60, 90)
    # spettrogramma: STFT, asse delle frequenze logaritmico 30 Hz - 20 kHz
    nfft = 2048
    hop = max(1, len(mono) // W)
    pad = np.concatenate([np.zeros(nfft // 2), mono, np.zeros(nfft)])
    frames = np.lib.stride_tricks.sliding_window_view(pad, nfft)[::hop][:W]
    spec = np.abs(np.fft.rfft(frames * np.hanning(nfft), axis=1)) / (nfft / 4)
    sdb = 20 * np.log10(np.maximum(spec, 1e-9))
    freqs = np.fft.rfftfreq(nfft, 1 / sr)
    rows = np.geomspace(20000, 30, SPEC_H)
    grid = np.stack([np.interp(rows, freqs, s) for s in sdb])  # (cols, rows)
    cols_img = _colormap((grid + 90) / 90)
    ncol = min(W, cols_img.shape[0])
    img[:ncol, HEAD + WAVE_H:] = cols_img[:ncol]
    # tacche a 100 Hz, 1 kHz, 10 kHz
    for f in (100, 1000, 10000):
        r = int(np.argmin(np.abs(rows - f)))
        img[:8, HEAD + WAVE_H + r] = (255, 255, 255)
    surf = pygame.surfarray.make_surface(img)
    font = pygame.font.Font(None, 20)
    surf.blit(font.render(title, True, (230, 230, 240)), (6, 4))
    for f, lab in ((100, "100"), (1000, "1k"), (10000, "10k")):
        r = int(np.argmin(np.abs(rows - f)))
        surf.blit(font.render(lab, True, (255, 255, 255)), (10, HEAD + WAVE_H + r - 7))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    pygame.image.save(surf, path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", help="percorsi relativi ad assets/audio")
    ap.add_argument("--png", metavar="DIR", help="salva forma d'onda e spettrogramma in DIR")
    ap.add_argument("--json", metavar="PATH", help="scrive le metriche in JSON")
    args = ap.parse_args(argv)
    manifest = load_manifest()
    if args.files:
        manifest = dict(manifest, files={k: v for k, v in manifest["files"].items()
                                         if k in args.files or os.path.basename(k) in args.files})
    results = analyze_all(manifest)
    bad = 0
    report = {}
    for rel, m, fails in results:
        status = "OK  " if not fails else "FAIL"
        bad += bool(fails)
        extra = ""
        if "seam_ratio" in m:
            extra = f" seam {m['seam_ratio']:.2f} step {m['seam_step_db']:+.1f} dB"
        elif "attack_ms" in m:
            extra = (f" att {m['attack_ms']:.1f} ms coda {m['tail_db']} dB"
                     f" crest {m['crest_db']:.1f} dB")
        if m:
            print(f"{status} {rel:28s} picco {m['peak_db']:6.2f} rms {m['rms_db']:6.2f} "
                  f"st {m['short_term_db']:6.2f} centr {m['centroid_hz']:7.0f} Hz{extra}")
        else:
            print(f"{status} {rel}")
        for f in fails:
            print(f"     - {f}")
        report[rel] = {"metrics": m, "fails": fails}
        if args.png and m:
            x, sr = read_audio(os.path.join(AUDIO_DIR, rel))
            name = rel.replace("/", "_").rsplit(".", 1)[0] + ".png"
            render_png(x, sr, os.path.join(args.png, name), rel)
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
    print(f"{len(results) - bad}/{len(results)} file conformi")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
