"""Boss della campagna: 7 incontri su 4 telai piu' il finale Eclipse.

Dati puri (dataclass congelate) letti dal motore `src/sim/boss.py`. Un boss
e' uno scafo con parti agganciate (punto debole, cannoni o segmenti), una
vita condivisa da tutte le parti, fasi a soglie di vita e, per ogni fase, un
movimento e una lista di attacchi eseguiti a rotazione.

| incontro | stage | telaio | variante | fasi |
|---|---|---|---|---|
| HERON | 1 Mountain | frigate | - | 2 |
| LEVIATHAN | 2 Sea | carrier | - | 3 |
| MAMBA | 3 Jungle | serpent | - | 2 |
| BASTION | 4 Desert | fortress | - | 3 |
| GLACIER | 5 Arctic | frigate | mk2 | 3 |
| SKYHOLD | 6 City | carrier | mk2 | 3 |
| HYDRA | 7 Space (meta' stage) | serpent | mk2 | 2 |
| ECLIPSE | 7 Space (finale) | eclipse | - | 3 |

Kind degli sprite: `boss_<telaio>` per lo scafo, `boss_<telaio>_core` per il
punto debole, `boss_<telaio>_turret` per cannoni e segmenti; la variante
(`mk2`) e' la palette degli incontri ripetuti (sprite `boss_frigate:mk2`;
se manca nell'atlas resta lo sprite base). Hitbox in src/dims.py `BOSS`.
Le posizioni di nucleo e cannoni coincidono con gli alloggiamenti disegnati
negli sprite (assets_src/archetypes.py `BOSSES`, `core` e `turret.pos`;
test in tests/test_campaign.py).

Armatura di una parte: moltiplicatore del danno, per fase (una tupla piu'
corta vale per le fasi successive con l'ultimo valore). 0 = assorbe i colpi
senza danno, 1 = normale, 2-3 = punto debole. Il nucleo del fortress si apre
e si chiude a ciclo (`Phase.core_cycle`): chiuso vale 0.

Attacchi (`Attack.kind`), sempre preceduti da un telegraph di almeno 0.5 s
(`telegraph_ms`, moltiplicato dalla difficolta'):
    aimed    `count` colpi mirati per cannone (ventaglio di `arc` gradi),
             `volleys` raffiche a `gap` passi; `stride` > 1 usa un
             cannone ogni `stride` (anche per fan)
    fan      ventaglio di `count` colpi su `arc` gradi verso sinistra (o
             mirato con `aimed`), ruotato di `spin` gradi a raffica
    spiral   `count` bracci a 360 gradi, ruotati di `spin` a raffica
    rain     `count` schegge che cadono dall'alto a ogni raffica (x casuali)
    laser    `count` raggi orizzontali: il primo sulla quota della nave,
             gli altri a `spacing` px; avviso per il telegraph, poi attivi
             per `beam_ms`
    minions  `count` nemici `minion` in formazione `formation` davanti al boss
    dash     carica dello scafo lungo la quota agganciata e ritorno

Movimenti (`Phase.move`): hover (oscilla in verticale), track (segue la
quota della nave), figure8, anchor (fermo, il fortress), serpent (testa su
una curva di Lissajous, segmenti sulla sua scia), orbit (Eclipse: cannoni
in orbita attorno allo scafo).
"""

from dataclasses import dataclass

from src import strings as S


@dataclass(frozen=True)
class PartDef:
    role: str                 # 'hull', 'core', 'turret'
    dx: int = 0               # posizione rispetto al centro dello scafo (px)
    dy: int = 0
    armor: tuple = (1,)       # moltiplicatore del danno per fase
    gun: bool = False         # i colpi partono da qui
    orbit_r: int = 0          # Eclipse: raggio dell'orbita (0 = fisso)
    orbit_a0: float = 0.0     # angolo iniziale (gradi)
    segment: int = 0          # serpent: indice del segmento nella scia (1..)


@dataclass(frozen=True)
class Attack:
    kind: str
    telegraph_ms: int = 600
    cooldown_ms: int = 900
    count: int = 3
    volleys: int = 1
    gap: int = 12             # passi tra due raffiche
    arc: float = 40.0         # gradi
    speed: float = 1.0        # moltiplicatore della velocita' dei proiettili
    spin: float = 0.0         # gradi di rotazione per raffica
    aimed: bool = False       # fan centrato sulla nave
    minion: str = "drone"
    formation: str = "column"
    beam_ms: int = 900
    spacing: int = 70         # laser: distanza tra i raggi (px)
    stride: int = 1           # aimed/fan: spara un cannone ogni `stride` (serpent:
                              # sei segmenti a ventaglio fanno un muro di 60 colpi)


