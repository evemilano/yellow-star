"""Pagina di ascolto per il cancello C2: build/audio_preview.html.

Un player <audio> per ogni file di assets/audio (percorsi relativi, funziona
da file://), le metriche di `analyze.py` con l'esito dei controlli, lo
spettrogramma di ogni file e tre prove d'ascolto:
- raffica: le varianti di shoot/explosion suonate a caso come nel gioco;
- giunzione: salta agli ultimi 4 s del loop per sentire il passaggio
  fine -> inizio;
- title/menu a tempo: i due brani partono insieme e un cursore dissolve
  dall'uno all'altro, come fara' l'AudioManager.

In cima, la sezione "C2 round 2" (correzioni dopo il primo ascolto):
esplosioni e bomba vecchie (estratte con git show dal commit del primo giro
in build/c2_old) contro nuove, le taglie s/m/l, i 6 tier di sparo in
sequenza e le tracce dimostrative di `demos.py` (fuoco continuo per tier e
raffiche di esplosioni sovrapposte, col picco della somma).

Uso: venv/Scripts/python.exe tools/audio/audition.py   (poi aprire il file)
"""

import html
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.audio import analyze  # noqa: E402

BUILD_DIR = os.path.join(ROOT, "build")
OUT_PATH = os.path.join(BUILD_DIR, "audio_preview.html")
PNG_DIR = os.path.join(BUILD_DIR, "audio_analysis")

OLD_COMMIT = "5e2d8cf"          # audio ascoltato al primo giro di C2
OLD_DIR = os.path.join(BUILD_DIR, "c2_old")
OLD_FILES = ("explosion_1", "explosion_2", "explosion_3", "bomb", "shoot_1")

DESCRIPTIONS = {
    "shoot": "Legacy name: alias of the tier 1 shot (3 variants).",
    "shoot_t1": "Tier 1 (weapon level 0-1): thin laser, narrow pulse with a falling pitch.",
    "shoot_t2": "Tier 2 (level 2-3): double laser a fifth apart, small sub click.",
    "shoot_t3": "Tier 3 (level 4-5): adds a detuned saw body under the laser.",
    "shoot_t4": "Tier 4 (level 6-7): plasma, FM ring and a firmer sub.",
    "shoot_t5": "Tier 5 (level 8-9): heavy blaster, five-voice saw body and a crack.",
    "shoot_t6": "Tier 6 (level 10) STAR: rising major-triad sparkle over the heaviest body.",
    "explosion": "Legacy name: medium explosion, 3 variants.",
    "explosion_s": "Small explosion (enemy): dry crack, mid body, short debris.",
    "explosion_m": "Medium explosion (elite, asteroid): crack, 150-800 Hz body, punch, debris grains.",
    "explosion_l": "Large explosion (Bulwark, boss): double blast, longer debris. Light music duck.",
    "powerup": "A major arpeggio on a pulse wave with a sparkle and ping-pong echo.",
    "player_hit": "Collapsing saw cluster, noise burst and bit-crushed grain. Ducks the music.",
    "missile": "Ignition click, rising jet noise and a saw motor.",
    "bomb": "Rare cinematic event: charge zap and rising whoosh, then crack, long sub drop "
            "and a slow shockwave sweep. Ducks the music hard.",
    "shield_hit": "Inharmonic FM bell, bright and short.",
    "shield_break": "Scattered glass shards over a falling tone.",
    "level_up": "Supersaw A major arpeggio opening into a held chord.",
    "game_over": "Stinger: impact, then the title theme head inverted (E-D-C to A) over F to Am.",
    "title": "Title theme, 100 BPM, A minor, 16 bars loop. Main hook in bars 1-4, "
             "reused by the other tracks.",
    "menu": "Same arrangement without drums (stem mix): crossfades with the title in sync.",
}

