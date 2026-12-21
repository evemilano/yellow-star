"""Colonna sonora di gioco (S3): quattro temi di stage e due temi di boss.

Stesso universo sonoro del title (supersaw, basso FM, pluck, lead con
portamento, batteria anni '80 con riverbero gated), ogni brano con una sua
identita' e il leitmotiv `THEME_HOOK` variato:

- stage_a (Mountain, Jungle): outrun luminoso, Do maggiore, 110.25 BPM,
  sopra F | Am | C | G (IV vi I V). La testa del tema in ritmo puntato, che
  nella terza battuta torna in maggiore (Sol-Do-Mi); la coda del title
  resta come firma. Cassa dritta, basso a sedicesimi nel B e nel drop.
- stage_b (Sea, Arctic): arioso, Re dorico, 108 BPM. Pad larghi (attacco
  lento, chorus e riverbero ampi), arpeggi di campana FM, batteria a tempo
  dimezzato. Il tema arriva aumentato (ogni battuta del tema dura due
  battute), poi a velocita' normale nel drop.
- stage_c (City, Desert): scuro, Mi minore armonico, 118.125 BPM. Basso in
  ottavi a ottave alternate per tutto il brano, stab di accordi, lead
  saturato. Il tema si piega sulla sensibile Re# (Sol-Mi-Re#-Mi).
- stage_d (Space, finale): il piu' denso, La minore (la tonalita' del
  title, si torna a casa), 126 BPM. Il tema si allarga all'ottava e va in
  sequenza nella prima frase, torna letterale nella seconda e nel drop con
  raddoppio all'ottava bassa; contromelodia di campane, due arpeggi, basso
  al galoppo.
- boss: 140 BPM, Re minore armonico, lead aggressivo e saturato sopra un
  ostinato di basso a sedicesimi; la testa del tema (Re-Fa-La) diventa il
  riff. 24 battute.
- boss_final (Eclipse): la stessa partitura un tono sopra (Mi minore
  armonico) con uno strato in piu': arpeggio di campane a ottavi, lead
  raddoppiato anche nel secondo periodo, piatti piu' fitti.

Forma degli stage (32 battute): intro filtrata (1-4), A col tema (5-12),
B con un'idea nuova (13-20), build con riser, rullata e filtro che si apre
(21-24), drop con piatto, boom e tema rinforzato (25-32). L'ultima battuta
prepara il ritorno alla prima: il loop riparte su un piatto.

BPM: il sedicesimo deve essere un numero intero di campioni (lint), quindi
110 e 118 diventano 110.25 (6000 campioni) e 118.125 (5600).
"""

from tools.audio.content.theme import _ARP, THEME_HOOK
from tools.audio.synth.core import midi_to_name, note_to_midi, pitch_class
from tools.audio.synth.core import NOTE_NAMES
from tools.audio.synth.score import Score, Track

STAGE_A_BPM = 110.25
STAGE_B_BPM = 108.0
STAGE_C_BPM = 118.125
STAGE_D_BPM = 126.0
BOSS_BPM = 140.0


# ── Utilita' ───────────────────────────────────────────────

def transpose_pattern(pat, semis: int):
    """Sposta di `semis` semitoni le note assolute (le relative restano)."""
    if not isinstance(pat, list) or semis == 0:
        return pat
    out = []
    for ev in pat:
        tok = ev[2]
        if tok != "chord" and not (tok.startswith("c") and tok[1:2].isdigit()):
            tok = midi_to_name(note_to_midi(tok) + semis)
        out.append((ev[0], ev[1], tok) + tuple(ev[3:]))
    return out


def transpose_chord(name: str, semis: int) -> str:
    root = name[0]
    rest = name[1:]
    if rest[:1] in ("#", "b"):
        root += rest[0]
        rest = rest[1:]
    return NOTE_NAMES[(pitch_class(root) + semis) % 12] + rest


def octave(pat, k: int):
    return transpose_pattern(pat, 12 * k)


def beat(**voices) -> dict:
    """Pattern di batteria: voce -> stringa di 16 caratteri."""
    return dict(voices)


def with_(base: dict, **voices) -> dict:
    d = dict(base)
    d.update(voices)
    return d


def bars8(pat_name: str, n: int) -> list:
    return [pat_name] * n


FOUR = "x...x...x...x..."
BACK = "....X.......X..."
HAT8 = "x.x.x.x.x.x.x.x."
OPEN_OFF = "..x...x...x...x."
CRASH = "x..............."

# Basso: ottavi sulla fondamentale con salti d'ottava (come il title)
def bass8(jumps=(6, 14)):
    return [(s, 2, "c0+1" if s in jumps else "c0", 1.0 if s in (0, 8) else 0.8)
            for s in range(0, 16, 2)]


def bass16(jumps=(6, 14)):
    return [(s, 1, "c0+1" if s in jumps else "c0", 1.0 if s % 4 == 0 else 0.72)
            for s in range(16)]