@dataclass(frozen=True)
class Phase:
    move: str = "hover"
    speed: float = 1.0        # velocita' del movimento (px per passo, track)
    amp: int = 70             # ampiezza verticale (px)
    period: int = 300         # passi di un'oscillazione
    attacks: tuple = ()
    core_cycle: tuple = ()    # fortress: (passi aperto, passi chiuso)


@dataclass(frozen=True)
class BossDef:
    key: str
    name: str
    frame: str                # telaio: frigate, carrier, serpent, fortress, eclipse
    hp: int
    thresholds: tuple         # frazioni di vita a cui finisce ogni fase
    phases: tuple
    parts: tuple
    points: int = 10000       # premio alla distruzione
    variant: str | None = None
    home_x: float = 0.80      # frazione della larghezza dove si ferma lo scafo
    final: bool = False
    segment_gap: int = 12     # serpent: passi di scia tra due segmenti

    def __post_init__(self):
        assert len(self.thresholds) == len(self.phases) - 1, self.key
        assert all(a > b for a, b in zip(self.thresholds, self.thresholds[1:])), self.key


# Moltiplicatore della vita per difficolta'
HP_MULT = {"easy": 0.8, "normal": 1.0, "hard": 1.2}


def _frigate_parts(core_armor=(2,)):
    return (
        PartDef("hull", armor=(1,)),
        PartDef("core", dx=-14, dy=0, armor=core_armor),
        PartDef("turret", dx=0, dy=-22, armor=(1,), gun=True),
        PartDef("turret", dx=0, dy=22, armor=(1,), gun=True),
    )


def _carrier_parts():
    return (
        PartDef("hull", armor=(1,)),
        PartDef("core", dx=-40, dy=0, armor=(2,), gun=True),
        PartDef("turret", dx=-8, dy=-31, armor=(1,), gun=True),
        PartDef("turret", dx=-8, dy=31, armor=(1,), gun=True),
    )


def _serpent_parts(segments=6):
    parts = [PartDef("hull", armor=(1,)), PartDef("core", dx=-8, dy=0, armor=(2,))]
    parts += [PartDef("turret", armor=(0,), gun=True, segment=i + 1) for i in range(segments)]
    return tuple(parts)


HERON = BossDef(
    key="heron", name=S.BOSS_NAMES["heron"], frame="frigate", hp=360, points=10000,
    thresholds=(0.5,),
    phases=(
        Phase("hover", amp=70, period=560, attacks=(
            Attack("aimed", telegraph_ms=700, cooldown_ms=1100, count=1, volleys=3, gap=10),
            Attack("fan", telegraph_ms=600, cooldown_ms=1200, count=5, arc=50, volleys=2, gap=26),
        )),
        Phase("hover", amp=100, period=700, attacks=(
            Attack("aimed", telegraph_ms=600, cooldown_ms=900, count=2, arc=10, volleys=3, gap=10),
            Attack("laser", telegraph_ms=800, cooldown_ms=900, count=1, beam_ms=700),
            Attack("fan", telegraph_ms=600, cooldown_ms=1000, count=7, arc=70, volleys=3,
                   gap=22, spin=8),
        )),
    ),
    parts=_frigate_parts(),
)

LEVIATHAN = BossDef(
    key="leviathan", name=S.BOSS_NAMES["leviathan"], frame="carrier", hp=950, points=15000,
    thresholds=(0.6, 0.25), home_x=0.82,
    phases=(
        Phase("hover", amp=50, period=500, attacks=(
            Attack("minions", telegraph_ms=600, cooldown_ms=900, count=4, minion="drone",
                   formation="column"),
            Attack("fan", telegraph_ms=600, cooldown_ms=1200, count=5, arc=46, volleys=2, gap=24),
        )),
        Phase("hover", amp=80, period=620, attacks=(
            Attack("minions", telegraph_ms=600, cooldown_ms=800, count=3, minion="weaver",
                   formation="vee"),
            Attack("aimed", telegraph_ms=600, cooldown_ms=900, count=3, arc=16, volleys=2, gap=14),
            Attack("laser", telegraph_ms=800, cooldown_ms=900, count=2, beam_ms=700, spacing=90),
        )),
        Phase("track", speed=0.9, attacks=(
            Attack("spiral", telegraph_ms=600, cooldown_ms=900, count=3, volleys=16, gap=6,
                   spin=13),
            Attack("minions", telegraph_ms=500, cooldown_ms=700, count=4, minion="diver",
                   formation="pincer"),
            Attack("fan", telegraph_ms=500, cooldown_ms=900, count=7, arc=60, volleys=2, gap=20,
                   aimed=True),
        )),
    ),
    parts=_carrier_parts(),
)

