"""Gli stage della campagna: 7 stage di circa 3:30, ondate scriptate e boss.

Dati puri (dataclass congelate) letti da `src/sim/stage_director.py`. Uno
stage e' una sequenza di eventi a tempo di copione (`t` in secondi dal suo
inizio; il copione si ferma mentre un boss di meta' stage e' in gioco):
- `Wave`: `count` nemici di un archetipo di src/sim/enemies.py in una
  formazione di src/sim/patterns.py attorno alla quota `y` (frazione
  dell'altezza; None = estratta con l'RNG del World);
- `Field`: campo di asteroidi di `seconds` secondi (evento hazard_start);
- `Drop`: un potenziamento che entra da destra;
- `MidBoss`: un boss a meta' stage (il copione riprende quando muore).
Dopo `length` secondi di copione, finite le ondate, arriva il boss dello
stage (`boss`, chiave di src/content/bosses.py) col suo avviso.

| # | stage | bioma | musica | boss |
|---|---|---|---|---|
| 1 | MOUNTAIN PASS | mountain | stage_a | HERON (frigate) |
| 2 | OPEN SEA | sea | stage_b | LEVIATHAN (carrier) |
| 3 | DEEP JUNGLE | jungle | stage_a | MAMBA (serpent) |
| 4 | DUNE SEA | desert | stage_c | BASTION (fortress) |
| 5 | FROZEN SHELF | arctic | stage_b | GLACIER (frigate mk2) |
| 6 | NEON CITY | city | stage_c | SKYHOLD (carrier mk2) |
| 7 | ECLIPSE | space | stage_d | HYDRA a meta', ECLIPSE (finale) |

Curva di difficolta' (moltiplicatori dello stage, poi quelli di
Easy/Normal/Hard di src/sim/difficulty.py): tabella `_CURVE`, dallo stage 2
in su. Crescono velocita', cadenza, proiettili, elite, vita dei nemici (`hp`),
numero di nemici per ondata (`density`), rinforzi (`_REINFORCEMENTS`), ritmo
degli attacchi dei boss (`boss_rate`) e, di pari passo, il tetto dell'arma
(`weapon_cap`, 5 -> 10: src/upgrades.py). Misura: tools/campaign_report.py.
Lo stage 1 e' scritto a mano (fetta verticale) e fa da riferimento; gli
altri seguono la stessa coreografia in sei movimenti (apertura, crescita,
campo, picco, respiro, finale) con gli archetipi del loro bioma.

`start_loadout`: potenziamenti di chi parte da questo stage dalla selezione
(chi arriva dallo stage prima tiene i suoi).
"""

from dataclasses import dataclass, field

from src import strings as S


@dataclass(frozen=True)
class Wave:
    t: float
    kind: str
    count: int = 1
    formation: str = "line"
    y: float | None = 0.5
    elite: bool = False


@dataclass(frozen=True)
class Field:
    t: float
    seconds: float = 5.0
    gap: int = 22                       # passi tra due asteroidi
    sizes: tuple = (("s", 0.45), ("m", 0.35), ("l", 0.20))
    speed: tuple = (0.9, 1.6)


@dataclass(frozen=True)
class Drop:
    t: float
    ptype: str
    y: float = 0.5


@dataclass(frozen=True)
class MidBoss:
    t: float
    boss: str


@dataclass(frozen=True)
class Stage:
    number: int
    key: str
    name: str
    tagline: str
    biome: str
    music: str
    boss: str
    length: float                       # secondi di copione prima del boss
    events: tuple
    speed: float = 1.0
    fire: float = 1.0
    bullet: float = 1.0
    elite: float = 0.0
    hp: float = 1.0                     # vita dei nemici (non dei boss)
    boss_rate: float = 1.0              # ritmo degli attacchi del boss (pause / boss_rate)
    weapon_cap: int = 5                 # livello massimo dell'arma
    start_loadout: dict = field(default_factory=dict)

    @property
    def boss_music(self):
        from src.content.bosses import BOSSES
        return "boss_final" if BOSSES[self.boss].final else "boss"


def _sorted(events):
    return tuple(sorted(events, key=lambda e: e.t))


# ── Stage 1: scritto a mano (fetta verticale) ──────────────