def bass_oct8():
    """Ottavi a ottave alternate (stage_c)."""
    return [(s, 2, "c0" if (s // 2) % 2 == 0 else "c0+1", 1.0 if s % 8 == 0 else 0.85)
            for s in range(0, 16, 2)]


ARP16 = [(i, 1, tok, 1.0 if i % 4 == 0 else 0.7) for i, tok in enumerate(_ARP)]

FILL_TOMS = beat(K=FOUR, S="....X...........", h="x.x.x.x.........",
                 T="........x.x.....", M="............x.x.", L="..............xx")
ROLL = beat(K=FOUR, S="g.g.g.g.x.x.xxXX")
# Build (revisione S3): la rullata a sedicesimi pieni e gli ottavi pieni della
# battuta prima facevano la battuta 24 piu' forte di 3-4 LU del drop, che
# arrivava come un buco. Ora crescono dal ghost all'accento e la battuta 24
# resta entro ~1 LU dalla prima del drop.
ROLL_UP = beat(K=FOUR, S="g.g.g.g.ggggxxXX")
BUILD8 = beat(K=FOUR, S="g.g.g.g.x.x.x.x.", h=HAT8)
DRUM_LEVELS = {"K": 0.8, "S": 0.9, "h": 0.36, "o": 0.28, "C": 0.32, "T": 0.6, "M": 0.6,
               "L": 0.6, "P": 0.45, "B": 0.85}


# ── stage_a: Mountain, Jungle ──────────────────────────────

def stage_a_score() -> Score:
    prog = (["F", "Am", "C", "G"] * 2 + ["F", "Am", "G", "C"]
            + ["Am", "F", "C", "G"] + ["Am", "F", "Dm", "G"]
            + ["F", "G", "Am", "G"]
            + ["F", "Am", "C", "G"] + ["F", "Am", "Dm", "G"])
    h4 = THEME_HOOK[3]
    p = {
        # tema variato (revisione S3: prima era il title nota per nota, uguale
        # anche a stage_d): la testa La-Do-Mi in ritmo puntato outrun, sopra
        # Fa diventa una settima maggiore e chiude sul Fa-Mi; nella battuta 3
        # la stessa cellula torna in maggiore (Sol-Do-Mi-Sol, la "luce" del
        # brano); la coda Re-Si-Sol del title resta come firma.
        "h1": [(0, 3, "A4"), (3, 3, "C5"), (6, 4, "E5"), (10, 2, "F5"), (12, 4, "E5")],
        "h2": [(0, 2, "E5"), (2, 2, "D5"), (4, 4, "C5"), (8, 4, "E5"), (12, 4, "A4")],
        "h3": [(0, 3, "G4"), (3, 3, "C5"), (6, 4, "E5"), (10, 2, "G5"), (12, 4, "E5")],
        "h4": h4,
        # risposta: sale al Si e chiude sul Do
        "a3": [(0, 2, "D5"), (2, 2, "G5"), (4, 4, "B5"), (8, 4, "G5"), (12, 4, "D5")],
        "a4": [(0, 6, "E5"), (6, 2, "D5"), (8, 8, "C5")],
        # B: frase outrun sincopata, piu' acuta
        "b1": [(0, 3, "E5"), (3, 3, "A5"), (6, 2, "G5"), (8, 4, "E5"), (12, 2, "D5"),
               (14, 2, "E5")],
        "b2": [(0, 3, "F5"), (3, 3, "A5"), (6, 2, "C6"), (8, 6, "A5"), (14, 2, "G5")],
        "b3": [(0, 3, "G5"), (3, 3, "E5"), (6, 2, "C5"), (8, 4, "E5"), (12, 4, "G5")],
        "b4": [(0, 6, "B5"), (6, 2, "A5"), (8, 8, "G5")],
        "b6": [(0, 3, "A5"), (3, 3, "C6"), (6, 2, "D6"), (8, 6, "C6"), (14, 2, "A5")],
        "b7": [(0, 4, "F5"), (4, 4, "A5"), (8, 4, "D6"), (12, 4, "C6")],
        "b8": [(0, 12, "B5"), (12, 2, "A5"), (14, 2, "G5")],
        # build: note lunghe che salgono, poi l'arpeggio di Sol verso il drop
        "u1": [(0, 16, "C5")], "u2": [(0, 16, "D5")], "u3": [(0, 16, "E5")],
        "u4": [(0, 4, "G4"), (4, 4, "B4"), (8, 4, "D5"), (12, 4, "G5")],
        # coda: chiude sospesa sulla quinta di Sol
        "e3": [(0, 2, "D5"), (2, 2, "F5"), (4, 4, "A5"), (8, 4, "F5"), (12, 4, "D5")],
        "e4": [(0, 6, "B4"), (6, 2, "C5"), (8, 8, "D5")],
        "pad": [(0, 16, "chord")],
        "bass8": bass8(), "bass16": bass16(),
        "bassq": [(s, 4, "c0") for s in (0, 4, 8, 12)],
        "bwalk": [(0, 4, "c0"), (4, 4, "c0"), (8, 2, "G2"), (10, 2, "A2"), (12, 2, "B2"),
                  (14, 2, "D3")],
        "arp": ARP16,
        "rise": [(0, 32, "C5")],
        # batteria
        "in1": beat(K=CRASH, C=CRASH, h=OPEN_OFF),
        "in2": beat(h=OPEN_OFF),
        "in3": beat(K=FOUR, h=OPEN_OFF),
        "in4": beat(K=FOUR, S="........g.g.xxXX", h=OPEN_OFF),
        "a": beat(K=FOUR, S=BACK, h=HAT8, o="..............x."),
        "a_c": beat(K=FOUR, S=BACK, h="..x.x.x.x.x.x.x.", o="..............x.", C=CRASH),
        "a_f": beat(K=FOUR, S="....X.......X.xg", h="x.x.x.x.x.x.x..."),
        "b": beat(K=FOUR, S=BACK, P="....x.......x...", h="xg.gxg.gxg.gxg.g", o=OPEN_OFF),
        "b_c": beat(K=FOUR, S=BACK, P="....x.......x...", h=".g.gxg.gxg.gxg.g", o=OPEN_OFF,
                    C=CRASH),
        "bl1": beat(K=FOUR, h=HAT8),
        "bl2": beat(K=FOUR, S="x...x...x...x...", h=HAT8),
        "roll": ROLL_UP,
        "drop": beat(K=FOUR, S=BACK, P="....x.......x...", h=".g.gxg.gxg.gxg.g", o=OPEN_OFF,
                     C=CRASH, B=CRASH),
        "fill": FILL_TOMS,
    }
    lead = ([None] * 4 + ["h1", "h2", "h3", "h4", "h1", "h2", "a3", "a4"]
            + ["b1", "b2", "b3", "b4", "b1", "b6", "b7", "b8"]
            + ["u1", "u2", "u3", "u4"]
            + ["h1", "h2", "h3", "h4", "h1", "h2", "e3", "e4"])
    # raddoppio all'ottava sopra nel drop
    for k in ("h1", "h2", "h3", "h4", "e3", "e4"):
        p[k + "_up"] = octave(p[k], 1)
    lead2 = [None] * 24 + ["h1_up", "h2_up", "h3_up", "h4_up", "h1_up", "h2_up", "e3_up",
                           "e4_up"]
    drums = (["in1", "in2", "in3", "in4"]
             + ["a_c"] + ["a"] * 6 + ["a_f"]
             + ["b_c"] + ["b"] * 6 + ["a_f"]
             + ["bl1", "bl1", "bl2", "roll"]
             + ["drop"] + ["b"] * 6 + ["fill"])
    bass = ([None, None, "bass8", "bass8"] + ["bass8"] * 8 + ["bass16"] * 8
            + ["bassq"] * 4 + ["bass16"] * 7 + ["bwalk"])
    tracks = [
        Track("drums", "drums", drums, stem="drums", gain=0.8, reverb=0.08,
              params={"levels": DRUM_LEVELS}),
        Track("bass", "bass", bass, stem="bass", octave=2, gain=0.4, sidechain=0.45,
              mono=True, params={"cutoff": 2000.0, "index": 1.8, "highpass": 32.0}),
        Track("pad", "pad", ["pad"] * 32, stem="harmony", gain=0.55, reverb=0.35,
              sidechain=0.55, chorus=0.35,
              params={"cutoff": 2600.0, "attack": 0.12, "release": 0.6, "highpass": 160.0,
                      "sweep": [(0, 4, 500.0, 12000.0), (20, 24, 700.0, 14000.0)]}),
        Track("arp", "arp", ["arp"] * 22 + [None, None] + ["arp"] * 8, stem="harmony",
              octave=4, gain=0.22, pan=0.25, delay=0.4, reverb=0.15, sidechain=0.3, mono=True,
              params={"bright": 1.0, "highpass": 250.0, "sweep": [(0, 4, 900.0, 14000.0)]}),
        Track("riser", "riser", [None] * 22 + ["rise"] + [None] * 9, stem="fx", gain=0.2,
              reverb=0.2, params={"lo": 250.0, "hi": 9000.0}),
        Track("lead", "lead", lead, stem="lead", octave=5, gain=0.32, reverb=0.3,
              delay=0.28, chorus=0.25, mono=True,
              params={"cutoff": 5000.0, "glide": 0.05, "highpass": 180.0}),
        Track("lead2", "lead", lead2, stem="lead", octave=6, gain=0.11, pan=-0.2,
              reverb=0.35, delay=0.3, mono=True,
              params={"cutoff": 6000.0, "glide": 0.05, "highpass": 400.0}),
    ]
    return Score("stage_a", "C", "major", STAGE_A_BPM, prog, p, tracks, seed="stage_a-v1")


# ── stage_b: Sea, Arctic ───────────────────────────────────

def stage_b_score() -> Score:
    prog = (["Dmadd9", "Fmaj7", "C", "G"]
            + ["Dmadd9", "Fmaj7", "Am7", "G"] + ["Dmadd9", "Fmaj7", "C", "G"]
            + ["Em7", "Am7", "Fmaj7", "G"] + ["Em7", "Am7", "Fmaj7", "Gsus2"]
            + ["Fmaj7", "G", "Am7", "Csus2"]
            + ["Dmadd9", "Fmaj7", "C", "G"] + ["Dmadd9", "Fmaj7", "Am7", "Gsus4"])
    p = {
        # A: il tema aumentato (Re-Fa-La tenuto, Sol-Fa; ...) su due battute ciascuna
        "s5": [(0, 4, "D5"), (4, 4, "F5"), (8, 8, "A5")],
        "s6": [(0, 4, "A5"), (4, 4, "G5"), (8, 8, "F5")],
        "s7": [(0, 8, "E5"), (8, 4, "D5"), (12, 4, "C5")],
        "s8": [(0, 8, "D5"), (8, 8, "B4")],
        "s9": [(0, 4, "A5"), (4, 4, "C6"), (8, 4, "A5"), (12, 4, "G5")],
        "s10": [(0, 12, "F5"), (12, 4, "E5")],
        "s11": [(0, 8, "G5"), (8, 4, "E5"), (12, 4, "C5")],
        "s12": [(0, 16, "D5")],
        # B2: note lunghe gravi sotto le campane
        "c17": [(0, 16, "B4")], "c18": [(0, 16, "C5")], "c19": [(0, 16, "A4")],
        "c20": [(0, 8, "A4"), (8, 8, "D5")],
        # build
        "u21": [(0, 8, "C5"), (8, 8, "E5")], "u22": [(0, 8, "D5"), (8, 8, "G5")],
        "u23": [(0, 8, "E5"), (8, 8, "A5")], "u24": [(0, 8, "G5"), (8, 4, "E5"), (12, 4, "D5")],
        # drop: il tema a velocita' normale, in Re dorico
        "d25": [(0, 2, "D5"), (2, 2, "F5"), (4, 6, "A5"), (10, 2, "G5"), (12, 4, "F5")],
        "d26": [(0, 4, "F5"), (4, 6, "D5"), (12, 2, "C5"), (14, 2, "D5")],
        "d27": [(0, 2, "G5"), (2, 2, "C6"), (4, 4, "A5"), (8, 4, "G5"), (12, 4, "E5")],
        "d28": [(0, 6, "G5"), (6, 2, "E5"), (8, 8, "D5")],
        "d30": [(0, 4, "C6"), (4, 6, "A5"), (12, 2, "G5"), (14, 2, "A5")],
        "d31": [(0, 6, "E5"), (6, 2, "G5"), (8, 8, "A5")],
        "d32": [(0, 8, "G5"), (8, 4, "D5"), (12, 4, "C5")],
        # campane: arpeggio a ottavi e melodia del B
        "barp": [(s, 2, tok, 1.0 if s % 8 == 0 else 0.75) for s, tok in
                 zip(range(0, 16, 2), ["c0", "c2", "c3", "c1+1", "c2+1", "c1+1", "c3", "c2"])],
        "m13": [(0, 2, "B5"), (2, 2, "E6"), (4, 4, "D6"), (8, 2, "B5"), (10, 2, "G5"),
                (12, 4, "A5")],
        "m14": [(0, 4, "E6"), (4, 4, "C6"), (8, 4, "A5"), (12, 4, "G5")],
        "m15": [(0, 4, "A5"), (4, 4, "C6"), (8, 4, "E6"), (12, 4, "D6")],
        "m16": [(0, 8, "D6"), (8, 8, "B5")],
        "m20": [(0, 8, "A5"), (8, 8, "D6")],
        "pad": [(0, 16, "chord")],
        "bw": [(0, 16, "c0", 0.9)],
        "bh": [(0, 8, "c0"), (8, 6, "c0", 0.8), (14, 2, "c0+1", 0.7)],
        "b8": bass8(jumps=(6, 14)),
        "b8s": [(0, 3, "c0"), (3, 3, "c0", 0.8), (6, 2, "c0+1", 0.8), (8, 3, "c0"),
                (11, 3, "c0", 0.8), (14, 2, "c0+1", 0.8)],
        "rise": [(0, 32, "D5")],
        # batteria: tempo dimezzato, poi dritto nel drop
        "in1": beat(C=CRASH, K=CRASH),
        "in3": beat(h="x.g.x.g.x.g.x.g."),
        "in4": beat(h="x.g.x.g.x.g.x.g.", T="..........x.....", M="............x...",
                    L="..............x."),
        "hh": beat(K="x.........x.....", S="........X.......", h=HAT8),
        "hh_c": beat(K="x.........x.....", S="........X.......", h="..x.x.x.x.x.x.x.", C=CRASH),
        "hh_f": beat(K="x.........x.....", S="........X.....xg", h=HAT8),
        "hb": beat(K="x.........x..x..", S="........X.......", P="........x.......",
                   h="x.xgx.xgx.xgx.xg"),
        "st": beat(K=FOUR, h=HAT8),
        "roll": ROLL,
        "dd": beat(K=FOUR, S=BACK, h=HAT8, o="..............x."),
        "dd_c": beat(K=FOUR, S=BACK, h="..x.x.x.x.x.x.x.", o="..............x.", C=CRASH,
                     B=CRASH),
        "fill": FILL_TOMS,
    }
    lead = ([None] * 4 + ["s5", "s6", "s7", "s8", "s9", "s10", "s11", "s12"]
            + [None] * 4 + ["c17", "c18", "c19", "c20"]
            + ["u21", "u22", "u23", "u24"]
            + ["d25", "d26", "d27", "d28", "d25", "d30", "d31", "d32"])
    bell = (["barp"] * 12 + ["m13", "m14", "m15", "m16", "m13", "m14", "m15", "m20"]
            + ["barp"] * 12)
    drums = (["in1", None, "in3", "in4"]
             + ["hh_c"] + ["hh"] * 6 + ["hh_f"]
             + ["hh_c"] + ["hb"] * 6 + ["hh_f"]
             + ["hh", "hh", "st", "roll"]
             + ["dd_c"] + ["dd"] * 6 + ["fill"])
    bass = ([None, None, "bw", "bw"] + ["bh"] * 16 + ["b8"] * 4 + ["b8s"] * 8)
    tracks = [
        Track("drums", "drums", drums, stem="drums", gain=0.72, reverb=0.14,
              params={"levels": DRUM_LEVELS, "kit": {"K": {"tau": 0.1, "click": 0.2}}}),
        Track("bass", "bass", bass, stem="bass", octave=2, gain=0.42, sidechain=0.3,
              mono=True, params={"cutoff": 900.0, "index": 1.0, "highpass": 30.0,
                                 "gate": 0.95}),
        Track("pad", "pad", ["pad"] * 32, stem="harmony", gain=0.62, reverb=0.55,
              sidechain=0.25, chorus=0.5,
              params={"cutoff": 2200.0, "attack": 0.5, "release": 1.2, "detune": 0.42,
                      "highpass": 150.0,
                      "sweep": [(0, 4, 400.0, 9000.0), (20, 24, 500.0, 12000.0)]}),
        Track("bell", "bell", bell, stem="harmony", octave=5, gain=0.2, pan=-0.3, delay=0.45,
              reverb=0.4, params={"tau": 0.6, "index": 2.0, "highpass": 300.0,
                                  "feedback": 0.5}),
        Track("riser", "riser", [None] * 22 + ["rise"] + [None] * 9, stem="fx", gain=0.16,
              reverb=0.35, params={"lo": 300.0, "hi": 8000.0}),
        Track("lead", "lead", lead, stem="lead", octave=5, gain=0.3, pan=0.1, reverb=0.45,
              delay=0.35, chorus=0.4, mono=True,
              params={"cutoff": 3200.0, "glide": 0.09, "vib_cents": 18.0, "highpass": 180.0}),
    ]
    return Score("stage_b", "D", "dorian", STAGE_B_BPM, prog, p, tracks, seed="stage_b-v1",
                 reverb_s=3.2)


# ── stage_c: City, Desert ──────────────────────────────────

def stage_c_score() -> Score:
    prog = (["Em", "Em", "Cmaj7", "B7"]
            + ["Em", "Cmaj7", "Am", "B7"] * 2
            + ["Am", "Am", "Em", "Em"] + ["Cmaj7", "Cmaj7", "B7", "B7"]
            + ["Am", "B7", "Cmaj7", "B7"]
            + ["Em", "Cmaj7", "Am", "B7"] * 2)
    p = {
        # A: il tema in Mi minore, piegato sulla sensibile Re#
        "k5": [(0, 2, "E5"), (2, 2, "G5"), (4, 6, "B5"), (10, 2, "A5"), (12, 4, "G5")],
        "k6": [(0, 4, "G5"), (4, 6, "E5"), (12, 2, "D#5"), (14, 2, "E5")],
        "k7": [(0, 2, "E5"), (2, 2, "A5"), (4, 4, "C6"), (8, 4, "B5"), (12, 4, "A5")],
        "k8": [(0, 6, "B5"), (6, 2, "A5"), (8, 8, "F#5")],
        "k10": [(0, 4, "G5"), (4, 6, "E5"), (12, 4, "B4")],
        "k11": [(0, 4, "C5"), (4, 4, "E5"), (8, 4, "A5"), (12, 4, "G5")],
        "k12": [(0, 8, "F#5"), (8, 4, "D#5"), (12, 4, "B4")],
        # B: riff grave e sincopato
        "r13": [(0, 3, "A4"), (3, 3, "C5"), (6, 2, "E5"), (8, 2, "D#5"), (10, 2, "E5"),
                (12, 4, "C5")],
        "r14": [(0, 3, "C5"), (3, 3, "B4"), (6, 2, "A4"), (8, 8, "E4")],
        "r15": [(0, 3, "G4"), (3, 3, "B4"), (6, 2, "E5"), (8, 2, "D#5"), (10, 2, "E5"),
                (12, 4, "B4")],
        "r16": [(0, 3, "G4"), (3, 3, "F#4"), (6, 2, "E4"), (8, 8, "B3")],
        "r17": [(0, 3, "G4"), (3, 3, "C5"), (6, 2, "E5"), (8, 2, "D#5"), (10, 2, "E5"),
                (12, 4, "G5")],
        "r18": [(0, 3, "B5"), (3, 3, "A5"), (6, 2, "G5"), (8, 8, "E5")],
        "r19": [(0, 3, "F#5"), (3, 3, "A5"), (6, 2, "B5"), (8, 2, "C6"), (10, 2, "B5"),
                (12, 4, "A5")],
        "r20": [(0, 6, "D#5"), (6, 2, "F#5"), (8, 8, "B4")],
        "w23": [(0, 16, "E5")], "w24": [(0, 8, "D#5"), (8, 8, "F#5")],
        "z31": [(0, 2, "C6"), (2, 2, "B5"), (4, 4, "A5"), (8, 4, "E5"), (12, 4, "C5")],
        "z32": [(0, 4, "D#5"), (4, 4, "F#5"), (8, 8, "B5")],
        "pad": [(0, 16, "chord")],
        "stab": [(0, 1, "chord"), (3, 1, "chord", 0.8), (6, 2, "chord", 0.9),
                 (10, 1, "chord", 0.8), (12, 2, "chord")],
        "oct8": bass_oct8(),
        "oct16": [(s, 1, "c0" if (s // 2) % 2 == 0 else "c0+1", 1.0 if s % 4 == 0 else 0.75)
                  for s in range(16)],
        "arp": ARP16,
        "rise": [(0, 32, "E5")],
        # batteria
        "in1": beat(K=CRASH, C=CRASH, h=HAT8),
        "in2": beat(h=HAT8),
        "in3": beat(K="x.....x...x.....", h="xgxgxgxgxgxgxgxg"),
        "in4": beat(K="x.....x...x.....", S="........g.g.xxXX", h="xgxgxgxg........"),
        "dc": beat(K="x.....x...x.....", S=BACK, P="....x.......x...", h="xgxgxgxgxgxgxgxg"),
        "dc_c": beat(K="x.....x...x.....", S=BACK, P="....x.......x...",
                     h=".gxgxgxgxgxgxgxg", C=CRASH),
        "dc_f": beat(K="x.....x...x.....", S="....X.......X.xx", h="xgxgxgxgxgxg...."),
        "db": beat(K="x..x..x...x..x..", S=BACK, h=HAT8, o="......x.......x."),
        "bl1": beat(K=FOUR, h="xgxgxgxgxgxgxgxg"),
        "bl2": BUILD8,
        "roll": ROLL_UP,
        "drop": beat(K="x.....x...x.....", S=BACK, P="....x.......x...",
                     h=".gxgxgxgxgxgxgxg", C=CRASH, B=CRASH),
        "fill": FILL_TOMS,
    }
    lead = ([None] * 4 + ["k5", "k6", "k7", "k8", "k5", "k10", "k11", "k12"]
            + ["r13", "r14", "r15", "r16", "r17", "r18", "r19", "r20"]
            + [None, None, "w23", "w24"]
            + ["k5", "k6", "k7", "k8", "k5", "k10", "z31", "z32"])
    drums = (["in1", "in2", "in3", "in4"]
             + ["dc_c"] + ["dc"] * 6 + ["dc_f"]
             + ["dc_c"] + ["db"] * 6 + ["dc_f"]
             + ["bl1", "bl1", "bl2", "roll"]
             + ["drop"] + ["dc"] * 6 + ["fill"])
    bass = ["oct8"] * 23 + ["oct16"] + ["oct8"] * 8
    pad = ["pad"] * 12 + [None] * 8 + ["pad"] * 12
    stab = [None] * 12 + ["stab"] * 8 + [None] * 4 + ["stab"] * 8
    arp = [None] * 4 + ["arp"] * 8 + [None] * 12 + ["arp"] * 8
    tracks = [
        Track("drums", "drums", drums, stem="drums", gain=0.8, reverb=0.1,
              params={"levels": DRUM_LEVELS,
                      "kit": {"K": {"f_hi": 130.0, "f_lo": 45.0, "tau": 0.16},
                              "S": {"tone_hz": 160.0, "gate_s": 0.32}}}),
        Track("bass", "bass", bass, stem="bass", octave=2, gain=0.42, sidechain=0.4,
              mono=True, params={"cutoff": 1500.0, "index": 2.4, "highpass": 32.0,
                                 "gate": 0.7}),
        Track("pad", "pad", pad, stem="harmony", gain=0.5, reverb=0.4, sidechain=0.5,
              chorus=0.3, params={"cutoff": 1100.0, "attack": 0.2, "release": 0.8,
                                  "highpass": 160.0,
                                  "sweep": [(20, 24, 400.0, 6000.0)]}),
        Track("stab", "pad", stab, stem="harmony", gain=0.36, pan=-0.15, reverb=0.25,
              sidechain=0.3, delay=0.2,
              params={"cutoff": 3200.0, "attack": 0.003, "release": 0.12, "highpass": 200.0}),
        Track("arp", "arp", arp, stem="harmony", octave=3, gain=0.2, pan=0.3, delay=0.35,
              reverb=0.15, sidechain=0.3, mono=True,
              params={"bright": 0.6, "tau": 0.1, "highpass": 200.0}),
        Track("riser", "riser", [None] * 22 + ["rise"] + [None] * 9, stem="fx", gain=0.18,
              reverb=0.2, params={"lo": 200.0, "hi": 7000.0}),
        Track("lead", "lead", lead, stem="lead", octave=5, gain=0.3, reverb=0.25,
              delay=0.3, chorus=0.15, mono=True,
              params={"cutoff": 3000.0, "glide": 0.04, "drive": 1.6, "highpass": 160.0}),
    ]
    return Score("stage_c", "E", "harmonic_minor", STAGE_C_BPM, prog, p, tracks,
                 seed="stage_c-v1", reverb_s=2.0)


# ── stage_d: Space, finale ─────────────────────────────────

def stage_d_score() -> Score:
    prog = (["Am", "F", "C", "G"] * 2 + ["Am", "F", "G", "Am"]
            + ["F", "G", "Em", "Am"] + ["F", "G", "Am", "G"]
            + ["Dm", "Em", "F", "G"]
            + ["Am", "F", "C", "G"] + ["Am", "F", "G", "G"])
    h1, h2, h3, h4 = THEME_HOOK
    p = {
        "h1": h1, "h2": h2, "h3": h3, "h4": h4,
        # A variato (revisione S3: prima le battute 5-12 erano le 1-8 del
        # title nota per nota e sugli stessi accordi): la testa si allarga
        # all'ottava e ricade, poi la stessa cellula in sequenza su Do
        # maggiore; il tema letterale arriva dalla seconda frase e nel drop,
        # il ritorno a casa del finale.
        "v5": [(0, 2, "A4"), (2, 2, "C5"), (4, 2, "E5"), (6, 2, "A5"), (8, 4, "G5"),
               (12, 4, "E5")],
        "v6": [(0, 4, "F5"), (4, 4, "C5"), (8, 2, "A4"), (10, 2, "C5"), (12, 4, "F5")],
        "v7": [(0, 2, "C5"), (2, 2, "E5"), (4, 2, "G5"), (6, 2, "C6"), (8, 4, "B5"),
               (12, 4, "G5")],
        "h7": [(0, 2, "D5"), (2, 2, "G5"), (4, 4, "B5"), (8, 4, "G5"), (12, 4, "D5")],
        "h8": [(0, 6, "C5"), (6, 2, "B4"), (8, 8, "A4")],
        "n13": [(0, 2, "A5"), (2, 2, "C6"), (4, 2, "A5"), (6, 2, "F5"), (8, 4, "C6"),
                (12, 4, "A5")],
        "n14": [(0, 2, "B5"), (2, 2, "D6"), (4, 2, "B5"), (6, 2, "G5"), (8, 4, "D6"),
                (12, 4, "B5")],
        "n15": [(0, 4, "E6"), (4, 4, "B5"), (8, 4, "G5"), (12, 4, "E5")],
        "n16": [(0, 6, "A5"), (6, 2, "G5"), (8, 4, "E5"), (12, 4, "C5")],
        "n19": [(0, 4, "A5"), (4, 4, "C6"), (8, 8, "E6")],
        "n20": [(0, 8, "D6"), (8, 4, "B5"), (12, 4, "G5")],
        "w21": [(0, 16, "F5")], "w22": [(0, 16, "G5")], "w23": [(0, 16, "A5")],
        "w24": [(0, 8, "B5"), (8, 8, "D6")],
        "pad": [(0, 16, "chord")],
        "counter": [(0, 4, "c2"), (4, 4, "c1"), (8, 4, "c0+1"), (12, 4, "c1")],
        "arp": ARP16,
        "arp2": [(s, 1, ["c2", "c0+1", "c1+1", "c0+1"][k % 4], 0.8)
                 for k, s in enumerate(range(1, 16, 2))],
        "b8": bass8(),
        "gal": bass16(jumps=(6, 14)),
        "rise": [(0, 32, "A5")],
        "in1": beat(K=FOUR, C=CRASH, h=HAT8),
        "in2": beat(K=FOUR, h=HAT8),
        "in3": beat(K=FOUR, S=BACK, h=HAT8),
        "in4": beat(K=FOUR, S="....X.......xxXX", h="x.x.x.x.x.x....."),
        "a": beat(K=FOUR, S=BACK, h="xgxgxgxgxgxgxgxg", o="..............x."),
        "a_c": beat(K=FOUR, S=BACK, h="..xgxgxgxgxgxgxg", o="..............x.", C=CRASH),
        "a_f": beat(K=FOUR, S="....X.......X.xg", h="xgxgxgxgxgxg...."),
        "b": beat(K=FOUR, S=BACK, P="....x.......x...", h="xgxgxgxgxgxgxgxg", o=OPEN_OFF),
        "b_c": beat(K=FOUR, S=BACK, P="....x.......x...", h=".gxgxgxgxgxgxgxg", o=OPEN_OFF,
                    C=CRASH),
        "bl1": beat(K=FOUR, S="....x.......x...", h=HAT8),
        "bl2": BUILD8,
        "roll": ROLL_UP,
        "drop": beat(K=FOUR, S=BACK, P="....x.......x...", h=".gxgxgxgxgxgxgxg", o=OPEN_OFF,
                     C=CRASH, B=CRASH),
        "fill": FILL_TOMS,
    }
    for k in ("h1", "h2", "h3", "h4", "h7", "n13", "n14", "n15", "n16", "n19", "n20"):
        p[k + "_lo"] = octave(p[k], -1)
    lead = ([None] * 4 + ["v5", "v6", "v7", "h4", "h1", "h2", "h7", "h8"]
            + ["n13", "n14", "n15", "n16", "n13", "n14", "n19", "n20"]
            + ["w21", "w22", "w23", "w24"]
            + ["h1", "h2", "h3", "h4", "h1", "h2", "h7", "h4"])
    lead2 = ([None] * 12 + ["n13_lo", "n14_lo", "n15_lo", "n16_lo", "n13_lo", "n14_lo",
                            "n19_lo", "n20_lo"] + [None] * 4
             + ["h1_lo", "h2_lo", "h3_lo", "h4_lo", "h1_lo", "h2_lo", "h7_lo", "h4_lo"])
    drums = (["in1", "in2", "in3", "in4"]
             + ["a_c"] + ["a"] * 6 + ["a_f"]
             + ["b_c"] + ["b"] * 6 + ["a_f"]
             + ["bl1", "bl1", "bl2", "roll"]
             + ["drop"] + ["b"] * 6 + ["fill"])
    bass = ["b8"] * 12 + ["gal"] * 8 + ["b8"] * 4 + ["gal"] * 8
    counter = [None] * 12 + ["counter"] * 8 + [None] * 4 + ["counter"] * 8
    arp2 = [None] * 8 + ["arp2"] * 12 + [None] * 4 + ["arp2"] * 8
    tracks = [
        Track("drums", "drums", drums, stem="drums", gain=0.8, reverb=0.08,
              params={"levels": DRUM_LEVELS}),
        Track("bass", "bass", bass, stem="bass", octave=2, gain=0.4, sidechain=0.45,
              mono=True, params={"cutoff": 2200.0, "index": 2.0, "highpass": 32.0,
                                 "gate": 0.8}),
        Track("pad", "pad", ["pad"] * 32, stem="harmony", gain=0.5, reverb=0.4,
              sidechain=0.55, chorus=0.35,
              params={"cutoff": 2600.0, "attack": 0.1, "release": 0.6, "highpass": 160.0,
                      "sweep": [(0, 4, 700.0, 12000.0), (20, 24, 600.0, 14000.0)]}),
        Track("arp", "arp", ["arp"] * 32, stem="harmony", octave=4, gain=0.2, pan=0.3,
              delay=0.35, reverb=0.15, sidechain=0.3, mono=True,
              params={"bright": 1.0, "highpass": 250.0, "sweep": [(0, 4, 900.0, 14000.0)]}),
        Track("arp2", "arp", arp2, stem="harmony", octave=4, gain=0.14, pan=-0.35, delay=0.3,
              reverb=0.2, sidechain=0.3, mono=True,
              params={"bright": 0.7, "tau": 0.09, "highpass": 300.0}),
        Track("counter", "bell", counter, stem="harmony", octave=5, gain=0.15, pan=-0.2,
              reverb=0.35, delay=0.3, params={"tau": 0.5, "highpass": 300.0}),
        Track("riser", "riser", [None] * 22 + ["rise"] + [None] * 9, stem="fx", gain=0.2,
              reverb=0.2, params={"lo": 300.0, "hi": 10000.0}),
        Track("lead", "lead", lead, stem="lead", octave=5, gain=0.31, reverb=0.3,
              delay=0.28, chorus=0.25, mono=True,
              params={"cutoff": 4800.0, "glide": 0.045, "highpass": 180.0}),
        Track("lead2", "lead", lead2, stem="lead", octave=4, gain=0.15, pan=0.15,
              reverb=0.25, mono=True,
              params={"cutoff": 3000.0, "glide": 0.045, "highpass": 120.0}),
    ]
    return Score("stage_d", "A", "minor", STAGE_D_BPM, prog, p, tracks, seed="stage_d-v1")


# ── boss e boss_final ──────────────────────────────────────

def _boss(semis: int, final: bool) -> Score:
    prog = (["Dm", "Dm", "Bb", "A"]
            + ["Dm", "Bb", "Gm", "A7"] * 2
            + ["Bb", "Gm", "Dm", "A"]
            + ["Gm", "Gm", "A", "A7"]
            + ["Dm", "Bb", "Gm", "A7"])
    p = {
        # riff: la testa del tema (Re-Fa-La) e la discesa Sol-Fa-Mi-Fa
        "r5": [(0, 2, "D5"), (2, 2, "F5"), (4, 4, "A5"), (8, 2, "G5"), (10, 2, "F5"),
               (12, 2, "E5"), (14, 2, "F5")],
        "r6": [(0, 4, "F5"), (4, 4, "D5"), (8, 2, "C#5"), (10, 2, "D5"), (12, 4, "F5")],
        "r7": [(0, 2, "G5"), (2, 2, "A#5"), (4, 4, "A5"), (8, 2, "G5"), (10, 2, "F5"),
               (12, 4, "D5")],
        "r8": [(0, 4, "E5"), (4, 4, "C#5"), (8, 4, "A4"), (12, 2, "C#5"), (14, 2, "E5")],
        "r9": [(0, 2, "A5"), (2, 2, "D6"), (4, 4, "C#6"), (8, 4, "A5"), (12, 4, "F5")],
        "r10": [(0, 4, "A#5"), (4, 4, "A5"), (8, 4, "F5"), (12, 4, "D5")],
        "r11": [(0, 2, "G5"), (2, 2, "A5"), (4, 4, "A#5"), (8, 4, "D6"), (12, 4, "A#5")],
        "r12": [(0, 8, "C#6"), (8, 8, "A5")],
        "q13": [(0, 3, "D5"), (3, 3, "F5"), (6, 2, "A#5"), (8, 3, "A5"), (11, 3, "F5"),
                (14, 2, "D5")],
        "q14": [(0, 3, "G5"), (3, 3, "A#5"), (6, 2, "D6"), (8, 3, "C#6"), (11, 3, "A#5"),
                (14, 2, "G5")],
        "q15": [(0, 3, "F5"), (3, 3, "A5"), (6, 2, "D6"), (8, 8, "A5")],
        "q16": [(0, 4, "E5"), (4, 4, "A5"), (8, 4, "C#6"), (12, 4, "E6")],
        "l19": [(0, 16, "E5")], "l20": [(0, 8, "G5"), (8, 8, "C#6")],
        "pad": [(0, 16, "chord")],
        "stab": [(0, 2, "chord"), (3, 2, "chord", 0.8), (6, 2, "chord", 0.9),
                 (10, 2, "chord", 0.8), (12, 4, "chord")],
        "ost": [(s, 1, "c0+1" if s % 4 == 3 else "c0", 1.0 if s % 4 == 0 else 0.7)
                for s in range(16)],
        "bh": [(0, 8, "c0"), (8, 8, "c0", 0.8)],
        "arp": ARP16,
        "barp": [(s, 2, tok, 1.0 if s % 8 == 0 else 0.75) for s, tok in
                 zip(range(0, 16, 2), ["c0", "c1", "c2", "c0+1", "c2", "c1", "c0+1", "c2"])],
        "rise": [(0, 32, "A5")],
        "in1": beat(K=FOUR, C=CRASH, B=CRASH, h=HAT8),
        "in2": beat(K="x..x..x.x...x...", S=BACK, h="xgxgxgxgxgxgxgxg"),
        "in4": beat(K=FOUR, S="....X.......xxXX", h="xgxgxgxgxgxg...."),
        "d": beat(K="x..x..x.x...x...", S=BACK, h="xgxgxgxgxgxgxgxg", o="..............x."),
        "d_c": beat(K="x..x..x.x...x...", S=BACK, h="..xgxgxgxgxgxgxg", C=CRASH),
        "d_f": beat(K=FOUR, S="....X.......X.xx", h="xgxgxgxgxgxg....", T="..............x."),
        "half": beat(K="x.......x.......", S="........X.......", h=HAT8),
        "bl": BUILD8,
        "roll": ROLL_UP,
        "drop": beat(K="x..x..x.x...x...", S=BACK, h="..xgxgxgxgxgxgxg", C=CRASH, B=CRASH),
        "fill": FILL_TOMS,
    }
    for k in ("r5", "r6", "r7", "r8", "r9", "r10", "r11", "r12", "q13", "q14", "q15", "q16"):
        p[k + "_lo"] = octave(p[k], -1)
    lead = ([None] * 4 + ["r5", "r6", "r7", "r8", "r9", "r10", "r11", "r12"]
            + ["q13", "q14", "q15", "q16"] + [None, None, "l19", "l20"]
            + ["r5", "r6", "r7", "r8"])
    lead2 = [None] * 20 + ["r5_lo", "r6_lo", "r7_lo", "r8_lo"]
    drums = (["in1", "in2", "in2", "in4"]
             + ["d_c"] + ["d"] * 6 + ["d_f"]
             + ["d_c", "d", "d", "d_f"]
             + ["half", "half", "bl", "roll"]
             + ["drop", "d", "d", "fill"])
    bass = ["ost"] * 16 + ["bh", "bh", "ost", "ost"] + ["ost"] * 4
    pad = [None] * 4 + ["pad"] * 8 + [None] * 4 + ["pad"] * 4 + [None] * 4
    stab = ["stab"] * 4 + [None] * 8 + ["stab"] * 4 + [None] * 4 + ["stab"] * 4
    arp = [None] * 4 + ["arp"] * 8 + [None] * 8 + ["arp"] * 4
    if final:
        # strato extra di Eclipse: lead raddoppiato anche nel secondo
        # periodo e nel B, campane a ottavi, piatti a ogni frase
        lead2 = ([None] * 8 + ["r9_lo", "r10_lo", "r11_lo", "r12_lo",
                               "q13_lo", "q14_lo", "q15_lo", "q16_lo"]
                 + [None] * 4 + ["r5_lo", "r6_lo", "r7_lo", "r8_lo"])
        drums = (["in1", "in2", "in2", "in4"]
                 + ["d_c", "d", "d", "d", "d_c", "d", "d", "d_f"]
                 + ["d_c", "d", "d", "d_f"]
                 + ["half", "half", "bl", "roll"]
                 + ["drop", "d", "d_c", "fill"])
    bell = [None] * 4 + ["barp"] * 20 if final else None
    if semis:
        prog = [transpose_chord(c, semis) for c in prog]
        p = {k: transpose_pattern(v, semis) for k, v in p.items()}
    tracks = [
        Track("drums", "drums", drums, stem="drums", gain=0.82, reverb=0.07,
              params={"levels": dict(DRUM_LEVELS, h=0.32),
                      "kit": {"K": {"f_hi": 170.0, "tau": 0.1, "click": 0.45},
                              "S": {"tone_hz": 200.0, "gate_s": 0.22}}}),
        Track("bass", "bass", bass, stem="bass", octave=2, gain=0.4, sidechain=0.35,
              mono=True, params={"cutoff": 2600.0, "index": 2.6, "highpass": 32.0,
                                 "gate": 0.72}),
        Track("pad", "pad", pad, stem="harmony", gain=0.48, reverb=0.35, sidechain=0.5,
              chorus=0.3, params={"cutoff": 2000.0, "attack": 0.1, "release": 0.5,
                                  "highpass": 160.0, "sweep": [(16, 20, 500.0, 9000.0)]}),
        Track("stab", "pad", stab, stem="harmony", gain=0.4, reverb=0.22, sidechain=0.3,
              params={"cutoff": 3800.0, "attack": 0.003, "release": 0.1, "highpass": 180.0}),
        Track("arp", "arp", arp, stem="harmony", octave=4, gain=0.18, pan=0.3, delay=0.3,
              reverb=0.12, sidechain=0.3, mono=True,
              params={"bright": 1.0, "tau": 0.09, "highpass": 250.0}),
        Track("riser", "riser", [None] * 18 + ["rise"] + [None] * 5, stem="fx", gain=0.2,
              reverb=0.2, params={"lo": 300.0, "hi": 10000.0}),
        Track("lead", "lead", lead, stem="lead", octave=5, gain=0.29, reverb=0.22,
              delay=0.22, chorus=0.15, mono=True,
              params={"cutoff": 6000.0, "glide": 0.03, "drive": 1.8, "vib_cents": 10.0,
                      "highpass": 180.0}),
        Track("lead2", "lead", lead2, stem="lead", octave=4, gain=0.15, pan=-0.15,
              reverb=0.2, mono=True,
              params={"cutoff": 3500.0, "glide": 0.03, "drive": 1.4, "highpass": 120.0}),
    ]
    if bell is not None:
        tracks.append(Track("bell", "bell", bell, stem="harmony", octave=5, gain=0.13,
                            pan=-0.3, delay=0.3, reverb=0.3,
                            params={"tau": 0.35, "index": 2.6, "highpass": 400.0}))
    key = NOTE_NAMES[(pitch_class("D") + semis) % 12]
    name = "boss_final" if final else "boss"
    return Score(name, key, "harmonic_minor", BOSS_BPM, prog, p, tracks, seed=f"{name}-v1",
                 reverb_s=1.8)


def boss_score() -> Score:
    return _boss(0, final=False)


def boss_final_score() -> Score:
    """Eclipse: il tema del boss un tono sopra, con lo strato extra."""
    return _boss(2, final=True)