CSS = """
:root { --bg:#0f0b1d; --card:#1a1430; --ink:#ece8ff; --dim:#a39cc4; --ok:#5fe3a1;
        --bad:#ff6b8b; --accent:#ff4fd8; --accent2:#40e0ff; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
       font:15px/1.45 system-ui, Segoe UI, sans-serif; }
main { max-width:1080px; margin:0 auto; padding:24px 16px 64px; }
h1 { margin:0 0 4px; font-size:26px; letter-spacing:.5px;
     background:linear-gradient(90deg,var(--accent),var(--accent2));
     -webkit-background-clip:text; background-clip:text; color:transparent; }
h2 { margin:32px 0 12px; font-size:18px; color:var(--accent2); }
p.lead { color:var(--dim); margin:0 0 16px; }
.summary { display:flex; gap:12px; flex-wrap:wrap; margin:12px 0 4px; }
.pill { background:var(--card); border-radius:999px; padding:4px 12px; color:var(--dim); }
.pill b { color:var(--ink); }
.card { background:var(--card); border-radius:12px; padding:14px 16px; margin:0 0 14px; }
.head { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap;
        align-items:baseline; }
.name { font-weight:600; font-size:16px; }
.tag { font-size:12px; color:var(--dim); margin-left:8px; }
.status { font-weight:600; }
.status.ok { color:var(--ok); } .status.bad { color:var(--bad); }
.desc { color:var(--dim); margin:4px 0 10px; }
audio { width:100%; height:36px; }
.metrics { display:flex; flex-wrap:wrap; gap:6px 16px; font-size:13px; color:var(--dim);
           margin:8px 0; font-variant-numeric:tabular-nums; }
.metrics span b { color:var(--ink); font-weight:500; }
.fails { color:var(--bad); font-size:13px; margin:4px 0; }
img.spec { width:100%; border-radius:6px; display:block; margin-top:8px; }
button { background:#2a2150; color:var(--ink); border:1px solid #4a3c86; border-radius:8px;
         padding:6px 12px; cursor:pointer; font:inherit; font-size:13px; margin:4px 6px 0 0; }
button:hover { border-color:var(--accent); }
.row { display:flex; gap:12px; align-items:center; flex-wrap:wrap; }
input[type=range] { flex:1; min-width:180px; accent-color:var(--accent); }
details summary { cursor:pointer; color:var(--dim); font-size:13px; margin-top:6px; }
table.cmp { width:100%; border-collapse:collapse; margin-top:8px; }
table.cmp th { text-align:left; color:var(--dim); font-weight:500; font-size:13px; padding:4px 6px; }
table.cmp td { vertical-align:top; padding:6px; border-top:1px solid #2a2150; }
table.cmp td.name { font-weight:600; white-space:nowrap; }
@media (max-width:640px) { table.cmp, table.cmp tr, table.cmp td { display:block; } }
"""

JS = """
function tierSeq(tiers, shots, gap, pause) {
  // tiers: [[file_a, file_b, volume], ...]: `shots` colpi per tier, varianti alternate
  let t = 0;
  tiers.forEach(([a, b, vol], i) => {
    for (let k = 0; k < shots; k++) {
      setTimeout(() => {
        const s = new Audio(k % 2 ? b : a); s.volume = Math.min(1, vol); s.play();
        const lab = document.getElementById('tierlabel');
        if (lab) lab.textContent = 'tier ' + (i + 1);
      }, t);
      t += gap;
    }
    t += pause;
  });
  setTimeout(() => { const lab = document.getElementById('tierlabel'); if (lab) lab.textContent = ''; }, t);
}
function burst(files, n, gap) {
  let last = -1;
  for (let i = 0; i < n; i++) {
    setTimeout(() => {
      let k; do { k = Math.floor(Math.random() * files.length); }
      while (files.length > 1 && k === last);
      last = k;
      const a = new Audio(files[k]); a.volume = 0.6; a.play();
    }, i * gap);
  }
}
function seam(id) {
  const a = document.getElementById(id);
  const go = () => { a.currentTime = Math.max(0, a.duration - 4); a.play(); };
  if (isNaN(a.duration)) { a.addEventListener('loadedmetadata', go, {once:true}); a.load(); }
  else go();
}
const sync = {a:null, b:null};
function syncStart() {
  sync.a = document.getElementById('sync_title'); sync.b = document.getElementById('sync_menu');
  sync.a.currentTime = 0; sync.b.currentTime = 0;
  syncMix(document.getElementById('xfade').value);
  Promise.all([sync.a.play(), sync.b.play()]);
}
function syncStop() { if (sync.a) { sync.a.pause(); sync.b.pause(); } }
function syncMix(v) {
  if (!sync.a) return;
  const t = v / 100;
  sync.a.volume = Math.cos(t * Math.PI / 2); sync.b.volume = Math.sin(t * Math.PI / 2);
  document.getElementById('xlabel').textContent =
    t < 0.05 ? 'title' : t > 0.95 ? 'menu' : Math.round((1 - t) * 100) + '% title';
}
"""