MAMBA = BossDef(
    key="mamba", name=S.BOSS_NAMES["mamba"], frame="serpent", hp=520, points=18000,
    thresholds=(0.5,), home_x=0.70, segment_gap=12,
    phases=(
        Phase("serpent", amp=90, period=900, attacks=(
            Attack("aimed", telegraph_ms=700, cooldown_ms=1200, count=1, volleys=1),
            # un segmento su tre (2 ventagli, come i due cannoni della frigate):
            # da tutti e sei il ventaglio era l'unico pattern che il bot con
            # lookahead non riusciva a schivare (QA M6)
            Attack("fan", telegraph_ms=600, cooldown_ms=1200, count=5, arc=40, volleys=2, gap=24,
                   stride=3),
        )),
        Phase("serpent", amp=100, period=800, attacks=(
            Attack("dash", telegraph_ms=800, cooldown_ms=900),
            Attack("aimed", telegraph_ms=600, cooldown_ms=900, count=1, volleys=2, gap=18),
            Attack("spiral", telegraph_ms=600, cooldown_ms=1000, count=4, volleys=10, gap=8,
                   spin=11),
        )),
    ),
    parts=_serpent_parts(6),
)

BASTION = BossDef(
    key="bastion", name=S.BOSS_NAMES["bastion"], frame="fortress", hp=1250, points=22000,
    thresholds=(0.6, 0.3), home_x=0.90,
    # quattro cannoni: gli attacchi a ventaglio ne usano due (`stride`), tutti
    # insieme facevano dello stage 4 il piu' duro della campagna
    phases=(
        Phase("anchor", core_cycle=(180, 120), attacks=(
            Attack("aimed", telegraph_ms=700, cooldown_ms=1000, count=1, volleys=2, gap=16),
            Attack("fan", telegraph_ms=600, cooldown_ms=1100, count=6, arc=56, volleys=2, gap=26,
                   stride=2),
        )),
        Phase("anchor", core_cycle=(180, 120), attacks=(
            Attack("laser", telegraph_ms=800, cooldown_ms=900, count=2, beam_ms=800, spacing=110),
            Attack("minions", telegraph_ms=600, cooldown_ms=900, count=2, minion="charger",
                   formation="line"),
            Attack("aimed", telegraph_ms=600, cooldown_ms=900, count=3, arc=20, volleys=2, gap=14,
                   stride=2),
        )),
        Phase("anchor", core_cycle=(220, 90), attacks=(
            Attack("spiral", telegraph_ms=600, cooldown_ms=800, count=4, volleys=14, gap=7,
                   spin=-12),
            Attack("laser", telegraph_ms=800, cooldown_ms=800, count=3, beam_ms=700, spacing=100),
            Attack("fan", telegraph_ms=500, cooldown_ms=800, count=8, arc=80, volleys=3, gap=18,
                   spin=7, stride=2),
        )),
    ),
    parts=(
        PartDef("hull", armor=(0,)),
        PartDef("core", dx=-36, dy=0, armor=(2,)),
        PartDef("turret", dx=12, dy=-44, armor=(1,), gun=True),
        PartDef("turret", dx=12, dy=44, armor=(1,), gun=True),
        PartDef("turret", dx=-30, dy=-28, armor=(1,), gun=True),
        PartDef("turret", dx=-30, dy=28, armor=(1,), gun=True),
    ),
)

GLACIER = BossDef(
    key="glacier", name=S.BOSS_NAMES["glacier"], frame="frigate", variant="mk2", hp=1400,
    points=26000, thresholds=(0.66, 0.33),
    phases=(
        Phase("hover", amp=90, period=640, attacks=(
            Attack("aimed", telegraph_ms=600, cooldown_ms=900, count=2, arc=12, volleys=3, gap=10),
            Attack("rain", telegraph_ms=600, cooldown_ms=900, count=3, volleys=8, gap=12),
        )),
        Phase("figure8", amp=100, period=720, attacks=(
            Attack("laser", telegraph_ms=700, cooldown_ms=800, count=2, beam_ms=700, spacing=80),
            Attack("fan", telegraph_ms=600, cooldown_ms=900, count=7, arc=70, volleys=3, gap=20,
                   spin=9),
            Attack("rain", telegraph_ms=500, cooldown_ms=800, count=4, volleys=8, gap=10),
        )),
        Phase("track", speed=1.2, attacks=(
            Attack("spiral", telegraph_ms=600, cooldown_ms=800, count=5, volleys=14, gap=7,
                   spin=10),
            Attack("laser", telegraph_ms=700, cooldown_ms=700, count=3, beam_ms=600, spacing=75),
            Attack("aimed", telegraph_ms=500, cooldown_ms=700, count=3, arc=18, volleys=4, gap=9),
        )),
    ),
    parts=_frigate_parts(),
)