STAGE_1 = Stage(
    number=1, key="mountain", name=S.STAGE_NAMES["mountain"],
    tagline=S.STAGE_TAGLINES["mountain"],
    biome="mountain", music="stage_a", boss="heron", length=136,
    events=_sorted((
        # apertura: solo Drone, per imparare
        Wave(2, "drone", 3, "line", 0.5),
        Wave(6, "drone", 4, "column", 0.3),
        Wave(10, "drone", 4, "column", 0.7),
        Wave(14, "drone", 5, "vee", 0.5),
        Drop(16, "weapon", 0.5),
        # crescita: Weaver e Diver
        Wave(20, "weaver", 2, "column", 0.35),
        Wave(23, "drone", 4, "line", 0.65),
        Wave(27, "weaver", 3, "stagger", 0.6),
        Wave(31, "diver", 2, "pincer", None),
        Wave(35, "drone", 6, "vee", 0.45),
        Wave(39, "weaver", 3, "column", 0.25),
        Wave(41, "weaver", 3, "column", 0.75),
        Drop(44, "shield", 0.4),
        Wave(46, "diver", 4, "pincer", None),
        Wave(51, "drone", 5, "line", 0.5),
        # campo: frana di rocce
        Field(56, seconds=6, gap=20),
        Wave(58, "drone", 3, "column", 0.5),
        # picco: Charger e primo Gunner
        Wave(65, "charger", 1, "line", 0.4),
        Wave(69, "drone", 4, "vee", 0.7),
        Wave(72, "charger", 2, "stagger", 0.55),
        Wave(76, "gunner", 1, "line", 0.3),
        Wave(79, "weaver", 4, "stagger", 0.7),
        Drop(82, "weapon", 0.6),
        Wave(84, "diver", 4, "pincer", None),
        Wave(88, "gunner", 1, "line", 0.7),
        Wave(90, "drone", 6, "vee", 0.35),
        # respiro, poi il Bulwark con il drop garantito
        Wave(97, "drone", 3, "line", 0.5),
        Wave(101, "bulwark", 1, "line", 0.5),
        Wave(105, "weaver", 2, "column", 0.2),
        Wave(105, "weaver", 2, "column", 0.8),
        # finale
        Wave(110, "charger", 2, "line", 0.5),
        Wave(113, "drone", 6, "vee", 0.3),
        Wave(116, "gunner", 2, "line", 0.5),
        Drop(118, "engine", 0.5),
        Wave(120, "diver", 4, "pincer", None),
        Wave(124, "weaver", 4, "stagger", 0.5),
        Wave(128, "drone", 6, "line", 0.5),
        Wave(131, "charger", 2, "stagger", 0.4),
    )),
    start_loadout={},
)


# ── Coreografia comune degli stage 2-7 ─────────────────────
#
# Lettere = ruoli nel bioma: a sciame, b corsia, c traverso, d minaccia,
# e torretta, f pesante. Ogni battuta: (secondi, ruolo, numero, formazione,
# quota). Le quote ruotano con lo stage (varieta' senza RNG).

