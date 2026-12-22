"""Dati degli archetipi grafici: dimensioni di canvas e hitbox per tipo.

Modulo puro (niente pygame): lo leggono le sorgenti degli sprite
(assets_src/*), le tavole di anteprima e, in M3, la simulazione
(`src/dims.py` / `src/sim/enemies.py`) per le hitbox. La hitbox e' quella
logica, centrata sul canvas come la usa il renderer; il canvas e' solo
grafico (ali, alone, fiamme) e non entra mai nelle collisioni.

Unita': pixel logici a 640x360.

Il piano non fissava le misure degli archetipi diversi dal Drone: quelle
qui sotto sono scelte per la leggibilita' della sagoma e per una scala di
minaccia coerente (piccolo e veloce -> grande e lento). `speed` e `hp`
sono solo indicativi per M3 (il tavolo gameplay decide i valori finali).
"""

# kind -> spec. `frames`: frame di animazione a tempo (2 per tutti), con le
# varianti automatiche `:flash` e `:elite`.
ENEMIES = {
    "drone": {
        "canvas": (24, 20), "hitbox": (18, 14),
        "role": "piccolo e veloce, a sciame; muso a cuneo con visore magenta",
        "speed": "fast", "hp": 1,
    },
    "weaver": {
        "canvas": (28, 22), "hitbox": (20, 14),
        "role": "traiettoria sinuosa; ali a manta viola e doppia coda a nastro",
        "speed": "medium", "hp": 2,
    },
    "diver": {
        "canvas": (30, 16), "hitbox": (22, 8),
        "role": "picchiata a freccia verso il giocatore; sagoma lunga e sottile",
        "speed": "very fast", "hp": 1,
    },
    "charger": {
        "canvas": (34, 24), "hitbox": (24, 16),
        "role": "carica in linea retta; muso a ariete d'acciaio con punte rosse",
        "speed": "burst", "hp": 4,
    },
    "gunner": {
        "canvas": (32, 28), "hitbox": (22, 20),
        "role": "si ferma e spara; disco con torretta centrale e canna lunga",
        "speed": "slow", "hp": 5,
    },
    "bulwark": {
        "canvas": (48, 40), "hitbox": (38, 30),
        "role": "grande corazzato, assorbe colpi; piastre a strati e nucleo",
        "speed": "very slow", "hp": 16,
    },
}

# Rampa scambiata dalla variante elite (base -> elite) per archetipo.
ELITE_SWAP = {
    "drone": {"mg": "or"},
    "weaver": {"mg": "or", "vi": "rd"},
    "diver": {"mg": "or"},
    "charger": {"mg": "or"},
    "gunner": {"mg": "or"},
    "bulwark": {"mg": "or", "vi": "rd"},
}

# Asteroidi: 4 taglie x 3 forme (`asteroid_<taglia><forma>`, forma 0-2),
# 8 frame di rotazione ciascuno, variante `:flash`.
ASTEROIDS = {
    "s": {"canvas": (16, 16), "hitbox": (10, 10), "fps": 10},
    "m": {"canvas": (24, 24), "hitbox": (16, 16), "fps": 8},
    "l": {"canvas": (36, 36), "hitbox": (26, 26), "fps": 6},
    "xl": {"canvas": (52, 52), "hitbox": (38, 38), "fps": 5},
}
ASTEROID_SHAPES = 3
ASTEROID_FRAMES = 8

# Pickup: capsula 16x16, hitbox 12x12, 4 frame di pulsazione.
# tipo -> rampa del simbolo e dell'anello.
PICKUPS = {
    "weapon": {"ramp": "ye", "ring": "cy", "glyph": "W"},
    "engine": {"ramp": "gr", "ring": "cy", "glyph": "E"},
    "shield": {"ramp": "bl", "ring": "cy", "glyph": "S"},
    "bomb": {"ramp": "vi", "ring": "cy", "glyph": "B"},
    "missile": {"ramp": "or", "ring": "bl", "glyph": "M"},
}
PICKUP = {"canvas": (16, 16), "hitbox": (12, 12), "frames": 4}

MISSILE = {"canvas": (16, 8), "hitbox": (10, 4), "frames": 2}

# Esplosioni: solo grafiche (hitbox 0x0), frame scelto dal mondo o a tempo.
EXPLOSIONS = {
    "explosion_s": {"canvas": (24, 24), "frames": 8, "fps": 24},
    "explosion_m": {"canvas": (48, 48), "frames": 10, "fps": 20},
    "explosion_l": {"canvas": (96, 96), "frames": 14, "fps": 18},
}

# Nave del giocatore: hitbox fissa, canvas per tier (vedi assets_src/ship.py).
PLAYER = {"hitbox": (22, 10),
          "tiers": {1: (48, 24), 2: (50, 24), 3: (52, 26), 4: (56, 28), 5: (60, 30),
                    6: (64, 32)}}


def tier_for_weapon(level):
    """Livello dell'arma (0-5, rules v3) -> tier della nave (1-6): `ship_t<tier>`.

    Uguale a src/player.py weapon_tier: un tier per livello.
    """
    return 1 + max(0, min(5, level))