SKYHOLD = BossDef(
    key="skyhold", name=S.BOSS_NAMES["skyhold"], frame="carrier", variant="mk2", hp=2200, points=30000,
    thresholds=(0.66, 0.33), home_x=0.82,
    phases=(
        Phase("hover", amp=70, period=560, attacks=(
            Attack("minions", telegraph_ms=600, cooldown_ms=800, count=2, minion="gunner",
                   formation="line"),
            Attack("fan", telegraph_ms=600, cooldown_ms=900, count=7, arc=60, volleys=3, gap=20),
        )),
        Phase("figure8", amp=90, period=720, attacks=(
            Attack("spiral", telegraph_ms=600, cooldown_ms=800, count=4, volleys=16, gap=6,
                   spin=14),
            Attack("minions", telegraph_ms=500, cooldown_ms=700, count=4, minion="diver",
                   formation="pincer"),
            Attack("laser", telegraph_ms=700, cooldown_ms=800, count=3, beam_ms=700, spacing=90),
        )),
        Phase("track", speed=1.1, attacks=(
            Attack("aimed", telegraph_ms=500, cooldown_ms=700, count=3, arc=20, volleys=4, gap=9),
            Attack("spiral", telegraph_ms=500, cooldown_ms=700, count=6, volleys=14, gap=6,
                   spin=-12),
            Attack("minions", telegraph_ms=500, cooldown_ms=700, count=2, minion="charger",
                   formation="stagger"),
        )),
    ),
    parts=_carrier_parts(),
)

HYDRA = BossDef(
    key="hydra", name=S.BOSS_NAMES["hydra"], frame="serpent", variant="mk2", hp=950, points=26000,
    thresholds=(0.5,), home_x=0.70, segment_gap=10,
    phases=(
        Phase("serpent", amp=100, period=820, attacks=(
            Attack("aimed", telegraph_ms=600, cooldown_ms=1000, count=1, volleys=2, gap=16),
            Attack("dash", telegraph_ms=700, cooldown_ms=800),
        )),
        Phase("serpent", amp=110, period=820, attacks=(
            Attack("spiral", telegraph_ms=600, cooldown_ms=800, count=5, volleys=12, gap=7,
                   spin=12),
            Attack("dash", telegraph_ms=600, cooldown_ms=700),
            Attack("rain", telegraph_ms=500, cooldown_ms=700, count=4, volleys=8, gap=10),
        )),
    ),
    parts=_serpent_parts(8),
)

ECLIPSE = BossDef(
    key="eclipse", name=S.BOSS_NAMES["eclipse"], frame="eclipse", hp=2400, points=60000,
    thresholds=(0.66, 0.33), home_x=0.80, final=True,
    phases=(
        # 1: guscio chiuso, cannoni in orbita
        Phase("orbit", amp=60, period=600, attacks=(
            Attack("spiral", telegraph_ms=700, cooldown_ms=900, count=4, volleys=16, gap=7,
                   spin=11),
            Attack("aimed", telegraph_ms=600, cooldown_ms=900, count=1, volleys=3, gap=12),
        )),
        # 2: il nucleo si scopre, laser e scorta
        Phase("figure8", amp=100, period=760, attacks=(
            Attack("laser", telegraph_ms=800, cooldown_ms=800, count=3, beam_ms=800, spacing=90),
            Attack("minions", telegraph_ms=500, cooldown_ms=700, count=4, minion="weaver",
                   formation="stagger"),
            Attack("fan", telegraph_ms=600, cooldown_ms=800, count=9, arc=90, volleys=3, gap=18,
                   spin=10),
        )),
        # 3: disperato
        Phase("track", speed=1.2, attacks=(
            Attack("rain", telegraph_ms=500, cooldown_ms=600, count=5, volleys=10, gap=9),
            Attack("dash", telegraph_ms=700, cooldown_ms=700),
            Attack("spiral", telegraph_ms=500, cooldown_ms=700, count=6, volleys=18, gap=6,
                   spin=-13),
            Attack("laser", telegraph_ms=700, cooldown_ms=700, count=2, beam_ms=600, spacing=120),
        )),
    ),
    parts=(
        PartDef("hull", armor=(0, 1, 1)),
        PartDef("core", dx=-6, dy=0, armor=(1, 2, 3)),
        PartDef("turret", armor=(1,), gun=True, orbit_r=46, orbit_a0=0),
        PartDef("turret", armor=(1,), gun=True, orbit_r=46, orbit_a0=90),
        PartDef("turret", armor=(1,), gun=True, orbit_r=46, orbit_a0=180),
        PartDef("turret", armor=(1,), gun=True, orbit_r=46, orbit_a0=270),
    ),
)

BOSSES = {b.key: b for b in (HERON, LEVIATHAN, MAMBA, BASTION, GLACIER, SKYHOLD, HYDRA,
                             ECLIPSE)}
FRAMES = ("frigate", "carrier", "serpent", "fortress", "eclipse")


def get_boss(key):
    return BOSSES[key]