_BEATS = (
    # apertura
    (2, "a", 4, "line"), (6, "a", 4, "column"), (9, "b", 3, "stagger"),
    (13, "a", 5, "vee"), (17, "c", 4, "pincer"), (20, "b", 3, "column"),
    # crescita
    (24, "d", 1, "line"), (27, "a", 6, "vee"), (31, "b", 4, "stagger"),
    (35, "e", 1, "line"), (38, "c", 4, "pincer"), (42, "a", 5, "line"),
    (46, "d", 2, "stagger"), (50, "b", 3, "column"),
    # campo (vedi _FIELD_AT), con poche ondate leggere
    (58, "a", 3, "column"), (63, "b", 2, "column"),
    # picco
    (70, "e", 2, "line"), (73, "d", 2, "line"), (76, "a", 6, "vee"),
    (80, "c", 4, "pincer"), (83, "f", 1, "line"), (87, "b", 4, "stagger"),
    (91, "e", 1, "line"), (94, "d", 2, "stagger"),
    # respiro
    (101, "a", 4, "line"), (106, "b", 3, "column"),
    # finale
    (111, "e", 2, "column"), (114, "d", 2, "line"), (117, "a", 6, "vee"),
    (121, "c", 4, "pincer"), (124, "f", 1, "line"), (127, "b", 4, "stagger"),
    (131, "e", 2, "line"), (134, "a", 6, "line"),
)
# Rinforzi: (stage da cui compaiono, secondi, ruolo, numero, formazione), tra
# una battuta e l'altra
_REINFORCEMENTS = (
    (2, 29, "b", 3, "column"), (2, 78, "a", 4, "column"), (2, 119, "b", 3, "column"),
    (3, 11, "c", 3, "pincer"), (3, 44, "a", 4, "stagger"), (3, 89, "a", 4, "vee"),
    (3, 129, "c", 4, "pincer"),
    (4, 22, "a", 5, "vee"), (4, 48, "c", 4, "pincer"), (4, 85, "b", 3, "stagger"),
    (4, 104, "a", 4, "vee"), (4, 116, "b", 4, "stagger"),
    (5, 18, "d", 1, "line"), (5, 40, "b", 4, "stagger"), (5, 60, "a", 4, "vee"),
    (5, 96, "a", 5, "line"), (5, 123, "a", 5, "vee"),
    (6, 7, "b", 3, "stagger"), (6, 33, "f", 1, "line"), (6, 52, "a", 5, "vee"),
    (6, 92, "c", 5, "pincer"), (6, 109, "a", 5, "line"), (6, 133, "f", 1, "line"),
    (7, 15, "e", 2, "line"), (7, 37, "a", 6, "vee"), (7, 65, "d", 2, "stagger"),
    (7, 99, "b", 5, "stagger"), (7, 113, "c", 6, "pincer"), (7, 126, "d", 3, "line"),
)
_FIELD_AT = 54
# stage -> moltiplicatori della curva di difficolta' (lo stage 1 vale 1 ovunque)
_CURVE = {
    2: dict(speed=1.06, fire=1.15, bullet=1.05, elite=0.04, hp=1.5, boss_rate=1.05, weapon_cap=6),
    3: dict(speed=1.12, fire=1.35, bullet=1.10, elite=0.08, hp=2.0, boss_rate=1.10, weapon_cap=7),
    4: dict(speed=1.19, fire=1.55, bullet=1.16, elite=0.12, hp=2.5, boss_rate=1.15, weapon_cap=8),
    5: dict(speed=1.26, fire=1.80, bullet=1.22, elite=0.17, hp=3.0, boss_rate=1.20, weapon_cap=9),
    6: dict(speed=1.33, fire=2.05, bullet=1.28, elite=0.22, hp=4.0, boss_rate=1.25, weapon_cap=10),
    7: dict(speed=1.40, fire=2.30, bullet=1.34, elite=0.28, hp=5.0, boss_rate=1.30, weapon_cap=10),
}
# stage -> nemici per ondata rispetto alla coreografia
_DENSITY = {2: 1.25, 3: 1.4, 4: 1.55, 5: 1.7, 6: 1.85, 7: 2.0}
_COUNT_MAX = 9                          # una `line` da 9 occupa tutta l'altezza
_DROPS = ((15, "weapon"), (44, "shield"), (68, "weapon"), (98, "bomb"), (119, "engine"))
_Y_CYCLE = (0.5, 0.3, 0.7, 0.45, 0.25, 0.75, 0.55, 0.35, 0.65)


def _choreography(number, roles, field_spec, extra=(), skip=()):
    """Eventi di uno stage dalla coreografia comune e dai suoi ruoli."""
    events = []
    beats = _BEATS + tuple(r[1:] for r in _REINFORCEMENTS if number >= r[0])
    for i, (t, role, count, form) in enumerate(beats):
        if t in skip:
            continue
        kind = roles[role]
        y = None if form == "pincer" else _Y_CYCLE[(i + number * 2) % len(_Y_CYCLE)]
        # Bulwark e Gunner in piu' esemplari solo dove la coreografia lo chiede
        if kind == "bulwark":
            count = 1
        else:
            count = min(_COUNT_MAX, int(count * _DENSITY[number] + 0.5))
        events.append(Wave(t, kind, count, form, y))
    events.append(field_spec)
    for k, (t, ptype) in enumerate(_DROPS):
        events.append(Drop(t, ptype, _Y_CYCLE[(k + number) % len(_Y_CYCLE)]))
    events.extend(extra)
    return _sorted(events)


