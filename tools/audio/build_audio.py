"""Genera gli asset audio del gioco e il loro manifest.

- assets/audio/sfx/*.wav: effetti mono, 16 bit, 44.1 kHz;
- assets/audio/music/*.ogg: musica stereo in loop (Vorbis, via soundfile),
  resa in parallelo una partitura per processo (`--jobs`);
- assets/audio/stingers/*.ogg: stinger stereo non in loop;
- assets/audio/manifest.json: per ogni file seed, durata, BPM, battute,
  picco, RMS e hash sha256 del PCM int16 prima della codifica.

La sintesi e' deterministica: `--check` rigenera tutto in memoria e
confronta gli hash col manifest (e il PCM dei .wav su disco), senza
scrivere niente. `--stems` scrive anche gli stem dei brani in
build/audio_stems (non committati).

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/audio/build_audio.py [--only NOME ...] [--check] [--stems]
"""

import argparse
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.audio.analyze import LEVEL_TARGETS, windowed_rms  # noqa: E402
from tools.audio.content import music as music_content  # noqa: E402
from tools.audio.content import sfx as sfx_content  # noqa: E402
from tools.audio.content import stingers as stinger_content  # noqa: E402
from tools.audio.synth.core import (SR, db_to_lin, fade, pcm16, pcm_hash,  # noqa: E402
                                    samples)
from tools.audio.synth.filters import dc_block  # noqa: E402
from tools.audio.synth.fx import limiter, soft_clip  # noqa: E402
from tools.audio.synth.score import lint, render_loop, render_stems  # noqa: E402

AUDIO_DIR = os.path.join(ROOT, "assets", "audio")
MANIFEST_PATH = os.path.join(AUDIO_DIR, "manifest.json")
STEMS_DIR = os.path.join(ROOT, "build", "audio_stems")
MANIFEST_VERSION = 1
CEILING_DB = -1.5        # margine sotto il -1 dBFS dell'analisi (Vorbis sfora un po')
OGG_QUALITY = 0.55       # compression_level di soundfile (0 = qualita' massima)
SOFT_CLIP_KNEE = 0.85    # ginocchio del soft-clip degli effetti (frazione del ceiling)
HEADROOM_TRADE_DB = 2.5  # livello a cui un effetto puo' rinunciare per non saturare
STINGER_LEAD_S = 0.002   # silenzio in testa agli stinger (pre-eco di Vorbis)


def _short_term_db(x: np.ndarray) -> float:
    return 20 * np.log10(max(float(windowed_rms(x, SR, 0.05, 0.01).max()), 1e-12))


def finish_sfx(x: np.ndarray, category: str, loop_s: float | None = None) -> np.ndarray:
    """Livello al target della categoria, soft-clip, limiter, coda e fade.

    Il livello si misura come loudness a breve termine (RMS massimo su 50 ms),
    cioe' come suona l'effetto nel momento in cui conta. Se a quel livello i
    picchi passerebbero il ginocchio del soft-clip, il target scende fino a
    `HEADROOM_TRADE_DB` dB: il transiente resta intero. Dopo il limiter la
    coda si taglia 20 ms dopo l'ultimo campione sopra -66 dBFS e si chiude con
    un fade: il file finisce in silenzio e senza code inutili.

    Con `loop_s` (effetto in loop) la durata resta esattamente quella del
    giro: niente rifilatura, solo il fade finale sul silenzio gia' presente.
    """
    _, target, _ = LEVEL_TARGETS[category]
    x = dc_block(np.asarray(x, dtype=np.float64), 25.0)
    x = fade(x, fade_in=0.0003)
    ceil = db_to_lin(CEILING_DB)
    # transienti oltre il ginocchio del soft-clip: invece di schiacciarli si
    # rinuncia a un po' di livello (fino a HEADROOM_TRADE_DB, dentro la
    # tolleranza dell'analisi); il volume relativo lo danno i SOUND_DEFS
    st = _short_term_db(x)
    peak_db = 20 * np.log10(max(float(np.abs(x).max()), 1e-12))
    room = CEILING_DB + 20 * np.log10(SOFT_CLIP_KNEE) - peak_db + st
    target = max(target - HEADROOM_TRADE_DB, min(target, room))
    gain = db_to_lin(target - st)
    y = x
    for _ in range(6):
        y = limiter(soft_clip(x * gain / ceil, SOFT_CLIP_KNEE) * ceil, CEILING_DB)
        err = target - _short_term_db(y)
        if abs(err) < 0.1:
            break
        gain *= db_to_lin(err)
    if loop_s is not None:
        n = samples(loop_s)
        y = np.concatenate([y, np.zeros(max(0, n - len(y)))])[:n]
        y = fade(y, fade_out=0.005)
        y[0] = 0.0
        return y
    above = np.flatnonzero(np.abs(y) > db_to_lin(-66.0))
    end = min(len(y), (above[-1] if len(above) else 0) + samples(0.02))
    y = fade(y[:end], fade_out=0.02)
    y[0] = 0.0
    return y


