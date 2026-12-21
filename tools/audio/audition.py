"""Pagina di ascolto per il cancello C2: build/audio_preview.html.

Un player <audio> per ogni file di assets/audio (percorsi relativi, funziona
da file://), le metriche di `analyze.py` con l'esito dei controlli, lo
spettrogramma di ogni file e tre prove d'ascolto:
- raffica: le varianti di shoot/explosion suonate a caso come nel gioco;
- giunzione: salta agli ultimi 4 s del loop per sentire il passaggio
  fine -> inizio;
- title/menu a tempo: i due brani partono insieme e un cursore dissolve
  dall'uno all'altro, come fara' l'AudioManager.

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

DESCRIPTIONS = {
    "shoot": "Laser: narrow pulse with a collapsing pitch and a click; 3 variants picked at random.",
    "explosion": "Sub thump, closing noise roar, crackling debris, short room; 3 variants.",
    "powerup": "A major arpeggio on a pulse wave with a sparkle and ping-pong echo.",
    "player_hit": "Collapsing saw cluster, noise burst and bit-crushed grain. Ducks the music.",
    "missile": "Ignition click, rising jet noise and a saw motor.",
    "bomb": "Crack, very long sub drop, closing noise wall in a big hall. Ducks the music hard.",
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
"""

JS = """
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
    bands = " / ".join(f"{k} {v * 100:.0f}%" for k, v in m["bands"].items())
    parts.append(("bands", bands))
    return "".join(f"<span>{html.escape(k)} <b>{html.escape(v)}</b></span>" for k, v in parts)


def build_page(results, manifest, with_png: bool = True) -> str:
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
            gap = 110 if event == "shoot" else 260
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
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(build_page(results, manifest, with_png=not args.no_png))
    bad = sum(1 for _, _, f in results if f)
    print(f"{os.path.relpath(OUT_PATH, ROOT)}: {len(results)} file, {bad} con controlli falliti")
    return 0


if __name__ == "__main__":
    sys.exit(main())
