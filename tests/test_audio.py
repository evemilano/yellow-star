"""Pipeline audio: file conformi all'analisi, manifest coerente, AudioManager.

Il mixer gira col driver SDL dummy (conftest): i canali esistono e i Sound
si caricano, ma non esce niente. Il tempo dell'AudioManager e' un orologio
finto, quindi limiti di voce, intervalli e ducking sono deterministici.
"""

import os
import random

import pytest

from src import audio
from tools.audio import analyze

AUDIO_DIR = analyze.AUDIO_DIR
SHOT_TIERS = [f"shoot_t{k}" for k in range(1, 7)]
EXPLOSIONS = ["explosion", "explosion_s", "explosion_m", "explosion_l"]
S3_SFX = {"ui_move", "ui_accept", "ui_back", "ui_error", "pause_in", "pause_out", "name_key",
          "score_tick", "ally_shoot", "ally_missile", "missile_hit", "enemy_shoot", "enemy_hit",
          "asteroid_break", "player_death", "low_life_alarm", "shield_recharge", "extra_life",
          "pickup_engine", "pickup_weapon", "pickup_shield", "pickup_bomb", "pickup_missile",
          "telegraph", "boss_hit", "boss_phase", "boss_death", "ally_down"}
STINGER_EVENTS = {"game_over", "boss_warning", "stage_clear", "victory", "new_record"}
EXPECTED_EVENTS = {"shoot", "explosion", "powerup", "player_hit", "missile", "bomb",
                   "shield_hit", "shield_break", "level_up",
                   *SHOT_TIERS, "explosion_s", "explosion_m", "explosion_l",
                   *S3_SFX, *STINGER_EVENTS}
STAGE_TRACKS = ("stage_a", "stage_b", "stage_c", "stage_d")
GAME_TRACKS = (*STAGE_TRACKS, "boss", "boss_final")
MAX_ASSETS_BYTES = 12_000_000
# peggiori casi di demos.render_stress_s3 sui seed 2000-2059 (brano, suono grande,
# seed), dopo la revisione S3 della colonna sonora: -1.45 dBFS con la morte del
# giocatore sopra boss, -1.6/-1.8 sopra stage_d e boss_final, -3.4/-3.9 col
# cambio di fase
S3_STRESS_WORST = [("boss", "player_death", 2025), ("stage_d", "player_death", 2025),
                   ("boss_final", "player_death", 2025), ("boss_final", "boss_phase", 2028),
                   ("stage_d", "boss_phase", 2015)]
EXPL_BOMB_MIN_DISTANCE_DB = 8.0   # le vecchie esplosioni stavano a 5.8-7.4 dalla bomba


@pytest.fixture(scope="module")
def manifest():
    return analyze.load_manifest()


# ── file e manifest ──

def test_analyze_all_green(manifest):
    results = analyze.analyze_all(manifest)
    failed = {rel: fails for rel, _, fails in results if fails}
    assert not failed, failed


def test_manifest_covers_all_events(manifest):
    files = manifest["files"]
    events = {e["event"] for e in files.values() if e["kind"] != "music"}
    assert EXPECTED_EVENTS <= events
    assert {e["event"] for e in files.values() if e["kind"] == "stinger"} == STINGER_EVENTS
    variants = lambda ev: [r for r, e in files.items() if e["event"] == ev]  # noqa: E731
    assert len(variants("shoot")) == 3
    assert len(variants("explosion")) == 3
    for ev in SHOT_TIERS:
        assert sorted(variants(ev)) == [f"sfx/{ev}_a.wav", f"sfx/{ev}_b.wav"]
    for size in "sml":
        assert variants(f"explosion_{size}") == [f"sfx/explosion_{size}.wav"]
    music = {e["event"]: e for e in files.values() if e["kind"] == "music"}
    assert {"title", "menu", *GAME_TRACKS} <= set(music)
    assert music["title"]["group"] == music["menu"]["group"]
    assert music["title"]["samples"] == music["menu"]["samples"]
    assert "drums" in music["menu"]["excluded_stems"]