def finish_stinger(x: np.ndarray) -> np.ndarray:
    """Stinger stereo: livello al target "stinger" sul mono, soft-clip, limiter.

    Stessa logica di `finish_sfx` (loudness a breve termine, rinuncia a un po'
    di livello invece di schiacciare i transienti) ma la durata resta quella
    data dal contenuto (il fade finale lo fa gia' lo stinger).
    """
    _, target, _ = LEVEL_TARGETS["stinger"]
    x = dc_block(np.asarray(x, dtype=np.float64), 25.0)
    # 2 ms di silenzio e un fade-in di 1.5 ms: il pre-eco di Vorbis non
    # arriva al primo campione (l'analisi lo vuole sotto -40 dBFS)
    x = np.concatenate([np.zeros((samples(STINGER_LEAD_S), 2)), x[:len(x) - samples(STINGER_LEAD_S)]])
    x = fade(x, fade_out=0.01)
    a = samples(STINGER_LEAD_S)
    x[a:a + samples(0.0015)] *= np.linspace(0.0, 1.0, samples(0.0015))[:, None]
    ceil = db_to_lin(CEILING_DB)

    def st_db(z):
        return _short_term_db(z.mean(axis=1))

    st = st_db(x)
    peak_db = 20 * np.log10(max(float(np.abs(x).max()), 1e-12))
    room = CEILING_DB + 20 * np.log10(SOFT_CLIP_KNEE) - peak_db + st
    target = max(target - HEADROOM_TRADE_DB, min(target, room))
    gain = db_to_lin(target - st)
    y = x
    for _ in range(6):
        y = limiter(soft_clip(x * gain / ceil, SOFT_CLIP_KNEE) * ceil, CEILING_DB)
        err = target - st_db(y)
        if abs(err) < 0.1:
            break
        gain *= db_to_lin(err)
    y[0] = 0.0
    return y


def _levels(pcm: np.ndarray) -> dict:
    x = pcm.astype(np.float64) / 32768.0
    return {
        "peak_dbfs": round(20 * np.log10(max(np.abs(x).max(), 1e-12)), 2),
        "rms_dbfs": round(20 * np.log10(max(np.sqrt(np.mean(x ** 2)), 1e-12)), 2),
        "pcm_sha256": pcm_hash(pcm),
    }


def _wav_entry(name: str, category: str, pcm: np.ndarray, event: str) -> dict:
    entry = {
        "kind": "sfx",
        "category": category,
        "event": event,
        "seed": f"sfx/{name}",
        "channels": 1,
        "samples": int(len(pcm)),
        "duration_s": round(len(pcm) / SR, 4),
    }
    if name in sfx_content.LOOP_SFX:
        entry["loop"] = True
    entry.update(_levels(pcm))
    return entry


def build_sfx(only=None) -> dict[str, tuple[np.ndarray, dict]]:
    out = {}
    for name, (fn, category, event) in sfx_content.SFX.items():
        if only and name not in only and event not in only and name.rsplit("_", 1)[0] not in only:
            continue
        pcm = pcm16(finish_sfx(fn(), category, sfx_content.LOOP_SFX.get(name)))
        out[f"sfx/{name}.wav"] = (pcm, _wav_entry(name, category, pcm, event))
    return out


