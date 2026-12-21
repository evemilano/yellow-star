"""Tracce dimostrative per l'ascolto (cancello C2, secondo giro).

Le tracce sono suonate dal vero `src.audio.AudioManager` (varianti, limiti di
voce, attenuazione delle raffiche, ducking, bus) con un backend che registra
ogni `play`, `stop` e `set_volume` sui canali invece di suonare; poi il
registro si rende sommando i canali e saturando a int16 come fa SDL. Per ogni
traccia si riportano il picco della somma e i campioni tagliati: si vede
subito se una raffica satura.

- build/audio_demo_shots.wav: 2 s di fuoco continuo per tier (4 colpi al
  secondo) sopra il title a volume di gioco;
- build/audio_demo_explosions.wav: esplosioni singole (s, m, l, bomba), poi
  raffiche di 6 esplosioni sovrapposte in 200 ms, senza e con la musica.

Uso: venv/Scripts/python.exe tools/audio/demos.py   (lo chiama anche audition.py)
"""

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.audio import analyze  # noqa: E402

BUILD_DIR = os.path.join(ROOT, "build")
SR = 44100
FRAME_MS = 16            # AudioManager.update() a ~60 fps
SHOTS_PER_S = 4.0
TIER_SECONDS = 2.0


# ── backend che registra ───────────────────────────────────

class _Clock:
    def __init__(self):
        self.t = 0

    def __call__(self):
        return self.t


class _RecChannel:
    def __init__(self, index, log, clock):
        self.index = index
        self._log = log
        self._clock = clock

    def play(self, sound, loops=0):
        self._log.append((self._clock(), self.index, "play", sound, loops))

    def stop(self):
        self._log.append((self._clock(), self.index, "stop", None, None))

    def pause(self):
        pass

    def unpause(self):
        pass

    def set_volume(self, left, right=None):
        self._log.append((self._clock(), self.index, "vol", left,
                          left if right is None else right))


class RecordingBackend:
    """Backend dell'AudioManager che annota i comandi con l'ora del clock."""

    available = True

    def __init__(self, clock, num_channels):
        self.log = []
        self._channels = [_RecChannel(i, self.log, clock) for i in range(num_channels)]
        self.sounds: dict[str, np.ndarray] = {}

    def load(self, path):
        x, _ = analyze.read_audio(path)
        self.sounds[path] = x if x.ndim == 2 else np.stack([x, x], axis=1)
        return path

    def channel(self, index):
        return self._channels[index]

    def find_channel(self):
        return None

    def stop_all(self):
        pass

    def pause_all(self):
        pass

    def resume_all(self):
        pass


def _render_log(log, sounds, n: int) -> np.ndarray:
    """Somma dei canali: ogni canale suona un Sound alla volta, col volume a gradini."""
    out = np.zeros((n, 2))
    by_ch: dict[int, list] = {}
    for ev in log:
        by_ch.setdefault(ev[1], []).append(ev)
    for evs in by_ch.values():
        cur = None          # (sound, start sample, loops)
        gain = (1.0, 1.0)
        marks = []          # (campione, gain) dall'ultimo play
        segs = []

        def close(end):
            if cur is None:
                return
            snd, start, loops = cur
            length = end - start
            if loops != 0:
                reps = int(np.ceil(max(1, length) / len(snd)))
                src = np.tile(snd, (reps, 1))[:length]
            else:
                src = snd[:max(0, min(length, len(snd)))]
            g = np.ones((len(src), 2))
            for i, (pos, gl) in enumerate(marks):
                a = max(0, pos - start)
                b = (marks[i + 1][0] - start) if i + 1 < len(marks) else len(src)
                g[a:max(a, b)] = gl
            segs.append((start, src * g))

        for t, _, kind, a, b in evs:
            pos = int(round(t * SR / 1000))
            if kind == "play":
                close(pos)
                cur = (sounds[a], pos, b)
                marks = [(pos, gain)]
            elif kind == "stop":
                close(pos)
                cur = None
            else:
                gain = (a, b)
                if cur is not None:
                    marks.append((pos, gain))
        close(n)
        for start, x in segs:
            end = min(n, start + len(x))
            if start < n:
                out[start:end] += x[:end - start]
    return out


def simulate(actions, seconds: float, manifest_path: str | None = None):
    """Esegue `actions` [(ms, funzione(am))] sull'AudioManager e rende il mix stereo."""
    from src import audio
    clock = _Clock()
    backend = RecordingBackend(clock, audio.NUM_CHANNELS)
    am = audio.AudioManager(manifest_path=manifest_path, clock=clock, backend=backend, seed=11)
    actions = sorted(actions, key=lambda a: a[0])
    end_ms = int(seconds * 1000)
    i = 0
    for t in range(0, end_ms + 1):
        clock.t = t
        while i < len(actions) and actions[i][0] <= t:
            actions[i][1](am)
            i += 1
        if t % FRAME_MS == 0:
            am.update()
    n = int(seconds * SR)
    return _render_log(backend.log, backend.sounds, n), am