def test_manifest_matches_files(manifest):
    import soundfile as sf
    from tools.audio.synth.core import pcm_hash
    listed = set()
    for rel, entry in manifest["files"].items():
        path = os.path.join(AUDIO_DIR, rel)
        assert os.path.isfile(path), rel
        listed.add(os.path.normcase(os.path.abspath(path)))
        info = sf.info(path)
        assert info.samplerate == manifest["sample_rate"] == 44100
        assert info.channels == entry["channels"]
        assert info.frames == entry["samples"], rel
        assert abs(entry["duration_s"] - entry["samples"] / 44100) < 1e-3
        for key in ("seed", "peak_dbfs", "rms_dbfs", "pcm_sha256", "category", "event"):
            assert key in entry, (rel, key)
        if rel.endswith(".wav"):
            assert entry["kind"] == "sfx" and entry["channels"] == 1
            assert info.subtype == "PCM_16"
            pcm, _ = sf.read(path, dtype="int16")
            assert pcm_hash(pcm) == entry["pcm_sha256"], rel
        elif entry["kind"] == "stinger":
            assert rel.startswith("stingers/") and rel.endswith(".ogg")
            assert entry["channels"] == 2
            assert abs(entry["duration_s"] - entry["nominal_s"]) < 0.01, rel
        else:
            assert rel.endswith(".ogg") and entry["kind"] == "music" and entry["channels"] == 2
            beats = entry["bars"] * entry["beats_per_bar"]
            assert entry["samples"] == round(beats * 60.0 / entry["bpm"] * 44100)
    # nessun file audio orfano e dimensione totale contenuta
    total = 0
    for dirpath, _, names in os.walk(AUDIO_DIR):
        for name in names:
            path = os.path.join(dirpath, name)
            total += os.path.getsize(path)
            if name.endswith((".wav", ".ogg")):
                assert os.path.normcase(os.path.abspath(path)) in listed, path
    assert total < MAX_ASSETS_BYTES


def test_sfx_synthesis_is_deterministic(manifest):
    from tools.audio import build_audio
    built = build_audio.build_sfx({"shoot", "shield_hit", "explosion_2", "shoot_t6", "explosion_l",
                                   "bomb"})
    assert built
    for rel, (_, entry) in built.items():
        assert entry["pcm_sha256"] == manifest["files"][rel]["pcm_sha256"], rel


def test_title_score_lints_clean():
    from tools.audio.content.music import title_score
    from tools.audio.synth.score import lint
    errors, _ = lint(title_score())
    assert errors == []


# ── S3: colonna sonora ──

def _score(name):
    from tools.audio.content.music import TRACKS
    return TRACKS[name][0]()


@pytest.mark.parametrize("name", GAME_TRACKS)
def test_soundtrack_scores_lint_clean(name):
    from tools.audio.synth.score import lint
    errors, warnings = lint(_score(name))
    assert errors == []
    assert warnings == []


def test_soundtrack_tempi_and_lengths(manifest):
    """BPM richiesti (110 e 118 arrotondati alla griglia a campioni interi),
    32 battute per gli stage, un gruppo di sincronia per brano."""
    files = manifest["files"]
    want = {"stage_a": 110.25, "stage_b": 108.0, "stage_c": 118.125, "stage_d": 126.0,
            "boss": 140.0, "boss_final": 140.0}
    for name, bpm in want.items():
        e = files[f"music/{name}.ogg"]
        assert e["bpm"] == bpm, name
        assert e["group"] == name
        if name in STAGE_TRACKS:
            assert e["bars"] == 32
    assert files["music/boss.ogg"]["key"] == "D harmonic_minor"
    assert files["music/boss_final.ogg"]["key"] == "E harmonic_minor"   # un tono sopra


def _first_lead_notes(score, k=3):
    from tools.audio.synth.score import resolve_note
    lead = next(t for t in score.tracks if t.name == "lead")
    for b, pname in enumerate(lead.bars):
        if pname:
            evs = sorted(score.patterns[pname], key=lambda e: e[0])[:k]
            return [resolve_note(e[2], score.progression[b], lead.octave) for e in evs]