def build_stingers(only=None) -> dict[str, tuple[np.ndarray, dict]]:
    """Stinger stereo non in loop (assets/audio/stingers/*.ogg)."""
    out = {}
    for name, (fn, nominal_s) in stinger_content.STINGERS.items():
        if only and name not in only:
            continue
        pcm = pcm16(finish_stinger(fn()))
        out[f"stingers/{name}.ogg"] = (pcm, {
            "kind": "stinger",
            "category": "stinger",
            "event": name,
            "seed": f"stinger/{name}",
            "channels": 2,
            "samples": int(len(pcm)),
            "duration_s": round(len(pcm) / SR, 4),
            "nominal_s": nominal_s,
            **_levels(pcm),
        })
    return out


def _render_score(job):
    """Lint, stem e mix in loop dei brani di una partitura (anche nel pool).

    `job` = (nome della funzione di partitura, [brani che la usano], stem?).
    Ritorna i PCM int16 e non gli stem dei due giri: passarli tra processi
    costerebbe centinaia di MB.
    """
    fn_name, names, want_stems = job
    score_fn = music_content.TRACKS[names[0]][0]
    score = score_fn()
    errors, warnings = lint(score)
    if errors:
        raise SystemExit(f"lint di {score.name} fallito:\n  " + "\n  ".join(errors))
    t0 = time.time()
    stems = render_stems(score, cycles=2)
    pcms, cycle = {}, {}
    for name in names:
        exclude = music_content.TRACKS[name][1]
        mix, cycle_stems = render_loop(score, exclude=exclude, rms_db=LEVEL_TARGETS["music"][1],
                                       ceiling_db=CEILING_DB, stems=stems)
        pcms[name] = pcm16(mix)
        if want_stems:
            cycle.update({f"{score.name}_{k}": v for k, v in cycle_stems.items()})
    return fn_name, warnings, pcms, cycle, time.time() - t0


def _music_entry(name, score, exclude, group, pcm) -> dict:
    return {
        "kind": "music",
        "category": "music",
        "event": name,
        "group": group,
        "seed": score.seed,
        "channels": 2,
        "samples": int(len(pcm)),
        "duration_s": round(len(pcm) / SR, 4),
        "bpm": score.bpm,
        "bars": score.bars,
        "beats_per_bar": score.beats_per_bar,
        "key": f"{score.key} {score.mode}",
        "excluded_stems": list(exclude),
        **_levels(pcm),
    }


def build_music(only=None, stems_out: dict | None = None,
                jobs: int | None = None) -> dict[str, tuple[np.ndarray, dict]]:
    """Brani in loop. Gli stem di partiture diverse si rendono in parallelo
    (`jobs` processi; la sintesi e' deterministica, il risultato non cambia)."""
    names = [n for n in music_content.TRACKS if not only or n in only]
    # una sola resa per partitura: title e menu condividono gli stem
    by_fn: dict[str, list] = {}
    for name in names:
        by_fn.setdefault(music_content.TRACKS[name][0].__name__, []).append(name)
    todo = [(fn, ns, stems_out is not None) for fn, ns in by_fn.items()]
    jobs = jobs if jobs is not None else max(1, min(len(todo), (os.cpu_count() or 2) - 1))
    if jobs > 1 and len(todo) > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            results = list(pool.map(_render_score, todo))
    else:
        results = [_render_score(j) for j in todo]
    pcms = {}
    for fn_name, warnings, track_pcms, cycle, dt in results:
        for w in warnings:
            print(f"  avviso lint {fn_name}: {w}")
        print(f"  {fn_name}: {dt:.1f} s")
        pcms.update(track_pcms)
        if stems_out is not None:
            stems_out.update(cycle)
    out = {}
    for name in names:
        score_fn, exclude, group = music_content.TRACKS[name]
        pcm = pcms[name]
        out[f"music/{name}.ogg"] = (pcm, _music_entry(name, score_fn(), exclude, group, pcm))
    return out


def write_file(rel: str, pcm: np.ndarray) -> None:
    import soundfile as sf
    path = os.path.join(AUDIO_DIR, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp" + os.path.splitext(path)[1]
    if rel.endswith(".wav"):
        sf.write(tmp, pcm, SR, subtype="PCM_16", format="WAV")
    else:
        # a blocchi: con una scrittura unica l'encoder Vorbis di libsndfile
        # va in stack overflow su Windows
        data = pcm.astype(np.float32) / 32768.0
        with sf.SoundFile(tmp, "w", SR, data.shape[1], format="OGG", subtype="VORBIS",
                          compression_level=OGG_QUALITY) as f:
            for s in range(0, len(data), 4096):
                f.write(data[s:s + 4096])
    os.replace(tmp, path)


def load_manifest() -> dict:
    if not os.path.isfile(MANIFEST_PATH):
        return {"version": MANIFEST_VERSION, "sample_rate": SR, "files": {}}
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_manifest(manifest: dict) -> None:
    tmp = MANIFEST_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=False)
        f.write("\n")
    os.replace(tmp, MANIFEST_PATH)


