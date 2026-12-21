"""Partiture della colonna sonora.

Il tema principale di Yellow Star (`THEME_HOOK`, battute 1-4 del brano
"title") e' scritto a parte perche' verra' riusato negli altri brani e negli
stinger: arpeggio ascendente La-Do-Mi tenuto, discesa Re-Do, risposta su Do
maggiore che ricade sul Sol. Tonalita' La minore naturale, 100 BPM.

Forma del brano "title" (periodo a domanda e risposta, poi sezione B):
- battute 1-4, antecedente: il tema, chiude sospeso sul Sol (Am F C G);
- battute 5-8, conseguente: stesso inizio, sale al Si5 (punto piu' alto della
  sezione A) e chiude sul La tonica con la cadenza eolia Am F G Am; la
  battuta 8 ricalca il ritmo della 4 (Re-Si-Sol -> Do-Si-La);
- battute 9-16, sezione B: sviluppo sugli accordi, chiude di nuovo sul Sol
  per ripartire dal tema al giro successivo.
"""

from tools.audio.content.theme import _ARP, THEME_HOOK  # noqa: F401
from tools.audio.synth.score import Score, Track

KEY, MODE, BPM = "A", "minor", 100.0


def _bass(octave_jump_steps=(6, 14), accent_steps=(0, 8)):
    pat = []
    for s in range(0, 16, 2):
        tok = "c0+1" if s in octave_jump_steps else "c0"
        pat.append((s, 2, tok, 1.0 if s in accent_steps else 0.8))
    return pat


def title_score() -> Score:
    progression = ["Am", "F", "C", "G", "Am", "F", "G", "Am",
                   "F", "G", "Em", "Am", "F", "G", "Am", "G"]
    p = {
        # lead: tema (domanda), conseguente che sale e chiude sulla tonica
        # (risposta), sezione B, ritorno
        "hook1": THEME_HOOK[0], "hook2": THEME_HOOK[1],
        "hook3": THEME_HOOK[2], "hook4": THEME_HOOK[3],
        "hook7": [(0, 2, "D5"), (2, 2, "G5"), (4, 4, "B5"), (8, 4, "G5"), (12, 4, "D5")],
        "hook8": [(0, 6, "C5"), (6, 2, "B4"), (8, 8, "A4")],
        "b9": [(0, 6, "F5"), (6, 2, "E5"), (8, 4, "C5"), (12, 4, "A4")],
        "b10": [(0, 6, "D5"), (6, 2, "B4"), (8, 4, "D5"), (12, 4, "G5")],
        "b11": [(0, 6, "E5"), (6, 2, "G5"), (8, 4, "B5"), (12, 4, "G5")],
        "b12": [(0, 8, "A5"), (8, 4, "E5"), (12, 4, "C5")],
        "b13": [(0, 4, "C5"), (4, 4, "F5"), (8, 4, "E5"), (12, 4, "C5")],
        "b14": [(0, 4, "D5"), (4, 4, "G5"), (8, 4, "F5"), (12, 4, "D5")],
        "b15": [(0, 12, "E5"), (12, 2, "D5"), (14, 2, "C5")],
        "b16": [(0, 6, "B4"), (6, 2, "G4"), (8, 8, "D5")],
        # accompagnamento
        "pad": [(0, 16, "chord")],
        "bass": _bass(),
        "bass_walk": [(0, 2, "c0"), (2, 2, "c0"), (4, 2, "c0+1"), (6, 2, "c0"),
                      (8, 2, "G2"), (10, 2, "A2"), (12, 2, "B2"), (14, 2, "D3")],
        "arp": [(i, 1, tok, 1.0 if i % 4 == 0 else 0.7) for i, tok in enumerate(_ARP)],
        # batteria
        "beat": {"K": "x.....x.x.......", "S": "....X.......X...",
                 "h": "x.x.x.x.x.x.x.x.", "o": "..............x."},
        "beat_crash": {"K": "x.....x.x.......", "S": "....X.......X...",
                       "h": "..x.x.x.x.x.x.x.", "o": "..............x.",
                       "C": "x..............."},
        "fill8": {"K": "x.....x.x.......", "S": "....X.......X.xg",
                  "h": "x.x.x.x.x.x.x..."},
        "fill16": {"K": "x.....x.x.......", "S": "....X...........",
                   "h": "x.x.x.x.........", "T": "........x.x.....",
                   "M": "............x.x.", "L": "..............xx"},
    }
    lead_bars = ["hook1", "hook2", "hook3", "hook4", "hook1", "hook2", "hook7", "hook8",
                 "b9", "b10", "b11", "b12", "b13", "b14", "b15", "b16"]
    drum_bars = ["beat_crash", "beat", "beat", "beat", "beat", "beat", "beat", "fill8",
                 "beat_crash", "beat", "beat", "beat", "beat", "beat", "beat", "fill16"]
    tracks = [
        Track("drums", "drums", drum_bars, stem="drums", gain=0.8, reverb=0.08,
              params={"levels": {"K": 0.8, "S": 0.9, "h": 0.38, "o": 0.3, "C": 0.32,
                                 "T": 0.6, "M": 0.6, "L": 0.6}}),
        Track("bass", "bass", ["bass"] * 15 + ["bass_walk"], stem="bass", octave=2,
              gain=0.4, sidechain=0.45, mono=True,
              params={"cutoff": 1800.0, "index": 1.8, "highpass": 32.0}),
        Track("pad", "pad", ["pad"] * 16, stem="harmony", gain=0.6, reverb=0.35,
              sidechain=0.55, chorus=0.35,
              params={"cutoff": 2400.0, "attack": 0.12, "release": 0.6, "highpass": 160.0}),
        Track("arp", "arp", [None] * 4 + ["arp"] * 12, stem="harmony", octave=4,
              gain=0.24, pan=0.25, delay=0.4, reverb=0.15, sidechain=0.3, mono=True,
              params={"bright": 0.9, "highpass": 250.0}),
        Track("lead", "lead", lead_bars, stem="lead", octave=5, gain=0.33, reverb=0.3,
              delay=0.28, chorus=0.25, mono=True,
              params={"cutoff": 4500.0, "glide": 0.05, "highpass": 180.0}),
    ]
    return Score("title", KEY, MODE, BPM, progression, p, tracks, seed="title-v1")


from tools.audio.content.soundtrack import (boss_final_score, boss_score,  # noqa: E402
                                            stage_a_score, stage_b_score,
                                            stage_c_score, stage_d_score)

# Brani prodotti: nome -> (partitura, stem esclusi, gruppo di sincronia)
# I brani dello stesso gruppo hanno la stessa durata e si possono suonare in
# parallelo e dissolvere l'uno nell'altro restando a tempo (AudioManager).
TRACKS = {
    "title": (title_score, (), "title"),
    "menu": (title_score, ("drums",), "title"),
    "stage_a": (stage_a_score, (), "stage_a"),
    "stage_b": (stage_b_score, (), "stage_b"),
    "stage_c": (stage_c_score, (), "stage_c"),
    "stage_d": (stage_d_score, (), "stage_d"),
    "boss": (boss_score, (), "boss"),
    "boss_final": (boss_final_score, (), "boss_final"),
}