@pytest.mark.parametrize("name", GAME_TRACKS)
def test_leitmotiv_in_every_track(name):
    """Ogni brano apre il lead con la testa del tema: arpeggio di triade minore
    ascendente (La-Do-Mi nel title, trasposto e riarmonizzato negli altri)."""
    from tools.audio.content.music import title_score
    head = _first_lead_notes(title_score())
    notes = _first_lead_notes(_score(name))
    assert [b - a for a, b in zip(notes, notes[1:])] == [b - a for a, b in zip(head, head[1:])]


@pytest.mark.parametrize("name", STAGE_TRACKS)
def test_stage_form_has_sections_build_and_drop(name):
    """Intro senza lead, A col tema, B con un'idea nuova, build con riser
    sulle battute 23-24, drop con piatto e boom sulla 25."""
    s = _score(name)
    tr = {t.name: t for t in s.tracks}
    lead = tr["lead"].bars
    assert lead[:4] == [None] * 4
    assert not set(lead[4:12]) & set(lead[12:20])          # B diverso da A
    assert tr["riser"].bars[22] is not None
    assert all(b is None for i, b in enumerate(tr["riser"].bars) if i != 22)
    drop = s.patterns[tr["drums"].bars[24]]
    assert drop["C"][0] in "xX" and drop["B"][0] in "xX"
    assert "sweep" in tr["pad"].params


def test_boss_final_is_boss_a_tone_up_with_extra_layer():
    from tools.audio.synth.core import note_to_midi
    boss, final = _score("boss"), _score("boss_final")
    lead_b = next(t for t in boss.tracks if t.name == "lead")
    r5b = boss.patterns[lead_b.bars[4]]
    r5f = final.patterns[lead_b.bars[4]]
    assert [note_to_midi(e[2]) + 2 for e in r5b] == [note_to_midi(e[2]) for e in r5f]
    assert len(final.tracks) > len(boss.tracks)


def test_stingers(manifest):
    files = manifest["files"]
    want = {"boss_warning": 3.0, "stage_clear": 4.0, "victory": 12.0, "new_record": 2.0}
    for name, dur in want.items():
        assert files[f"stingers/{name}.ogg"]["duration_s"] == pytest.approx(dur, abs=0.01)
    assert files["stingers/game_over.ogg"]["duration_s"] < 4.6       # accorciato
    assert "sfx/game_over.wav" not in files
    assert audio.STINGERS == STINGER_EVENTS
    for ev in STINGER_EVENTS:
        assert audio.SOUND_DEFS[ev].duck_db < 0, ev


# ── S3: effetti ──

def test_sound_defs_cover_every_event(manifest):
    events = {e["event"] for e in manifest["files"].values() if e["kind"] != "music"}
    assert events <= set(audio.SOUND_DEFS)


def test_frequent_sounds_are_quiet_and_short(manifest):
    """Gerarchia: spari nemici e alleati sotto lo sparo del giocatore, colpi
    non letali sotto le esplosioni, tick e tasti brevi e bassi."""
    t1 = _effective_lufs(manifest, "shoot_t1")
    weakest_expl = min(min(_variant_lufs(manifest, ev)) for ev in EXPLOSIONS)
    assert _effective_lufs(manifest, "enemy_shoot") <= t1 - 3.0
    assert _effective_lufs(manifest, "ally_shoot") <= t1 - 3.0
    assert _effective_lufs(manifest, "enemy_hit") <= weakest_expl - 8.0
    assert (_effective_lufs(manifest, "enemy_hit") < _effective_lufs(manifest, "boss_hit")
            < weakest_expl)
    assert _effective_lufs(manifest, "score_tick") < _effective_lufs(manifest, "ui_accept") - 6
    assert _effective_lufs(manifest, "ui_move") < _effective_lufs(manifest, "ui_accept") - 3
    for ev in ("enemy_shoot", "ally_shoot", "enemy_hit", "score_tick", "name_key", "ui_move"):
        durs = [e["duration_s"] for e in manifest["files"].values() if e["event"] == ev]
        assert max(durs) <= 0.16, ev
        assert audio.SOUND_DEFS[ev].min_interval_ms > 0, ev