def _rel_from_build(rel: str) -> str:
    return "../assets/audio/" + rel


def _fmt_metrics(m: dict) -> str:
    parts = [("peak", f"{m['peak_db']:.2f} dBFS"), ("RMS", f"{m['rms_db']:.2f} dBFS"),
             ("short-term", f"{m['short_term_db']:.2f} dBFS"),
             ("length", f"{m['duration_s']:.3f} s"), ("centroid", f"{m['centroid_hz']:.0f} Hz")]
    if "seam_ratio" in m:
        parts += [("seam jump", f"{m['seam_ratio']:.2f}x p99.9"),
                  ("seam step", f"{m['seam_step_db']:+.1f} dB"),
                  ("bars exact", "yes" if m.get("bars_exact") else "no")]
    if "attack_ms" in m:
        parts += [("attack", f"{m['attack_ms']:.1f} ms"), ("tail", f"{m['tail_db']:.0f} dBFS")]
    if "crest_db" in m:
        parts += [("crest", f"{m['crest_db']:.1f} dB"), ("near limit", f"{m['near_limit_pct']:.2f}%"),
                  ("flat", f"{m['flat_pct']:.1f}%")]
    bands = " / ".join(f"{k} {v * 100:.0f}%" for k, v in m["bands"].items())
    parts.append(("bands", bands))
    return "".join(f"<span>{html.escape(k)} <b>{html.escape(v)}</b></span>" for k, v in parts)


def extract_old(commit: str = OLD_COMMIT, names=OLD_FILES) -> dict[str, str]:
    """Copia in build/c2_old gli effetti del primo giro di C2 (git show)."""
    import subprocess
    os.makedirs(OLD_DIR, exist_ok=True)
    out = {}
    for name in names:
        rel = f"assets/audio/sfx/{name}.wav"
        try:
            data = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT,
                                  capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            continue
        path = os.path.join(OLD_DIR, f"{name}.wav")
        with open(path, "wb") as f:
            f.write(data)
        out[name] = path
    return out


def _mini(m: dict) -> str:
    keys = (("crest", "crest_db", "{:.1f} dB"), ("flat", "flat_pct", "{:.1f}%"),
            ("length", "duration_s", "{:.2f} s"), ("centroid", "centroid_hz", "{:.0f} Hz"))
    return "".join(f"<span>{k} <b>{fmt.format(m[key])}</b></span>" for k, key, fmt in keys if key in m)