def _finish(buf: np.ndarray, path: str) -> dict:
    """Satura a int16 come SDL e scrive il WAV; ritorna picco e campioni tagliati."""
    import soundfile as sf
    peak = float(np.abs(buf).max())
    clipped = int((np.abs(buf) >= 1.0).sum())
    pcm = np.clip(np.round(buf * 32767.0), -32768, 32767).astype(np.int16)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, pcm, SR, subtype="PCM_16")
    return {"path": path, "peak_db": round(20 * np.log10(max(peak, 1e-12)), 2),
            "clipped": clipped, "seconds": round(len(buf) / SR, 2)}


def _peak_db(buf, t0: float, t1: float) -> float:
    seg = buf[int(t0 * SR):int(t1 * SR)]
    return round(20 * np.log10(max(float(np.abs(seg).max()), 1e-12)), 2)


# ── tracce ─────────────────────────────────────────────────

def render_shots(path: str | None = None) -> dict:
    """Fuoco continuo per ogni tier (t1..t6) sopra il title a volume di gioco."""
    gap = 0.5
    tiers = [f"shoot_t{k}" for k in range(1, 7)]
    actions = [(0, lambda am: am.play_music("title", fade_ms=0))]
    t0 = 0.25
    marks = []
    for ev in tiers:
        k = 0
        while k < TIER_SECONDS * SHOTS_PER_S:
            ms = int(round((t0 + k / SHOTS_PER_S) * 1000))
            actions.append((ms, lambda am, ev=ev: am.play(ev)))
            k += 1
        marks.append((ev, round(t0, 2)))
        t0 += TIER_SECONDS + gap
    buf, am = simulate(actions, t0 + 0.3)
    info = _finish(buf, path or os.path.join(BUILD_DIR, "audio_demo_shots.wav"))
    info["marks"] = marks
    info["tier_peaks_db"] = [_peak_db(buf, s, s + TIER_SECONDS) for _, s in marks]
    info["stats"] = dict(am.stats)
    return info


BURST_POOL = ("explosion_s", "explosion", "explosion", "explosion_s", "explosion_m",
              "explosion_l")


def render_explosions(path: str | None = None, seed: int = 5) -> dict:
    """Esplosioni singole, poi raffiche di 6 sovrapposte (senza e con musica)."""
    rnd = np.random.default_rng(seed)
    actions = []
    t = 0.2
    for ev in ("explosion_s", "explosion_m", "explosion_l", "bomb"):
        actions.append((int(t * 1000), lambda am, ev=ev: am.play(ev)))
        t += 1.0 if ev != "bomb" else 1.8
    bursts = []
    for with_music in (False, True, True):
        if with_music:
            actions.append((int((t - 0.5) * 1000), lambda am: am.play_music("title", fade_ms=0)))
        offs = np.sort(rnd.uniform(0.0, 0.2, len(BURST_POOL)))
        for off, ev in zip(offs, rnd.permutation(BURST_POOL)):
            x = float(rnd.uniform(40, 600))
            actions.append((int((t + off) * 1000), lambda am, ev=str(ev), x=x: am.play(ev, x=x)))
        bursts.append((round(t, 2), with_music))
        t += 1.6
        if with_music:
            actions.append((int((t - 0.25) * 1000), lambda am: am.stop_music(fade_ms=200)))
    buf, am = simulate(actions, t + 0.4)
    info = _finish(buf, path or os.path.join(BUILD_DIR, "audio_demo_explosions.wav"))
    info["bursts"] = bursts
    info["burst_peaks_db"] = [_peak_db(buf, s, s + 1.2) for s, _ in bursts]
    info["stats"] = dict(am.stats)
    return info


STRESS_POOL = ("explosion_s", "explosion_m", "explosion_l", "explosion", "explosion_s",
               "explosion_m")