def test_event_durations(manifest):
    files = manifest["files"]
    assert 2.3 <= files["sfx/boss_death.wav"]["duration_s"] <= 2.7
    assert files["sfx/telegraph.wav"]["duration_s"] <= 0.6
    alarm = files["sfx/low_life_alarm.wav"]
    assert alarm["loop"] and alarm["duration_s"] == 1.6
    assert audio.SOUND_DEFS["low_life_alarm"].loop


def test_pickups_are_distinct(manifest):
    import itertools
    names = ["pickup_engine", "pickup_weapon", "pickup_shield", "pickup_bomb",
             "pickup_missile", "powerup"]
    x = {n: analyze.read_audio(os.path.join(AUDIO_DIR, f"sfx/{n}.wav"))[0] for n in names}
    for a, b in itertools.combinations(names, 2):
        assert analyze.spectral_distance(x[a], x[b], 44100) >= 10.0, (a, b)


def test_music_maps_point_to_real_tracks():
    am, _ = _manager()
    tracks = set(am.tracks())
    assert set(audio.MUSIC_BY_SCENE.values()) <= tracks
    assert set(audio.MUSIC_BY_BIOME.values()) == set(STAGE_TRACKS)
    for biome in ("Mountain", "Sea", "City", "Jungle", "Desert", "Arctic", "Space"):
        assert audio.music_for_biome(biome) in tracks
        assert audio.music_for_biome(biome + "Biome") == audio.music_for_biome(biome)
    assert audio.music_for_biome("Space") == "stage_d"


def _variant_lufs(manifest, event):
    """Loudness K-weighted di ogni variante, col volume di SOUND_DEFS."""
    import math
    out = []
    for rel, e in manifest["files"].items():
        if e.get("event") == event and e["kind"] == "sfx":
            x, sr = analyze.read_audio(os.path.join(AUDIO_DIR, rel))
            out.append(analyze.momentary_lufs(x, sr))
    assert out, event
    return [v + 20 * math.log10(audio.SOUND_DEFS[event].volume) for v in out]


def _effective_lufs(manifest, event):
    """Loudness K-weighted piu' alta tra le varianti, col volume di SOUND_DEFS."""
    return max(_variant_lufs(manifest, event))


def test_shoot_below_explosion(manifest):
    """Lo sparo (4 al secondo) resta sotto e piu' corto dell'esplosione."""
    shoot = _effective_lufs(manifest, "shoot")
    expl = _effective_lufs(manifest, "explosion")
    assert shoot <= expl - 6.0, (shoot, expl)
    files = manifest["files"]
    longest_shot = max(e["duration_s"] for e in files.values() if e.get("event") == "shoot")
    shortest_expl = min(e["duration_s"] for e in files.values() if e.get("event") == "explosion")
    assert longest_shot < shortest_expl / 3


def test_shot_tiers_below_explosions(manifest):
    """Anche il tier piu' forte (variante piu' forte) resta 6 LU sotto la
    variante piu' debole di ogni esplosione, e ogni sparo dura meno di 0.25 s."""
    weakest_expl = min(min(_variant_lufs(manifest, ev)) for ev in EXPLOSIONS)
    for ev in SHOT_TIERS + ["shoot"]:
        assert _effective_lufs(manifest, ev) <= weakest_expl - 6.0, ev
    for rel, e in manifest["files"].items():
        if e["event"].startswith("shoot"):
            assert e["duration_s"] < 0.25, rel


def test_shot_tiers_crescendo(manifest):
    """Dal t1 al t6 la loudness sale a gradini regolari; crescono bassi e bande occupate."""
    import numpy as np
    loud = [_effective_lufs(manifest, ev) for ev in SHOT_TIERS]
    # ogni gradino sale di almeno 0.4 LU (0.17 tra t1 e t2 non si sentiva)
    assert all(b >= a + 0.4 for a, b in zip(loud, loud[1:])), loud
    assert 2.5 <= loud[-1] - loud[0] <= 4.0, loud
    low, rich = [], []
    for ev in SHOT_TIERS:
        lo, ri = [], []
        for rel, e in manifest["files"].items():
            if e["event"] == ev:
                x, sr = analyze.read_audio(os.path.join(AUDIO_DIR, rel))
                prof = analyze.band_profile(x, sr)
                lo.append(float(np.sum(10 ** (prof[:9] / 10))))      # sotto ~250 Hz
                ri.append(int((prof >= prof.max() - 20).sum()))
        low.append(np.mean(lo))
        rich.append(np.mean(ri))
    assert all(b > a for a, b in zip(low[1:], low[2:])), low
    assert low[-1] > 0.3 and low[0] < 0.01, low
    assert rich[-1] >= rich[0] + 5, rich