def round2_section(files: dict, res: dict, old: dict, demos_info: list) -> list[str]:
    """Sezione "C2 round 2": vecchio contro nuovo, bomba, tier di sparo, demo."""
    from src.audio import SOUND_DEFS
    out = ["<h2>C2 round 2</h2>",
           "<p class='lead'>Fixes after the first listen: explosions rebuilt without the "
           "saturation that made them crackle (crest factor now above "
           f"{analyze.CREST_MIN_DB} dB, the old ones were 5.3-6.2), kept apart from the bomb, "
           "and one shot per ship tier in a clear crescendo.</p>"]

    def player(src):
        return f"<audio controls preload='none' src='{html.escape(src)}'></audio>"

    # esplosioni e bomba: vecchio contro nuovo
    out.append("<div class='card'><div class='head'><span class='name'>Explosions and bomb: "
               "old vs new</span></div><table class='cmp'><tr><th></th><th>old (round 1)</th>"
               "<th>new</th></tr>")
    for name in ("explosion_1", "explosion_2", "explosion_3", "bomb"):
        rel = f"sfx/{name}.wav"
        cells = []
        if name in old:
            x, sr = analyze.read_audio(old[name])
            mo, fo = analyze.analyze_signal(x, sr, "sfx", event=files.get(rel, {}).get("event"))
            verdict = ("<span class='status bad'>FAIL</span> " + html.escape("; ".join(fo))
                       if fo else "<span class='status ok'>OK</span>")
            cells.append(f"{player('c2_old/' + name + '.wav')}<div class='metrics'>{_mini(mo)}</div>"
                         f"<div class='fails'>{verdict}</div>")
        else:
            cells.append("<span class='desc'>not available</span>")
        m, f = res.get(rel, ({}, []))
        cells.append(f"{player(_rel_from_build(rel))}<div class='metrics'>{_mini(m)}</div>"
                     + ("<span class='status ok'>OK</span>" if not f else
                        "<span class='status bad'>FAIL</span>"))
        out.append(f"<tr><td class='name'>{name}</td><td>{cells[0]}</td><td>{cells[1]}</td></tr>")
    out.append("</table>")
    out.append("<p class='desc'>New sizes: small (enemy), medium (elite, asteroid), "
               "large (Bulwark, boss). explosion_1..3 are the medium variants.</p><div class='row'>")
    for name in ("explosion_s", "explosion_m", "explosion_l"):
        rel = f"sfx/{name}.wav"
        out.append(f"<div style='flex:1;min-width:220px'><b>{name}</b>{player(_rel_from_build(rel))}"
                   f"<div class='metrics'>{_mini(res.get(rel, ({}, []))[0])}</div></div>")
    out.append("</div></div>")

    # tier di sparo
    tiers = []
    for k in range(1, 7):
        ev = f"shoot_t{k}"
        rels = sorted(r for r, e in files.items() if e.get("event") == ev)
        if len(rels) >= 2:
            tiers.append((ev, rels))
    seq = json.dumps([[_rel_from_build(r[0]), _rel_from_build(r[1]),
                       SOUND_DEFS[ev].volume / SOUND_DEFS["shoot_t6"].volume] for ev, r in tiers])
    out.append("<div class='card'><div class='head'><span class='name'>Shot tiers t1 to t6</span>"
               "<span class='tag'>weapon levels 0-1, 2-3, 4-5, 6-7, 8-9, 10</span></div>"
               "<p class='desc'>Four shots per tier at game rate (4 per second), the two variants "
               "alternating, at the relative game volumes. Loudness rises only about 2 LU from t1 "
               "to t6: the character grows, not the fatigue.</p>"
               f"<div class='row'><button onclick='tierSeq({html.escape(seq)}, 4, 250, 600)'>"
               "Play t1 to t6 in sequence</button><span id='tierlabel' class='tag'></span></div>")
    if old.get("shoot_1"):
        out.append(f"<p class='desc'>Round 1 shot for reference:</p>{player('c2_old/shoot_1.wav')}")
    for ev, rels in tiers:
        out.append(f"<div style='margin-top:10px'><b>{ev}</b> "
                   f"<span class='tag'>{html.escape(DESCRIPTIONS.get(ev, ''))}</span>"
                   f"<div class='row'>" + "".join(f"<div style='flex:1;min-width:200px'>"
                                                  f"{player(_rel_from_build(r))}</div>" for r in rels)
                   + "</div></div>")
    out.append("</div>")

    # tracce dimostrative
    for info, title, desc in demos_info:
        part = info.get("burst_peaks_db") or info.get("tier_peaks_db") or []
        clip = ("<span class='status ok'>no clipping</span>" if not info["clipped"] else
                f"<span class='status bad'>{info['clipped']} clipped samples</span>")
        out.append(f"<div class='card'><div class='head'><span class='name'>{html.escape(title)}</span>"
                   f"{clip}</div><p class='desc'>{html.escape(desc)}</p>"
                   f"{player(os.path.basename(info['path']))}"
                   f"<div class='metrics'><span>peak <b>{info['peak_db']:.2f} dBFS</b></span>"
                   f"<span>parts <b>{' / '.join(f'{float(p):.1f}' for p in part)} dBFS</b></span>"
                   f"<span>length <b>{info['seconds']:.1f} s</b></span></div></div>")
    return out