def render_stress(seed: int, span_s: float = 0.04, path: str | None = None) -> dict:
    """Momento denso di gioco: 6 esplosioni in `span_s`, bomba, fuoco continuo
    di due navi al t6 (coop) e title sotto. Ritorna il picco del mix.

    Senza margine del mix (MIX_HEADROOM_DB) su 100 seed il picco arrivava a
    +1.7 dBFS; con il margine il peggiore dei seed 1000-1099 e' il 1071
    (-1.3 dBFS), poi 1019 (-2.2) e 1048 (-2.8).
    """
    rnd = np.random.default_rng(seed)
    actions = [(0, lambda am: am.play_music("title", fade_ms=0))]
    t = 1.0
    offs = np.sort(rnd.uniform(0.0, span_s, len(STRESS_POOL)))
    for off, ev in zip(offs, rnd.permutation(STRESS_POOL)):
        x = float(rnd.uniform(40, 600))
        actions.append((int((t + off) * 1000), lambda am, ev=str(ev), x=x: am.play(ev, x=x)))
    bt = t + float(rnd.uniform(-0.1, 0.15))
    actions.append((int(bt * 1000), lambda am: am.play("bomb")))
    for k in range(12):
        actions.append((int((0.5 + k / 6) * 1000), lambda am: am.play("shoot_t6", x=100)))
        actions.append((int((0.52 + k / 6) * 1000), lambda am: am.play("shoot_t6", x=120)))
    buf, am = simulate(actions, 3.0)
    peak = float(np.abs(buf).max())
    info = {"peak_db": round(20 * np.log10(max(peak, 1e-12)), 2),
            "clipped": int((np.abs(buf) >= 1.0).sum())}
    if path:
        info.update(_finish(buf, path))
    return info


S3_POOL = ("explosion_s", "explosion_m", "explosion_l", "asteroid_break", "explosion_s",
           "explosion_m")


def render_stress_s3(seed: int, track: str = "stage_d", big: str = "boss_phase",
                     path: str | None = None) -> dict:
    """Momento piu' denso con i suoni di S3, sopra un brano di gioco.

    In 3 s: fuoco continuo della nave al t6 e dell'alleata, raffica di spari
    nemici, colpi non letali e sul boss, telegraph, 6 esplosioni (asteroide
    compreso) in 40 ms con due impatti di missile, bomba, cambio di fase del
    boss, allarme dell'ultima vita in loop, sotto stage_d (il brano piu'
    denso) o boss. Ritorna il picco del mix.
    """
    rnd = np.random.default_rng(seed)
    actions = [(0, lambda am: am.play_music(track, fade_ms=0)),
               (200, lambda am: am.play("low_life_alarm"))]
    for k in range(16):
        actions.append((int((0.3 + k / 6) * 1000), lambda am: am.play("shoot_t6", x=100)))
        actions.append((int((0.35 + k / 5) * 1000), lambda am: am.play("ally_shoot", x=130)))
    for _ in range(14):
        ms = int(rnd.uniform(0.4, 2.6) * 1000)
        x = float(rnd.uniform(300, 640))
        actions.append((ms, lambda am, x=x: am.play("enemy_shoot", x=x)))
    for _ in range(8):
        ms = int(rnd.uniform(0.4, 2.6) * 1000)
        ev = str(rnd.choice(["enemy_hit", "boss_hit"]))
        actions.append((ms, lambda am, ev=ev: am.play(ev, x=500)))
    actions.append((int(rnd.uniform(0.5, 1.5) * 1000), lambda am: am.play("telegraph", x=560)))
    t = 1.2
    offs = np.sort(rnd.uniform(0.0, 0.04, len(S3_POOL)))
    for off, ev in zip(offs, rnd.permutation(S3_POOL)):
        x = float(rnd.uniform(40, 600))
        actions.append((int((t + off) * 1000), lambda am, ev=str(ev), x=x: am.play(ev, x=x)))
    for _ in range(2):
        ms = int((t + rnd.uniform(-0.02, 0.05)) * 1000)
        actions.append((ms, lambda am: am.play("missile_hit", x=400)))
    actions.append((int((t + rnd.uniform(-0.1, 0.15)) * 1000), lambda am: am.play("bomb")))
    actions.append((int((t + rnd.uniform(-0.2, 0.3)) * 1000), lambda am: am.play(big)))
    buf, am = simulate(actions, 3.0)
    peak = float(np.abs(buf).max())
    info = {"peak_db": round(20 * np.log10(max(peak, 1e-12)), 2),
            "clipped": int((np.abs(buf) >= 1.0).sum())}
    if path:
        info.update(_finish(buf, path))
    return info


def worst_seeds(fn, seeds, **kw) -> list[tuple[float, int]]:
    """Picchi del mix su piu' seed, dal peggiore."""
    return sorted(((fn(s, **kw)["peak_db"], s) for s in seeds), reverse=True)


def main() -> int:
    for info in (render_shots(), render_explosions()):
        extra = info.get("burst_peaks_db") or info.get("tier_peaks_db")
        print(f"{os.path.relpath(info['path'], ROOT)}: {info['seconds']} s, picco "
              f"{info['peak_db']} dBFS, {info['clipped']} campioni tagliati, parti {extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