def test_explosions_distinct_from_bomb(manifest):
    """Esplosione = colpo secco e corto, bomba = evento lungo: spettri e durate diversi."""
    bomb, sr = analyze.read_audio(os.path.join(AUDIO_DIR, "sfx/bomb.wav"))
    files = manifest["files"]
    for rel, e in files.items():
        if e["event"] in EXPLOSIONS:
            x, _ = analyze.read_audio(os.path.join(AUDIO_DIR, rel))
            d = analyze.spectral_distance(x, bomb, sr)
            assert d >= EXPL_BOMB_MIN_DISTANCE_DB, (rel, d)
            assert e["duration_s"] <= 1.0, rel
    assert 1.1 <= files["sfx/bomb.wav"]["duration_s"] <= 1.8
    sizes = [files[f"sfx/explosion_{s}.wav"]["duration_s"] for s in "sml"]
    assert sizes == sorted(sizes)


def _decaying_noise(seed=1, seconds=0.6):
    import numpy as np
    from tools.audio.synth.filters import lowpass
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * 44100)) / 44100
    x = lowpass(rng.standard_normal(len(t)), 3000.0) * np.exp(-t / 0.1)
    x[0] = 0.0
    return x, t


def test_distortion_metrics_flag_saturation():
    """Crest e campioni al limite separano un colpo pulito da uno saturato."""
    import numpy as np
    from tools.audio.build_audio import finish_sfx
    x, t = _decaying_noise()
    clean = finish_sfx(x, "sfx")
    m, fails = analyze.analyze_signal(clean, 44100, "sfx")
    assert not fails, fails
    assert m["crest_db"] >= 9.0
    # tanh x4 sul segnale gia' a livello: picchi schiacciati come nelle vecchie esplosioni
    driven = finish_sfx(np.tanh(4.0 * x / np.abs(x).max()), "sfx")
    md, fd = analyze.analyze_signal(driven, 44100, "sfx")
    assert md["crest_db"] < analyze.CREST_MIN_DB
    assert md["flat_pct"] > m["flat_pct"] * 2
    assert any("crest" in f for f in fd)
    # limiter che cavalca: segnale gia' a fondo scala per lunghi tratti
    sq = np.sign(np.sin(2 * np.pi * 220.0 * t)) * np.exp(-t / 0.3) * 0.9
    sq[0] = 0.0
    ms, fs = analyze.analyze_signal(sq, 44100, "sfx")
    assert ms["near_limit_pct"] > analyze.NEAR_LIMIT_MAX_PCT
    assert any("ginocchio" in f for f in fs)
    # la grana voluta (bitcrush del colpo subito) e' esentata solo dal crest
    _, fg = analyze.analyze_signal(driven, 44100, "sfx", event="player_hit")
    assert not any("crest" in f for f in fg)


def test_finish_sfx_keeps_transients_whole():
    """Un transiente oltre il ginocchio non viene schiacciato: si rinuncia a livello."""
    import numpy as np
    from tools.audio.build_audio import HEADROOM_TRADE_DB, SOFT_CLIP_KNEE, finish_sfx
    x, t = _decaying_noise(seed=2)
    x[1:40] += np.hanning(39) * 40 * np.abs(x).max()          # schiocco di 1 ms
    y = finish_sfx(x, "sfx")
    _, target, tol = analyze.LEVEL_TARGETS["sfx"]
    st = analyze._db(float(analyze.windowed_rms(y, 44100, 0.05, 0.01).max()))
    assert target - HEADROOM_TRADE_DB - 0.2 <= st <= target + 0.2
    assert abs(st - target) <= tol
    knee = 10 ** (-1.5 / 20) * SOFT_CLIP_KNEE
    assert np.abs(y).max() <= 10 ** (-1.5 / 20) + 1e-9
    assert (np.abs(y) > knee).sum() < 40