# --------------------------------------------------------------------------
# Boss (A4, kit grafico per M6)
# --------------------------------------------------------------------------
# telaio -> spec grafica. Misure in pixel logici, sullo sprite girato col
# muso a sinistra come lo disegna il renderer (centrato sul rect):
# - `canvas`: dimensione dello sprite; `hitbox`: hitbox consigliata del
#   corpo (w, h), centrata come per gli archetipi (finisce in sprites.json);
# - `core`: punto debole (dx, dy, w, h), con (dx, dy) = centro rispetto al
#   centro del canvas, uguale alla posizione della parte `core` in
#   src/content/bosses.py (test); e' l'ancora `core` dello sprite, dove lo
#   scafo ha l'alloggiamento; il nucleo animato `boss_<telaio>_core` (w x h)
#   lo disegna il renderer sulla parte della simulazione, non e' agganciato;
# - `turret`: sprite `boss_<telaio>_turret` dei cannoni (canvas, hitbox
#   uguale a src/dims.py `BOSS`) e `pos`, le posizioni (dx, dy) delle parti
#   rispetto al centro dello scafo (uguali a src/content/bosses.py; vuoto
#   per l'Eclipse, i cui cannoni orbitano);
# - `mk2`: scambio di rampe della palette degli incontri ripetuti (variante
#   `mk2` di scafo, nucleo, cannoni e segmenti);
# - `muzzles`: bocche di fuoco consigliate (ancore `muzzle<i>` nello
#   sprite), (dx, dy) dal centro del canvas; `muzzle0` e' sempre l'arma
#   principale sull'asse;
# - `accent` / `enrage`: rampe dell'identita' e scambio della variante
#   `enrage` (oltre a `flash`, generata dalla pipeline).
# Il Serpent ha testa, segmenti e coda come sprite separati (la simulazione
# muove i segmenti). L'Eclipse ha tre fasi: la fase 1 e' lo sprite base, le
# altre sono le varianti `phase2` e `phase3` (ciascuna con `_flash` ed
# `_enrage`); `phases` da' hitbox e punto debole consigliati per fase.
BOSSES = {
    "frigate": {
        "canvas": (96, 56), "hitbox": (72, 28),
        "core": (-14, 0, 10, 6),
        "muzzles": ((-48, 0), (-11, -23), (-11, 22)),
        "accent": ("mg", "bl"), "enrage": {"mg": "rd", "bl": "or"},
        "mk2": {"mg": "bl", "bl": "cy"},
        "turret": {"canvas": (16, 12), "hitbox": (12, 8), "pos": ((0, -22), (0, 22))},
        "role": "nave da guerra lunga a prua affilata; torrette dorsale e "
                "ventrale, reattore magenta sull'asse",
    },
    "carrier": {
        "canvas": (128, 72), "hitbox": (108, 52),
        "core": (-40, 0, 12, 8),
        "muzzles": ((-25, 0), (-15, -34), (-15, 33)),
        "accent": ("or", "mg"), "enrage": {"or": "rd", "mg": "rd"},
        "mk2": {"or": "gr", "mg": "cy"},
        "turret": {"canvas": (16, 14), "hitbox": (12, 10), "pos": ((-8, -31), (-8, 31))},
        "role": "portaerei piatta e massiccia; hangar aperto a prua da cui "
                "escono i droni (muzzle0), ponte con luci di pista",
    },
    "serpent": {
        "canvas": (40, 32), "hitbox": (30, 22),
        "core": (-8, 0, 8, 4),
        "muzzles": ((-14, 0),),
        "accent": ("vi", "mg"), "enrage": {"vi": "rd", "mg": "or"},
        "mk2": {"vi": "gr", "mg": "ye"},
        "segment": {"canvas": (24, 20), "hitbox": (16, 14)},
        "tail": {"canvas": (20, 16), "hitbox": (12, 10)},
        "role": "serpente meccanico: testa a fauci aperte con occhi rossi, "
                "segmenti ad anello con luce viola, coda a pinna",
    },
    "fortress": {
        "canvas": (112, 96), "hitbox": (84, 88),
        "core": (-36, 0, 18, 18),
        "muzzles": ((-56, 0), (6, -46), (6, 45), (-35, -31), (-35, 30)),
        "accent": ("mg", "or"), "enrage": {"mg": "rd", "or": "rd"},
        "turret": {"canvas": (20, 16), "hitbox": (16, 12),
                   "pos": ((12, -44), (12, 44), (-30, -28), (-30, 28))},
        "role": "cittadella volante a gradoni; due torri, cinque cannoni, "
                "grande reattore arancio al centro",
    },
    "eclipse": {
        "canvas": (160, 128), "hitbox": (108, 92),
        "core": (-6, 0, 20, 20),
        "muzzles": ((-58, 0), (-12, -56), (-12, 55)),
        "accent": ("vi", "mg"), "enrage": {"vi": "rd", "mg": "rd"},
        "turret": {"canvas": (18, 18), "hitbox": (14, 14), "pos": ()},
        "phases": {
            "phase1": {"hitbox": (108, 92), "core": (-6, 0, 20, 20)},
            "phase2": {"hitbox": (96, 84), "core": (-6, 0, 24, 24)},
            "phase3": {"hitbox": (80, 80), "core": (-6, 0, 28, 28)},
        },
        "phase_enrage": {"phase2": {"vi": "rd", "mg": "rd", "or": "rd"},
                         "phase3": {"or": "rd", "ye": "rd", "mg": "rd", "vi": "rd"}},
        "role": "finale: sfera scura eclissata con corona e lame a mezzaluna; "
                "fase 2 perde la corazza frontale, fase 3 e' incrinata e "
                "incandescente",
    },
}

# Kind degli sprite dei boss: varianti 'flash' ed 'enrage' per tutti, piu'
# 'phase2', 'phase3', 'phase2_flash', 'phase2_enrage', 'phase3_flash' e
# 'phase3_enrage' per l'Eclipse.
BOSS_KINDS = ("boss_frigate", "boss_carrier", "boss_serpent", "boss_serpent_segment",
              "boss_frigate_turret", "boss_carrier_turret", "boss_fortress_turret",
              "boss_eclipse_turret",
              "boss_serpent_tail", "boss_fortress", "boss_eclipse")