def build_page(results, manifest, with_png: bool = True, round2: list[str] | None = None) -> str:
    files = manifest["files"]
    ok = sum(1 for _, _, f in results if not f)
    size = sum(os.path.getsize(os.path.join(analyze.AUDIO_DIR, r)) for r in files
               if os.path.isfile(os.path.join(analyze.AUDIO_DIR, r)))
    by_event: dict[str, list[str]] = {}
    for rel, e in files.items():
        by_event.setdefault(e["event"], []).append(rel)
    out = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
           "<meta name='viewport' content='width=device-width, initial-scale=1'>",
           "<title>Yellow Star Audio</title>", f"<style>{CSS}</style></head><body><main>",
           "<h1>Yellow Star audio preview</h1>",
           "<p class='lead'>Gate C2: listen to every sound effect and the title theme. "
           "All files are generated by tools/audio/build_audio.py; metrics come from "
           "tools/audio/analyze.py.</p>",
           "<div class='summary'>",
           f"<span class='pill'>checks <b>{ok}/{len(results)}</b> passed</span>",
           f"<span class='pill'>files <b>{len(files)}</b></span>",
           f"<span class='pill'>assets/audio <b>{size / 1e6:.2f} MB</b></span>",
           "</div>"]
    if round2:
        out += round2

    # prova title/menu a tempo
    music = {e["event"]: rel for rel, e in files.items() if e["kind"] == "music"}
    if "title" in music and "menu" in music:
        t = files[music["title"]]
        out += ["<h2>Music</h2><div class='card'>",
                "<div class='head'><span class='name'>title / menu in sync</span>"
                f"<span class='tag'>{t['bpm']:.0f} BPM, {html.escape(t.get('key', ''))}, "
                f"{t['bars']} bars, {t['duration_s']:.1f} s loop</span></div>",
                "<p class='desc'>Both loops start together; the slider crossfades from the "
                "full arrangement to the drumless menu mix, as the game will do when you "
                "move between the title and the menus.</p>",
                f"<audio id='sync_title' preload='auto' loop src='{_rel_from_build(music['title'])}'></audio>",
                f"<audio id='sync_menu' preload='auto' loop src='{_rel_from_build(music['menu'])}'></audio>",
                "<div class='row'><button onclick='syncStart()'>Play both</button>"
                "<button onclick='syncStop()'>Stop</button>"
                "<input id='xfade' type='range' min='0' max='100' value='0' "
                "oninput='syncMix(this.value)'><span id='xlabel'>title</span></div></div>"]

    def card(rel, m, fails):
        e = files[rel]
        name = os.path.basename(rel)
        is_music = e["kind"] == "music"
        status = ("<span class='status ok'>OK</span>" if not fails
                  else "<span class='status bad'>FAIL</span>")
        aid = "a_" + name.replace(".", "_")
        loop = " loop" if is_music else ""
        parts = ["<div class='card'>",
                 f"<div class='head'><span class='name'>{html.escape(name)}"
                 f"<span class='tag'>{html.escape(e['category'])}</span></span>{status}</div>",
                 f"<p class='desc'>{html.escape(DESCRIPTIONS.get(e['event'], ''))}</p>",
                 f"<audio id='{aid}' controls preload='none'{loop} "
                 f"src='{_rel_from_build(rel)}'></audio>"]
        if is_music:
            parts.append(f"<button onclick=\"seam('{aid}')\">Jump to last 4 s (hear the loop seam)</button>")
        if m:
            parts.append(f"<div class='metrics'>{_fmt_metrics(m)}</div>")
        for f in fails:
            parts.append(f"<div class='fails'>{html.escape(f)}</div>")
        if with_png:
            png = rel.replace("/", "_").rsplit(".", 1)[0] + ".png"
            parts.append(f"<details><summary>waveform and spectrogram</summary>"
                         f"<img class='spec' loading='lazy' src='audio_analysis/{png}' "
                         f"alt='spectrogram of {html.escape(name)}'></details>")
        parts.append("</div>")
        return "".join(parts)

    res = {rel: (m, f) for rel, m, f in results}
    for rel in sorted(music.values()):
        out.append(card(rel, *res[rel]))
    out.append("<h2>Sound effects</h2>")
    for event in sorted(by_event):
        rels = sorted(r for r in by_event[event] if files[r]["kind"] == "sfx")
        if not rels:
            continue
        if len(rels) > 1:
            srcs = json.dumps([_rel_from_build(r) for r in rels])
            gap = 250 if event.startswith("shoot") else 260
            out.append(f"<div class='row'><button onclick='burst({html.escape(srcs)}, 12, {gap})'>"
                       f"Burst: {html.escape(event)} variants at random, like in game</button></div>")
        for rel in rels:
            out.append(card(rel, *res[rel]))
    out.append(f"</main><script>{JS}</script></body></html>")
    return "\n".join(out)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Genera build/audio_preview.html")
    ap.add_argument("--no-png", action="store_true", help="senza spettrogrammi")
    args = ap.parse_args(argv)
    manifest = analyze.load_manifest()
    results = analyze.analyze_all(manifest)
    if not args.no_png:
        for rel, m, _ in results:
            if m:
                x, sr = analyze.read_audio(os.path.join(analyze.AUDIO_DIR, rel))
                png = rel.replace("/", "_").rsplit(".", 1)[0] + ".png"
                analyze.render_png(x, sr, os.path.join(PNG_DIR, png), rel)
    os.makedirs(BUILD_DIR, exist_ok=True)
    from tools.audio import demos
    old = extract_old()
    shots = demos.render_shots()
    expl = demos.render_explosions()
    demos_info = [
        (shots, "Demo: continuous fire, every tier",
         "2 s of fire per tier (4 shots per second) over the title theme at game volume, "
         "played through the real AudioManager (variants, voice limits, buses)."),
        (expl, "Demo: explosions and bursts",
         "Single small, medium, large explosion and the bomb; then three bursts of 6 "
         "overlapping explosions within 200 ms (the last two over the title theme), to check "
         "that the sum does not clip."),
    ]
    res = {rel: (m, f) for rel, m, f in results}
    round2 = round2_section(manifest["files"], res, old, demos_info)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_page(results, manifest, with_png=not args.no_png, round2=round2))
    for info, _, _ in demos_info:
        print(f"{os.path.relpath(info['path'], ROOT)}: picco {info['peak_db']} dBFS, "
              f"{info['clipped']} campioni tagliati")
    bad = sum(1 for _, _, f in results if f)
    print(f"{os.path.relpath(OUT_PATH, ROOT)}: {len(results)} file, {bad} con controlli falliti")
    return 0


if __name__ == "__main__":
    sys.exit(main())