def test_title_theme_is_a_period():
    """Domanda e risposta: la frase 1-4 chiude sospesa, la 5-8 sulla tonica."""
    from tools.audio.content.music import THEME_HOOK, title_score
    from tools.audio.synth.score import resolve_note
    s = title_score()
    lead = next(t for t in s.tracks if t.name == "lead")

    def last_note(bar):
        ev = max(s.patterns[lead.bars[bar]], key=lambda e: e[0])
        return resolve_note(ev[2], s.progression[bar], lead.octave) % 12

    assert [s.patterns[lead.bars[b]] for b in range(4)] == THEME_HOOK
    assert lead.bars[4:6] == lead.bars[0:2]          # il conseguente riparte dal tema
    assert s.progression[3] == "G" and last_note(3) == 7      # antecedente: sul Sol
    assert s.progression[7] == "Am" and last_note(7) == 9     # conseguente: sul La


def test_lint_catches_errors():
    from tools.audio.content.music import title_score
    from tools.audio.synth.score import lint
    s = title_score()
    s.patterns["hook1"] = [(0, 4, "A#4"), (2, 4, "C5"), (14, 4, "E5")]
    errors, _ = lint(s)
    text = "\n".join(errors)
    assert "fuori dalla scala" in text
    assert "sovrappone" in text
    assert "fuori dalla battuta" in text


# ── AudioManager ──

class FakeClock:
    def __init__(self):
        self.t = 1000

    def __call__(self):
        return self.t


def _manager(**kw):
    clock = FakeClock()
    am = audio.AudioManager(clock=clock, seed=7, **kw)
    return am, clock


def test_manager_loads_everything():
    am, _ = _manager()
    assert am.available  # driver dummy: il mixer si apre
    assert EXPECTED_EVENTS <= set(am.events())
    assert {"title", "menu"} <= set(am.tracks())
    import pygame
    assert pygame.mixer.get_init() == (44100, -16, 2)
    assert pygame.mixer.get_num_channels() == audio.NUM_CHANNELS


@pytest.mark.parametrize("enabled", [True, False])
def test_burst_of_200_events_respects_voice_limits(enabled):
    am, clock = _manager(enabled=enabled)
    am.play_music("title", fade_ms=0)
    rnd = random.Random(3)
    events = sorted(e for e in EXPECTED_EVENTS - STINGER_EVENTS
                    if not audio.SOUND_DEFS[e].loop)
    weights = [12 if e == "shoot" else 6 if e == "explosion" else 1 for e in events]
    for _ in range(200):
        ev = rnd.choices(events, weights)[0]
        am.play(ev, x=rnd.uniform(0, am.screen_width))
        # tutte le voci su canali distinti, fuori dai deck musicali
        chans = [v.channel for v in am._voices]
        assert len(chans) == len(set(chans))
        assert not set(chans) & set(audio.MUSIC_DECKS)
        assert len(chans) <= audio.NUM_CHANNELS - len(audio.MUSIC_DECKS)
        for e in events:
            assert am.active(e) <= audio.SOUND_DEFS[e].max_instances, e
        clock.t += rnd.choice((0, 0, 5, 10, 16, 33))
        am.update()
    st = am.stats
    assert st["played"] > 50
    assert st["played"] + st["throttled"] + st["dropped"] == 200
    # niente doppio avvio dello stesso suono entro l'intervallo minimo
    assert st["throttled"] > 0
    # la musica e' sopravvissuta alla raffica
    assert am.music_track == "title"
    assert am.deck_gains()["title"] == pytest.approx(1.0)