def check(built: dict, manifest: dict, full: bool = True) -> list[str]:
    import soundfile as sf
    problems = []
    if full:
        for rel in manifest["files"]:
            if rel not in built:
                problems.append(f"{rel}: nel manifest ma non piu' prodotto dagli script")
    for rel, (pcm, entry) in built.items():
        old = manifest["files"].get(rel)
        if old is None:
            problems.append(f"{rel}: assente dal manifest")
            continue
        if old.get("pcm_sha256") != entry["pcm_sha256"]:
            problems.append(f"{rel}: hash PCM diverso (sintesi cambiata o non deterministica)")
        path = os.path.join(AUDIO_DIR, rel)
        if not os.path.isfile(path):
            problems.append(f"{rel}: file mancante")
            continue
        info = sf.info(path)
        if info.frames != entry["samples"]:
            problems.append(f"{rel}: {info.frames} campioni su disco invece di {entry['samples']}")
        if rel.endswith(".wav"):
            disk, _ = sf.read(path, dtype="int16")
            if pcm_hash(disk) != entry["pcm_sha256"]:
                problems.append(f"{rel}: il PCM su disco non corrisponde")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Genera assets/audio e manifest.json")
    ap.add_argument("--only", nargs="*", help="solo questi effetti o brani (es. shoot title)")
    ap.add_argument("--check", action="store_true", help="rigenera e confronta, senza scrivere")
    ap.add_argument("--stems", action="store_true", help="scrive gli stem in build/audio_stems")
    ap.add_argument("--jobs", type=int, default=None,
                    help="processi per i brani (default: cpu-1, al massimo uno per brano)")
    args = ap.parse_args(argv)
    only = set(args.only) if args.only else None
    t0 = time.time()
    stems = {} if args.stems else None
    built = build_sfx(only)
    built.update(build_stingers(only))
    built.update(build_music(only, stems, jobs=args.jobs))
    manifest = load_manifest()
    if args.check:
        problems = check(built, manifest, full=only is None)
        for p in problems:
            print("FAIL", p)
        print(f"{len(built) - len({p.split(':')[0] for p in problems} & set(built))}/{len(built)} "
              f"file identici al manifest ({time.time() - t0:.1f} s)")
        return 1 if problems else 0
    if only is None:
        # build completa: via dal manifest (e dal disco) i file non piu' prodotti
        for rel in [r for r in manifest["files"] if r not in built]:
            path = os.path.join(AUDIO_DIR, rel)
            if os.path.isfile(path):
                os.remove(path)
            del manifest["files"][rel]
            print(f"  rimosso {rel}")
    for rel, (pcm, entry) in built.items():
        write_file(rel, pcm)
        manifest["files"][rel] = entry
        print(f"  {rel:30s} {entry['duration_s']:7.3f} s  picco {entry['peak_dbfs']:6.2f}  "
              f"rms {entry['rms_dbfs']:6.2f}")
    manifest["version"] = MANIFEST_VERSION
    manifest["sample_rate"] = SR
    manifest["generator"] = "tools/audio/build_audio.py"
    manifest["files"] = dict(sorted(manifest["files"].items()))
    save_manifest(manifest)
    if stems:
        import soundfile as sf
        os.makedirs(STEMS_DIR, exist_ok=True)
        for k, v in stems.items():
            peak = max(float(np.abs(v).max()), 1e-9)
            sf.write(os.path.join(STEMS_DIR, f"{k}.wav"), pcm16(v / peak * 0.89), SR,
                     subtype="PCM_16")
        print(f"  stem in {os.path.relpath(STEMS_DIR, ROOT)}")
    total = sum(os.path.getsize(os.path.join(AUDIO_DIR, r)) for r in manifest["files"]
                if os.path.isfile(os.path.join(AUDIO_DIR, r)))
    print(f"{len(built)} file in {time.time() - t0:.1f} s, assets/audio = {total / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