def _loadout(n):
    """Potenziamenti di partenza dalla selezione dello stage `n`."""
    k = n - 1
    return {"weapon": min(9, k + 2), "engine": min(3, k // 2), "shield": min(3, k // 2),
            "bomb": min(2, k // 3), "missiles": min(3, 1 + k // 2)}


STAGE_2 = Stage(
    number=2, key="sea", name=S.STAGE_NAMES["sea"],
    tagline=S.STAGE_TAGLINES["sea"],
    biome="sea", music="stage_b", boss="leviathan", length=136,
    events=_choreography(2, {"a": "drone", "b": "weaver", "c": "diver", "d": "charger",
                             "e": "gunner", "f": "bulwark"},
                         Field(_FIELD_AT, seconds=6, gap=22, sizes=(("s", 0.6), ("m", 0.4)))),
    start_loadout=_loadout(2), **_CURVE[2],
)

STAGE_3 = Stage(
    number=3, key="jungle", name=S.STAGE_NAMES["jungle"],
    tagline=S.STAGE_TAGLINES["jungle"],
    biome="jungle", music="stage_a", boss="mamba", length=136,
    events=_choreography(3, {"a": "weaver", "b": "drone", "c": "diver", "d": "charger",
                             "e": "gunner", "f": "bulwark"},
                         Field(_FIELD_AT, seconds=5, gap=20),
                         extra=(Wave(66, "diver", 4, "pincer", None),)),
    start_loadout=_loadout(3), **_CURVE[3],
)

STAGE_4 = Stage(
    number=4, key="desert", name=S.STAGE_NAMES["desert"],
    tagline=S.STAGE_TAGLINES["desert"],
    biome="desert", music="stage_c", boss="bastion", length=136,
    events=_choreography(4, {"a": "drone", "b": "weaver", "c": "diver", "d": "charger",
                             "e": "gunner", "f": "bulwark"},
                         # tempesta di sabbia: il campo piu' lungo
                         Field(_FIELD_AT, seconds=9, gap=16,
                               sizes=(("s", 0.5), ("m", 0.3), ("l", 0.2)), speed=(1.0, 1.8)),
                         extra=(Wave(98, "bulwark", 1, "line", 0.3),)),
    start_loadout=_loadout(4), **_CURVE[4],
)

STAGE_5 = Stage(
    number=5, key="arctic", name=S.STAGE_NAMES["arctic"],
    tagline=S.STAGE_TAGLINES["arctic"],
    biome="arctic", music="stage_b", boss="glacier", length=136,
    events=_choreography(5, {"a": "diver", "b": "weaver", "c": "diver", "d": "gunner",
                             "e": "gunner", "f": "bulwark"},
                         # ghiaccio: tanti frammenti piccoli
                         Field(_FIELD_AT, seconds=7, gap=14,
                               sizes=(("s", 0.75), ("m", 0.25)), speed=(1.1, 1.9)),
                         extra=(Wave(108, "bulwark", 1, "line", 0.7),)),
    start_loadout=_loadout(5), **_CURVE[5],
)

STAGE_6 = Stage(
    number=6, key="city", name=S.STAGE_NAMES["city"],
    tagline=S.STAGE_TAGLINES["city"],
    biome="city", music="stage_c", boss="skyhold", length=136,
    events=_choreography(6, {"a": "drone", "b": "charger", "c": "diver", "d": "gunner",
                             "e": "gunner", "f": "bulwark"},
                         Field(_FIELD_AT, seconds=5, gap=20),
                         extra=(Wave(66, "charger", 2, "stagger", 0.4),
                                Wave(104, "bulwark", 1, "line", 0.5))),
    start_loadout=_loadout(6), **_CURVE[6],
)

# Stage 7: la coreografia fino al boss di meta' stage (HYDRA a 72 s), poi il
# finale e l'Eclipse
STAGE_7 = Stage(
    number=7, key="space", name=S.STAGE_NAMES["space"],
    tagline=S.STAGE_TAGLINES["space"],
    biome="space", music="stage_d", boss="eclipse", length=136,
    events=_choreography(7, {"a": "drone", "b": "weaver", "c": "diver", "d": "charger",
                             "e": "gunner", "f": "bulwark"},
                         Field(_FIELD_AT, seconds=8, gap=14,
                               sizes=(("s", 0.4), ("m", 0.35), ("l", 0.25)), speed=(1.0, 1.9)),
                         extra=(MidBoss(72, "hydra"),),
                         skip=(73, 76, 80)),
    start_loadout=_loadout(7), **_CURVE[7],
)

STAGES = (STAGE_1, STAGE_2, STAGE_3, STAGE_4, STAGE_5, STAGE_6, STAGE_7)
STAGE_COUNT = len(STAGES)


def get_stage(number):
    """Stage numero `number` (1..7)."""
    return STAGES[number - 1]