def test_priority_voice_in_pool_is_not_stolen(monkeypatch):
    """Un effetto prioritario finito nel pool generico non lo ruba la raffica."""
    monkeypatch.setattr(audio.SOUND_DEFS["explosion"], "max_instances", 40)
    monkeypatch.setattr(audio.SOUND_DEFS["explosion"], "min_interval_ms", 0)
    am, clock = _manager()
    for ev in ("bomb", "player_hit", "level_up", "shield_break"):  # 4 su 3 riservati
        am.play(ev)
        clock.t += 1
    overflow = next(v for v in am._voices if v.channel >= audio.RESERVED)
    for _ in range(40):
        am.play("explosion")
        clock.t += 1
    assert overflow in am._voices
    assert am.active() == audio.NUM_CHANNELS - len(audio.MUSIC_DECKS) - 1  # niente stinger


def test_min_interval_and_variants():
    am, clock = _manager()
    assert am.play("shoot") is not None
    assert am.play("shoot") is None              # entro 45 ms
    clock.t += audio.SOUND_DEFS["shoot"].min_interval_ms
    assert am.play("shoot") is not None
    picks = []
    for _ in range(12):
        clock.t += 100
        am.play("explosion")
        picks.append(am._last_variant["explosion"])
    assert all(a != b for a, b in zip(picks, picks[1:]))  # mai la stessa due volte
    assert len(set(picks)) == 3


def test_burst_stacking_lowers_overlapping_voices():
    """Esplosioni ravvicinate entrano via via piu' basse e la musica fa spazio;
    il fuoco continuo (4-6 colpi al secondo) non viene attenuato."""
    am, clock = _manager()
    am.play_music("title", fade_ms=0)
    gains = []
    for ev in ("explosion_s", "explosion", "explosion_m", "explosion_s"):
        assert am.play(ev) is not None
        v = am._voices[-1]
        gains.append(v.base_l / audio.SOUND_DEFS[ev].volume)
        clock.t += 40
    assert gains == pytest.approx([audio.stack_gain(k) for k in range(4)])
    assert am._duck_target <= audio.BURST_DUCK["explosion"][1]
    am2, clock2 = _manager()
    for _ in range(12):
        am2.play("shoot_t6")
        v = am2._voices[-1]
        assert v.base_l == pytest.approx(audio.SOUND_DEFS["shoot_t6"].volume)
        clock2.t += 167
    assert am2.duck_db == 0.0


def test_burst_of_six_explosions_does_not_clip(tmp_path):
    """Raffiche di 6 esplosioni in 200 ms, anche col title sotto: la somma
    del mixer (simulata con l'AudioManager vero) resta sotto il fondo scala."""
    from tools.audio import demos
    for seed in (5, 10):
        info = demos.render_explosions(path=str(tmp_path / f"b{seed}.wav"), seed=seed)
        assert info["clipped"] == 0, info
        assert max(info["burst_peaks_db"]) < 0.0, info


def test_dense_mix_headroom():
    """Momento piu' denso (6 esplosioni in 40 ms, bomba, due navi al t6, title):
    il mixer di SDL non ha limiter, il picco resta sotto -1 dBFS. I seed sono
    i peggiori su 100 (demos.render_stress)."""
    from tools.audio import demos
    for seed in (1071, 1019, 1048):
        info = demos.render_stress(seed)
        assert info["clipped"] == 0, (seed, info)
        assert info["peak_db"] <= -1.0, (seed, info)


def test_ducking_recovers():
    am, clock = _manager()
    am.play_music("title", fade_ms=0)
    am.update()
    full = am._music_gain()
    am.play("bomb")
    hold = audio.SOUND_DEFS["bomb"].duck_hold_ms
    for _ in range(10):
        clock.t += 16
        am.update()
    assert am.duck_db < -6.0
    assert am._music_gain() < full * 0.5
    clock.t += hold
    for _ in range(200):                         # ~3.2 s: hold e rilascio
        clock.t += 16
        am.update()
    assert am.duck_db == 0.0
    assert am._music_gain() == pytest.approx(full)


def test_music_group_crossfade_stays_in_sync():
    am, clock = _manager()
    am.play_music("title", fade_ms=0)
    am.update()
    gains = am.deck_gains()
    assert gains == {"title": 1.0, "menu": 0.0}  # i due stem partono insieme
    am.play_music("menu", fade_ms=1000)
    clock.t += 500
    am.update()
    mid = am.deck_gains()
    assert 0.3 < mid["menu"] < 0.7 and 0.3 < mid["title"] < 0.7
    clock.t += 600
    am.update()
    assert am.deck_gains() == {"title": 0.0, "menu": 1.0}
    am.stop_music(fade_ms=400)
    clock.t += 500
    am.update()
    assert am.deck_gains() == {}


