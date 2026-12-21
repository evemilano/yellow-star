"""Genera gli asset audio del gioco e il loro manifest.

- assets/audio/sfx/*.wav: effetti mono, 16 bit, 44.1 kHz;
- assets/audio/music/*.ogg: musica stereo in loop (Vorbis, via soundfile);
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


def _short_term_db(x: np.ndarray) -> float:
    return 20 * np.log10(max(float(windowed_rms(x, SR, 0.05, 0.01).max()), 1e-12))


def finish_sfx(x: np.ndarray, category: str) -> np.ndarray:
    """Livello al target della categoria, soft-clip, limiter, coda e fade.

    Il livello si misura come loudness a breve termine (RMS massimo su 50 ms),
    cioe' come suona l'effetto nel momento in cui conta. Se a quel livello i
    picchi passerebbero il ginocchio del soft-clip, il target scende fino a
    `HEADROOM_TRADE_DB` dB: il transiente resta intero. Dopo il limiter la
    coda si taglia 20 ms dopo l'ultimo campione sopra -66 dBFS e si chiude con
    un fade: il file finisce in silenzio e senza code inutili.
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
    above = np.flatnonzero(np.abs(y) > db_to_lin(-66.0))
    end = min(len(y), (above[-1] if len(above) else 0) + samples(0.02))
    y = fade(y[:end], fade_out=0.02)
    y[0] = 0.0
    return y


def _wav_entry(name: str, category: str, pcm: np.ndarray, event: str) -> dict:
    x = pcm.astype(np.float64) / 32768.0
    return {
        "kind": "sfx",
        "category": category,
        "event": event,
        "seed": f"sfx/{name}",
        "channels": 1,
        "samples": int(len(pcm)),
        "duration_s": round(len(pcm) / SR, 4),
        "peak_dbfs": round(20 * np.log10(max(np.abs(x).max(), 1e-12)), 2),
        "rms_dbfs": round(20 * np.log10(max(np.sqrt(np.mean(x ** 2)), 1e-12)), 2),
        "pcm_sha256": pcm_hash(pcm),
    }


def build_sfx(only=None) -> dict[str, tuple[np.ndarray, dict]]:
    out = {}
    for name, (fn, category, event) in sfx_content.SFX.items():
        if only and name not in only and event not in only and name.rsplit("_", 1)[0] not in only:
            continue
        pcm = pcm16(finish_sfx(fn(), category))
        out[f"sfx/{name}.wav"] = (pcm, _wav_entry(name, category, pcm, event))
    return out


def build_music(only=None, stems_out: dict | None = None) -> dict[str, tuple[np.ndarray, dict]]:
    out = {}
    stem_cache = {}
    for name, (score_fn, exclude, group) in music_content.TRACKS.items():
        if only and name not in only:
            continue
        score = score_fn()
        errors, warnings = lint(score)
        for w in warnings:
            print(f"  avviso lint {name}: {w}")
        if errors:
            raise SystemExit(f"lint di {name} fallito:\n  " + "\n  ".join(errors))
        key = score_fn.__name__
        if key not in stem_cache:
            t0 = time.time()
            stem_cache[key] = render_stems(score, cycles=2)
            print(f"  stem di {score.name}: {time.time() - t0:.1f} s")
        mix, cycle_stems = render_loop(score, exclude=exclude, rms_db=LEVEL_TARGETS["music"][1],
                                       ceiling_db=CEILING_DB, stems=stem_cache[key])
        if stems_out is not None:
            for k, v in cycle_stems.items():
                stems_out[f"{score.name}_{k}"] = v
        pcm = pcm16(mix)
        x = pcm.astype(np.float64) / 32768.0
        out[f"music/{name}.ogg"] = (pcm, {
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
            "peak_dbfs": round(20 * np.log10(max(np.abs(x).max(), 1e-12)), 2),
            "rms_dbfs": round(20 * np.log10(max(np.sqrt(np.mean(x ** 2)), 1e-12)), 2),
            "pcm_sha256": pcm_hash(pcm),
        })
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


def check(built: dict, manifest: dict) -> list[str]:
    import soundfile as sf
    problems = []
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
    args = ap.parse_args(argv)
    only = set(args.only) if args.only else None
    t0 = time.time()
    stems = {} if args.stems else None
    built = build_sfx(only)
    built.update(build_music(only, stems))
    manifest = load_manifest()
    if args.check:
        problems = check(built, manifest)
        for p in problems:
            print("FAIL", p)
        print(f"{len(built) - len({p.split(':')[0] for p in problems})}/{len(built)} file "
              f"identici al manifest ({time.time() - t0:.1f} s)")
        return 1 if problems else 0
    for rel, (pcm, entry) in built.items():
        write_file(rel, pcm)
        manifest["files"][rel] = entry
        print(f"  {rel:26s} {entry['duration_s']:7.3f} s  picco {entry['peak_dbfs']:6.2f}  "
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