def test_pan_and_buses():
    l, r = audio.pan_gains(0.0)
    assert l == pytest.approx(1.0) and r == pytest.approx(1.0)
    l, r = audio.pan_gains(-1.0)
    assert l == pytest.approx(1.0) and r == pytest.approx(0.0, abs=1e-9)
    am, _ = _manager()
    am.set_volume("sfx", 0.5)
    am.set_volume("master", 2.0)                 # limitato a 1
    assert am.bus == {"master": 1.0, "music": 0.8, "sfx": 0.5}
    with pytest.raises(KeyError):
        am.set_volume("voice", 1.0)


def test_pause_freezes_voices():
    am, clock = _manager()
    am.play("bomb")
    clock.t += 500
    am.pause()
    assert am.play("shoot") is None
    clock.t += 10_000
    am.resume()
    assert am.active("bomb") == 1                # la pausa non consuma la voce


def test_loop_sound_until_stopped():
    """L'allarme dell'ultima vita suona in loop finche' non lo si ferma, e
    una seconda richiesta non lo fa ripartire."""
    am, clock = _manager()
    ch = am.play("low_life_alarm")
    assert ch is not None
    clock.t += 3_000
    am.update()
    assert am.playing("low_life_alarm")
    assert am.play("low_life_alarm") is None
    am.pause()
    clock.t += 5_000
    am.resume()
    assert am.playing("low_life_alarm")
    assert am.stop("low_life_alarm") == 1
    assert not am.playing("low_life_alarm")


def test_alarm_stops_by_itself():
    """L'allarme non insiste: `loop_count + 1` giri, poi tace da solo (la
    pausa non consuma giri). Un loop con loop_count -1 resta senza fine."""
    rule = audio.SOUND_DEFS["low_life_alarm"]
    assert 2 <= rule.loop_count <= 6
    total_ms = round(1600 * (rule.loop_count + 1))
    am, clock = _manager()
    am.play("low_life_alarm")
    clock.t += total_ms - 100
    am.pause()
    clock.t += 10_000
    am.resume()
    am.update()
    assert am.playing("low_life_alarm")
    clock.t += 200
    am.update()
    assert not am.playing("low_life_alarm")
    assert am.play("low_life_alarm") is not None     # si puo' riarmare


def test_ui_sounds_play_while_paused():
    am, clock = _manager()
    am.pause()
    assert am.play("pause_in") is not None
    clock.t += 200
    assert am.play("ui_move") is not None
    assert am.play("explosion") is None           # il gioco resta muto
    am.resume()
    assert am.play("pause_out") is not None


def test_stingers_share_one_channel():
    am, clock = _manager()
    am.play_music("stage_a", fade_ms=0)
    assert am.play("boss_warning") == audio.STINGER_CHANNEL
    clock.t += 500
    assert am.play("stage_clear") == audio.STINGER_CHANNEL
    assert am.active("boss_warning") == 0
    assert am._duck_target <= audio.SOUND_DEFS["stage_clear"].duck_db


def test_dense_mix_headroom_s3():
    """Momento piu' denso coi suoni di S3 (spari nemici e alleati, colpi,
    telegraph, raffica con asteroide e missili, bomba, cambio di fase o morte,
    allarme in loop) sopra stage_d, boss e boss_final: picco sotto -1 dBFS. I seed
    sono i peggiori su 60 (demos.render_stress_s3)."""
    from tools.audio import demos
    for track, big, seed in S3_STRESS_WORST:
        info = demos.render_stress_s3(seed, track=track, big=big)
        assert info["clipped"] == 0, (track, big, seed, info)
        assert info["peak_db"] <= -1.0, (track, big, seed, info)


def test_null_backend_when_disabled():
    am, _ = _manager(enabled=False)
    assert not am.available
    assert am.play("shoot") is not None          # la logica gira lo stesso
    assert am.play_music("menu")
